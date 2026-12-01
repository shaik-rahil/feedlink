from django.conf import settings
from django.db import models


class Store(models.Model):
    name = models.CharField(max_length=150)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='owned_stores',
    )
    phone = models.CharField(max_length=20)
    address = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Company(models.Model):
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=20, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'Companies'

    def __str__(self):
        return self.name


class Product(models.Model):
    class Category(models.TextChoices):
        FEED = 'FEED', 'Animal Feed'
        MEDICINE = 'MEDICINE', 'Veterinary Medicine'

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name='products')
    name = models.CharField(max_length=150)
    sku = models.CharField(max_length=50, unique=True)
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.FEED)
    unit_weight_kg = models.DecimalField(max_digits=8, decimal_places=2, default=50)
    unit_label = models.CharField(max_length=30, default='50 kg bag')
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f'{self.company.name} - {self.name}'
