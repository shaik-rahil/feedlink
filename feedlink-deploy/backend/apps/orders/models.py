from django.conf import settings
from django.db import models
from catalog.models import Product, Store
from inventory.models import ProductBatch, StockReservation


class Order(models.Model):
    class FulfillmentType(models.TextChoices):
        PICKUP = 'PICKUP', 'Store Pickup'
        DELIVERY = 'DELIVERY', 'Vehicle Delivery'

    class PaymentStatus(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        PAID = 'PAID', 'Paid'
        FAILED = 'FAILED', 'Failed'
        REFUNDED = 'REFUNDED', 'Refunded'

    class OrderStatus(models.TextChoices):
        PENDING_PAYMENT = 'PENDING_PAYMENT', 'Pending Payment'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        READY_FOR_PICKUP = 'READY_FOR_PICKUP', 'Ready for Pickup'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    order_number = models.CharField(max_length=30, unique=True)
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='orders'
    )
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='orders')
    fulfillment_type = models.CharField(
        max_length=15, choices=FulfillmentType.choices, default=FulfillmentType.PICKUP
    )
    delivery_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    payment_status = models.CharField(
        max_length=15, choices=PaymentStatus.choices, default=PaymentStatus.PENDING
    )
    order_status = models.CharField(
        max_length=20, choices=OrderStatus.choices, default=OrderStatus.PENDING_PAYMENT
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.order_number} (₹{self.total_amount} - {self.order_status})'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    batch = models.ForeignKey(ProductBatch, on_delete=models.PROTECT)
    reservation = models.OneToOneField(StockReservation, on_delete=models.PROTECT)
    qty = models.PositiveIntegerField()
    locked_unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    line_total = models.DecimalField(max_digits=12, decimal_places=2)


class Payment(models.Model):
    class Gateway(models.TextChoices):
        RAZORPAY = 'RAZORPAY', 'Razorpay'
        CASHFREE = 'CASHFREE', 'Cashfree'

    class Status(models.TextChoices):
        CREATED = 'CREATED', 'Created'
        CAPTURED = 'CAPTURED', 'Captured'
        FAILED = 'FAILED', 'Failed'

    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='payments')
    gateway = models.CharField(max_length=20, choices=Gateway.choices, default=Gateway.RAZORPAY)
    gateway_order_id = models.CharField(max_length=100, unique=True)
    gateway_payment_id = models.CharField(max_length=100, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.CREATED)
    raw_payload = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class DeliveryRate(models.Model):
    store = models.OneToOneField(Store, on_delete=models.CASCADE, related_name='delivery_rate')
    auto_rate_per_km = models.DecimalField(max_digits=8, decimal_places=2, default=25)
    lorry_rate_per_km = models.DecimalField(max_digits=8, decimal_places=2, default=55)
    min_charge = models.DecimalField(max_digits=8, decimal_places=2, default=150)
    loading_charge = models.DecimalField(max_digits=8, decimal_places=2, default=50)
    auto_max_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=500)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.store.name} (Auto: ₹{self.auto_rate_per_km}/km, Lorry: ₹{self.lorry_rate_per_km}/km)'


class DeliveryChallan(models.Model):
    class VehicleType(models.TextChoices):
        AUTO = 'AUTO', 'Auto'
        LORRY = 'LORRY', 'Lorry'

    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='challan')
    challan_number = models.CharField(max_length=30, unique=True)
    distance_km = models.PositiveIntegerField()
    vehicle_type = models.CharField(max_length=10, choices=VehicleType.choices)
    total_weight_kg = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_cost = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_address = models.TextField(blank=True)
    delivery_otp = models.CharField(max_length=6)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.challan_number} ({self.vehicle_type}, {self.distance_km} km)'
