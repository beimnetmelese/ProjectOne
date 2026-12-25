"""
Security services: audit logging, hash-chain verification, alerting, and encrypted backups.
"""
import hashlib
import json
from pathlib import Path
from django.conf import settings
from django.core import serializers
from django.db import transaction
from django.utils import timezone
from config.encryption import encrypt_bytes, decrypt_bytes
from .models import AuditLog, BackupRecord, SecurityAlert


def get_client_ip(request) -> str | None:
    if request is None:
        return None
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def log_audit_event(
    *,
    action: str,
    category: str = 'DATA',
    status: str = 'SUCCESS',
    request=None,
    actor=None,
    actor_email: str = '',
    hotel=None,
    resource_type: str = '',
    resource_id: str = '',
    details: dict | str | None = None,
) -> AuditLog:
    """Create a tamper-evident, hash-chained audit log entry."""
    if actor is None and request is not None and getattr(request, 'user', None) and request.user.is_authenticated:
        actor = request.user
    if not actor_email:
        actor_email = getattr(actor, 'email', '') or 'anonymous'

    ip = get_client_ip(request)
    ua = (request.META.get('HTTP_USER_AGENT', '')[:500]) if request is not None else ''
    details_str = json.dumps(details, default=str) if isinstance(details, dict) else (details or '')

    with transaction.atomic():
        return AuditLog.objects.create(
            actor=actor,
            actor_email=actor_email,
            ip_address=ip,
            user_agent=ua,
            hotel=hotel,
            category=category,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else '',
            status=status,
            details_encrypted=details_str,
        )


def create_security_alert(
    *,
    title: str,
    description: str,
    severity: str = 'MEDIUM',
    hotel=None,
    actor_email: str = '',
    ip_address: str | None = None,
    escalated_to: str = 'Platform Security Team',
) -> SecurityAlert:
    """Create a security alert for anomalous or critical events."""
    return SecurityAlert.objects.create(
        title=title,
        description=description,
        severity=severity,
        hotel=hotel,
        actor_email=actor_email,
        ip_address=ip_address,
        escalated_to=escalated_to,
    )


def verify_audit_chain() -> dict:
    """Verify the cryptographic integrity of the entire AuditLog hash chain."""
    logs = list(AuditLog.objects.order_by('sequence'))
    expected_prev = '0' * 64
    broken_ids = []

    for entry in logs:
        expected_hash = AuditLog.compute_hash(
            entry.sequence,
            entry.timestamp.isoformat(),
            entry.actor_email,
            entry.category,
            entry.action,
            entry.resource_type,
            entry.resource_id,
            entry.status,
            expected_prev,
        )
        if entry.previous_hash != expected_prev or entry.record_hash != expected_hash:
            broken_ids.append(str(entry.id))
        expected_prev = entry.record_hash

    return {
        'total_records': len(logs),
        'valid': len(broken_ids) == 0,
        'broken_record_ids': broken_ids,
        'verified_at': timezone.now().isoformat(),
    }


def create_encrypted_backup(user=None, backup_type: str = 'FULL', notes: str = '') -> BackupRecord:
    """Serialize core platform data, encrypt with Fernet, compute SHA-256, and store in BACKUP_DIR."""
    backup_dir = Path(settings.BACKUP_DIR)
    backup_dir.mkdir(parents=True, exist_ok=True)

    from django.apps import apps
    model_labels = [
        'accounts.Role',
        'accounts.Permission',
        'accounts.User',
        'accounts.HotelMembership',
        'hotels.Hotel',
        'hotels.HotelService',
        'hotels.RoomType',
        'hotels.Room',
        'bookings.Reservation',
        'bookings.Payment',
        'security.SystemConfig',
    ]
    objects = []
    for label in model_labels:
        model = apps.get_model(label)
        objects.extend(list(model.objects.all()))

    raw_json = serializers.serialize('json', objects).encode('utf-8')
    encrypted_bytes = encrypt_bytes(raw_json)
    checksum = hashlib.sha256(encrypted_bytes).hexdigest()

    ts = timezone.now().strftime('%Y%m%d_%H%M%S')
    file_name = f'aureliastay_{backup_type.lower()}_{ts}.bak.enc'
    file_path = backup_dir / file_name
    file_path.write_bytes(encrypted_bytes)

    record = BackupRecord.objects.create(
        created_by=user,
        backup_type=backup_type,
        file_name=file_name,
        size_bytes=len(encrypted_bytes),
        sha256_checksum=checksum,
        is_encrypted=True,
        is_immutable=True,
        status='COMPLETED',
        notes=notes,
    )
    return record


def verify_backup_restoration(record: BackupRecord) -> dict:
    """Verify backup file exists, checksum matches, and payload decrypts & parses cleanly."""
    file_path = Path(settings.BACKUP_DIR) / record.file_name
    if not file_path.exists():
        record.status = 'FAILED'
        record.save(update_fields=['status'])
        return {'valid': False, 'error': 'Backup file missing from vault.'}

    data = file_path.read_bytes()
    actual_checksum = hashlib.sha256(data).hexdigest()
    if actual_checksum != record.sha256_checksum:
        record.status = 'FAILED'
        record.save(update_fields=['status'])
        return {'valid': False, 'error': 'Checksum mismatch — backup file may be corrupted or tampered.'}

    try:
        decrypted = decrypt_bytes(data)
        parsed = json.loads(decrypted.decode('utf-8'))
    except Exception as exc:
        record.status = 'FAILED'
        record.save(update_fields=['status'])
        return {'valid': False, 'error': f'Decryption/parse verification failed: {exc}'}

    record.status = 'VERIFIED'
    record.last_restored_test_at = timezone.now()
    record.save(update_fields=['status', 'last_restored_test_at'])
    return {
        'valid': True,
        'record_count': len(parsed),
        'checksum_verified': True,
        'tested_at': record.last_restored_test_at.isoformat(),
    }
