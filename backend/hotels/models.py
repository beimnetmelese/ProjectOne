import uuid
from django.conf import settings
from django.db import models


class Hotel(models.Model):
    """Represents a registered hotel property with its own isolated management environment."""
    APPROVAL_CHOICES = [
        ('PENDING', 'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('SUSPENDED', 'Suspended'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    description = models.TextField()
    city = models.CharField(max_length=100, db_index=True)
    country = models.CharField(max_length=100, db_index=True)
    address = models.CharField(max_length=255)
    star_rating = models.PositiveSmallIntegerField(default=4)
    contact_email = models.EmailField()
    contact_phone = models.CharField(max_length=32)
    cover_image_url = models.URLField(max_length=500, blank=True, default='')
    uploaded_image = models.ImageField(upload_to='hotels/', null=True, blank=True)
    amenities = models.JSONField(default=list, blank=True)
    approval_status = models.CharField(max_length=16, choices=APPROVAL_CHOICES, default='APPROVED', db_index=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='created_hotels',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-star_rating', 'name']

    def __str__(self):
        return f'{self.name} ({self.city}, {self.country})'


class HotelService(models.Model):
    """Additional hotel services (Spa, Dining, Airport Shuttle, etc.)."""
    CATEGORY_CHOICES = [
        ('DINING', 'Dining'),
        ('SPA', 'Spa & Wellness'),
        ('TRANSPORT', 'Transport'),
        ('CONCIERGE', 'Concierge'),
        ('BUSINESS', 'Business'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='services')
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='CONCIERGE')
    description = models.TextField(blank=True, default='')
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_available = models.BooleanField(default=True)

    class Meta:
        ordering = ['category', 'name']


class RoomType(models.Model):
    """Room category with pricing, capacity, and amenities."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='room_types')
    name = models.CharField(max_length=120)
    description = models.TextField()
    base_price = models.DecimalField(max_digits=10, decimal_places=2)
    max_guests = models.PositiveSmallIntegerField(default=2)
    bed_type = models.CharField(max_length=60, default='King Bed')
    size_sqm = models.PositiveIntegerField(default=35)
    amenities = models.JSONField(default=list, blank=True)
    image_url = models.URLField(max_length=500, blank=True, default='')

    class Meta:
        ordering = ['base_price']

    def __str__(self):
        return f'{self.hotel.name} - {self.name}'


class Room(models.Model):
    """Physical room belonging to a hotel and room type."""
    STATUS_CHOICES = [
        ('AVAILABLE', 'Available'),
        ('OCCUPIED', 'Occupied'),
        ('CLEANING', 'Cleaning'),
        ('MAINTENANCE', 'Maintenance'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='rooms')
    room_type = models.ForeignKey(RoomType, on_delete=models.CASCADE, related_name='rooms')
    room_number = models.CharField(max_length=20)
    floor = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='AVAILABLE', db_index=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['room_number']
        constraints = [
            models.UniqueConstraint(fields=['hotel', 'room_number'], name='unique_room_number_per_hotel')
        ]

    def __str__(self):
        return f'{self.hotel.name} #{self.room_number}'


class StaffTask(models.Model):
    """Operational tasks for hotel staff (housekeeping, maintenance, concierge)."""
    PRIORITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('URGENT', 'Urgent'),
    ]
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('IN_PROGRESS', 'In Progress'),
        ('COMPLETED', 'Completed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    hotel = models.ForeignKey(Hotel, on_delete=models.CASCADE, related_name='staff_tasks')
    room = models.ForeignKey(Room, null=True, blank=True, on_delete=models.SET_NULL, related_name='tasks')
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_tasks',
    )
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True, default='')
    priority = models.CharField(max_length=16, choices=PRIORITY_CHOICES, default='MEDIUM')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='PENDING')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
