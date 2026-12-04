from django.contrib.auth.views import LoginView, LogoutView
from django.urls import path

from . import views

app_name = "recordcrate"

urlpatterns = [
    path("", views.index, name="homepage"),
    path("random/", views.random_release, name="random_release"),

    # catalog
    path("listings/", views.listings, name="listings"),
    path("listings/item/<int:item_id>/", views.item_detail, name="item_detail"),
    path("releases/", views.releases, name="releases"),
    path("release/<int:release_id>/", views.release_detail, name="release_detail"),
    path("artist/<path:artist>/", views.artist_releases, name="artist_releases"),
    path("create-release/", views.create_release, name="create_release"),

    # cart and checkout
    path("cart/", views.cart, name="cart"),
    path("items/<int:item_id>/cart/add/", views.add_to_cart, name="add_to_cart"),
    path("items/<int:item_id>/cart/remove/", views.remove_from_cart, name="remove_from_cart"),
    path(
        "profile/<int:user_id>/orders/<int:order_id>/place-order/",
        views.place_order,
        name="place_order",
    ),

    # orders
    path("profile/<int:user_id>/orders/", views.order_list, name="order_list"),
    path(
        "profile/<int:user_id>/orders/<int:order_id>/",
        views.order_detail,
        name="order_detail",
    ),
    path(
        "orders/<int:order_id>/status/",
        views.update_order_status,
        name="update_order_status",
    ),

    # selling
    path("items/<int:item_id>/sell/", views.sell_item, name="sell_item"),
    path("items/<int:item_id>/unlist/", views.unlist_item, name="unlist_item"),
    path(
        "profile/<int:user_id>/activelistings/",
        views.my_listings,
        name="my_listings",
    ),

    # accounts
    path("register/", views.register, name="register"),
    path(
        "login/",
        LoginView.as_view(template_name="authenticate/login.html"),
        name="login",
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("profile/<int:user_id>/", views.profile, name="user_profile"),
    path("profile/<int:user_id>/collection/", views.my_collection, name="my_collection"),
    path("profile/<int:user_id>/collection/remove/<int:item_id>/", views.remove_from_collection, name="remove_from_collection")
]
