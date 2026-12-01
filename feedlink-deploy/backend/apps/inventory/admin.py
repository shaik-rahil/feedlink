from django.contrib import admin
from .models import ProductBatch, StockLedger, StockReservation


@admin.register(ProductBatch)
class ProductBatchAdmin(admin.ModelAdmin):
    list_display = ('id', 'store', 'product', 'batch_no', 'qty_available', 'qty_reserved', 'expiry_date')
    list_filter = ('store', 'product__category')
    search_fields = ('product__name', 'batch_no')


@admin.register(StockReservation)
class StockReservationAdmin(admin.ModelAdmin):
    list_display = ('id', 'batch', 'customer', 'qty', 'status', 'expires_at')
    list_filter = ('status',)


@admin.register(StockLedger)
class StockLedgerAdmin(admin.ModelAdmin):
    list_display = ('id', 'batch', 'movement_type', 'qty_change', 'balance_after', 'reference', 'created_at')
    list_filter = ('movement_type',)
    search_fields = ('reference', 'batch__product__name')
