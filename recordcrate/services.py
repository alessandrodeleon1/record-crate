"""
Business logic for the catalogue, cart, and orders.

Views call these functions and translate the exceptions into messages or
redirects. Keeping the rules here makes them easy to test on their own.
"""

from django.db import transaction
from django.db.models import Count, Q

from .models import Item, Order_Item, Orders, Owns


class RecordCrateError(Exception):
    """Base class for expected, user-facing errors."""


class CartError(RecordCrateError):
    pass


class CheckoutError(RecordCrateError):
    pass


class OrderError(RecordCrateError):
    pass


# --- Collection -----------------------------------------------------------


@transaction.atomic
def add_copy_to_collection(user, release, physical_format):
    """Create a new physical copy of `release` owned by `user` (not for sale)."""
    item = Item.objects.create(
        physical_format=physical_format,
        for_sale=False,
        release=release,
    )
    Owns.objects.create(owner=user, item=item)
    return item


# --- Listing --------------------------------------------------------------


@transaction.atomic
def unlist_item(user, item):
    """Take an owned item off sale and drop it from any carts."""
    if not Owns.objects.filter(item=item, owner=user).exists():
        raise OrderError("You don't own this item.")
    item.for_sale = False
    item.save(update_fields=["for_sale"])
    release_items_from_carts([item])


# --- Cart -----------------------------------------------------------------


def _remove_empty_carts(order_ids):
    """Delete any open carts from `order_ids` that no longer have line items."""
    empty_ids = list(
        Orders.objects.filter(pk__in=order_ids, shipping_status=Orders.CART)
        .annotate(n=Count("line_items"))
        .filter(n=0)
        .values_list("pk", flat=True)
    )
    if empty_ids:
        Orders.objects.filter(pk__in=empty_ids).delete()


def release_items_from_carts(items, keep_order=None):
    """
    Remove `items` from every open cart, optionally leaving `keep_order` alone.
    Carts left empty are deleted. Call this inside a transaction.
    """
    lines = Order_Item.objects.filter(
        item__in=items, order__shipping_status=Orders.CART
    )
    if keep_order is not None:
        lines = lines.exclude(order=keep_order)
    affected = set(lines.values_list("order_id", flat=True))
    lines.delete()
    _remove_empty_carts(affected)


@transaction.atomic
def add_to_cart(buyer, item_id):
    """
    Put an item in the buyer's cart for its seller.
    Returns True if the item was newly added, False if it was already there.
    """
    item = Item.objects.select_for_update().filter(pk=item_id).first()
    if item is None or not item.for_sale:
        raise CartError("This item is not for sale.")

    ownership = Owns.objects.filter(item=item).first()
    if ownership is None:
        raise CartError("This item has no seller.")
    if ownership.owner_id == buyer.pk:
        raise CartError("You can't buy your own item.")

    cart, _ = Orders.objects.get_or_create(
        placed_by=buyer,
        received_by_id=ownership.owner_id,
        shipping_status=Orders.CART,
        defaults={"shipping_address": ""},
    )
    _, created = Order_Item.objects.get_or_create(order=cart, item=item)
    return created


@transaction.atomic
def remove_from_cart(buyer, item_id):
    """Remove an item from the buyer's cart. Returns True if the cart was deleted."""
    line = (
        Order_Item.objects.select_related("order")
        .filter(
            item_id=item_id,
            order__placed_by=buyer,
            order__shipping_status=Orders.CART,
        )
        .first()
    )
    if line is None:
        raise CartError("That item is not in your cart.")

    cart = line.order
    line.delete()
    if not cart.line_items.exists():
        cart.delete()
        return True
    return False


# --- Checkout -------------------------------------------------------------


def checkout(buyer, order_id, shipping_address):
    """
    Turn one of the buyer's carts into a pending order.

    Items that were sold or unlisted since they were added are removed from
    the cart, and CheckoutError is raised so the buyer can review the cart.
    Anything else is completed in one transaction:
      * the items are marked as no longer for sale,
      * ownership moves from the seller to the buyer,
      * the items are removed from other people's carts,
      * the order becomes PENDING with the shipping address.
    """
    stale_titles = []

    with transaction.atomic():
        cart = (
            Orders.objects.select_for_update()
            .filter(pk=order_id, placed_by=buyer, shipping_status=Orders.CART)
            .first()
        )
        if cart is None:
            raise CheckoutError("That cart could not be found.")

        lines = list(Order_Item.objects.filter(order=cart).select_related("item__release"))
        if not lines:
            raise CheckoutError("Your cart is empty.")

        # Lock the item rows so two buyers can't purchase the same copy at once.
        items = list(
            Item.objects.select_for_update().filter(
                pk__in=[line.item_id for line in lines]
            )
        )
        sold_or_unlisted = {
            item.pk
            for item in items
            if not item.for_sale
            or not Owns.objects.filter(item=item, owner_id=cart.received_by_id).exists()
        }

        if sold_or_unlisted:
            stale = [line for line in lines if line.item_id in sold_or_unlisted]
            stale_titles = [str(line.item) for line in stale]
            Order_Item.objects.filter(pk__in=[line.pk for line in stale]).delete()
            _remove_empty_carts([cart.pk])
        else:
            release_items_from_carts(items, keep_order=cart)
            Owns.objects.filter(item__in=items).update(owner=buyer)
            Item.objects.filter(pk__in=[item.pk for item in items]).update(for_sale=False)
            cart.shipping_address = shipping_address
            cart.shipping_status = Orders.PENDING
            cart.save(update_fields=["shipping_address", "shipping_status"])
            return cart

    # Raised outside the atomic block so the removal above is committed.
    raise CheckoutError(
        "These items are no longer available and were removed from your cart: "
        + ", ".join(stale_titles)
    )


# --- Order status ---------------------------------------------------------


def _participant_order(user, order_id):
    order = Orders.objects.select_for_update().filter(
        Q(placed_by=user) | Q(received_by=user), pk=order_id
    ).first()
    if order is None:
        raise OrderError("Order not found.")
    return order


@transaction.atomic
def mark_shipped(seller, order_id):
    order = _participant_order(seller, order_id)
    if order.received_by_id != seller.pk:
        raise OrderError("Only the seller can mark this order as shipped.")
    if order.shipping_status != Orders.PENDING:
        raise OrderError("Only pending orders can be marked as shipped.")
    order.shipping_status = Orders.SHIPPED
    order.save(update_fields=["shipping_status"])
    return order


@transaction.atomic
def mark_arrived(buyer, order_id):
    order = _participant_order(buyer, order_id)
    if order.placed_by_id != buyer.pk:
        raise OrderError("Only the buyer can confirm arrival.")
    if order.shipping_status != Orders.SHIPPED:
        raise OrderError("Only shipped orders can be marked as arrived.")
    order.shipping_status = Orders.ARRIVED
    order.save(update_fields=["shipping_status"])
    return order
