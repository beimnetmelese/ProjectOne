import hashlib
import uuid
from datetime import timedelta
from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone
from config.encryption import EncryptedTextField


class Permission(models.Model):
    """Granular permission code assigned to roles."""
    code = models.CharField(max_length=80, unique=True)
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=60, default='General')
    description = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['category', 'code']

    def __str__(self):
        return self.code


class Role(models.Model):
    """Organizational role with least-privilege permissions."""
    SUPER_ADMIN = 'SUPER_ADMIN'
    HOTEL_ADMIN = 'HOTEL_ADMIN'
    HOTEL_MANAGER = 'HOTEL_MANAGER'
    RECEPTIONIST = 'RECEPTIONIST'
    HOTEL_STAFF = 'HOTEL_STAFF'
    CUSTOMER = 'CUSTOMER'

    CODE_CHOICES = [
        (SUPER_ADMIN, 'Super Administrator'),
        (HOTEL_ADMIN, 'Hotel General Administrator'),
        (HOTEL_MANAGER, 'Hotel Manager'),
        (RECEPTIONIST, 'Receptionist'),
        (HOTEL_STAFF, 'Hotel Staff'),
        (CUSTOMER, 'Customer / Guest'),
    ]

    code = models.CharField(max_length=32, unique=True, choices=CODE_CHOICES)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, default='')
    hierarchy_level = models.PositiveIntegerField(default=10)
    permissions = models.ManyToManyField(Permission, blank=True, related_name='roles')

    class Meta:
        ordering = ['-hierarchy_level']

    def __str__(self):
        return self.name


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('Email address is required.')
        email = self.normalize_email(email).lower()
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_platform_super_admin', True)
        extra_fields.setdefault('is_verified', True)
        extra_fields.setdefault('is_active', True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Platform user supporting customers, hotel staff, hotel admins, and super admins."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, max_length=255)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=32, blank=True, default='')

    is_active = models.BooleanField(default=True)
    is_verified = models.BooleanField(default=False)
    is_staff = models.BooleanField(default=False)
    is_platform_super_admin = models.BooleanField(default=False)

    # Brute-force & Lockout tracking
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    # MFA (TOTP) & Biometric/Passkey fallback
    mfa_enabled = models.BooleanField(default=False)
    mfa_secret_encrypted = EncryptedTextField(blank=True, default='')
    biometric_enabled = models.BooleanField(default=False)
    biometric_credential_id = models.CharField(max_length=255, blank=True, default='')
    biometric_public_key = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['full_name']

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.full_name} ({self.email})'

    def is_locked(self) -> bool:
        if self.locked_until and self.locked_until > timezone.now():
            return True
        return False

    def record_failed_login(self) -> bool:
        """Increment failed attempts and lock account if threshold reached. Returns True if locked."""
        self.failed_login_attempts += 1
        max_attempts = getattr(settings, 'ACCOUNT_LOCKOUT_ATTEMPTS', 5)
        lock_minutes = getattr(settings, 'ACCOUNT_LOCKOUT_MINUTES', 15)
        locked_now = False
        if self.failed_login_attempts >= max_attempts:
            self.locked_until = timezone.now() + timedelta(minutes=lock_minutes)
            locked_now = True
        self.save(update_fields=['failed_login_attempts', 'locked_until'])
        return locked_now

    def reset_failed_logins(self):
        if self.failed_login_attempts > 0 or self.locked_until is not None:
            self.failed_login_attempts = 0
            self.locked_until = None
            self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def get_active_memberships(self):
        return self.memberships.filter(is_active=True).select_related('role', 'hotel')

    def has_permission_for_hotel(self, perm_code: str, hotel_id=None) -> bool:
        if self.is_platform_super_admin:
            return True
        qs = self.memberships.filter(is_active=True).select_related('role')
        if hotel_id is not None:
            qs = qs.filter(hotel_id=hotel_id)
        for membership in qs:
            if membership.role.permissions.filter(code=perm_code).exists():
                return True
        return False


class HotelMembership(models.Model):
    """Associates a user with a specific hotel and role (enforces multi-hotel isolation)."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='memberships')
    hotel = models.ForeignKey(
        'hotels.Hotel',
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name='memberships',
    )
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name='memberships')
    department = models.CharField(max_length=80, blank=True, default='')
    assigned_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='assigned_memberships',
    )
    is_active = models.BooleanField(default=True)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'hotel'],
                condition=models.Q(hotel__isnull=False),
                name='unique_user_per_hotel',
            )
        ]

    def __str__(self):
        hotel_name = self.hotel.name if self.hotel else 'Platform'
        return f'{self.user.email} - {self.role.code} @ {hotel_name}'


class RoleChangeRequest(models.Model):
    """
    Documented approval workflow for dynamic role changes with Separation of Duties:
    Requester cannot approve their own request or a request targeting themselves.
    """
    STATUS_CHOICES = [
        ('PENDING', 'Pending Approval'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    requester = models.ForeignKey(User, on_delete=models.CASCADE, related_name='role_requests_made')
    target_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='role_requests_received')
    hotel = models.ForeignKey('hotels.Hotel', null=True, blank=True, on_delete=models.CASCADE)
    requested_role = models.ForeignKey(Role, on_delete=models.PROTECT)
    reason = models.TextField()
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='PENDING')
    reviewed_by = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='role_requests_reviewed',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_note = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class RoleAccessReview(models.Model):
    """Periodic (e.g., quarterly) role review record to remove stale access."""
    DECISION_CHOICES = [
        ('CONFIRMED', 'Confirmed Active'),
        ('REVOKED', 'Access Revoked'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    membership = models.ForeignKey(HotelMembership, on_delete=models.CASCADE, related_name='reviews')
    reviewer = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='conducted_reviews')
    decision = models.CharField(max_length=16, choices=DECISION_CHOICES)
    notes = models.TextField(blank=True, default='')
    reviewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-reviewed_at']


class MFABackupCode(models.Model):
    """Single-use hashed MFA backup codes."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='mfa_backup_codes')
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)

    @staticmethod
    def hash_code(code: str) -> str:
        return hashlib.sha256(code.strip().upper().encode('utf-8')).hexdigest()


class VerificationToken(models.Model):
    """Email verification and password reset single-use hashed tokens."""
    PURPOSE_CHOICES = [
        ('EMAIL_VERIFY', 'Email Verification'),
        ('PASSWORD_RESET', 'Password Reset'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='verification_tokens')
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    token_hash = models.CharField(max_length=64, db_index=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @staticmethod
    def hash_token(raw_token: str) -> str:
        return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()

    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()


class UserSession(models.Model):
    """Tracks active JWT sessions for idle timeout, revocation, and security monitoring."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sessions')
    jti = models.CharField(max_length=128, unique=True, db_index=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity_at = models.DateTimeField(default=timezone.now)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-last_activity_at']

    def is_active(self) -> bool:
        now = timezone.now()
        if self.revoked_at is not None or self.expires_at <= now:
            return False
        idle_minutes = getattr(settings, 'SESSION_IDLE_TIMEOUT_MINUTES', 30)
        if self.last_activity_at + timedelta(minutes=idle_minutes) <= now:
            return False
        return True
