from django.shortcuts import get_object_or_404, render, redirect
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.db.models import Q
from django.db.models import Count
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth import login, logout
from recordcrate.forms import CustomUserCreationForm, ReleaseCreationForm, SellItemForm
from django.http import HttpResponseRedirect
from django.db import transaction

from recordcrate.models import Release, Item, Owns, Order_Item, Orders, AuthUser
from recordcrate.forms import CustomUserCreationForm, SellItemForm


def index(request):
    recent_releases = Release.objects.order_by("-release_id")[:10]
    return render(
        request,
        "home.html",
        {
            "recent_releases": recent_releases,
        },
    )


def releases(request):
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "").strip()

    releases = Release.objects.order_by("-release_id")

    if query:
        releases = releases.filter(
            Q(title__icontains=query)
            | Q(artist__icontains=query)
            | Q(label__icontains=query)
        )
    if genre:
        releases = releases.filter(genre__iexact=genre)

    genres = (
        Release.objects.exclude(genre__isnull=True)
        .exclude(genre="")
        .values_list("genre", flat=True)
        .distinct()
        .order_by("genre")
    )

    return render(
        request,
        "release/releases.html",
        {
            "releases": releases,
            "genres": genres,
            "query": query,
            "selected_genre": genre,
        },
    )


def listings(request):
    query = request.GET.get("q", "").strip()
    genre = request.GET.get("genre", "").strip()

    items = Item.objects.select_related("release_id").order_by("-item_id")
    for_sale_items = items.filter(for_sale=True)

    if query:
        items = items.filter(
            Q(release_id__title__icontains=query)
            | Q(release_id__artist__icontains=query)
            | Q(release_id__label__icontains=query)
        )
    if genre:
        items = items.filter(release_id__genre__iexact=genre)

    genres = (
        Release.objects.exclude(genre__isnull=True)
        .exclude(genre="")
        .values_list("genre", flat=True)
        .distinct()
        .order_by("genre")
    )

    owned_ids = set()
    cart_ids = set()
    if request.user.is_authenticated:
        owned_ids = set(
            Owns.objects.filter(user_id=request.user.pk).values_list(
                "item_id", flat=True
            )
        )
        # set of all items in cart
        cart_ids = set(
            Order_Item.objects.filter(
                order_id__placed_by_user_id=request.user.pk,
                order_id__shipping_status="cart",
            ).values_list("item_id", flat=True)
        )
        
        
    return render(
        request,
        "listings.html",
        {
            "items": items,
            "for_sale_items": for_sale_items,
            "genres": genres,
            "query": query,
            "selected_genre": genre,
            "owned_ids": owned_ids,
            "cart_ids": cart_ids,
        },
    )


def item_detail(request, item_id):
    item = get_object_or_404(Item.objects.select_related("release_id"), pk=item_id)
    owners = Owns.objects.filter(item_id=item)
    
    # set of all items in cart
    cart_ids = set()
    if request.user.is_authenticated:
        cart_ids = set(
            Order_Item.objects.filter(
                order_id__placed_by_user_id=request.user.pk,
                order_id__shipping_status="cart",
            ).values_list("item_id", flat=True)
        )
    
    return render(request, "item_detail.html", {
        "item": item, 
        "owners": owners,
        "cart_ids": cart_ids,
        }
    )


def release_detail(request, release_id):
    release = get_object_or_404(Release, pk=release_id)
    copies = Item.objects.filter(release_id=release).order_by("physical_format")

    if request.method == "POST" and request.user.is_authenticated:
        physical_format = request.POST.get("physical_format")
        if physical_format:
            copy = Item.objects.create(
                physical_format=physical_format,
                for_sale=False,
                release_id=release,
            )
            Owns.objects.create(user_id=request.user, item_id=copy)
        return redirect("recordcrate:release_detail", release_id=release.release_id)

    return render(
        request, "release/release_detail.html", {"release": release, "copies": copies}
    )


def artist_releases(request, artist):
    releases = Release.objects.filter(artist__iexact=artist).order_by("year", "title")
    return render(request, "artist.html", {"artist": artist, "releases": releases})


@login_required(login_url="recordcrate:login")
def user_collection(request, user_id):
    user = get_object_or_404(AuthUser, pk=user_id)
    owned = Owns.objects.filter(user_id=user.pk).select_related("item_id__release_id")
    return render(request, "collection.html", {"profile_user": user, "owned": owned})


