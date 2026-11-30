from django.urls import path

from . import views

app_name = "recordcrate"

urlpatterns = [
    path("", views.index, name="homepage"),
    path("listings/", views.listings, name="listings"),
    path("random/", views.random_release, name="random_release"),
    path("listings/item/<int:item_id>/", views.item_detail, name="item_detail"),

    # release
    path("create-release", views.create_release, name="create_release"),
    path("releases/", views.releases, name="releases"),
    path("release/<int:release_id>/", views.release_detail, name="release_detail"),
    path("artist/<str:artist>/", views.artist_releases, name="artist_releases"),
    
    # buying / selling
    path("items/<int:item_id>/cart/add", views.add_to_cart, name="add_to_cart"),
    path("items/<int:item_id>/cart/remove", views.remove_from_cart, name="remove_from_cart"),
    
    path("profile/<int:user_id>/orders/<int:order_id>/place-order/", views.place_order, name="place_order"),
    path("profile/<int:user_id>/orders/", views.order_list, name="order_list"),
    path("profile/<int:user_id>/orders/<int:order_id>/", views.order_detail, name="order_detail"),
    
    path("items/<int:item_id>/unlist/", views.unlist_item, name="unlist_item"),
    path("profile/<int:user_id>/activelistings/", views.my_listings, name="my_listings"),
    path("items/<int:item_id>/sell/", views.sell_item, name="sell_item"),

    
    # authorization
    path("register/", views.register, name="register"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),

    # user
    path("profile/<int:user_id>/", views.profile, name="user_profile"),
    path("profile/<int:user_id>/collection/", views.my_collection, name="my_collection"),

]
