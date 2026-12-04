from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.db.models import Count, DecimalField, Prefetch, Q, Sum, Value
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .forms import (
    CopyForm,
    CustomUserCreationForm,
    PlaceOrderForm,
    ReleaseCreationForm,
    SellItemForm,
)
from .models import Item, Order_Item, Orders, Owns, Release

User = get_user_model()

MONEY = DecimalField(max_digits=10, decimal_places=2)


# --- helpers --------------------------------------------------------------


def _genre_choices():
    return (
        Release.objects.exclude(genre__isnull=True)
        .exclude(genre="")
        .values_list("genre", flat=True)
        .distinct()
        .order_by("genre")
    )


def _cart_item_ids(user):
    """IDs of items currently in any of this user's carts."""
    return set(
        Order_Item.objects.filter(
            order__placed_by=user, order__shipping_status=Orders.CART
        ).values_list("item_id", flat=True)
    )


def _owned_item_ids(user):
    return set(Owns.objects.filter(owner=user).values_list("item_id", flat=True))


def _require_self(request, user_id):
    """Private pages (orders, checkout) are only for the user they belong to."""
    if request.user.pk != user_id:
        raise PermissionDenied


def _redirect_back(request, fallback):
    """Redirect to the `next` form field if it's a safe local URL, else `fallback`."""
    next_url = request.POST.get("next", "")
    if next_url and url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(next_url)
    return redirect(fallback)


def _order_totals(queryset):
    """Annotate orders with their total price and number of items."""
    return queryset.annotate(
        total=Coalesce(Sum("line_items__item__price"), Value(Decimal("0.00")), output_field=MONEY),
        item_count=Count("line_items", distinct=True),
    )


# --- public catalog -----------------------------------------------------


def index(request):
    recent_releases = Release.objects.order_by("-release_id")[:10]
    return render(request, "home.html", {"recent_releases": recent_releases})


def releases(request):
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "").strip()

    releases = Release.objects.order_by("-release_id")
    if query:
        releases = releases.filter(
            Q(title__icontains=query) | Q(artist__icontains=query) | Q(label__icontains=query)
        )
    if genre:
        releases = releases.filter(genre__iexact=genre)

    return render(
        request,
        "release/releases.html",
        {
            "releases": releases,
            "genres": _genre_choices(),
            "query": query,
            "selected_genre": genre,
        },
    )


def listings(request):
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "").strip()

    items = Item.objects.filter(for_sale=True).select_related("release").order_by("-item_id")
    if query:
        items = items.filter(
            Q(release__title__icontains=query)
            | Q(release__artist__icontains=query)
            | Q(release__label__icontains=query)
        )
    if genre:
        items = items.filter(release__genre__iexact=genre)

    owned, in_cart = set(), set()
    if request.user.is_authenticated:
        owned = _owned_item_ids(request.user)
        in_cart = _cart_item_ids(request.user)

    rows = [
        {"item": item, "is_owner": item.pk in owned, "in_cart": item.pk in in_cart}
        for item in items
    ]

    return render(
        request,
        "listings.html",
        {
            "rows": rows,
            "genres": _genre_choices(),
            "query": query,
            "selected_genre": genre,
        },
    )


def item_detail(request, item_id):
    item = get_object_or_404(Item.objects.select_related("release"), pk=item_id)
    owners = Owns.objects.filter(item=item).select_related("owner")

    is_owner = in_cart = False
    if request.user.is_authenticated:
        is_owner = owners.filter(owner=request.user).exists()
        in_cart = item.pk in _cart_item_ids(request.user)

    return render(
        request,
        "item_detail.html",
        {"item": item, "owners": owners, "is_owner": is_owner, "in_cart": in_cart},
    )


def release_detail(request, release_id):
    release = get_object_or_404(Release, pk=release_id)

    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        form = CopyForm(request.POST)
        if form.is_valid():
            services.add_copy_to_collection(
                request.user, release, form.cleaned_data["physical_format"]
            )
            messages.success(request, "Copy added to your collection.")
            return redirect("recordcrate:release_detail", release_id=release.pk)
    else:
        form = CopyForm()

    copies = Item.objects.filter(release=release).order_by("physical_format")
    return render(
        request,
        "release/release_detail.html",
        {"release": release, "copies": copies, "form": form},
    )


