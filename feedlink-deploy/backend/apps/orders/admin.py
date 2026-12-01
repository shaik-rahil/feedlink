from django.contrib import admin
from .models import DeliveryChallan, DeliveryRate, Order, OrderItem, Payment


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'order_number', 'customer', 'store', 'fulfillment_type', 'total_amount', 'payment_status', 'order_status', 'created_at')
    list_filter = ('fulfillment_type', 'payment_status', 'order_status', 'store')
    search_fields = ('order_number', 'customer__phone')


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'product', 'qty', 'locked_unit_price', 'line_total')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('id', 'order', 'gateway', 'gateway_order_id', 'amount', 'status', 'created_at')
    list_filter = ('gateway', 'status')


admin.site.register(DeliveryRate)
admin.site.register(DeliveryChallan)
