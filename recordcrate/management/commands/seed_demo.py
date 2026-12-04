"""
Create demo users, releases, and listings so the site can be shown or graded.

    python manage.py seed_demo              # creates demo data (safe to re-run)
    python manage.py seed_demo --password X # use a specific demo password

Demo accounts: seller_demo and buyer_demo (plus collector_demo, who owns a copy).
"""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from recordcrate.models import Item, Owns, Release

User = get_user_model()

DEMO_USERS = ["seller_demo", "buyer_demo", "collector_demo"]

DEMO_RELEASES = [
    # title, artist, genre, year, label, [(format, price), ...]
    ("Kind of Blue", "Miles Davis", "Jazz", 1959, "Columbia", [("vinyl", "32.00"), ("cd", "12.50")]),
    ("A Love Supreme", "John Coltrane", "Jazz", 1965, "Impulse!", [("vinyl", "45.00")]),
    ("Abbey Road", "The Beatles", "Rock", 1969, "Apple", [("vinyl", "38.00"), ("cassette", "9.00")]),
    ("Rumours", "Fleetwood Mac", "Rock", 1977, "Warner Bros.", [("vinyl", "25.00")]),
    ("Blue", "Joni Mitchell", "Folk", 1971, "Reprise", [("vinyl", "28.00")]),
    ("Random Access Memories", "Daft Punk", "Electronic", 2013, "Columbia", [("vinyl", "35.00"), ("cd", "11.00")]),
]


class Command(BaseCommand):
    help = "Create demo users, releases, and listings (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument("--password", default="demo-pass-123", help="Password for demo accounts.")

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"]

        users = {}
        for username in DEMO_USERS:
            user, created = User.objects.get_or_create(
                username=username, defaults={"email": f"{username}@example.com"}
            )
            if created:
                user.set_password(password)
                user.save()
            users[username] = user

        seller = users["seller_demo"]
        collector = users["collector_demo"]

        created_items = 0
        for title, artist, genre, year, label, copies in DEMO_RELEASES:
            release, _ = Release.objects.get_or_create(
                title=title,
                artist=artist,
                defaults={"genre": genre, "year": year, "label": label, "media_format": "Album"},
            )
            if Item.objects.filter(release=release).exists():
                continue  # already seeded
            for index, (physical_format, price) in enumerate(copies):
                item = Item.objects.create(
                    release=release,
                    physical_format=physical_format,
                    for_sale=True,
                    price=Decimal(price),
                    condition="near_mint" if index == 0 else "very_good",
                )
                Owns.objects.create(owner=seller, item=item)
                created_items += 1

        # One copy in the collector's collection, not for sale.
        if not Owns.objects.filter(owner=collector).exists():
            release = Release.objects.get(title="Kind of Blue")
            item = Item.objects.create(release=release, physical_format="vinyl", for_sale=False)
            Owns.objects.create(owner=collector, item=item)

        self.stdout.write(self.style.SUCCESS(
            f"Demo data ready: {created_items} new listings. "
            f"Log in as {', '.join(DEMO_USERS)} with password '{password}'."
        ))
