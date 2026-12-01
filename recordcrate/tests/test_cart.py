from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from recordcrate import services
from recordcrate.models import Order_Item, Orders

from .helpers import make_copy, make_user


class AddToCartTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.item = make_copy(self.seller, price="20.00")

    def test_adding_creates_one_cart_for_the_seller(self):
        self.assertTrue(services.add_to_cart(self.buyer, self.item.pk))

        cart = Orders.objects.get(placed_by=self.buyer)
        self.assertEqual(cart.shipping_status, Orders.CART)
        self.assertEqual(cart.received_by, self.seller)
        self.assertEqual(list(cart.line_items.values_list("item", flat=True)), [self.item.pk])

    def test_same_seller_items_share_a_cart(self):
        second = make_copy(self.seller, price="15.00")
        services.add_to_cart(self.buyer, self.item.pk)
        services.add_to_cart(self.buyer, second.pk)

        self.assertEqual(Orders.objects.filter(placed_by=self.buyer).count(), 1)
        self.assertEqual(Order_Item.objects.filter(order__placed_by=self.buyer).count(), 2)

    def test_different_sellers_get_separate_carts(self):
        other_seller = make_user("other")
        other_item = make_copy(other_seller, price="9.00")
        services.add_to_cart(self.buyer, self.item.pk)
        services.add_to_cart(self.buyer, other_item.pk)

        self.assertEqual(Orders.objects.filter(placed_by=self.buyer).count(), 2)

    def test_adding_twice_is_harmless(self):
        services.add_to_cart(self.buyer, self.item.pk)
        created_again = services.add_to_cart(self.buyer, self.item.pk)

        self.assertFalse(created_again)
        self.assertEqual(Order_Item.objects.filter(order__placed_by=self.buyer).count(), 1)

    def test_cannot_buy_your_own_item(self):
        with self.assertRaisesMessage(services.CartError, "own item"):
            services.add_to_cart(self.seller, self.item.pk)

    def test_cannot_add_an_item_that_is_not_for_sale(self):
        unlisted = make_copy(self.seller, for_sale=False, price=None)
        with self.assertRaisesMessage(services.CartError, "not for sale"):
            services.add_to_cart(self.buyer, unlisted.pk)

    def test_view_redirects_anonymous_users_to_login(self):
        response = self.client.post(reverse("recordcrate:add_to_cart", args=[self.item.pk]))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("recordcrate:login"), response["Location"])
        self.assertFalse(Orders.objects.exists())

    def test_view_rejects_get_requests(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("recordcrate:add_to_cart", args=[self.item.pk]))
        self.assertEqual(response.status_code, 405)

    def test_view_shows_confirmation_message(self):
        self.client.force_login(self.buyer)
        response = self.client.post(
            reverse("recordcrate:add_to_cart", args=[self.item.pk]), follow=True
        )
        self.assertContains(response, "Added to your cart.")


class RemoveFromCartTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.a = make_copy(self.seller, price="5.00")
        self.b = make_copy(self.seller, price="6.00")
        services.add_to_cart(self.buyer, self.a.pk)
        services.add_to_cart(self.buyer, self.b.pk)

    def test_removing_one_item_keeps_the_cart(self):
        deleted = services.remove_from_cart(self.buyer, self.a.pk)

        self.assertFalse(deleted)
        self.assertEqual(Order_Item.objects.filter(order__placed_by=self.buyer).count(), 1)

    def test_removing_last_item_deletes_the_cart(self):
        services.remove_from_cart(self.buyer, self.a.pk)
        deleted = services.remove_from_cart(self.buyer, self.b.pk)

        self.assertTrue(deleted)
        self.assertFalse(Orders.objects.filter(placed_by=self.buyer).exists())

    def test_cannot_remove_someone_elses_cart_item(self):
        stranger = make_user("stranger")
        with self.assertRaises(services.CartError):
            services.remove_from_cart(stranger, self.a.pk)

    def test_cart_page_shows_per_seller_totals(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("recordcrate:cart"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["grand_total"], Decimal("11.00"))
        self.assertEqual(len(response.context["carts"]), 1)
        self.assertEqual(response.context["carts"][0].total, Decimal("11.00"))


class CartVisibilityTests(TestCase):
    def test_listings_mark_items_already_in_cart(self):
        seller = make_user("seller")
        buyer = make_user("buyer")
        item = make_copy(seller)
        services.add_to_cart(buyer, item.pk)

        self.client.force_login(buyer)
        response = self.client.get(reverse("recordcrate:listings"))

        row = response.context["rows"][0]
        self.assertTrue(row["in_cart"])
        self.assertFalse(row["is_owner"])
