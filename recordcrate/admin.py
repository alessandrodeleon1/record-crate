from django.contrib import admin

from .models import Item, Order_Item, Orders, Owns, Release


@admin.register(Release)
class ReleaseAdmin(admin.ModelAdmin):
    list_display = ("title", "artist", "label", "year", "genre")
    search_fields = ("title", "artist", "label")
    list_filter = ("genre", "year")


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ("item_id", "release", "physical_format", "for_sale", "price")
    list_filter = ("physical_format", "for_sale")
    search_fields = ("release__title", "release__artist")


@admin.register(Owns)
class OwnsAdmin(admin.ModelAdmin):
    list_display = ("owner", "item")
    search_fields = ("owner__username",)


class OrderItemInline(admin.TabularInline):
    model = Order_Item
    extra = 0


@admin.register(Orders)
class OrdersAdmin(admin.ModelAdmin):
    list_display = ("order_id", "shipping_status", "placed_by", "received_by")
    list_filter = ("shipping_status",)
    inlines = [OrderItemInline]