@login_required(login_url="recordcrate:login")
def order_list(request, user_id):
    user = get_object_or_404(AuthUser, pk=user_id)
    placed = Orders.objects.filter(placed_by_user_id=user.pk).prefetch_related(
        "order_item_set__item_id__release_id"
    )
    received = Orders.objects.filter(received_by_user_id=user.pk).prefetch_related(
        "order_item_set__item_id__release_id"
    )
    # Get line items
    p_line_items = Order_Item.objects.filter(
        order_id__in=placed
    ).select_related("item_id__release_id")

    r_line_items = Order_Item.objects.filter(
        order_id__in=received
    ).select_related("item_id__release_id")

    # calculate totals
    placed_total = sum(li.item_id.price or 0 for li in p_line_items)
    received_total = sum(li.item_id.price or 0 for li in r_line_items)
    
    # count Items
    placed_items = p_line_items.count()
    received_items = r_line_items.count()
    return render(
        request,
        "order_list.html",
        {
            "profile_user": user,
            "placed_orders": placed,
            "received_orders": received,
            "placed_total": placed_total,
            "received_total": received_total,
            "placed_items": placed_items,
            "received_items": received_items,
        },
    )


@login_required(login_url="recordcrate:login")
def order_detail(request, user_id, order_id):
    order = get_object_or_404(Orders, pk=order_id)
    line_items = Order_Item.objects.filter(order_id=order).select_related(
        "item_id__release_id"
    )
    profile_user = get_object_or_404(AuthUser, pk=user_id)
    total = sum(li.item_id.price or 0 for li in line_items)
    items = line_items.count()
    buyer = request.user.pk == order.placed_by_user_id_id
    return render(
        request,
        "order_detail.html",
        {
            "profile_user": profile_user,
            "order": order,
            "line_items": line_items,
            "total": total,
            "items": items,
            "buyer": buyer,
        },
    )

@login_required(login_url="recordcrate:login")
@require_POST
def place_order(request, user_id, order_id):
    order = get_object_or_404(
        Orders,
        pk=order_id,
        placed_by_user_id=request.user.pk,
        shipping_status="cart",
    )

    shipping_address = request.POST.get("shipping_address", "").strip()

    if not shipping_address:
        messages.error(request, "Please enter a shipping address.")
        return redirect(
            "recordcrate:order_detail",
            user_id=user_id,
            order_id=order_id,
        )

    if len(shipping_address) > 50:
        messages.error(request, "Shipping address cannot exceed 50 characters.")
        return redirect(
            "recordcrate:order_detail",
            user_id=user_id,
            order_id=order_id,
        )

    with transaction.atomic():

        purchased_items = Order_Item.objects.filter(
            order_id=order
        ).values_list("item_id", flat=True)

        # remove purchased items from other users' carts/Orders
        Order_Item.objects.filter(
            item_id__in=purchased_items,
            order_id__shipping_status="cart",
        ).exclude(
            order_id=order
        ).delete()

        # submit Order
        order.shipping_address = shipping_address
        order.shipping_status = "pending"
        order.save(update_fields=["shipping_address", "shipping_status"])

        # mark Item as sold
        Item.objects.filter(
            pk__in=purchased_items
        ).update(for_sale=False)

        # delete empty carts belonging to other users
        Orders.objects.annotate(
            item_count=Count("order_item")
        ).filter(
            shipping_status="cart",
            item_count=0
        ).exclude( # don't delete the current buyer's Order 
            pk=order.pk
        ).delete()

    messages.success(request, "Your order has been placed.")

    return redirect(
        "recordcrate:order_detail",
        user_id=user_id,
        order_id=order_id,
    )
    
    
def random_release(request):
    release = Release.objects.order_by("?").first()
    if release is None:
        return redirect("recordcrate:listings")
    return redirect("recordcrate:release_detail", release_id=release.release_id)


# user folder
@login_required(login_url="recordcrate:login")
def profile(request, user_id):
    profile_user = get_object_or_404(AuthUser, pk=user_id)
    return render(request, "user/profile.html", {"current_user": profile_user})


@login_required(login_url="recordcrate:login")
def create_release(request):
    if request.method == "POST":
        form = ReleaseCreationForm(request.POST)
        if form.is_valid():
            new_release = form.save()
            return redirect(
                "recordcrate:release_detail", release_id=new_release.release_id
            )
    else:
        form = ReleaseCreationForm()
    return render(request, "release/create_release.html", {"form": form})


