from django.db.models import F, Sum
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from inventory.models import ProductBatch
from pricing.models import PriceRule
from .models import Company, Store


class StoreSerializer(serializers.ModelSerializer):
    class Meta:
        model = Store
        fields = ('id', 'name', 'phone', 'address')


class CompanySerializer(serializers.ModelSerializer):
    class Meta:
        model = Company
        fields = ('id', 'name', 'code')


class StoreListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        stores = Store.objects.filter(is_active=True)
        return Response(StoreSerializer(stores, many=True).data)


class CompanyListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        companies = Company.objects.filter(is_active=True)
        return Response(CompanySerializer(companies, many=True).data)


class ProductCatalogView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        store_id = request.query_params.get('store_id')
        company_id = request.query_params.get('company_id')
        if not store_id:
            store = Store.objects.filter(is_active=True).first()
            store_id = store.id if store else None

        rules = PriceRule.objects.select_related('product', 'product__company').filter(
            store_id=store_id, is_live=True, product__is_active=True
        )
        if company_id:
            rules = rules.filter(product__company_id=company_id)

        stock_map = dict(
            ProductBatch.objects.filter(store_id=store_id)
            .values('product_id')
            .annotate(free=Sum(F('qty_available') - F('qty_reserved')))
            .values_list('product_id', 'free')
        )

        image_map = {
            'GOD-DMP-50': '/static/images/dairy_feed.jpg',
            'CAR-PBS-50': '/static/images/broiler_feed.jpg',
            'SUG-SLM-50': '/static/images/layer_feed.jpg',
            'AVA-FFF-25': '/static/images/fish_feed.jpg',
            'VET-CAL-1L': '/static/images/vet_medicine.jpg',
            'VET-PRO-1K': '/static/images/vet_medicine.jpg',
        }

        items = []
        for r in rules:
            free_qty = max(0, stock_map.get(r.product_id, 0) or 0)
            items.append(
                {
                    'product_id': r.product_id,
                    'company_id': r.product.company_id,
                    'company_name': r.product.company.name,
                    'name': r.product.name,
                    'sku': r.product.sku,
                    'category': r.product.category,
                    'unit_label': r.product.unit_label,
                    'selling_price': str(r.selling_price),
                    'available_qty': free_qty,
                    'in_stock': free_qty > 0,
                    'image_url': image_map.get(r.product.sku, '/static/images/dairy_feed.jpg'),
                }
            )
        return Response(items)
