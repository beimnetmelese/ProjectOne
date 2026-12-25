"""
HttpOnly Cookie-based JWT Authentication with CSRF protection,
session revocation, and idle timeout enforcement.
"""
from django.utils import timezone
from rest_framework import exceptions
from rest_framework.authentication import CSRFCheck
from rest_framework_simplejwt.authentication import JWTAuthentication
from .models import UserSession


def enforce_csrf(request):
    """Enforce Django CSRF validation on cookie-authenticated unsafe requests."""
    check = CSRFCheck(lambda req: None)
    check.process_request(request)
    reason = check.process_view(request, None, (), {})
    if reason:
        raise exceptions.PermissionDenied(f'CSRF Failed: {reason}')


class CookieJWTAuthentication(JWTAuthentication):
    """
    Authenticates requests using the 'access_token' HttpOnly cookie (or Bearer header for API clients).
    Enforces CSRF on cookie-authenticated state-changing requests and checks UserSession idle timeout.
    """

    def authenticate(self, request):
        header = self.get_header(request)
        raw_token = None
        used_cookie = False

        if header is not None:
            raw_token = self.get_raw_token(header)
        else:
            raw_token = request.COOKIES.get('access_token')
            if raw_token is not None:
                used_cookie = True

        if not raw_token:
            return None

        validated_token = self.get_validated_token(raw_token)
        user = self.get_user(validated_token)

        if not user.is_active:
            raise exceptions.AuthenticationFailed('User account is inactive.')

        if used_cookie and request.method not in ('GET', 'HEAD', 'OPTIONS', 'TRACE'):
            enforce_csrf(request)

        # Verify session is not revoked or idle-timed-out
        session_jti = validated_token.get('sid')
        if session_jti:
            session = UserSession.objects.filter(jti=session_jti, user=user).first()
            if not session or not session.is_active():
                raise exceptions.AuthenticationFailed('Session expired or revoked. Please sign in again.')
            # Update last_activity_at periodically (throttle DB writes to once per 60s)
            if (timezone.now() - session.last_activity_at).total_seconds() > 60:
                session.last_activity_at = timezone.now()
                session.save(update_fields=['last_activity_at'])

        return user, validated_token
