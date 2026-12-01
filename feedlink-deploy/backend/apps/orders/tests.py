import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal
from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from catalog.models import Company, Product, Store
from inventory.models import ProductBatch, StockLedger, StockReservation, release_expired_reservations
from orders.models import Order, Payment
from pricing.models import PriceHistory, PriceRule, apply_company_price_update
from users.models import User


class FeedLinkEndToEndTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(phone='+919000000001', name='Owner', role=User.Role.STORE_OWNER)
        self.customer = User.objects.create_user(phone='+919000000002', name='Farmer', role=User.Role.CUSTOMER)
        self.store = Store.objects.create(name='Test Agro Store', owner=self.owner, phone='+919000000001')
        self.company = Company.objects.create(name='Godrej', code='GODREJ')
        self.product = Product.objects.create(
            company=self.company, name='Dairy Milk Plus', sku='GOD-DMP-50'
        )
        self.rule = PriceRule.objects.create(
            store=self.store,
            product=self.product,
            company_price=Decimal('1400.00'),
            extra_type=PriceRule.ExtraType.FIXED,
            extra_value=Decimal('60.00'),
        )
        self.batch = ProductBatch.objects.create(
            store=self.store, product=self.product, batch_no='B1', qty_available=15
        )

    def test_price_guardrail_over_10_percent(self):
        hist = apply_company_price_update(self.rule, Decimal('1600.00'), changed_by='AUTO_FEED')
        self.assertEqual(hist.status, PriceHistory.Status.PENDING_APPROVAL)
        self.rule.refresh_from_db()
        self.assertEqual(self.rule.selling_price, Decimal('1460.00'))

        # Store owner approves
        self.client.force_authenticate(user=self.owner)
        resp = self.client.post(f'/api/store/prices/{hist.id}/approve/', {'action': 'APPROVE'}, format='json')
        self.assertEqual(resp.status_code, 200)
        self.rule.refresh_from_db()
        self.assertEqual(self.rule.selling_price, Decimal('1660.00'))

    def test_booking_price_lock_oversell_and_webhook(self):
        self.client.force_authenticate(user=self.customer)
        # Book 10 bags at ₹1,460
        resp = self.client.post(
            '/api/orders/',
            {'store_id': self.store.id, 'items': [{'product_id': self.product.id, 'qty': 10}]},
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        gateway_order_id = resp.data['gateway_order_id']
        order_id = resp.data['id']
        self.assertEqual(Decimal(resp.data['total_amount']), Decimal('14600.00'))

        # Oversell attempt for 10 more bags (only 5 free) must return 409
        resp_over = self.client.post(
            '/api/orders/',
            {'store_id': self.store.id, 'items': [{'product_id': self.product.id, 'qty': 10}]},
            format='json',
        )
        self.assertEqual(resp_over.status_code, 409)

        # Price change after booking must NOT alter existing order
        self.rule.company_price = Decimal('1500.00')
        self.rule.save()
        order = Order.objects.get(pk=order_id)
        self.assertEqual(order.total_amount, Decimal('14600.00'))

        # Signed webhook confirms payment & deducts stock
        payload = json.dumps(
            {
                'gateway_order_id': gateway_order_id,
                'gateway_payment_id': 'pay_test_123',
                'event': 'payment.captured',
            }
        ).encode('utf-8')
        sig = hmac.new(settings.RAZORPAY_WEBHOOK_SECRET.encode('utf-8'), payload, hashlib.sha256).hexdigest()

        wh_resp = self.client.post(
            '/api/payments/webhook/razorpay/',
            data=payload,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE=sig,
        )
        self.assertEqual(wh_resp.status_code, 200)

        self.batch.refresh_from_db()
        self.assertEqual(self.batch.qty_available, 5)
        self.assertEqual(self.batch.qty_reserved, 0)
        self.assertTrue(StockLedger.objects.filter(batch=self.batch, movement_type='SALE').exists())

        # Duplicate webhook is idempotent
        wh_dup = self.client.post(
            '/api/payments/webhook/razorpay/',
            data=payload,
            content_type='application/json',
            HTTP_X_RAZORPAY_SIGNATURE=sig,
        )
        self.assertEqual(wh_dup.status_code, 200)
        self.assertEqual(wh_dup.data['status'], 'already_processed')
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.qty_available, 5)

    def test_expired_reservation_release(self):
        res = StockReservation.objects.create(
            batch=self.batch,
            customer=self.customer,
            qty=4,
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        self.batch.qty_reserved = 4
        self.batch.save()

        released = release_expired_reservations()
        self.assertEqual(released, 1)
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.qty_reserved, 0)
        res.refresh_from_db()
        self.assertEqual(res.status, StockReservation.Status.EXPIRED)

    def test_medicine_fefo_and_delivery_challan(self):
        med = Product.objects.create(
            company=self.company,
            name='VetCare Calcium',
            sku='VET-CAL-1L',
            category=Product.Category.MEDICINE,
            unit_weight_kg=Decimal('1.00'),
        )
        PriceRule.objects.create(
            store=self.store,
            product=med,
            company_price=Decimal('300.00'),
            extra_value=Decimal('50.00'),
        )
        early_batch = ProductBatch.objects.create(
            store=self.store,
            product=med,
            batch_no='EARLY',
            qty_available=5,
            expiry_date=timezone.localdate() + timedelta(days=20),
        )
        ProductBatch.objects.create(
            store=self.store,
            product=med,
            batch_no='LATE',
            qty_available=10,
            expiry_date=timezone.localdate() + timedelta(days=180),
        )

        self.client.force_authenticate(user=self.customer)
        resp = self.client.post(
            '/api/orders/',
            {
                'store_id': self.store.id,
                'fulfillment_type': 'DELIVERY',
                'distance_km': 7.2,
                'delivery_address': 'Guntur Farm',
                'items': [{'product_id': med.id, 'qty': 2}],
            },
            format='json',
        )
        self.assertEqual(resp.status_code, 201)
        # Auto rate default 25 * ceil(7.2)=8 km = 200 + 50 loading = 250; 2*350 + 250 = 950
        self.assertEqual(Decimal(resp.data['delivery_cost']), Decimal('250.00'))
        self.assertEqual(Decimal(resp.data['total_amount']), Decimal('950.00'))
        self.assertEqual(resp.data['challan']['vehicle_type'], 'AUTO')
        self.assertEqual(resp.data['challan']['distance_km'], 8)

        # Earliest-expiring batch must be reserved first (FEFO)
        early_batch.refresh_from_db()
        self.assertEqual(early_batch.qty_reserved, 2)

        # Printable challan page renders
        challan_resp = self.client.get(f"/challan/{resp.data['id']}/")
        self.assertEqual(challan_resp.status_code, 200)

    @override_settings(DEBUG=True)
    def test_cancel_paid_order_restores_stock(self):
        self.client.force_authenticate(user=self.customer)
        order_resp = self.client.post(
            '/api/orders/',
            {'store_id': self.store.id, 'items': [{'product_id': self.product.id, 'qty': 5}]},
            format='json',
        )
        order_id = order_resp.data['id']
        self.client.post(f'/api/orders/{order_id}/dev-pay/')

        self.batch.refresh_from_db()
        self.assertEqual(self.batch.qty_available, 10)

        cancel_resp = self.client.post(f'/api/orders/{order_id}/cancel/')
        self.assertEqual(cancel_resp.status_code, 200)
        self.assertEqual(cancel_resp.data['order_status'], 'CANCELLED')
        self.assertEqual(cancel_resp.data['payment_status'], 'REFUNDED')

        self.batch.refresh_from_db()
        self.assertEqual(self.batch.qty_available, 15)
        self.assertTrue(StockLedger.objects.filter(batch=self.batch, movement_type='RETURN').exists())
