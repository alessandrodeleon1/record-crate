from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Release(models.Model):
    """An album/title in the catalogue (not a physical copy)."""

    release_id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=50)
    genre = models.CharField(max_length=50, blank=True, null=True)  # may be unknown
    year = models.PositiveIntegerField(blank=True, null=True)  # may be unknown
    media_format = models.CharField(max_length=20, blank=True, null=True)
    artist = models.CharField(max_length=50, blank=True, null=True)
    label = models.CharField(max_length=50, blank=True, null=True)

    class Meta:
        db_table = "Release"

    def __str__(self):
        return self.title


class Item(models.Model):
    """A single physical copy of a Release."""

    CONDITION_CHOICES = [
        ("mint", "Mint"),
        ("near_mint", "Near mint"),
        ("very_good", "Very good"),
        ("good", "Good"),
        ("fair", "Fair"),
        ("poor", "Poor"),
    ]

    item_id = models.AutoField(primary_key=True)
    physical_format = models.CharField(max_length=20)
    for_sale = models.BooleanField(default=False)
    price = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        blank=True,
        null=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    condition = models.CharField(
        max_length=20, choices=CONDITION_CHOICES, blank=True, null=True
    )
    release = models.ForeignKey(
        Release,
        db_column="release_id",
        on_delete=models.SET_NULL,
        null=True,
        related_name="copies",
    )

    class Meta:
        db_table = "Item"

    def __str__(self):
        title = self.release.title if self.release else "Unknown release"
        return f"{title} ({self.physical_format})"


class Owns(models.Model):
    """Who currently owns a physical copy. Each item has one owner."""

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        db_column="user_id",
        on_delete=models.CASCADE,
        related_name="owned_copies",
    )
    item = models.ForeignKey(
        Item,
        db_column="item_id",
        on_delete=models.CASCADE,
        related_name="ownerships",
    )

    class Meta:
        db_table = "Owns"

    def __str__(self):
        return f"{self.owner} owns item {self.item_id}"


class Orders(models.Model):
    """
    An order between one buyer and one seller.

    A buyer keeps one open cart per seller (status CART). Checking out turns
    that cart into a PENDING order. The seller then marks it SHIPPED and the
    buyer confirms it ARRIVED.
    """

    CART = "cart"
    PENDING = "pending"
    SHIPPED = "shipped"
    ARRIVED = "arrived"
    STATUS_CHOICES = [
        (CART, "Cart"),
        (PENDING, "Pending"),
        (SHIPPED, "Shipped"),
        (ARRIVED, "Arrived"),
    ]

    order_id = models.AutoField(primary_key=True)
    shipping_address = models.CharField(max_length=50, blank=True)
    shipping_status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default=CART
    )
    placed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        db_column="placed_by_user_id",
        related_name="placed_orders",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        db_column="received_by_user_id",
        related_name="received_orders",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "Orders"
        verbose_name_plural = "orders"

    def __str__(self):
        return f"Order #{self.pk} ({self.shipping_status})"


class Order_Item(models.Model):
    """A line item: one copy inside one order or cart."""

    order = models.ForeignKey(
        Orders,
        db_column="order_id",
        on_delete=models.CASCADE,
        related_name="line_items",
    )
    item = models.ForeignKey(
        Item,
        db_column="item_id",
        on_delete=models.CASCADE,
        related_name="order_lines",
    )

    class Meta:
        db_table = "Order_Item"
        constraints = [
            models.UniqueConstraint(
                fields=["order", "item"], name="unique_item_per_order"
            ),
        ]

    def __str__(self):
        return f"item {self.item_id} in order #{self.order_id}"
