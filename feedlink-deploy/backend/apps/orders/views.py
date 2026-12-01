import hashlib
import hmac
import math
import random
import uuid
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from catalog.models import Product, Store
from inventory.models import InsufficientStockError, ProductBatch, StockLedger, StockReservation, confirm_reservation, reserve_stock
from pricing.models import PriceRule
from users.permissions import IsStoreOwner
from .models import DeliveryChallan, DeliveryRate, Order, OrderItem, Payment


def compute_delivery_quote(store: Store, total_weight_kg: Decimal, distance_km_raw: float, vehicle_override: str = ''):
    rate, _ = DeliveryRate.objects.get_or_create(store=store)
    km = max(1, math.ceil(float(distance_km_raw)))
    suggested = (
        DeliveryChallan.VehicleType.AUTO
        if total_weight_kg <= rate.auto_max_weight_kg
        else DeliveryChallan.VehicleType.LORRY
    )
    vehicle = vehicle_override if vehicle_override in ('AUTO', 'LORRY') else suggested
    per_km = rate.auto_rate_per_km if vehicle == DeliveryChallan.VehicleType.AUTO else rate.lorry_rate_per_km
    base_cost = max(rate.min_charge, Decimal(km) * per_km)
    total_cost = (base_cost + rate.loading_charge).quantize(Decimal('0.01'))
    return {
        'distance_km': km,
        'suggested_vehicle': suggested,
        'vehicle_type': vehicle,
        'rate_per_km': str(per_km),
        'loading_charge': str(rate.loading_charge),
        'delivery_cost': total_cost,
    }


class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.CharField(source='product.name', read_only=True)

    class Meta:
        model = OrderItem
        fields = ('id', 'product', 'product_name', 'qty', 'locked_unit_price', 'line_total')


class DeliveryChallanSerializer(serializers.ModelSerializer):
    class Meta:
        model = DeliveryChallan
        fields = (
            'challan_number',
            'distance_km',
            'vehicle_type',
            'total_weight_kg',
            'delivery_cost',
            'delivery_address',
            'delivery_otp',
            'created_at',
        )


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    store_name = serializers.CharField(source='store.name', read_only=True)
    challan = DeliveryChallanSerializer(read_only=True)

    class Meta:
        model = Order
        fields = (
            'id',
            'order_number',
            'store',
            'store_name',
            'fulfillment_type',
            'delivery_cost',
            'total_amount',
            'payment_status',
            'order_status',
            'items',
            'challan',
            'created_at',
        )


class DeliveryQuoteView(APIView):
    def post(self, request):
        store_id = request.data.get('store_id', 1)
        product_id = request.data.get('product_id')
        qty = int(request.data.get('qty', 1))
        distance_km = float(request.data.get('distance_km', 5))
        vehicle_type = request.data.get('vehicle_type', '')

        store = Store.objects.filter(pk=store_id, is_active=True).first()
        product = Product.objects.filter(pk=product_id, is_active=True).first()
        if not store or not product:
            return Response({'error': 'Invalid store or product'}, status=status.HTTP_400_BAD_REQUEST)

        weight = Decimal(product.unit_weight_kg) * qty
        quote = compute_delivery_quote(store, weight, distance_km, vehicle_type)
        quote['total_weight_kg'] = str(weight)
        quote['delivery_cost'] = str(quote['delivery_cost'])
        return Response(quote)


class DeliveryRateView(APIView):
    permission_classes = [IsStoreOwner]

    def get(self, request):
        store = Store.objects.filter(owner=request.user).first()
        rate, _ = DeliveryRate.objects.get_or_create(store=store)
        return Response({
            'auto_rate_per_km': str(rate.auto_rate_per_km),
            'lorry_rate_per_km': str(rate.lorry_rate_per_km),
            'min_charge': str(rate.min_charge),
            'loading_charge': str(rate.loading_charge),
            'auto_max_weight_kg': str(rate.auto_max_weight_kg),
        })

    def patch(self, request):
        store = Store.objects.filter(owner=request.user).first()
        rate, _ = DeliveryRate.objects.get_or_create(store=store)
        for field in ('auto_rate_per_km', 'lorry_rate_per_km', 'min_charge', 'loading_charge', 'auto_max_weight_kg'):
            if field in request.data:
                setattr(rate, field, Decimal(str(request.data[field])))
        rate.save()
        return self.get(request)


