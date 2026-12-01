from django.contrib import admin
from .models import PriceHistory, PriceRule, ScheduledPrice


@admin.register(PriceRule)
class PriceRuleAdmin(admin.ModelAdmin):
    list_display = ('id', 'store', 'product', 'company_price', 'extra_type', 'extra_value', 'selling_price', 'is_live', 'updated_at')
    list_filter = ('store', 'extra_type', 'is_live')
    search_fields = ('product__name', 'product__sku')


@admin.register(PriceHistory)
class PriceHistoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'price_rule', 'old_company_price', 'new_company_price', 'change_pct', 'status', 'changed_by', 'created_at')
    list_filter = ('status',)
    search_fields = ('price_rule__product__name', 'changed_by')


@admin.register(ScheduledPrice)
class ScheduledPriceAdmin(admin.ModelAdmin):
    list_display = ('id', 'price_rule', 'new_company_price', 'effective_at', 'applied')
    list_filter = ('applied',)
