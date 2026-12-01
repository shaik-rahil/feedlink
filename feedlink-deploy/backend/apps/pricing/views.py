import csv
import io
from decimal import Decimal
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from catalog.models import Product, Store
from users.permissions import IsStoreOwner
from .models import PriceHistory, PriceRule, apply_company_price_update


class PriceRuleSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)
    sku = serializers.CharField(source='product.sku', read_only=True)
    company_name = serializers.CharField(source='product.company.name', read_only=True)

    class Meta:
        model = PriceRule
        fields = (
            'id',
            'product',
            'product_name',
            'sku',
            'company_name',
            'company_price',
            'extra_type',
            'extra_value',
            'selling_price',
            'auto_pricing_enabled',
            'is_live',
            'updated_at',
        )


class PriceHistorySerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='price_rule.product.name', read_only=True)

    class Meta:
        model = PriceHistory
        fields = (
            'id',
            'price_rule',
            'product_name',
            'old_company_price',
            'new_company_price',
            'old_selling_price',
            'new_selling_price',
            'change_pct',
            'status',
            'changed_by',
            'created_at',
        )


class ExtraChargesListUpdateView(APIView):
    """Store owner views all price rules and updates extra charges (Extra Charges tab)."""

    permission_classes = [IsStoreOwner]

    def get(self, request):
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            return Response({'error': 'No store found for owner'}, status=status.HTTP_404_NOT_FOUND)
        rules = PriceRule.objects.select_related('product', 'product__company').filter(store=store)
        return Response(PriceRuleSerializer(rules, many=True).data)

    def patch(self, request, product_id):
        store = Store.objects.filter(owner=request.user).first()
        rule = PriceRule.objects.filter(store=store, product_id=product_id).first()
        if not rule:
            return Response({'error': 'Price rule not found'}, status=status.HTTP_404_NOT_FOUND)

        if 'extra_type' in request.data:
            rule.extra_type = request.data['extra_type']
        if 'extra_value' in request.data:
            rule.extra_value = Decimal(str(request.data['extra_value']))
        if 'auto_pricing_enabled' in request.data:
            rule.auto_pricing_enabled = bool(request.data['auto_pricing_enabled'])
        rule.save()
        return Response(PriceRuleSerializer(rule).data)


class PriceCSVUploadView(APIView):
    """Upload company price CSV (sku,company_price). Applies >10% guardrail."""

    permission_classes = [IsStoreOwner]

    def post(self, request):
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            return Response({'error': 'No store found for owner'}, status=status.HTTP_404_NOT_FOUND)

        csv_text = request.data.get('csv_content')
        if not csv_text and 'file' in request.FILES:
            csv_text = request.FILES['file'].read().decode('utf-8')
        if not csv_text:
            return Response({'error': 'Provide csv_content or file'}, status=status.HTTP_400_BAD_REQUEST)

        reader = csv.DictReader(io.StringIO(csv_text))
        results = []
        for row in reader:
            sku = row.get('sku', '').strip()
            new_price = Decimal(row.get('company_price', '0').strip())
            product = Product.objects.filter(sku=sku).first()
            if not product:
                results.append({'sku': sku, 'status': 'SKIPPED_UNKNOWN_SKU'})
                continue
            rule, created = PriceRule.objects.get_or_create(
                store=store,
                product=product,
                defaults={'company_price': new_price},
            )
            if created:
                results.append({'sku': sku, 'status': 'CREATED', 'selling_price': str(rule.selling_price)})
            elif rule.auto_pricing_enabled:
                hist = apply_company_price_update(rule, new_price, changed_by='AUTO_FEED')
                results.append({'sku': sku, 'status': hist.status, 'change_pct': str(hist.change_pct)})
        return Response({'processed': results})


class PendingPriceApprovalsView(APIView):
    permission_classes = [IsStoreOwner]

    def get(self, request):
        store = Store.objects.filter(owner=request.user).first()
        pending = PriceHistory.objects.select_related('price_rule__product').filter(
            price_rule__store=store, status=PriceHistory.Status.PENDING_APPROVAL
        )
        return Response(PriceHistorySerializer(pending, many=True).data)


class ApprovePriceView(APIView):
    permission_classes = [IsStoreOwner]

    @transaction.atomic
    def post(self, request, history_id):
        store = Store.objects.filter(owner=request.user).first()
        hist = PriceHistory.objects.select_for_update().filter(
            pk=history_id,
            price_rule__store=store,
            status=PriceHistory.Status.PENDING_APPROVAL,
        ).first()
        if not hist:
            return Response({'error': 'Pending price change not found'}, status=status.HTTP_404_NOT_FOUND)

        action = request.data.get('action', 'APPROVE').upper()
        if action == 'REJECT':
            hist.status = PriceHistory.Status.REJECTED
            hist.save(update_fields=['status'])
            return Response(PriceHistorySerializer(hist).data)

        rule = hist.price_rule
        rule.company_price = hist.new_company_price
        rule.save()
        hist.status = PriceHistory.Status.APPLIED
        hist.changed_by = f'STORE_APPROVED:{request.user.phone}'
        hist.save(update_fields=['status', 'changed_by'])
        return Response(PriceHistorySerializer(hist).data)