class CreateOrderView(APIView):
    """Create a booking, lock today's selling_price, and reserve stock for 10 minutes."""

    @transaction.atomic
    def post(self, request):
        store_id = request.data.get('store_id')
        items_input = request.data.get('items', [])
        if not store_id or not items_input:
            return Response(
                {'error': 'store_id and items are required'}, status=status.HTTP_400_BAD_REQUEST
            )

        store = Store.objects.filter(pk=store_id, is_active=True).first()
        if not store:
            return Response({'error': 'Store not found'}, status=status.HTTP_404_NOT_FOUND)

        order = Order.objects.create(
            order_number=f'ORD-{uuid.uuid4().hex[:8].upper()}',
            customer=request.user,
            store=store,
            fulfillment_type=request.data.get('fulfillment_type', Order.FulfillmentType.PICKUP),
            total_amount=Decimal('0.00'),
        )

        total = Decimal('0.00')
        total_weight = Decimal('0.00')
        for entry in items_input:
            product = Product.objects.filter(pk=entry.get('product_id'), is_active=True).first()
            qty = int(entry.get('qty', 0))
            if not product or qty <= 0:
                transaction.set_rollback(True)
                return Response({'error': 'Invalid product or qty'}, status=status.HTTP_400_BAD_REQUEST)

            rule = PriceRule.objects.filter(store=store, product=product, is_live=True).first()
            if not rule:
                transaction.set_rollback(True)
                return Response(
                    {'error': f'No live price for {product.name}'}, status=status.HTTP_400_BAD_REQUEST
                )

            try:
                reservation = reserve_stock(store=store, product=product, customer=request.user, qty=qty)
            except InsufficientStockError as exc:
                transaction.set_rollback(True)
                return Response({'error': str(exc)}, status=status.HTTP_409_CONFLICT)

            locked_price = rule.selling_price
            line_total = locked_price * qty
            total += line_total
            total_weight += Decimal(product.unit_weight_kg) * qty

            OrderItem.objects.create(
                order=order,
                product=product,
                batch=reservation.batch,
                reservation=reservation,
                qty=qty,
                locked_unit_price=locked_price,
                line_total=line_total,
            )

        if order.fulfillment_type == Order.FulfillmentType.DELIVERY:
            distance_km = float(request.data.get('distance_km', 5))
            vehicle_override = request.data.get('vehicle_type', '')
            address = request.data.get('delivery_address', 'Farm Delivery Pin')
            quote = compute_delivery_quote(store, total_weight, distance_km, vehicle_override)
            order.delivery_cost = quote['delivery_cost']
            total += order.delivery_cost
            DeliveryChallan.objects.create(
                order=order,
                challan_number=f'CHL-{uuid.uuid4().hex[:6].upper()}',
                distance_km=quote['distance_km'],
                vehicle_type=quote['vehicle_type'],
                total_weight_kg=total_weight,
                delivery_cost=order.delivery_cost,
                delivery_address=address,
                delivery_otp=f'{random.randint(1000, 9999)}',
            )

        order.total_amount = total
        order.save(update_fields=['delivery_cost', 'total_amount'])

        gateway_order_id = f'order_{uuid.uuid4().hex[:12]}'
        Payment.objects.create(
            order=order,
            gateway=Payment.Gateway.RAZORPAY,
            gateway_order_id=gateway_order_id,
            amount=total,
        )

        data = OrderSerializer(order).data
        data['gateway_order_id'] = gateway_order_id
        return Response(data, status=status.HTTP_201_CREATED)


class MyOrdersView(APIView):
    def get(self, request):
        orders = Order.objects.prefetch_related('items__product').filter(customer=request.user)
        return Response(OrderSerializer(orders, many=True).data)


class StoreOrdersView(APIView):
    permission_classes = [IsStoreOwner]

    def get(self, request):
        store = Store.objects.filter(owner=request.user).first()
        orders = Order.objects.prefetch_related('items__product').filter(store=store)
        return Response(OrderSerializer(orders, many=True).data)


class UpdateOrderStatusView(APIView):
    permission_classes = [IsStoreOwner]

    def patch(self, request, order_id):
        store = Store.objects.filter(owner=request.user).first()
        order = Order.objects.filter(pk=order_id, store=store).first()
        if not order:
            return Response({'error': 'Order not found'}, status=status.HTTP_404_NOT_FOUND)

        new_status = request.data.get('order_status')
        if new_status not in dict(Order.OrderStatus.choices):
            return Response({'error': 'Invalid order_status'}, status=status.HTTP_400_BAD_REQUEST)

        order.order_status = new_status
        order.save(update_fields=['order_status'])
        return Response(OrderSerializer(order).data)


