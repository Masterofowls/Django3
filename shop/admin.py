from django.contrib import admin
from .models import (
    Category, Supplier, Manufacturer, Product,
    PickupPoint, Order, OrderItem, UserProfile
)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('article', 'name', 'category', 'price', 'discount', 'stock')
    list_filter = ('category', 'supplier', 'manufacturer')
    search_fields = ('article', 'name', 'description')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_number', 'user', 'status', 'order_date', 'delivery_date', 'pickup_code')
    list_filter = ('status',)
    search_fields = ('order_number', 'user__username')
    inlines = [OrderItemInline]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'role')


admin.site.register(Category)
admin.site.register(Supplier)
admin.site.register(Manufacturer)
admin.site.register(PickupPoint)
admin.site.register(OrderItem)
