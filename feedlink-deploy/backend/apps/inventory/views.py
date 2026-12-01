from django.utils import timezone
from django.db import transaction
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from catalog.models import Product, Store
from users.permissions import IsStoreOwner
from .models import ProductBatch, StockLedger


class ProductBatchSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)
    category = serializers.CharField(source='product.category', read_only=True)
    free_qty = serializers.IntegerField(read_only=True)
    near_expiry = serializers.SerializerMethodField()

    class Meta:
        model = ProductBatch
        fields = (
            'id',
            'product',
            'product_name',
            'category',
            'batch_no',
            'qty_available',
            'qty_reserved',
            'free_qty',
            'expiry_date',
            'near_expiry',
        )

    def get_near_expiry(self, obj):
        if not obj.expiry_date:
            return False
        return (obj.expiry_date - timezone.localdate()).days <= 60


class StoreBatchListView(APIView):
    permission_classes = [IsStoreOwner]

    def get(self, request):
        store = Store.objects.filter(owner=request.user).first()
        batches = ProductBatch.objects.select_related('product').filter(store=store)
        return Response(ProductBatchSerializer(batches, many=True).data)


class StoreStockAdjustView(APIView):
    """Add purchase/opening stock or make an adjustment, logging to stock_ledger."""

    permission_classes = [IsStoreOwner]

    @transaction.atomic
    def post(self, request):
        store = Store.objects.filter(owner=request.user).first()
        if not store:
            return Response({'error': 'No store found for owner'}, status=status.HTTP_404_NOT_FOUND)

        product_id = request.data.get('product_id')
        batch_no = request.data.get('batch_no', 'DEFAULT-BATCH')
        qty_change = int(request.data.get('qty_change', 0))
        movement_type = request.data.get('movement_type', StockLedger.MovementType.PURCHASE)
        reference = request.data.get('reference', 'Manual Stock Update')
        expiry_date = request.data.get('expiry_date') or None

        product = Product.objects.filter(pk=product_id).first()
        if not product:
            return Response({'error': 'Product not found'}, status=status.HTTP_404_NOT_FOUND)

        batch, _ = ProductBatch.objects.select_for_update().get_or_create(
            store=store,
            product=product,
            batch_no=batch_no,
            defaults={'qty_available': 0, 'qty_reserved': 0, 'expiry_date': expiry_date},
        )
        if expiry_date and not batch.expiry_date:
            batch.expiry_date = expiry_date
            batch.save(update_fields=['expiry_date'])
        new_qty = batch.qty_available + qty_change
        if new_qty < batch.qty_reserved:
            return Response(
                {'error': 'Cannot reduce stock below reserved quantity'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        batch.qty_available = new_qty
        batch.save(update_fields=['qty_available'])

        StockLedger.objects.create(
            batch=batch,
            movement_type=movement_type,
            qty_change=qty_change,
            balance_after=batch.qty_available,
            reference=reference,
            created_by=request.user,
        )
        return Response(ProductBatchSerializer(batch).data, status=status.HTTP_201_CREATED)