def artist_releases(request, artist):
    releases = Release.objects.filter(artist__iexact=artist).order_by("year", "title")
    return render(request, "artist.html", {"artist": artist, "releases": releases})


def random_release(request):
    release = Release.objects.order_by("?").first()
    if release is None:
        return redirect("recordcrate:listings")
    return redirect("recordcrate:release_detail", release_id=release.release_id)


# --- releasing and selling ------------------------------------------------


@login_required
def create_release(request):
    if request.method == "POST":
        form = ReleaseCreationForm(request.POST)
        if form.is_valid():
            new_release = form.save()
            return redirect("recordcrate:release_detail", release_id=new_release.pk)
    else:
        form = ReleaseCreationForm()
    return render(request, "release/create_release.html", {"form": form})


@login_required
def sell_item(request, item_id):
    # Only the current owner of this copy can list it.
    ownership = get_object_or_404(
        Owns.objects.select_related("item__release"), item_id=item_id, owner=request.user
    )
    item = ownership.item

    if request.method == "POST":
        form = SellItemForm(request.POST, instance=item)
        if form.is_valid():
            item = form.save(commit=False)
            item.for_sale = True
            item.save()
            messages.success(request, "Your item is now listed for sale.")
            return redirect("recordcrate:my_listings", user_id=request.user.pk)
    else:
        form = SellItemForm(instance=item)

    return render(request, "user/sell_item.html", {"form": form, "item": item})


@login_required
@require_POST
def unlist_item(request, item_id):
    item = get_object_or_404(Item, pk=item_id)
    try:
        services.unlist_item(request.user, item)
    except services.OrderError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Item removed from sale.")
    return _redirect_back(
        request, reverse("recordcrate:my_listings", kwargs={"user_id": request.user.pk})
    )


# --- cart and checkout ----------------------------------------------------


@login_required
def cart(request):
    carts = (
        _order_totals(
            Orders.objects.filter(placed_by=request.user, shipping_status=Orders.CART)
        )
        .filter(item_count__gt=0)
        .select_related("received_by")
        .prefetch_related(
            Prefetch(
                "line_items",
                queryset=Order_Item.objects.select_related("item__release").order_by(
                    "item__release__title"
                ),
            )
        )
        .order_by("order_id")
    )
    grand_total = sum((c.total for c in carts), Decimal("0.00"))
    return render(
        request,
        "cart.html",
        {"carts": carts, "grand_total": grand_total, "checkout_form": PlaceOrderForm()},
    )


@login_required
@require_POST
def add_to_cart(request, item_id):
    try:
        created = services.add_to_cart(request.user, item_id)
    except services.CartError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            "Added to your cart." if created else "That item is already in your cart.",
        )
    return _redirect_back(request, reverse("recordcrate:listings"))


@login_required
@require_POST
def remove_from_cart(request, item_id):
    try:
        services.remove_from_cart(request.user, item_id)
    except services.CartError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, "Item removed from your cart.")
    return _redirect_back(request, reverse("recordcrate:cart"))


@login_required
@require_POST
def place_order(request, user_id, order_id):
    _require_self(request, user_id)

    form = PlaceOrderForm(request.POST)
    if not form.is_valid():
        for errors in form.errors.values():
            for error in errors:
                messages.error(request, error)
        return redirect("recordcrate:cart")

    try:
        order = services.checkout(request.user, order_id, form.cleaned_data["shipping_address"])
    except services.CheckoutError as exc:
        messages.error(request, str(exc))
        return redirect("recordcrate:cart")

    messages.success(request, "Your order has been placed.")
    return redirect("recordcrate:order_detail", user_id=request.user.pk, order_id=order.pk)


# --- orders ---------------------------------------------------------------


@login_required
def order_list(request, user_id):
    _require_self(request, user_id)

    # Open carts are shown on the cart page, not here.
    orders = _order_totals(Orders.objects.exclude(shipping_status=Orders.CART))
    placed = orders.filter(placed_by=request.user).select_related("received_by").order_by("-order_id")
    received = orders.filter(received_by=request.user).select_related("placed_by").order_by("-order_id")

    return render(
        request,
        "order_list.html",
        {
            "profile_user": request.user,
            "placed_orders": placed,
            "received_orders": received,
        },
    )