#
#         return HttpResponseRedirect
#
#     return redirect(request, "create_release.html")


def my_collection(request, user_id):
    profile_user = get_object_or_404(AuthUser, pk=user_id)

    collection_items = Owns.objects.filter(user_id=profile_user.pk).select_related(
        "item_id", "item_id__release_id"
    )

    context = {
        "profile_user": profile_user,
        "collection_items": collection_items,
    }

    return render(request, "user/collection.html", context)


@login_required(login_url="recordcrate:login")
def sell_item(request, item_id):
    # Only the owner of this copy can list it
    ownership = get_object_or_404(Owns, item_id=item_id, user_id=request.user.pk)
    item = ownership.item_id

    if request.method == "POST":
        form = SellItemForm(request.POST, instance=item)
        if form.is_valid():
            item = form.save(commit=False)
            item.for_sale = True
            item.save()
            return redirect("recordcrate:my_listings", user_id=request.user.pk)
    else:
        form = SellItemForm(instance=item)

    return render(request, "user/sell_item.html", {"form": form, "item": item})


def my_listings(request, user_id):
    profile_user = get_object_or_404(AuthUser, pk=user_id)

    active_listings = Owns.objects.filter(
        user_id=profile_user.pk, item_id__for_sale=True
    ).select_related("item_id", "item_id__release_id")

    context = {
        "profile_user": profile_user,
        "active_listings": active_listings,
    }

    return render(request, "user/active_listings.html", context)


@login_required(login_url="recordcrate:login")
@require_POST
def add_to_cart(request, item_id):
    item = get_object_or_404(Item, pk=item_id, for_sale=True)

    # trying to add an owned item to order
    if Owns.objects.filter(item_id=item, user_id=request.user.pk).exists():
        messages.error(request, "You can't buy your own item.")
        return redirect("recordcrate:listings")

    seller = get_object_or_404(Owns, item_id=item).user_id

    # cart
    order = Orders.objects.filter(
        placed_by_user_id=request.user.pk,
        received_by_user_id=seller, 
        shipping_status="cart"
    ).first()
    # create an Order if not exists
    if order is None:
        order = Orders.objects.create(
            placed_by_user_id_id=request.user.pk,
            received_by_user_id=seller,
            shipping_address="",
            shipping_status="cart",
        )

    # add to cart/Order
    Order_Item.objects.get_or_create(
        order_id=order,
        item_id=item,
    )

    messages.success(request, "Added to cart.")
    return redirect("recordcrate:listings")

@login_required(login_url="recordcrate:login")
@require_POST
def remove_from_cart(request, item_id):
    
    # the Order/cart the item belongs to
    order = get_object_or_404(Orders,
        placed_by_user_id=request.user.pk,
        shipping_status="cart",
        order_item__item_id=item_id,
    )
    
    Order_Item.objects.filter(
        order_id=order,
        item_id=item_id,
    ).delete()
        
    if not order.order_item_set.exists():
        order.delete()
        messages.success(request, "Item removed from cart. Cart is now empty.")
        return redirect("recordcrate:order_list", request.user.pk)
        
    messages.success(request, "Item removed from your cart.")
    
    return redirect("recordcrate:order_detail", request.user.pk, order.pk)


@login_required(login_url="recordcrate:login")
@require_POST
def unlist_item(request, item_id):
    get_object_or_404(Owns, item_id=item_id, user_id=request.user.pk)
    Item.objects.filter(pk=item_id).update(for_sale=False)
    messages.success(request, "Item removed from sale.")
    return redirect("recordcrate:my_listings", user_id=request.user.pk)


# User Authentication ###############3
def register(request):
    if request.method == "POST":
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect("recordcrate:login")
    else:
        form = CustomUserCreationForm()
    return render(request, "authenticate/register.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        form = AuthenticationForm(data=request.POST)  # just need username and pass
        if form.is_valid():
            login(request, form.get_user())
            return redirect("recordcrate:homepage")
    else:
        form = AuthenticationForm()
    return render(request, "authenticate/login.html", {"form": form})


def logout_view(request):
    if request.method == "POST":
        logout(request)
        return redirect("recordcrate:homepage")


########################
