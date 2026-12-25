import hashlib
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone
from config.encryption import EncryptedTextField


class AuditLog(models.Model):
    """
    Tamper-evident, append-only audit log with cryptographic hash chaining
    and encrypted sensitive details payload.
    """
    CATEGORY_CHOICES = [
        ('AUTH', 'Authentication'),
        ('AUTHZ', 'Authorization'),
        ('DATA', 'Data Access & Modification'),
        ('SYSTEM', 'System Event'),
        ('SECURITY', 'Security Alert / Anomaly'),
        ('BACKUP', 'Backup & Recovery'),
        ('ROLE', 'Role & Permission Change'),
    ]
    STATUS_CHOICES = [
        ('SUCCESS', 'Success'),
        ('FAILURE', 'Failure'),
        ('DENIED', 'Denied'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sequence = models.BigIntegerField(unique=True, editable=False, db_index=True)
    timestamp = models.DateTimeField(default=timezone.now, db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='audit_logs',
    )
    actor_email = models.CharField(max_length=255, blank=True, default='anonymous')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=512, blank=True, default='')
    hotel = models.ForeignKey(
        'hotels.Hotel',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='audit_logs',
    )
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, db_index=True)
    action = models.CharField(max_length=128, db_index=True)
    resource_type = models.CharField(max_length=64, blank=True, default='')
    resource_id = models.CharField(max_length=64, blank=True, default='')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='SUCCESS', db_index=True)
    details_encrypted = EncryptedTextField(blank=True, default='')
    previous_hash = models.CharField(max_length=64, editable=False)
    record_hash = models.CharField(max_length=64, editable=False, db_index=True)

    class Meta:
        ordering = ['-sequence']
        indexes = [
            models.Index(fields=['hotel', '-timestamp']),
            models.Index(fields=['category', '-timestamp']),
        ]

    @staticmethod
    def compute_hash(
        sequence: int,
        timestamp_iso: str,
        actor_email: str,
        category: str,
        action: str,
        resource_type: str,
        resource_id: str,
        status: str,
        previous_hash: str,
    ) -> str:
        payload = '|'.join([
            str(sequence),
            timestamp_iso,
            actor_email or '',
            category or '',
            action or '',
            resource_type or '',
            resource_id or '',
            status or '',
            previous_hash or '',
        ])
        return hashlib.sha256(payload.encode('utf-8')).hexdigest()

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise PermissionError('AuditLog records are append-only and cannot be modified.')
        last = AuditLog.objects.order_by('-sequence').first()
        self.sequence = (last.sequence + 1) if last else 1
        self.previous_hash = last.record_hash if last else ('0' * 64)
        self.record_hash = self.compute_hash(
            self.sequence,
            self.timestamp.isoformat(),
            self.actor_email,
            self.category,
            self.action,
            self.resource_type,
            self.resource_id,
            self.status,
            self.previous_hash,
        )
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError('AuditLog records are append-only and cannot be deleted.')


class SecurityAlert(models.Model):
    """Real-time security alerts for anomalies, brute-force, and privilege events."""
    SEVERITY_CHOICES = [
        ('LOW', 'Low'),
        ('MEDIUM', 'Medium'),
        ('HIGH', 'High'),
        ('CRITICAL', 'Critical'),
    ]
    STATUS_CHOICES = [
        ('OPEN', 'Open'),
        ('ACKNOWLEDGED', 'Acknowledged'),
        ('RESOLVED', 'Resolved'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    severity = models.CharField(max_length=16, choices=SEVERITY_CHOICES, default='MEDIUM', db_index=True)
    title = models.CharField(max_length=200)
    description = models.TextField()
    hotel = models.ForeignKey(
        'hotels.Hotel',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='security_alerts',
    )
    actor_email = models.CharField(max_length=255, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='OPEN', db_index=True)
    escalated_to = models.CharField(max_length=120, default='Platform Security Team')
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='resolved_alerts',
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_note = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['-created_at']


class BackupRecord(models.Model):
    """Encrypted, immutable backup records with integrity checksums and restore verification."""
    TYPE_CHOICES = [
        ('FULL', 'Full Backup'),
        ('INCREMENTAL', 'Incremental Backup'),
    ]
    STATUS_CHOICES = [
        ('COMPLETED', 'Completed'),
        ('VERIFIED', 'Verified'),
        ('FAILED', 'Failed'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='backups_created',
    )
    backup_type = models.CharField(max_length=16, choices=TYPE_CHOICES, default='FULL')
    file_name = models.CharField(max_length=255)
    size_bytes = models.BigIntegerField(default=0)
    sha256_checksum = models.CharField(max_length=64)
    is_encrypted = models.BooleanField(default=True)
    is_immutable = models.BooleanField(default=True)
    storage_location = models.CharField(max_length=120, default='Local Encrypted Vault + Offsite Replica')
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default='COMPLETED')
    last_restored_test_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')

    class Meta:
        ordering = ['-created_at']


class SystemConfig(models.Model):
    """Platform-wide configuration and security policy settings."""
    key = models.CharField(max_length=100, primary_key=True)
    value = models.TextField()
    description = models.CharField(max_length=255, blank=True, default='')
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        ordering = ['key']
