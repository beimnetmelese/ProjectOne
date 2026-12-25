"""
Field-level encryption and cryptographic helpers using Fernet (AES-128-CBC + HMAC-SHA256).
Used for encrypting sensitive data at rest (MFA secrets, guest IDs, audit log payloads, backups).
"""
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db import models


def _get_fernet() -> Fernet:
    key = getattr(settings, 'FIELD_ENCRYPTION_KEY', None)
    if not key:
        # Derive a deterministic 32-byte url-safe base64 key from SECRET_KEY in dev
        digest = hashlib.sha256(settings.SECRET_KEY.encode('utf-8')).digest()
        key = base64.urlsafe_b64encode(digest)
    elif isinstance(key, str):
        key = key.encode('utf-8')
    return Fernet(key)


def encrypt_value(plaintext: str) -> str:
    """Encrypt a plaintext string and return a UTF-8 ciphertext token."""
    if plaintext is None or plaintext == '':
        return ''
    f = _get_fernet()
    return f.encrypt(plaintext.encode('utf-8')).decode('utf-8')


def decrypt_value(ciphertext: str) -> str:
    """Decrypt a Fernet token back to plaintext. Returns '' if empty or invalid."""
    if not ciphertext:
        return ''
    f = _get_fernet()
    try:
        return f.decrypt(ciphertext.encode('utf-8')).decode('utf-8')
    except InvalidToken:
        return ''


def encrypt_bytes(data: bytes) -> bytes:
    """Encrypt raw bytes (used for encrypted database/media backups)."""
    return _get_fernet().encrypt(data)


def decrypt_bytes(data: bytes) -> bytes:
    """Decrypt raw bytes."""
    return _get_fernet().decrypt(data)


class EncryptedTextField(models.TextField):
    """Django model field that transparently encrypts on save and decrypts on read."""

    def get_prep_value(self, value):
        val = super().get_prep_value(value)
        if val is None or val == '':
            return ''
        return encrypt_value(str(val))

    def from_db_value(self, value, expression, connection):
        if value is None or value == '':
            return ''
        return decrypt_value(value)

    def to_python(self, value):
        if value is None or value == '':
            return ''
        # If it looks like a Fernet token, try decrypting; otherwise return as-is
        if isinstance(value, str) and value.startswith('gAAAAA'):
            decrypted = decrypt_value(value)
            if decrypted != '':
                return decrypted
        return value
