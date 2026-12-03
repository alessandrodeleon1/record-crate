"""Order status flow and who is allowed to see what."""

from django.test import TestCase
from django.urls import reverse

from recordcrate import services
from recordcrate.models import Orders

from .helpers import make_copy, make_user


class OrderStatusFlowTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        item = make_copy(self.seller, price="20.00")
        services.add_to_cart(self.buyer, item.pk)
        cart = Orders.objects.get(placed_by=self.buyer)
        self.order = services.checkout(self.buyer, cart.pk, "1 Main St")

    def test_full_flow_pending_shipped_arrived(self):
        self.assertEqual(self.order.shipping_status, Orders.PENDING)

        services.mark_shipped(self.seller, self.order.pk)
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipping_status, Orders.SHIPPED)

        services.mark_arrived(self.buyer, self.order.pk)
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipping_status, Orders.ARRIVED)

    def test_buyer_cannot_mark_shipped(self):
        with self.assertRaisesMessage(services.OrderError, "Only the seller"):
            services.mark_shipped(self.buyer, self.order.pk)

    def test_seller_cannot_confirm_arrival(self):
        services.mark_shipped(self.seller, self.order.pk)
        with self.assertRaisesMessage(services.OrderError, "Only the buyer"):
            services.mark_arrived(self.seller, self.order.pk)

    def test_cannot_arrive_before_shipping(self):
        with self.assertRaisesMessage(services.OrderError, "Only shipped"):
            services.mark_arrived(self.buyer, self.order.pk)

    def test_cannot_ship_twice(self):
        services.mark_shipped(self.seller, self.order.pk)
        with self.assertRaisesMessage(services.OrderError, "Only pending"):
            services.mark_shipped(self.seller, self.order.pk)

    def test_strangers_get_order_not_found(self):
        stranger = make_user("stranger")
        with self.assertRaisesMessage(services.OrderError, "not found"):
            services.mark_shipped(stranger, self.order.pk)

    def test_status_endpoint_updates_and_redirects(self):
        self.client.force_login(self.seller)
        response = self.client.post(
            reverse("recordcrate:update_order_status", args=[self.order.pk]),
            {"action": "ship"},
        )
        self.assertRedirects(
            response,
            reverse("recordcrate:order_detail", args=[self.seller.pk, self.order.pk]),
        )
        self.order.refresh_from_db()
        self.assertEqual(self.order.shipping_status, Orders.SHIPPED)


class OrderPrivacyTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.stranger = make_user("stranger")
        self.item = make_copy(self.seller, price="20.00")
        services.add_to_cart(self.buyer, self.item.pk)
        self.cart = Orders.objects.get(placed_by=self.buyer)

    def test_anonymous_users_are_sent_to_login(self):
        response = self.client.get(reverse("recordcrate:order_list", args=[self.buyer.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("recordcrate:login"), response["Location"])

    def test_cannot_view_another_users_order_list(self):
        self.client.force_login(self.stranger)
        response = self.client.get(reverse("recordcrate:order_list", args=[self.buyer.pk]))
        self.assertEqual(response.status_code, 403)

    def test_cannot_view_an_order_you_are_not_part_of(self):
        order = services.checkout(self.buyer, self.cart.pk, "1 Main St")
        self.client.force_login(self.stranger)
        response = self.client.get(
            reverse("recordcrate:order_detail", args=[self.stranger.pk, order.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_sellers_cannot_see_a_buyers_open_cart(self):
        self.client.force_login(self.seller)
        response = self.client.get(
            reverse("recordcrate:order_detail", args=[self.seller.pk, self.cart.pk])
        )
        self.assertEqual(response.status_code, 404)

    def test_buyer_visiting_their_open_cart_is_sent_to_cart_page(self):
        self.client.force_login(self.buyer)
        response = self.client.get(
            reverse("recordcrate:order_detail", args=[self.buyer.pk, self.cart.pk])
        )
        self.assertRedirects(response, reverse("recordcrate:cart"))

    def test_open_carts_are_hidden_from_order_history(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("recordcrate:order_list", args=[self.buyer.pk]))
        self.assertEqual(list(response.context["placed_orders"]), [])

    def test_logout_requires_post(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("recordcrate:logout"))
        self.assertEqual(response.status_code, 405)

    def test_logout_post_logs_out(self):
        self.client.force_login(self.buyer)
        response = self.client.post(reverse("recordcrate:logout"))
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)
