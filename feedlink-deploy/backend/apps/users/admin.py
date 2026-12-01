from django.contrib import admin
from .models import OTPVerification, User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ('id', 'phone', 'name', 'role', 'language', 'is_active')
    list_filter = ('role', 'language', 'is_active')
    search_fields = ('phone', 'name')


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ('phone', 'otp_code', 'expires_at', 'is_used', 'created_at')
