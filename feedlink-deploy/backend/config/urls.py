from django.contrib import admin
from django.urls import path
from django.views.generic import TemplateView

admin.site.site_header = 'FeedLink Administration'
admin.site.site_title = 'FeedLink Admin'
admin.site.index_title = 'Platform Management'
from catalog.admin_views import (
    AdminCompanyCreateView,
    AdminOverviewView,
    AdminProductCreateView,
    AdminStoreCreateView,
    AdminStoreToggleView,
)
from catalog.views import CompanyListView, ProductCatalogView, StoreListView
from inventory.views import StoreBatchListView, StoreStockAdjustView
from orders.views import (
    CancelOrderView,
    CreateOrderView,
    DeliveryChallanHTMLView,
    DeliveryQuoteView,
    DeliveryRateView,
    DevPayOrderView,
    MyOrdersView,
    PaymentWebhookView,
    StoreOrdersView,
    StoreReportsView,
    UpdateOrderStatusView,
)
from pricing.views import (
    ApprovePriceView,
    ExtraChargesListUpdateView,
    PendingPriceApprovalsView,
    PriceCSVUploadView,
)
from users.views import ProfileView, SendOTPView, VerifyOTPView

urlpatterns = [
    path('', TemplateView.as_view(template_name='app.html'), name='web-app'),
    path('admin/', admin.site.urls),
    # Auth
    path('api/auth/send-otp/', SendOTPView.as_view(), name='send-otp'),
    path('api/auth/verify-otp/', VerifyOTPView.as_view(), name='verify-otp'),
    path('api/auth/profile/', ProfileView.as_view(), name='profile'),
    # Catalog (Customer & Public)
    path('api/stores/', StoreListView.as_view(), name='store-list'),
    path('api/companies/', CompanyListView.as_view(), name='company-list'),
    path('api/products/', ProductCatalogView.as_view(), name='product-catalog'),
    # Store Pricing & Extra Charges
    path('api/store/extra-charges/', ExtraChargesListUpdateView.as_view(), name='extra-charges-list'),
    path('api/store/extra-charges/<int:product_id>/', ExtraChargesListUpdateView.as_view(), name='extra-charges-update'),
    path('api/store/prices/upload-csv/', PriceCSVUploadView.as_view(), name='price-csv-upload'),
    path('api/store/prices/pending/', PendingPriceApprovalsView.as_view(), name='price-pending'),
    path('api/store/prices/<int:history_id>/approve/', ApprovePriceView.as_view(), name='price-approve'),
    # Store Inventory
    path('api/store/stock/', StoreBatchListView.as_view(), name='store-stock-list'),
    path('api/store/stock/adjust/', StoreStockAdjustView.as_view(), name='store-stock-adjust'),
    # Orders & Payments
    path('api/orders/delivery-quote/', DeliveryQuoteView.as_view(), name='delivery-quote'),
    path('api/orders/', CreateOrderView.as_view(), name='create-order'),
    path('api/orders/<int:order_id>/dev-pay/', DevPayOrderView.as_view(), name='dev-pay-order'),
    path('api/orders/<int:order_id>/cancel/', CancelOrderView.as_view(), name='cancel-order'),
    path('api/orders/my/', MyOrdersView.as_view(), name='my-orders'),
    path('api/store/delivery-rate/', DeliveryRateView.as_view(), name='store-delivery-rate'),
    path('api/store/reports/', StoreReportsView.as_view(), name='store-reports'),
    path('api/store/orders/', StoreOrdersView.as_view(), name='store-orders'),
    path('api/store/orders/<int:order_id>/status/', UpdateOrderStatusView.as_view(), name='update-order-status'),
    path('api/payments/webhook/razorpay/', PaymentWebhookView.as_view(), name='razorpay-webhook'),
    path('challan/<int:order_id>/', DeliveryChallanHTMLView.as_view(), name='delivery-challan'),
    # App Admin Panel APIs
    path('api/admin/overview/', AdminOverviewView.as_view(), name='admin-overview'),
    path('api/admin/companies/', AdminCompanyCreateView.as_view(), name='admin-company-create'),
    path('api/admin/products/', AdminProductCreateView.as_view(), name='admin-product-create'),
    path('api/admin/stores/', AdminStoreCreateView.as_view(), name='admin-store-create'),
    path('api/admin/stores/<int:store_id>/toggle/', AdminStoreToggleView.as_view(), name='admin-store-toggle'),
]