class CancelOrderView(APIView):
    """Cancel an order, restore stock if already deducted, and mark refund if paid."""

    @transaction.atomic
    def post(self, request, order_id):
        order = Order.objects.select_for_update().filter(pk=order_id, customer=request.user).first()
        if not order:
            return Response({'error': 'Order not found'}, status=status.HTTP_404_NOT_FOUND)
        if order.order_status in (Order.OrderStatus.COMPLETED, Order.OrderStatus.CANCELLED):
            return Response({'error': f'Cannot cancel order in {order.order_status} state'}, status=status.HTTP_400_BAD_REQUEST)

        for item in order.items.select_related('reservation', 'batch').all():
            res = item.reservation
            batch = ProductBatch.objects.select_for_update().get(pk=item.batch_id)
            if res.status == StockReservation.Status.ACTIVE:
                batch.qty_reserved = max(0, batch.qty_reserved - item.qty)
                batch.save(update_fields=['qty_reserved'])
                res.status = StockReservation.Status.RELEASED
                res.save(update_fields=['status'])
            elif res.status == StockReservation.Status.CONFIRMED:
                batch.qty_available += item.qty
                batch.save(update_fields=['qty_available'])
                StockLedger.objects.create(
                    batch=batch,
                    movement_type=StockLedger.MovementType.RETURN,
                    qty_change=item.qty,
                    balance_after=batch.qty_available,
                    reference=f'CANCEL:{order.order_number}',
                    created_by=request.user,
                )

        if order.payment_status == Order.PaymentStatus.PAID:
            order.payment_status = Order.PaymentStatus.REFUNDED
        order.order_status = Order.OrderStatus.CANCELLED
        order.save(update_fields=['payment_status', 'order_status'])
        return Response(OrderSerializer(order).data)


class PaymentWebhookView(APIView):
    """Server-to-server signed webhook handler (idempotent)."""

    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        signature = request.headers.get('X-Razorpay-Signature', '')
        secret = settings.RAZORPAY_WEBHOOK_SECRET.encode('utf-8')
        expected = hmac.new(secret, request.body, hashlib.sha256).hexdigest()

        if not hmac.compare_digest(signature, expected):
            return Response({'error': 'Invalid webhook signature'}, status=status.HTTP_403_FORBIDDEN)

        gateway_order_id = request.data.get('gateway_order_id')
        gateway_payment_id = request.data.get('gateway_payment_id', '')
        event = request.data.get('event', 'payment.captured')

        payment = Payment.objects.select_for_update().select_related('order').filter(
            gateway_order_id=gateway_order_id
        ).first()
        if not payment:
            return Response({'error': 'Payment record not found'}, status=status.HTTP_404_NOT_FOUND)

        # Idempotency: ignore duplicate webhook if already captured
        if payment.status == Payment.Status.CAPTURED:
            return Response({'status': 'already_processed'})

        if event == 'payment.captured':
            payment.status = Payment.Status.CAPTURED
            payment.gateway_payment_id = gateway_payment_id
            payment.raw_payload = request.data
            payment.save()

            order = payment.order
            order.payment_status = Order.PaymentStatus.PAID
            order.order_status = Order.OrderStatus.CONFIRMED
            order.save(update_fields=['payment_status', 'order_status'])

            for item in order.items.all():
                confirm_reservation(
                    reservation_id=item.reservation_id,
                    reference=order.order_number,
                    actor=order.customer,
                )
        elif event == 'payment.failed':
            payment.status = Payment.Status.FAILED
            payment.raw_payload = request.data
            payment.save()
            payment.order.payment_status = Order.PaymentStatus.FAILED
            payment.order.save(update_fields=['payment_status'])

        return Response({'status': 'ok'})


