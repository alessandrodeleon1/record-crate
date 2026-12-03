"""Small factory helpers shared by the test modules."""

from decimal import Decimal

from django.contrib.auth import get_user_model

from recordcrate.models import Item, Owns, Release

User = get_user_model()
PASSWORD = "a-long-test-password-42"


def make_user(username):
    return User.objects.create_user(
        username=username, password=PASSWORD, email=f"{username}@example.com"
    )


def make_release(
    title="Kind of Blue",
    artist="Miles Davis",
    genre="Jazz",
    year=1959,
    label="Columbia",
    media_format="LP",
):
    return Release.objects.create(
        title=title,
        artist=artist,
        genre=genre,
        year=year,
        label=label,
        media_format=media_format,
    )


def make_copy(owner, release=None, price="20.00", for_sale=True, physical_format="vinyl"):
    """Create a physical copy owned by `owner`."""
    release = release or make_release()
    item = Item.objects.create(
        release=release,
        physical_format=physical_format,
        for_sale=for_sale,
        price=Decimal(price) if price is not None else None,
        condition="near_mint",
    )
    Owns.objects.create(owner=owner, item=item)
    return item
