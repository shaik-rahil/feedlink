from datetime import timedelta
from django.conf import settings
from django.db import models, transaction
from django.utils import timezone
from catalog.models import Product, Store


class ProductBatch(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='batches')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='batches')
    batch_no = models.CharField(max_length=60)
    qty_available = models.PositiveIntegerField(default=0)
    qty_reserved = models.PositiveIntegerField(default=0)
    expiry_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['expiry_date', 'created_at']
        unique_together = ('store', 'product', 'batch_no')

    @property
    def free_qty(self) -> int:
        return max(0, self.qty_available - self.qty_reserved)

    def __str__(self):
        return f'{self.product.name} [{self.batch_no}] (free: {self.free_qty})'


class StockReservation(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        EXPIRED = 'EXPIRED', 'Expired'
        RELEASED = 'RELEASED', 'Released'

    batch = models.ForeignKey(ProductBatch, on_delete=models.CASCADE, related_name='reservations')
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    qty = models.PositiveIntegerField()
    expires_at = models.DateTimeField()
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)


class StockLedger(models.Model):
    class MovementType(models.TextChoices):
        OPENING = 'OPENING', 'Opening Stock'
        PURCHASE = 'PURCHASE', 'Purchase'
        SALE = 'SALE', 'Sale'
        RETURN = 'RETURN', 'Return'
        ADJUSTMENT = 'ADJUSTMENT', 'Adjustment'

    batch = models.ForeignKey(ProductBatch, on_delete=models.CASCADE, related_name='ledger_entries')
    movement_type = models.CharField(max_length=15, choices=MovementType.choices)
    qty_change = models.IntegerField()
    balance_after = models.PositiveIntegerField()
    reference = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class InsufficientStockError(Exception):
    pass


@transaction.atomic
def reserve_stock(store: Store, product: Product, customer, qty: int) -> StockReservation:
    """Atomically reserve stock using row-level locking to prevent overselling."""
    release_expired_reservations()

    batches = (
        ProductBatch.objects.select_for_update()
        .filter(store=store, product=product)
        .order_by('expiry_date', 'created_at')
    )
    for batch in batches:
        if batch.free_qty >= qty:
            batch.qty_reserved += qty
            batch.save(update_fields=['qty_reserved'])
            ttl = getattr(settings, 'DEFAULT_RESERVATION_MINUTES', 10)
            return StockReservation.objects.create(
                batch=batch,
                customer=customer,
                qty=qty,
                expires_at=timezone.now() + timedelta(minutes=ttl),
            )
    raise InsufficientStockError(f'Insufficient stock for {product.name}')


@transaction.atomic
def confirm_reservation(reservation_id: int, reference: str, actor=None):
    """Deduct reserved stock on verified payment and record a SALE in stock_ledger."""
    res = StockReservation.objects.select_for_update().select_related('batch').get(pk=reservation_id)
    if res.status == StockReservation.Status.CONFIRMED:
        return res
    if res.status != StockReservation.Status.ACTIVE:
        raise InsufficientStockError('Reservation is no longer active')

    batch = ProductBatch.objects.select_for_update().get(pk=res.batch_id)
    batch.qty_available = max(0, batch.qty_available - res.qty)
    batch.qty_reserved = max(0, batch.qty_reserved - res.qty)
    batch.save(update_fields=['qty_available', 'qty_reserved'])

    res.status = StockReservation.Status.CONFIRMED
    res.save(update_fields=['status'])

    StockLedger.objects.create(
        batch=batch,
        movement_type=StockLedger.MovementType.SALE,
        qty_change=-res.qty,
        balance_after=batch.qty_available,
        reference=reference,
        created_by=actor,
    )
    return res


@transaction.atomic
def release_expired_reservations() -> int:
    """Release any active reservations past their expiry timestamp."""
    expired = list(
        StockReservation.objects.select_for_update()
        .filter(status=StockReservation.Status.ACTIVE, expires_at__lt=timezone.now())
    )
    for res in expired:
        batch = ProductBatch.objects.select_for_update().get(pk=res.batch_id)
        batch.qty_reserved = max(0, batch.qty_reserved - res.qty)
        batch.save(update_fields=['qty_reserved'])
        res.status = StockReservation.Status.EXPIRED
        res.save(update_fields=['status'])
    return len(expired)
