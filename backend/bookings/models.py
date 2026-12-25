import secrets
import uuid
from django.conf import settings
from django.db import models
from config.encryption import EncryptedTextField


def generate_reference_code() -> str:
    return 'AUR-' + secrets.token_hex(3).upper()


class Reservation(models.Model):
    """Customer hotel reservation with encrypted sensitive guest ID and full lifecycle tracking."""
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('CONFIRMED', 'Confirmed'),
        ('CHECKED_IN', 'Checked In'),
        ('COMPLETED', 'Completed'),
        ('CANCELLED', 'Cancelled'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_code = models.CharField(max_length=16, unique=True, default=generate_reference_code)
    hotel = models.ForeignKey('hotels.Hotel', on_delete=models.CASCADE, related_name='reservations')
    room_type = models.ForeignKey('hotels.RoomType', on_delete=models.PROTECT, related_name='reservations')
    room = models.ForeignKey(
        'hotels.Room',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='reservations',
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reservations',
    )
    guest_name = models.CharField(max_length=150)
    guest_email = models.EmailField()
    guest_phone = models.CharField(max_length=32, blank=True, default='')
    guest_id_number_encrypted = EncryptedTextField(blank=True, default='')

    check_in_date = models.DateField(db_index=True)
    check_out_date = models.DateField(db_index=True)
    num_guests = models.PositiveSmallIntegerField(default=1)
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='PENDING', db_index=True)
    special_requests = models.TextField(blank=True, default='')

    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['hotel', 'status']),
            models.Index(fields=['hotel', 'check_in_date', 'check_out_date']),
        ]

    def __str__(self):
        return f'{self.reference_code} ({self.hotel.name})'


class Payment(models.Model):
    """Payment tracking for reservations (never stores full card numbers or CVV)."""
    METHOD_CHOICES = [
        ('CARD', 'Credit / Debit Card'),
        ('BANK_TRANSFER', 'Bank Transfer'),
        ('CASH', 'Cash at Desk'),
        ('MOBILE_MONEY', 'Mobile Money'),
    ]
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('PAID', 'Paid'),
        ('REFUNDED', 'Refunded'),
        ('FAILED', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name='payments')
    hotel = models.ForeignKey('hotels.Hotel', on_delete=models.CASCADE, related_name='payments')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default='CARD')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='PAID')
    transaction_ref = models.CharField(max_length=64, unique=True)
    card_last4 = models.CharField(max_length=4, blank=True, default='')
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class Notification(models.Model):
    """User booking and security notifications."""
    CATEGORY_CHOICES = [
        ('BOOKING', 'Booking Update'),
        ('SECURITY', 'Security Notice'),
        ('SYSTEM', 'System Notice'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    category = models.CharField(max_length=16, choices=CATEGORY_CHOICES, default='BOOKING')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
