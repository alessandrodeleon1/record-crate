"""Smoke tests: every page renders (200/302/404 as expected) for anonymous and logged-in users."""

from django.test import TestCase
from django.urls import reverse

from recordcrate import services
from recordcrate.models import Item, Orders, Owns

from .helpers import make_copy, make_release, make_user


class PageSmokeTests(TestCase):
    def setUp(self):
        self.seller = make_user("seller")
        self.buyer = make_user("buyer")
        self.release = make_release()
        self.listed = make_copy(self.seller, self.release, price="25.00")
        self.unlisted = make_copy(self.seller, self.release, price=None, for_sale=False)
        services.add_to_cart(self.buyer, self.listed.pk)
        self.cart = Orders.objects.get(placed_by=self.buyer)

    def assertOK(self, name, *args, user=None, **params):
        if user:
            self.client.force_login(user)
        response = self.client.get(reverse(name, args=args), params)
        self.assertEqual(response.status_code, 200, f"{name} returned {response.status_code}")
        return response

    def test_public_pages_render_anonymously(self):
        self.assertOK("recordcrate:homepage")
        self.assertOK("recordcrate:listings")
        self.assertOK("recordcrate:listings", q="kind", genre="Jazz")
        self.assertOK("recordcrate:releases")
        self.assertOK("recordcrate:release_detail", self.release.pk)
        self.assertOK("recordcrate:item_detail", self.listed.pk)
        self.assertOK("recordcrate:item_detail", self.unlisted.pk)
        self.assertOK("recordcrate:artist_releases", "Miles Davis")
        self.assertOK("recordcrate:my_collection", self.seller.pk)
        self.assertOK("recordcrate:my_listings", self.seller.pk)
        self.assertOK("recordcrate:register")
        self.assertOK("recordcrate:login")

    def test_logged_in_pages_render(self):
        self.assertOK("recordcrate:cart", user=self.buyer)
        self.assertOK("recordcrate:order_list", self.buyer.pk, user=self.buyer)
        self.assertOK("recordcrate:user_profile", self.buyer.pk, user=self.buyer)
        self.assertOK("recordcrate:create_release", user=self.buyer)
        self.assertOK("recordcrate:sell_item", self.unlisted.pk, user=self.seller)
        self.assertOK("recordcrate:item_detail", self.listed.pk, user=self.seller)
        self.assertOK("recordcrate:listings", user=self.buyer)
        self.assertOK("recordcrate:my_collection", self.seller.pk, user=self.seller)

    def test_order_detail_renders_for_both_parties(self):
        order = services.checkout(self.buyer, self.cart.pk, "1 Main St")
        self.assertOK("recordcrate:order_detail", self.buyer.pk, order.pk, user=self.buyer)
        self.client.force_login(self.seller)
        response = self.client.get(
            reverse("recordcrate:order_detail", args=[self.seller.pk, order.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Mark as shipped")

    def test_item_detail_for_copy_without_release_does_not_crash(self):
        orphan = make_copy(self.seller, release=None, price="5.00")
        Item.objects.filter(pk=orphan.pk).update(release=None)
        self.assertOK("recordcrate:item_detail", orphan.pk)

    def test_unknown_item_is_404(self):
        response = self.client.get(reverse("recordcrate:item_detail", args=[99999]))
        self.assertEqual(response.status_code, 404)

    def test_anonymous_user_cannot_create_release(self):
        response = self.client.get(reverse("recordcrate:create_release"))
        self.assertEqual(response.status_code, 302)

    def test_stray_template_brace_is_gone(self):
        response = self.assertOK("recordcrate:homepage")
        self.assertNotContains(response, "%}}")
        self.assertNotContains(response, "endblock %}}")

    def test_selling_someone_elses_copy_is_404(self):
        self.client.force_login(self.buyer)
        response = self.client.get(reverse("recordcrate:sell_item", args=[self.unlisted.pk]))
        self.assertEqual(response.status_code, 404)

    def test_ownership_rows_exist_for_seeded_copies(self):
        self.assertEqual(Owns.objects.filter(owner=self.seller).count(), 2)


class ProfileNavigationTests(TestCase):
    """Regression: profile sub-pages must keep the profile section tabs visible."""

    def setUp(self):
        self.user = make_user("member")
        self.client.force_login(self.user)

    def test_every_profile_section_shows_the_tabs(self):
        pages = [
            reverse("recordcrate:user_profile", args=[self.user.pk]),
            reverse("recordcrate:my_listings", args=[self.user.pk]),
            reverse("recordcrate:my_collection", args=[self.user.pk]),
            reverse("recordcrate:order_list", args=[self.user.pk]),
            reverse("recordcrate:cart"),
        ]
        for url in pages:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, 'class="tabs"')
                self.assertContains(response, 'aria-current="page"')

    def test_order_detail_shows_the_tabs(self):
        seller = make_user("sell")
        item = make_copy(seller, price="9.00")
        services.add_to_cart(self.user, item.pk)
        order = services.checkout(self.user, Orders.objects.get(placed_by=self.user).pk, "1 Main St")
        response = self.client.get(reverse("recordcrate:order_detail", args=[self.user.pk, order.pk]))
        self.assertContains(response, 'class="tabs"')
