"""
Custom password validators enforcing complexity and breached/common password checks.
"""
import re
from django.core.exceptions import ValidationError


COMMON_BREACHED_PASSWORDS = {
    'password1234', '123456789012', 'qwertyuiop12', 'admin1234567',
    'welcome12345', 'letmein12345', 'hotel1234567', 'aureliastay1',
    'password123!', 'P@ssword1234', 'Admin@123456', 'Qwerty@12345',
}


class ComplexPasswordValidator:
    """Require uppercase, lowercase, digit, and special character."""

    def validate(self, password, user=None):
        errors = []
        if not re.search(r'[A-Z]', password):
            errors.append('Password must contain at least one uppercase letter.')
        if not re.search(r'[a-z]', password):
            errors.append('Password must contain at least one lowercase letter.')
        if not re.search(r'\d', password):
            errors.append('Password must contain at least one digit.')
        if not re.search(r'[^A-Za-z0-9]', password):
            errors.append('Password must contain at least one special character (e.g. !@#$%^&*).')
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        return (
            'Your password must be at least 12 characters long and include uppercase, '
            'lowercase, a number, and a special character.'
        )


class BreachedPasswordValidator:
    """Reject known breached/common passwords."""

    def validate(self, password, user=None):
        if password.lower() in {p.lower() for p in COMMON_BREACHED_PASSWORDS}:
            raise ValidationError(
                'This password appears in known breach lists. Please choose a unique passphrase.'
            )

    def get_help_text(self):
        return 'Your password must not be a commonly breached password.'