class DeliveryChallanHTMLView(APIView):
    """Printable Delivery Challan receipt."""

    permission_classes = [AllowAny]

    def get(self, request, order_id):
        order = Order.objects.select_related('store', 'customer', 'challan').prefetch_related('items__product').filter(
            pk=order_id
        ).first()
        if not order or not hasattr(order, 'challan'):
            return HttpResponse('<h2>Delivery Challan not found</h2>', status=404)

        c = order.challan
        rows = ''.join(
            f'<tr><td>{i.product.name}</td><td>{i.qty}</td><td>₹{i.locked_unit_price}</td><td>₹{i.line_total}</td></tr>'
            for i in order.items.all()
        )
        html = f"""<!DOCTYPE html><html><head><title>{c.challan_number}</title>
        <style>body{{font-family:sans-serif;max-width:680px;margin:30px auto;padding:20px;border:1px solid #ddd;border-radius:12px}}
        table{{width:100%;border-collapse:collapse;margin:16px 0}}th,td{{border-bottom:1px solid #eee;padding:8px;text-align:left}}
        .top{{display:flex;justify-content:space-between;align-items:center}}.otp{{background:#dcfce7;color:#166534;padding:8px 14px;border-radius:8px;font-weight:700}}
        @media print{{button{{display:none}}}}</style></head><body>
        <div class="top"><div><h2>FeedLink Delivery Challan</h2><p>{order.store.name}</p></div>
        <div class="otp">Delivery OTP: {c.delivery_otp}</div></div>
        <hr/><p><strong>Challan #:</strong> {c.challan_number} &nbsp;|&nbsp; <strong>Order #:</strong> {order.order_number} &nbsp;|&nbsp; <strong>Date:</strong> {c.created_at.strftime('%d %b %Y, %I:%M %p')}</p>
        <p><strong>Customer:</strong> {order.customer.name or order.customer.phone} &nbsp;|&nbsp; <strong>Address:</strong> {c.delivery_address}</p>
        <p><strong>Vehicle:</strong> {c.vehicle_type} &nbsp;|&nbsp; <strong>Distance:</strong> {c.distance_km} km &nbsp;|&nbsp; <strong>Total Weight:</strong> {c.total_weight_kg} kg</p>
        <table><thead><tr><th>Item</th><th>Qty</th><th>Rate</th><th>Total</th></tr></thead><tbody>{rows}</tbody></table>
        <p><strong>Delivery Cost:</strong> ₹{c.delivery_cost}</p>
        <h3>Grand Total: ₹{order.total_amount}</h3>
        <button onclick="window.print()" style="padding:10px 18px;background:#15803d;color:#fff;border:none;border-radius:8px;cursor:pointer">Print / Save PDF</button>
        </body></html>"""
        return HttpResponse(html)


class DevPayOrderView(APIView):
    """Sandbox payment completion (DEBUG only) that confirms reservation & marks order PAID."""

    @transaction.atomic
    def post(self, request, order_id):
        if not settings.DEBUG:
            return Response({'error': 'Only available in DEBUG mode'}, status=status.HTTP_403_FORBIDDEN)
        order = Order.objects.select_for_update().filter(pk=order_id, customer=request.user).first()
        if not order:
            return Response({'error': 'Order not found'}, status=status.HTTP_404_NOT_FOUND)

        payment = order.payments.select_for_update().first()
        if payment and payment.status != Payment.Status.CAPTURED:
            payment.status = Payment.Status.CAPTURED
            payment.gateway_payment_id = f'pay_demo_{uuid.uuid4().hex[:8]}'
            payment.save(update_fields=['status', 'gateway_payment_id'])

        order.payment_status = Order.PaymentStatus.PAID
        order.order_status = Order.OrderStatus.CONFIRMED
        order.save(update_fields=['payment_status', 'order_status'])

        for item in order.items.all():
            confirm_reservation(
                reservation_id=item.reservation_id,
                reference=order.order_number,
                actor=order.customer,
            )
        return Response(OrderSerializer(order).data)


class StoreReportsView(APIView):
    """Store business reports: daily sales, stock by company, low stock, and expiring medicines."""

    permission_classes = [IsStoreOwner]

    def get(self, request):
        from inventory.models import ProductBatch

        store = Store.objects.filter(owner=request.user).first()
        if not store:
            return Response({'error': 'No store found'}, status=status.HTTP_404_NOT_FOUND)

        today = timezone.localdate()
        today_orders = Order.objects.filter(store=store, created_at__date=today)
        daily_sales = {
            'date': str(today),
            'orders_count': today_orders.count(),
            'revenue': str(today_orders.aggregate(s=Sum('total_amount'))['s'] or Decimal('0.00')),
        }

        batches = ProductBatch.objects.select_related('product', 'product__company').filter(store=store)
        low_stock = [
            {
                'product': b.product.name,
                'batch_no': b.batch_no,
                'free_qty': b.free_qty,
            }
            for b in batches
            if b.free_qty <= 15
        ]
        expiring_medicines = [
            {
                'product': b.product.name,
                'batch_no': b.batch_no,
                'expiry_date': str(b.expiry_date),
                'free_qty': b.free_qty,
            }
            for b in batches
            if b.expiry_date and b.expiry_date <= today + timedelta(days=60)
        ]
        company_totals = {}
        for b in batches:
            cname = b.product.company.name
            company_totals[cname] = company_totals.get(cname, 0) + b.free_qty

        return Response({
            'daily_sales': daily_sales,
            'low_stock': low_stock,
            'expiring_medicines': expiring_medicines,
            'stock_by_company': [{'company': k, 'free_qty': v} for k, v in company_totals.items()],
        })
