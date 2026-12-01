"""
System-level tests for the Part C testing requirement.

Three retrieval tasks and three update tasks, each exercised end-to-end
through the HTTP layer and checked against the database:

  Retrieval
    R1  search the listings by artist name
    R2  filter the release catalogue by genre
    R3  show a buyer's order history with correct per-order totals

  Update
    U1  INSERT a new copy into a user's collection
    U2  DELETE an item from a cart
    U3  UPDATE a listing's price and condition
"""

from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from recordcrate.models import Item, Order_Item, Orders, Owns

from .helpers import make_copy, make_release, make_user


class RetrievalTasks(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.seller = make_user("seller")
        cls.buyer = make_user("buyer")
        cls.jazz = make_release()
        cls.rock = make_release(
            title="Abbey Road", artist="The Beatles", genre="Rock", year=1969, label="Apple"
        )
        cls.blue_copy = make_copy(cls.seller, cls.jazz, price="25.00")
        cls.abbey_copy = make_copy(cls.seller, cls.rock, price="30.00")
        cls.unlisted_copy = make_copy(cls.seller, cls.rock, price=None, for_sale=False)

    def test_r1_search_listings_by_artist(self):
        """R1: searching for an artist returns only matching items that are for sale."""
        response = self.client.get(reverse("recordcrate:listings"), {"q": "beatles"})

        self.assertEqual(response.status_code, 200)
        shown = [row["item"] for row in response.context["rows"]]
        self.assertEqual(shown, [self.abbey_copy])
        self.assertNotIn(self.unlisted_copy, shown)

    def test_r2_filter_releases_by_genre(self):
        """R2: filtering by genre returns only releases in that genre."""
        response = self.client.get(reverse("recordcrate:releases"), {"genre": "Jazz"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["releases"]), [self.jazz])
        self.assertIn("Jazz", response.context["genres"])

    def test_r3_order_history_shows_correct_totals(self):
        """R3: each order in the history shows its own total, not the sum of all orders."""
        cheap = make_copy(self.seller, price="10.00")
        pricey = make_copy(self.seller, price="40.00")

        self.client.force_login(self.buyer)
        self.client.post(reverse("recordcrate:add_to_cart", args=[cheap.pk]))
        self.client.post(reverse("recordcrate:place_order", args=[self.buyer.pk, self.cart_pk(cheap)]),
                         {"shipping_address": "1 First St"})

        self.client.post(reverse("recordcrate:add_to_cart", args=[pricey.pk]))
        self.client.post(reverse("recordcrate:place_order", args=[self.buyer.pk, self.cart_pk(pricey)]),
                         {"shipping_address": "1 First St"})

        response = self.client.get(reverse("recordcrate:order_list", args=[self.buyer.pk]))
        totals = sorted(order.total for order in response.context["placed_orders"])
        self.assertEqual(totals, [Decimal("10.00"), Decimal("40.00")])

    @staticmethod
    def cart_pk(item):
        return Orders.objects.get(line_items__item=item).pk


class UpdateTasks(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("collector")
        cls.seller = make_user("seller")
        cls.release = make_release()

    def test_u1_insert_copy_into_collection(self):
        """U1 (insert): adding a copy creates an Item and an Owns row for the user."""
        items_before = Item.objects.count()
        owns_before = Owns.objects.filter(owner=self.user).count()

        self.client.force_login(self.user)
        response = self.client.post(
            reverse("recordcrate:release_detail", args=[self.release.pk]),
            {"physical_format": "cassette"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Item.objects.count(), items_before + 1)
        self.assertEqual(Owns.objects.filter(owner=self.user).count(), owns_before + 1)

        new_item = Item.objects.latest("item_id")
        self.assertEqual(new_item.release, self.release)
        self.assertEqual(new_item.physical_format, "cassette")
        self.assertFalse(new_item.for_sale)
        self.assertTrue(Owns.objects.filter(owner=self.user, item=new_item).exists())

    def test_u2_delete_item_from_cart(self):
        """U2 (delete): removing the only item from a cart deletes the line and the cart."""
        item = make_copy(self.seller)
        self.client.force_login(self.user)
        self.client.post(reverse("recordcrate:add_to_cart", args=[item.pk]))
        self.assertTrue(Order_Item.objects.filter(item=item).exists())

        response = self.client.post(reverse("recordcrate:remove_from_cart", args=[item.pk]))

        self.assertEqual(response.status_code, 302)
        self.assertFalse(Order_Item.objects.filter(item=item).exists())
        self.assertFalse(Orders.objects.filter(placed_by=self.user).exists())

    def test_u3_update_listing_price_and_condition(self):
        """U3 (update): editing a listing changes its price and condition in place."""
        item = make_copy(self.user, price=None, for_sale=False)

        self.client.force_login(self.user)
        response = self.client.post(
            reverse("recordcrate:sell_item", args=[item.pk]),
            {"price": "42.50", "condition": "very_good"},
        )

        self.assertEqual(response.status_code, 302)
        item.refresh_from_db()
        self.assertTrue(item.for_sale)
        self.assertEqual(item.price, Decimal("42.50"))
        self.assertEqual(item.condition, "very_good")
        self.assertEqual(Item.objects.filter(pk=item.pk).count(), 1)  # updated, not duplicated
