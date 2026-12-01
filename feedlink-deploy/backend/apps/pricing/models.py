from decimal import Decimal, ROUND_HALF_UP
from django.conf import settings
from django.db import models, transaction
from catalog.models import Product, Store


def calculate_selling_price(company_price: Decimal, extra_type: str, extra_value: Decimal) -> Decimal:
    """Compute selling_price = company_price + extra_charge (fixed or percentage)."""
    if extra_type == PriceRule.ExtraType.PERCENT:
        margin = (company_price * extra_value) / Decimal('100')
    else:
        margin = extra_value
    return (company_price + margin).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class PriceRule(models.Model):
    class ExtraType(models.TextChoices):
        FIXED = 'FIXED', 'Fixed Amount (₹)'
        PERCENT = 'PERCENT', 'Percentage (%)'

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='price_rules')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='price_rules')
    company_price = models.DecimalField(max_digits=10, decimal_places=2)
    extra_type = models.CharField(max_length=10, choices=ExtraType.choices, default=ExtraType.FIXED)
    extra_value = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    selling_price = models.DecimalField(max_digits=10, decimal_places=2, editable=False)
    auto_pricing_enabled = models.BooleanField(default=True)
    is_live = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('store', 'product')

    def save(self, *args, **kwargs):
        self.selling_price = calculate_selling_price(
            Decimal(self.company_price),
            self.extra_type,
            Decimal(self.extra_value),
        )
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.store.name} | {self.product.name}: ₹{self.selling_price}'


class PriceHistory(models.Model):
    class Status(models.TextChoices):
        APPLIED = 'APPLIED', 'Applied'
        PENDING_APPROVAL = 'PENDING_APPROVAL', 'Pending Store Approval'
        REJECTED = 'REJECTED', 'Rejected'

    price_rule = models.ForeignKey(PriceRule, on_delete=models.CASCADE, related_name='history')
    old_company_price = models.DecimalField(max_digits=10, decimal_places=2)
    new_company_price = models.DecimalField(max_digits=10, decimal_places=2)
    old_selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    new_selling_price = models.DecimalField(max_digits=10, decimal_places=2)
    change_pct = models.DecimalField(max_digits=6, decimal_places=2)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.APPLIED)
    changed_by = models.CharField(max_length=80, default='SYSTEM')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class ScheduledPrice(models.Model):
    price_rule = models.ForeignKey(PriceRule, on_delete=models.CASCADE, related_name='scheduled_prices')
    new_company_price = models.DecimalField(max_digits=10, decimal_places=2)
    effective_at = models.DateTimeField()
    applied = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)


@transaction.atomic
def apply_company_price_update(
    price_rule: PriceRule,
    new_company_price: Decimal,
    changed_by: str = 'AUTO_FEED',
) -> PriceHistory:
    """Apply a company price update, holding changes > guardrail_pct for store approval."""
    old_company = Decimal(price_rule.company_price)
    old_selling = Decimal(price_rule.selling_price)
    new_company = Decimal(new_company_price)
    new_selling = calculate_selling_price(new_company, price_rule.extra_type, Decimal(price_rule.extra_value))

    if old_company > 0:
        change_pct = (((new_company - old_company) / old_company) * Decimal('100')).quantize(
            Decimal('0.01'), rounding=ROUND_HALF_UP
        )
    else:
        change_pct = Decimal('0.00')

    guardrail = Decimal(getattr(settings, 'PRICE_GUARDRAIL_PERCENT', 10))
    needs_approval = abs(change_pct) > guardrail and changed_by == 'AUTO_FEED'

    status = PriceHistory.Status.PENDING_APPROVAL if needs_approval else PriceHistory.Status.APPLIED

    if not needs_approval:
        price_rule.company_price = new_company
        price_rule.save()

    return PriceHistory.objects.create(
        price_rule=price_rule,
        old_company_price=old_company,
        new_company_price=new_company,
        old_selling_price=old_selling,
        new_selling_price=new_selling,
        change_pct=change_pct,
        status=status,
        changed_by=changed_by,
    )
