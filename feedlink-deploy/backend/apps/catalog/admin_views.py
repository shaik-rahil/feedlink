from decimal import Decimal
from django.db.models import Sum
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from catalog.models import Company, Product, Store
from inventory.models import StockLedger
from orders.models import Order
from pricing.models import PriceHistory, PriceRule
from users.models import User
from users.permissions import IsAppAdmin


class AdminOverviewView(APIView):
    permission_classes = [IsAppAdmin]

    def get(self, request):
        total_revenue = Order.objects.aggregate(total=Sum('total_amount'))['total'] or Decimal('0.00')
        stores = [
            {
                'id': s.id,
                'name': s.name,
                'owner_name': s.owner.name or s.owner.phone,
                'phone': s.phone,
                'address': s.address,
                'is_active': s.is_active,
            }
            for s in Store.objects.select_related('owner').all()
        ]
        companies = list(Company.objects.values('id', 'name', 'code', 'is_active'))
        products = [
            {
                'id': p.id,
                'name': p.name,
                'sku': p.sku,
                'company_id': p.company_id,
                'company_name': p.company.name,
                'category': p.category,
                'unit_weight_kg': str(p.unit_weight_kg),
                'unit_label': p.unit_label,
                'is_active': p.is_active,
            }
            for p in Product.objects.select_related('company').all()
        ]
        users = list(User.objects.values('id', 'phone', 'name', 'role', 'language', 'is_active'))
        price_history = [
            {
                'id': h.id,
                'product': h.price_rule.product.name,
                'old_price': str(h.old_company_price),
                'new_price': str(h.new_company_price),
                'change_pct': str(h.change_pct),
                'status': h.status,
                'changed_by': h.changed_by,
                'created_at': h.created_at.strftime('%d %b %Y %H:%M'),
            }
            for h in PriceHistory.objects.select_related('price_rule__product')[:25]
        ]
        stock_ledger = [
            {
                'id': l.id,
                'product': l.batch.product.name,
                'batch_no': l.batch.batch_no,
                'movement_type': l.movement_type,
                'qty_change': l.qty_change,
                'balance_after': l.balance_after,
                'reference': l.reference,
                'created_at': l.created_at.strftime('%d %b %Y %H:%M'),
            }
            for l in StockLedger.objects.select_related('batch__product')[:25]
        ]
        return Response({
            'kpis': {
                'stores': len(stores),
                'companies': len(companies),
                'products': len(products),
                'users': len(users),
                'orders': Order.objects.count(),
                'revenue': str(total_revenue),
            },
            'stores': stores,
            'companies': companies,
            'products': products,
            'users': users,
            'price_history': price_history,
            'stock_ledger': stock_ledger,
        })


class AdminCompanyCreateView(APIView):
    permission_classes = [IsAppAdmin]

    def post(self, request):
        name = request.data.get('name', '').strip()
        code = request.data.get('code', '').strip().upper()
        if not name or not code:
            return Response({'error': 'name and code are required'}, status=status.HTTP_400_BAD_REQUEST)
        company, created = Company.objects.get_or_create(code=code, defaults={'name': name})
        if not created:
            return Response({'error': 'Company code already exists'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({'id': company.id, 'name': company.name, 'code': company.code}, status=status.HTTP_201_CREATED)


class AdminProductCreateView(APIView):
    permission_classes = [IsAppAdmin]

    def post(self, request):
        company_id = request.data.get('company_id')
        name = request.data.get('name', '').strip()
        sku = request.data.get('sku', '').strip().upper()
        category = request.data.get('category', Product.Category.FEED)
        unit_weight_kg = Decimal(str(request.data.get('unit_weight_kg', 50)))
        unit_label = request.data.get('unit_label', '50 kg bag').strip()
        initial_price = Decimal(str(request.data.get('company_price', 1000)))

        company = Company.objects.filter(pk=company_id).first()
        if not company or not name or not sku:
            return Response({'error': 'company_id, name, and sku are required'}, status=status.HTTP_400_BAD_REQUEST)

        product = Product.objects.create(
            company=company,
            name=name,
            sku=sku,
            category=category,
            unit_weight_kg=unit_weight_kg,
            unit_label=unit_label,
        )
        # Seed a default live price rule for active stores so it appears in catalog immediately
        for store in Store.objects.filter(is_active=True):
            PriceRule.objects.get_or_create(
                store=store,
                product=product,
                defaults={'company_price': initial_price, 'extra_value': Decimal('50.00')},
            )
        return Response({'id': product.id, 'name': product.name, 'sku': product.sku}, status=status.HTTP_201_CREATED)


class AdminStoreCreateView(APIView):
    permission_classes = [IsAppAdmin]

    def post(self, request):
        name = request.data.get('name', '').strip()
        owner_phone = request.data.get('owner_phone', '').strip()
        owner_name = request.data.get('owner_name', '').strip()
        address = request.data.get('address', '').strip()
        if not name or not owner_phone:
            return Response({'error': 'name and owner_phone are required'}, status=status.HTTP_400_BAD_REQUEST)

        owner, _ = User.objects.get_or_create(
            phone=owner_phone,
            defaults={'name': owner_name or name, 'role': User.Role.STORE_OWNER},
        )
        if owner.role == User.Role.CUSTOMER:
            owner.role = User.Role.STORE_OWNER
            owner.save(update_fields=['role'])

        store = Store.objects.create(name=name, owner=owner, phone=owner_phone, address=address)
        return Response({'id': store.id, 'name': store.name}, status=status.HTTP_201_CREATED)


class AdminStoreToggleView(APIView):
    permission_classes = [IsAppAdmin]

    def patch(self, request, store_id):
        store = Store.objects.filter(pk=store_id).first()
        if not store:
            return Response({'error': 'Store not found'}, status=status.HTTP_404_NOT_FOUND)
        store.is_active = not store.is_active
        store.save(update_fields=['is_active'])
        return Response({'id': store.id, 'is_active': store.is_active})
