import os
import sys
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))
sys.path.insert(0, str(BASE_DIR / 'apps'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')

import django

django.setup()

from django.utils import timezone
from catalog.models import Company, Product, Store
from inventory.models import ProductBatch, StockLedger
from orders.models import DeliveryRate
from pricing.models import PriceRule
from users.models import User


def run_seed():
    admin, _ = User.objects.get_or_create(
        phone='+919876500003',
        defaults={'name': 'App Admin', 'role': User.Role.ADMIN, 'is_staff': True, 'is_superuser': True},
    )
    if not admin.has_usable_password():
        admin.set_password('admin123')
        admin.save()

    owner, _ = User.objects.get_or_create(
        phone='+919876500001',
        defaults={'name': 'Ramesh (Sri Sai Agro Feeds)', 'role': User.Role.STORE_OWNER, 'language': 'te'},
    )
    customer, _ = User.objects.get_or_create(
        phone='+919876500002',
        defaults={'name': 'Venkat Reddy', 'role': User.Role.CUSTOMER, 'language': 'te'},
    )

    store, _ = Store.objects.get_or_create(
        name='Sri Sai Agro Feeds',
        defaults={
            'owner': owner,
            'phone': '+919876500001',
            'address': 'Main Market Road, Guntur, Andhra Pradesh',
        },
    )

    godrej, _ = Company.objects.get_or_create(code='GODREJ', defaults={'name': 'Godrej Agrovet'})
    cargill, _ = Company.objects.get_or_create(code='CARGILL', defaults={'name': 'Cargill'})
    suguna, _ = Company.objects.get_or_create(code='SUGUNA', defaults={'name': 'Suguna Foods'})
    avanti, _ = Company.objects.get_or_create(code='AVANTI', defaults={'name': 'Avanti Feeds'})
    vetcare, _ = Company.objects.get_or_create(code='VETCARE', defaults={'name': 'VetCare Pharma'})

    DeliveryRate.objects.get_or_create(
        store=store,
        defaults={
            'auto_rate_per_km': Decimal('25.00'),
            'lorry_rate_per_km': Decimal('55.00'),
            'min_charge': Decimal('150.00'),
            'loading_charge': Decimal('50.00'),
            'auto_max_weight_kg': Decimal('500.00'),
        },
    )

    products_data = [
        (godrej, 'Dairy Milk Plus (50 kg)', 'GOD-DMP-50', Product.Category.FEED, 50, '50 kg bag', Decimal('1400.00'), PriceRule.ExtraType.FIXED, Decimal('60.00'), 120, None),
        (cargill, 'Purina Broiler Starter (50 kg)', 'CAR-PBS-50', Product.Category.FEED, 50, '50 kg bag', Decimal('2100.00'), PriceRule.ExtraType.PERCENT, Decimal('5.00'), 45, None),
        (suguna, 'Suguna Layer Mash (50 kg)', 'SUG-SLM-50', Product.Category.FEED, 50, '50 kg bag', Decimal('1550.00'), PriceRule.ExtraType.FIXED, Decimal('50.00'), 80, None),
        (avanti, 'Avanti Floating Fish Feed (25 kg)', 'AVA-FFF-25', Product.Category.FEED, 25, '25 kg bag', Decimal('1250.00'), PriceRule.ExtraType.FIXED, Decimal('50.00'), 100, None),
        (vetcare, 'VetCare Calcium Oral (1 L)', 'VET-CAL-1L', Product.Category.MEDICINE, 1, '1 L bottle', Decimal('320.00'), PriceRule.ExtraType.FIXED, Decimal('40.00'), 30, timezone.localdate() + timedelta(days=35)),
        (vetcare, 'AquaPro Probiotic Powder (1 kg)', 'VET-PRO-1K', Product.Category.MEDICINE, 1, '1 kg pack', Decimal('480.00'), PriceRule.ExtraType.FIXED, Decimal('45.00'), 25, timezone.localdate() + timedelta(days=180)),
    ]

    for company, name, sku, category, weight_kg, unit_label, comp_price, extra_type, extra_val, qty, exp_date in products_data:
        product, _ = Product.objects.get_or_create(
            sku=sku,
            defaults={'company': company, 'name': name, 'category': category, 'unit_weight_kg': weight_kg, 'unit_label': unit_label},
        )
        PriceRule.objects.get_or_create(
            store=store,
            product=product,
            defaults={
                'company_price': comp_price,
                'extra_type': extra_type,
                'extra_value': extra_val,
            },
        )
        batch, created = ProductBatch.objects.get_or_create(
            store=store,
            product=product,
            batch_no='BATCH-NOV-01',
            defaults={'qty_available': qty, 'qty_reserved': 0, 'expiry_date': exp_date},
        )
        if created:
            StockLedger.objects.create(
                batch=batch,
                movement_type=StockLedger.MovementType.OPENING,
                qty_change=qty,
                balance_after=qty,
                reference='Initial Seed Stock',
                created_by=owner,
            )

    print('Seed data loaded successfully!')
    print(f'Store: {store.name} | Owner: {owner.phone} | Customer: {customer.phone}')
    for rule in PriceRule.objects.filter(store=store).select_related('product'):
        print(f'  - {rule.product.name}: Company ₹{rule.company_price} -> Selling ₹{rule.selling_price}')


if __name__ == '__main__':
    run_seed()
