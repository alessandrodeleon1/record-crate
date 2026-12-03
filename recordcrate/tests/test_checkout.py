"""Checkout, ownership transfer, and sold-out handling."""

from django.test import TestCase
from django.urls import reverse

from recordcrate import services
from recordcrate.models import Item, Order_Item, Orders, Owns

from .helpers import make_copy, make_user


class CheckoutServiceTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.rival = make_user("rival")
        self.item = make_copy(self.seller, price="20.00")

    def _cart_for(self, buyer):
        return Orders.objects.get(placed_by=buyer, shipping_status=Orders.CART)

    def test_checkout_turns_cart_into_pending_order(self):
        services.add_to_cart(self.buyer, self.item.pk)
        order = services.checkout(self.buyer, self._cart_for(self.buyer).pk, "1 Main St")

        self.assertEqual(order.shipping_status, Orders.PENDING)
        self.assertEqual(order.shipping_address, "1 Main St")

    def test_checkout_transfers_ownership_to_buyer(self):
        services.add_to_cart(self.buyer, self.item.pk)
        services.checkout(self.buyer, self._cart_for(self.buyer).pk, "1 Main St")

        self.assertTrue(Owns.objects.filter(item=self.item, owner=self.buyer).exists())
        self.assertFalse(Owns.objects.filter(item=self.item, owner=self.seller).exists())

    def test_checkout_takes_the_item_off_sale(self):
        services.add_to_cart(self.buyer, self.item.pk)
        services.checkout(self.buyer, self._cart_for(self.buyer).pk, "1 Main St")

        self.item.refresh_from_db()
        self.assertFalse(self.item.for_sale)

    def test_checkout_removes_item_from_other_buyers_carts(self):
        services.add_to_cart(self.buyer, self.item.pk)
        services.add_to_cart(self.rival, self.item.pk)

        services.checkout(self.buyer, self._cart_for(self.buyer).pk, "1 Main St")

        # The rival's open cart lost the item and was then deleted as empty.
        self.assertFalse(
            Order_Item.objects.filter(item=self.item, order__shipping_status=Orders.CART).exists()
        )
        self.assertFalse(Orders.objects.filter(placed_by=self.rival).exists())

    def test_second_buyer_cannot_buy_an_already_sold_item(self):
        services.add_to_cart(self.buyer, self.item.pk)
        services.checkout(self.buyer, self._cart_for(self.buyer).pk, "1 Main St")

        with self.assertRaisesMessage(services.CartError, "not for sale"):
            services.add_to_cart(self.rival, self.item.pk)

    def test_unlisted_item_is_removed_at_checkout(self):
        services.add_to_cart(self.buyer, self.item.pk)
        cart = self._cart_for(self.buyer)
        # The seller unlists after the item went into the buyer's cart.
        Item.objects.filter(pk=self.item.pk).update(for_sale=False)

        with self.assertRaisesMessage(services.CheckoutError, "no longer available"):
            services.checkout(self.buyer, cart.pk, "1 Main St")

        self.assertFalse(Order_Item.objects.filter(order=cart).exists())
        self.assertFalse(Orders.objects.filter(pk=cart.pk).exists())  # empty cart cleaned up
        self.assertTrue(Owns.objects.filter(item=self.item, owner=self.seller).exists())

    def test_empty_cart_cannot_be_checked_out(self):
        other = make_copy(self.seller)
        services.add_to_cart(self.buyer, other.pk)
        cart = self._cart_for(self.buyer)
        Order_Item.objects.filter(order=cart).delete()

        with self.assertRaisesMessage(services.CheckoutError, "empty"):
            services.checkout(self.buyer, cart.pk, "1 Main St")

    def test_checkout_rejects_someone_elses_cart(self):
        services.add_to_cart(self.buyer, self.item.pk)
        cart = self._cart_for(self.buyer)

        with self.assertRaises(services.CheckoutError):
            services.checkout(self.rival, cart.pk, "9 Evil Rd")

        cart.refresh_from_db()
        self.assertEqual(cart.shipping_status, Orders.CART)


class CheckoutViewTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.item = make_copy(self.seller, price="20.00")
        self.client.force_login(self.buyer)
        self.client.post(reverse("recordcrate:add_to_cart", args=[self.item.pk]))
        self.cart = Orders.objects.get(placed_by=self.buyer)

    def _place(self, address):
        return self.client.post(
            reverse("recordcrate:place_order", args=[self.buyer.pk, self.cart.pk]),
            {"shipping_address": address},
        )

    def test_placing_order_redirects_to_order_detail_with_success_message(self):
        response = self._place("1 Main St")
        self.assertRedirects(
            response,
            reverse("recordcrate:order_detail", args=[self.buyer.pk, self.cart.pk]),
            fetch_redirect_response=False,  # keep the flash message for the next request
        )
        follow = self.client.get(response["Location"])
        self.assertContains(follow, "Your order has been placed.")

    def test_address_longer_than_50_characters_is_rejected(self):
        response = self._place("x" * 51)

        self.assertRedirects(response, reverse("recordcrate:cart"))
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.shipping_status, Orders.CART)
        self.assertTrue(Order_Item.objects.filter(order=self.cart).exists())

    def test_blank_address_is_rejected(self):
        self._place("   ")
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.shipping_status, Orders.CART)

    def test_checkout_requires_post(self):
        response = self.client.get(
            reverse("recordcrate:place_order", args=[self.buyer.pk, self.cart.pk])
        )
        self.assertEqual(response.status_code, 405)

    def test_cannot_check_out_another_users_cart_by_url(self):
        other = make_user("other")
        self.client.force_login(other)
        response = self.client.post(
            reverse("recordcrate:place_order", args=[other.pk, self.cart.pk]),
            {"shipping_address": "1 Main St"},
        )
        self.assertEqual(response.status_code, 302)
        self.cart.refresh_from_db()
        self.assertEqual(self.cart.shipping_status, Orders.CART)