@login_required
def order_detail(request, user_id, order_id):
    _require_self(request, user_id)

    order = get_object_or_404(Orders.objects.select_related("placed_by", "received_by"), pk=order_id)
    is_buyer = order.placed_by_id == request.user.pk
    is_seller = order.received_by_id == request.user.pk
    # Don't reveal orders to anyone who isn't involved in them.
    if not (is_buyer or is_seller):
        raise Http404

    if order.shipping_status == Orders.CART:
        if not is_buyer:
            raise Http404  # sellers never see a buyer's cart
        return redirect("recordcrate:cart")

    line_items = order.line_items.select_related("item__release")
    total = line_items.aggregate(total=Sum("item__price"))["total"] or Decimal("0.00")

    stages = [
        ("Placed", Orders.PENDING),
        ("Shipped", Orders.SHIPPED),
        ("Arrived", Orders.ARRIVED),
    ]
    order_stages = [s for _, s in stages]
    current_index = order_stages.index(order.shipping_status)
    steps = [
        {"label": label, "done": index <= current_index, "current": index == current_index}
        for index, (label, _) in enumerate(stages)
    ]

    return render(
        request,
        "order_detail.html",
        {
            "order": order,
            "line_items": line_items,
            "total": total,
            "is_buyer": is_buyer,
            "is_seller": is_seller,
            "steps": steps,
        },
    )


@login_required
@require_POST
def update_order_status(request, order_id):
    action = request.POST.get("action")
    try:
        if action == "ship":
            services.mark_shipped(request.user, order_id)
            messages.success(request, "Order marked as shipped.")
        elif action == "arrive":
            services.mark_arrived(request.user, order_id)
            messages.success(request, "Thanks! Order marked as arrived.")
        else:
            raise services.OrderError("Unknown action.")
    except services.OrderError as exc:
        messages.error(request, str(exc))

    return _redirect_back(
        request,
        reverse(
            "recordcrate:order_detail",
            kwargs={"user_id": request.user.pk, "order_id": order_id},
        ),
    )


# --- profiles and collections --------------------------------------------


@login_required
def profile(request, user_id):
    profile_user = get_object_or_404(User, pk=user_id)
    context = {
        "current_user": profile_user,
        "collection_count": Owns.objects.filter(owner=profile_user).count(),
        "listing_count": Owns.objects.filter(owner=profile_user, item__for_sale=True).count(),
    }
    if request.user.pk == profile_user.pk:
        context["order_count"] = Orders.objects.filter(placed_by=profile_user).exclude(
            shipping_status=Orders.CART
        ).count()
    return render(request, "user/profile.html", context)


def my_collection(request, user_id):
    profile_user = get_object_or_404(User, pk=user_id)
    collection_items = (
        Owns.objects.filter(owner=profile_user)
        .select_related("item__release")
        .order_by("item__release__title")
    )
    return render(
        request,
        "user/collection.html",
        {
            "profile_user": profile_user,
            "collection_items": collection_items,
            "is_self": request.user.is_authenticated and request.user.pk == profile_user.pk,
        },
    )


def my_listings(request, user_id):
    profile_user = get_object_or_404(User, pk=user_id)
    active_listings = (
        Owns.objects.filter(owner=profile_user, item__for_sale=True)
        .select_related("item__release")
        .order_by("item__release__title")
    )
    return render(
        request,
        "user/active_listings.html",
        {
            "profile_user": profile_user,
            "active_listings": active_listings,
            "is_self": request.user.is_authenticated and request.user.pk == profile_user.pk,
        },
    )

@login_required
@require_POST
def remove_from_collection(request, user_id, item_id):
    _require_self(request, user_id)

    item = get_object_or_404(
        Item,
        item_id=item_id,
        ownerships__owner=request.user,
    )

    if item.for_sale:
        messages.error(request, "Unlist this item before deleting it.")
        return _redirect_back(
            request,
            reverse("recordcrate:my_collection", kwargs={"user_id": user_id})
        )
    # delete item from database since there is no longer a user tied to it
    item.delete()

    messages.success(request, "Item removed from your collection and the database.")

    return redirect(
        "recordcrate:my_collection",
        user_id=user_id
    )


# --- accounts -------------------------------------------------------------


def register(request):
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Account created. Please log in.")
            return redirect("recordcrate:login")
    else:
        form = CustomUserCreationForm()
    return render(request, "authenticate/register.html", {"form": form})
