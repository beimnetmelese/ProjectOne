import base64
import io
import secrets
import uuid
from datetime import timedelta

import pyotp
import qrcode
from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core import signing
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from security.services import create_security_alert, get_client_ip, log_audit_event
from .captcha import generate_captcha_challenge, verify_captcha_challenge
from .webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from .models import (
    HotelMembership,
    MFABackupCode,
    Role,
    RoleAccessReview,
    RoleChangeRequest,
    User,
    UserSession,
    VerificationToken,
)
from .permissions import HasHotelPermission, IsSuperAdmin, get_user_hotel_ids
from .serializers import (
    ChangePasswordSerializer,
    HotelMembershipSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    RoleAccessReviewSerializer,
    RoleChangeRequestSerializer,
    RoleSerializer,
    UserSerializer,
    UserSessionSerializer,
    sanitize_text,
)


def _generate_otp() -> str:
    return str(secrets.randbelow(900000) + 100000)


def _send_otp_email(email: str, full_name: str, otp_code: str, purpose: str):
    if purpose == 'EMAIL_VERIFY':
        subject = 'AureliaStay — Verify Your Email Address'
        body = (
            f'Hello {full_name},\n\n'
            f'Your AureliaStay email verification code is: {otp_code}\n\n'
            f'This 6-digit code expires in 10 minutes. If you did not create an account, please ignore this email.\n'
        )
    else:
        subject = 'AureliaStay — Password Reset Verification Code'
        body = (
            f'Hello {full_name},\n\n'
            f'Your AureliaStay password reset code is: {otp_code}\n\n'
            f'This 6-digit code expires in 10 minutes. If you did not request a reset, secure your account immediately.\n'
        )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str):
    secure = getattr(settings, 'COOKIE_SECURE', False)
    samesite = getattr(settings, 'COOKIE_SAMESITE', 'Lax')
    response.set_cookie(
        key='access_token',
        value=access_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=int(settings.SIMPLE_JWT['ACCESS_TOKEN_LIFETIME'].total_seconds()),
        path='/',
    )
    response.set_cookie(
        key='refresh_token',
        value=refresh_token,
        httponly=True,
        secure=secure,
        samesite=samesite,
        max_age=int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds()),
        path='/api/auth/',
    )


def _clear_auth_cookies(response: Response):
    response.delete_cookie('access_token', path='/')
    response.delete_cookie('refresh_token', path='/api/auth/')


def _issue_session_tokens(user: User, request) -> tuple[str, str]:
    session_id = uuid.uuid4().hex
    refresh = RefreshToken.for_user(user)
    refresh['sid'] = session_id
    access = refresh.access_token
    access['sid'] = session_id

    UserSession.objects.create(
        user=user,
        jti=session_id,
        ip_address=get_client_ip(request),
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500],
        expires_at=timezone.now() + settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'],
    )
    return str(access), str(refresh)


@method_decorator(ensure_csrf_cookie, name='dispatch')
class CsrfCookieView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response({'detail': 'CSRF cookie set.'})


class CaptchaChallengeView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(generate_captcha_challenge())


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if not verify_captcha_challenge(data['captcha_token'], data['captcha_answer']):
            log_audit_event(
                action='REGISTER_CAPTCHA_FAILED',
                category='AUTH',
                status='FAILURE',
                request=request,
                actor_email=data['email'],
            )
            return Response(
                {'error': 'Security check (CAPTCHA) failed or expired. Please try again.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            user = User.objects.create_user(
                email=data['email'],
                password=data['password'],
                full_name=data['full_name'],
                phone=data.get('phone', ''),
                is_verified=False,
            )
            customer_role, _ = Role.objects.get_or_create(
                code=Role.CUSTOMER,
                defaults={'name': 'Customer / Guest', 'hierarchy_level': 10},
            )
            HotelMembership.objects.create(user=user, hotel=None, role=customer_role)

            otp_code = _generate_otp()
            VerificationToken.objects.create(
                user=user,
                purpose='EMAIL_VERIFY',
                token_hash=VerificationToken.hash_token(f'{user.email}:{otp_code}'),
                expires_at=timezone.now() + timedelta(minutes=10),
            )

        _send_otp_email(user.email, user.full_name, otp_code, 'EMAIL_VERIFY')

        log_audit_event(
            action='USER_REGISTERED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
            resource_type='User',
            resource_id=str(user.id),
        )

        return Response(
            {
                'message': 'Registration successful. A 6-digit verification code has been sent to your email.',
                'email': user.email,
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        otp = request.data.get('otp', '').strip()
        if not email or not otp:
            return Response({'error': 'Email and 6-digit verification code are required.'}, status=status.HTTP_400_BAD_REQUEST)

        token_hash = VerificationToken.hash_token(f'{email}:{otp}')
        record = VerificationToken.objects.filter(
            user__email=email, token_hash=token_hash, purpose='EMAIL_VERIFY'
        ).select_related('user').first()

        if not record or not record.is_valid():
            return Response({'error': 'Invalid or expired verification code.'}, status=status.HTTP_400_BAD_REQUEST)

        record.used_at = timezone.now()
        record.save(update_fields=['used_at'])
        record.user.is_verified = True
        record.user.save(update_fields=['is_verified'])

        access_token, refresh_token = _issue_session_tokens(record.user, request)
        log_audit_event(
            action='EMAIL_VERIFIED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=record.user,
        )
        response = Response({
            'message': 'Email verified successfully. You may optionally configure MFA or Biometrics now.',
            'user': UserSerializer(record.user).data,
        })
        _set_auth_cookies(response, access_token, refresh_token)
        return response


class ResendVerificationView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        user = User.objects.filter(email=email).first()
        if user and not user.is_verified:
            otp_code = _generate_otp()
            VerificationToken.objects.create(
                user=user,
                purpose='EMAIL_VERIFY',
                token_hash=VerificationToken.hash_token(f'{user.email}:{otp_code}'),
                expires_at=timezone.now() + timedelta(minutes=10),
            )
            _send_otp_email(user.email, user.full_name, otp_code, 'EMAIL_VERIFY')
        return Response({'message': 'If that account exists and is unverified, a new 6-digit verification code has been sent.'})


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        password = request.data.get('password', '')
        captcha_token = request.data.get('captcha_token', '')
        captcha_answer = request.data.get('captcha_answer', '')

        if not email or not password:
            return Response(
                {'error': 'Email and password are required.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not verify_captcha_challenge(captcha_token, captcha_answer):
            log_audit_event(
                action='LOGIN_CAPTCHA_FAILED',
                category='AUTH',
                status='FAILURE',
                request=request,
                actor_email=email,
            )
            return Response(
                {'error': 'Security verification (CAPTCHA) failed or expired. Please try again.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        existing_user = User.objects.filter(email=email).first()
        if existing_user and existing_user.is_locked():
            log_audit_event(
                action='LOGIN_BLOCKED_LOCKED_ACCOUNT',
                category='SECURITY',
                status='DENIED',
                request=request,
                actor=existing_user,
            )
            return Response(
                {'error': 'Account is temporarily locked due to multiple failed login attempts. Please try again later or reset your password.'},
                status=status.HTTP_423_LOCKED,
            )

        user = authenticate(request, username=email, password=password)
        if user is None:
            if existing_user:
                locked_now = existing_user.record_failed_login()
                log_audit_event(
                    action='LOGIN_FAILED',
                    category='AUTH',
                    status='FAILURE',
                    request=request,
                    actor=existing_user,
                    details={'attempts': existing_user.failed_login_attempts, 'locked_now': locked_now},
                )
                if locked_now:
                    create_security_alert(
                        title='Brute-Force Account Lockout Triggered',
                        description=f'Account {existing_user.email} was locked after {existing_user.failed_login_attempts} failed login attempts.',
                        severity='HIGH',
                        actor_email=existing_user.email,
                        ip_address=get_client_ip(request),
                    )
            else:
                log_audit_event(
                    action='LOGIN_FAILED_UNKNOWN_USER',
                    category='AUTH',
                    status='FAILURE',
                    request=request,
                    actor_email=email,
                )
            return Response(
                {'error': 'Invalid email or password.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response({'error': 'This account has been deactivated.'}, status=status.HTTP_403_FORBIDDEN)

        if not user.is_verified:
            return Response(
                {'error': 'Please verify your email address before signing in.', 'code': 'email_unverified'},
                status=status.HTTP_403_FORBIDDEN,
            )

        user.reset_failed_logins()

        if user.mfa_enabled:
            mfa_token = signing.dumps({'user_id': str(user.id)}, salt='mfa-login')
            return Response({
                'mfa_required': True,
                'mfa_token': mfa_token,
                'message': 'Multi-factor authentication code required.',
            })

        access_token, refresh_token = _issue_session_tokens(user, request)
        log_audit_event(
            action='LOGIN_SUCCESS',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        response = Response({'user': UserSerializer(user).data, 'mfa_required': False})
        _set_auth_cookies(response, access_token, refresh_token)
        return response


class VerifyMFALoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        mfa_token = request.data.get('mfa_token', '')
        code = request.data.get('code', '').strip()

        try:
            payload = signing.loads(mfa_token, salt='mfa-login', max_age=300)
            user = User.objects.get(id=payload['user_id'])
        except Exception:
            return Response({'error': 'MFA session expired. Please sign in again.'}, status=status.HTTP_401_UNAUTHORIZED)

        totp = pyotp.TOTP(user.mfa_secret_encrypted)
        valid = totp.verify(code, valid_window=1)

        if not valid:
            # Check single-use backup codes
            code_hash = MFABackupCode.hash_code(code)
            backup = MFABackupCode.objects.filter(user=user, code_hash=code_hash, used_at__isnull=True).first()
            if backup:
                backup.used_at = timezone.now()
                backup.save(update_fields=['used_at'])
                valid = True

        if not valid:
            log_audit_event(
                action='MFA_LOGIN_FAILED',
                category='AUTH',
                status='FAILURE',
                request=request,
                actor=user,
            )
            return Response({'error': 'Invalid authentication code.'}, status=status.HTTP_401_UNAUTHORIZED)

        access_token, refresh_token = _issue_session_tokens(user, request)
        log_audit_event(
            action='MFA_LOGIN_SUCCESS',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        response = Response({'user': UserSerializer(user).data})
        _set_auth_cookies(response, access_token, refresh_token)
        return response


class RefreshTokenView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get('refresh_token')
        if not raw_refresh:
            return Response({'error': 'Refresh token missing.'}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            old_refresh = RefreshToken(raw_refresh)
            user_id = old_refresh.get('user_id')
            session_id = old_refresh.get('sid')
            user = User.objects.get(id=user_id, is_active=True)

            if session_id:
                session = UserSession.objects.filter(jti=session_id, user=user).first()
                if not session or not session.is_active():
                    return Response({'error': 'Session expired or revoked.'}, status=status.HTTP_401_UNAUTHORIZED)

            # Blacklist old refresh token and rotate
            old_refresh.blacklist()
            new_refresh = RefreshToken.for_user(user)
            if session_id:
                new_refresh['sid'] = session_id
            new_access = new_refresh.access_token
            if session_id:
                new_access['sid'] = session_id

            response = Response({'detail': 'Token refreshed.'})
            _set_auth_cookies(response, str(new_access), str(new_refresh))
            return response
        except (TokenError, User.DoesNotExist):
            return Response({'error': 'Invalid or expired refresh token.'}, status=status.HTTP_401_UNAUTHORIZED)


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        raw_refresh = request.COOKIES.get('refresh_token')
        if raw_refresh:
            try:
                token = RefreshToken(raw_refresh)
                session_id = token.get('sid')
                if session_id:
                    UserSession.objects.filter(jti=session_id).update(revoked_at=timezone.now())
                token.blacklist()
            except TokenError:
                pass

        if request.user and request.user.is_authenticated:
            log_audit_event(
                action='LOGOUT',
                category='AUTH',
                status='SUCCESS',
                request=request,
                actor=request.user,
            )

        response = Response({'detail': 'Signed out successfully.'})
        _clear_auth_cookies(response)
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = ProfileUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        for field, val in serializer.validated_data.items():
            setattr(user, field, val)
        user.save()
        log_audit_event(
            action='PROFILE_UPDATED',
            category='DATA',
            status='SUCCESS',
            request=request,
            actor=user,
            resource_type='User',
            resource_id=str(user.id),
        )
        return Response(UserSerializer(user).data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user

        if not user.check_password(serializer.validated_data['current_password']):
            return Response({'error': 'Current password is incorrect.'}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(serializer.validated_data['new_password'])
        user.save()
        # Revoke all active sessions on password change
        UserSession.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())
        log_audit_event(
            action='PASSWORD_CHANGED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        response = Response({'message': 'Password updated successfully. Please sign in again.'})
        _clear_auth_cookies(response)
        return response


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        user = User.objects.filter(email=email).first()
        if user:
            otp_code = _generate_otp()
            VerificationToken.objects.create(
                user=user,
                purpose='PASSWORD_RESET',
                token_hash=VerificationToken.hash_token(f'{user.email}:{otp_code}'),
                expires_at=timezone.now() + timedelta(minutes=10),
            )
            _send_otp_email(user.email, user.full_name, otp_code, 'PASSWORD_RESET')
            log_audit_event(
                action='PASSWORD_RESET_REQUESTED',
                category='AUTH',
                status='SUCCESS',
                request=request,
                actor=user,
            )
        return Response({'message': 'If an account with that email exists, a 6-digit password reset code has been sent.'})


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        otp = request.data.get('otp', '').strip()
        new_password = request.data.get('new_password', '')
        if not email or not otp or not new_password:
            return Response({'error': 'Email, 6-digit code, and new password are required.'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            validate_password(new_password)
        except DjangoValidationError as exc:
            return Response({'error': ' '.join(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        token_hash = VerificationToken.hash_token(f'{email}:{otp}')
        record = VerificationToken.objects.filter(
            user__email=email, token_hash=token_hash, purpose='PASSWORD_RESET'
        ).select_related('user').first()

        if not record or not record.is_valid():
            return Response({'error': 'Invalid or expired reset code.'}, status=status.HTTP_400_BAD_REQUEST)

        record.used_at = timezone.now()
        record.save(update_fields=['used_at'])
        user = record.user
        user.set_password(new_password)
        user.failed_login_attempts = 0
        user.locked_until = None
        user.save()
        UserSession.objects.filter(user=user, revoked_at__isnull=True).update(revoked_at=timezone.now())

        log_audit_event(
            action='PASSWORD_RESET_COMPLETED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        return Response({'message': 'Password reset successful. You may now sign in.'})


class MFAEnrollView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        secret = pyotp.random_base32()
        user.mfa_secret_encrypted = secret
        user.save(update_fields=['mfa_secret_encrypted'])

        totp = pyotp.TOTP(secret)
        uri = totp.provisioning_uri(name=user.email, issuer_name='AureliaStay')

        qr = qrcode.make(uri)
        buf = io.BytesIO()
        qr.save(buf)
        qr_b64 = base64.b64encode(buf.getvalue()).decode('utf-8')

        return Response({
            'secret': secret,
            'otpauth_uri': uri,
            'qr_code_data_url': f'data:image/png;base64,{qr_b64}',
        })


class MFAConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        code = request.data.get('code', '').strip()
        if not user.mfa_secret_encrypted:
            return Response({'error': 'MFA enrollment not initiated.'}, status=status.HTTP_400_BAD_REQUEST)

        totp = pyotp.TOTP(user.mfa_secret_encrypted)
        if not totp.verify(code, valid_window=1):
            return Response({'error': 'Invalid TOTP verification code.'}, status=status.HTTP_400_BAD_REQUEST)

        user.mfa_enabled = True
        user.save(update_fields=['mfa_enabled'])

        # Generate 8 single-use backup codes
        MFABackupCode.objects.filter(user=user).delete()
        plain_codes = []
        for _ in range(8):
            raw_code = secrets.token_hex(4).upper()
            plain_codes.append(raw_code)
            MFABackupCode.objects.create(user=user, code_hash=MFABackupCode.hash_code(raw_code))

        log_audit_event(
            action='MFA_ENABLED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        return Response({
            'message': 'MFA enabled successfully.',
            'backup_codes': plain_codes,
        })


class MFADisableView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = request.user
        password = request.data.get('password', '')
        if not user.check_password(password):
            return Response({'error': 'Incorrect password.'}, status=status.HTTP_400_BAD_REQUEST)
        user.mfa_enabled = False
        user.mfa_secret_encrypted = ''
        user.save(update_fields=['mfa_enabled', 'mfa_secret_encrypted'])
        MFABackupCode.objects.filter(user=user).delete()
        log_audit_event(
            action='MFA_DISABLED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        return Response({'message': 'MFA disabled.'})


class BiometricRegisterOptionsView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        return Response(generate_registration_options(request.user, request))


class BiometricRegisterVerifyView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        ok, err = verify_registration_response(
            user=request.user,
            challenge_token=request.data.get('challenge_token', ''),
            credential_id=request.data.get('credential_id', ''),
            client_data_b64=request.data.get('client_data_json', ''),
            public_key_spki_b64=request.data.get('public_key', ''),
            request=request,
        )
        if not ok:
            return Response({'error': err}, status=status.HTTP_400_BAD_REQUEST)

        user = request.user
        user.biometric_enabled = True
        user.biometric_credential_id = request.data.get('credential_id', '')
        user.biometric_public_key = request.data.get('public_key', '')
        user.save(update_fields=['biometric_enabled', 'biometric_credential_id', 'biometric_public_key'])
        log_audit_event(
            action='BIOMETRIC_PASSKEY_ENROLLED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        return Response({'message': 'WebAuthn Biometric Passkey enrolled successfully.'})


class BiometricLoginOptionsView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        user = User.objects.filter(email=email, is_active=True, is_verified=True).first()
        if not user or not user.biometric_enabled or not user.biometric_credential_id:
            return Response(
                {'error': 'No biometric passkey is enrolled for this account.'},
                status=status.HTTP_404_NOT_FOUND,
            )
        if user.is_locked():
            return Response({'error': 'Account is temporarily locked.'}, status=status.HTTP_423_LOCKED)
        return Response(generate_authentication_options(user, request))


class BiometricLoginVerifyView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request):
        email = request.data.get('email', '').strip().lower()
        user = User.objects.filter(email=email, is_active=True, is_verified=True).first()
        if not user or not user.biometric_enabled:
            return Response({'error': 'Biometric authentication unavailable.'}, status=status.HTTP_401_UNAUTHORIZED)

        ok, err = verify_authentication_response(
            user=user,
            challenge_token=request.data.get('challenge_token', ''),
            credential_id=request.data.get('credential_id', ''),
            client_data_b64=request.data.get('client_data_json', ''),
            authenticator_data_b64=request.data.get('authenticator_data', ''),
            signature_b64=request.data.get('signature', ''),
            request=request,
        )
        if not ok:
            log_audit_event(
                action='BIOMETRIC_LOGIN_FAILED',
                category='AUTH',
                status='FAILURE',
                request=request,
                actor=user,
                details={'reason': err},
            )
            return Response({'error': err}, status=status.HTTP_401_UNAUTHORIZED)

        user.reset_failed_logins()
        access_token, refresh_token = _issue_session_tokens(user, request)
        log_audit_event(
            action='BIOMETRIC_LOGIN_SUCCESS',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=user,
        )
        response = Response({'user': UserSerializer(user).data})
        _set_auth_cookies(response, access_token, refresh_token)
        return response


class UserSessionListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSessionSerializer

    def get_queryset(self):
        return UserSession.objects.filter(user=self.request.user)


class UserSessionRevokeView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        session = UserSession.objects.filter(id=pk, user=request.user).first()
        if not session:
            return Response({'error': 'Session not found.'}, status=status.HTTP_404_NOT_FOUND)
        session.revoked_at = timezone.now()
        session.save(update_fields=['revoked_at'])
        log_audit_event(
            action='SESSION_REVOKED',
            category='AUTH',
            status='SUCCESS',
            request=request,
            actor=request.user,
            resource_type='UserSession',
            resource_id=str(session.id),
        )
        return Response({'message': 'Session revoked.'})


class RoleListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = RoleSerializer
    queryset = Role.objects.prefetch_related('permissions').all()


class PlatformUserListView(generics.ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = UserSerializer
    queryset = User.objects.all()


class UnlockUserView(APIView):
    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        user = User.objects.filter(id=pk).first()
        if not user:
            return Response({'error': 'User not found.'}, status=status.HTTP_404_NOT_FOUND)
        user.reset_failed_logins()
        log_audit_event(
            action='USER_UNLOCKED_BY_ADMIN',
            category='SECURITY',
            status='SUCCESS',
            request=request,
            actor=request.user,
            resource_type='User',
            resource_id=str(user.id),
        )
        return Response({'message': f'Account {user.email} unlocked.'})


class HotelMembershipListCreateView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'employee.view', 'POST': 'employee.manage'}

    def get(self, request):
        if request.user.is_platform_super_admin:
            qs = HotelMembership.objects.filter(hotel__isnull=False)
            hotel_id = request.query_params.get('hotel_id')
            if hotel_id:
                qs = qs.filter(hotel_id=hotel_id)
        else:
            hotel_ids = get_user_hotel_ids(request.user)
            qs = HotelMembership.objects.filter(hotel_id__in=hotel_ids)
        qs = qs.select_related('user', 'role', 'hotel').order_by('-created_at')
        return Response(HotelMembershipSerializer(qs, many=True).data)

    def post(self, request):
        hotel_id = request.data.get('hotel') or (
            get_user_hotel_ids(request.user)[0] if not request.user.is_platform_super_admin and get_user_hotel_ids(request.user) else None
        )
        if not hotel_id:
            return Response({'error': 'Hotel ID is required.'}, status=status.HTTP_400_BAD_REQUEST)

        if not request.user.is_platform_super_admin and not request.user.has_permission_for_hotel('employee.manage', hotel_id):
            return Response({'error': 'You cannot manage employees for this hotel.'}, status=status.HTTP_403_FORBIDDEN)

        email = request.data.get('email', '').strip().lower()
        full_name = sanitize_text(request.data.get('full_name', ''))
        role_code = request.data.get('role_code', Role.RECEPTIONIST)
        department = sanitize_text(request.data.get('department', 'Operations'))
        password = request.data.get('password', '')

        if role_code == Role.SUPER_ADMIN and not request.user.is_platform_super_admin:
            return Response({'error': 'Only Super Admins can assign Super Admin role.'}, status=status.HTTP_403_FORBIDDEN)

        role = Role.objects.filter(code=role_code).first()
        if not role:
            return Response({'error': 'Invalid role code.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            user = User.objects.filter(email=email).first()
            if not user:
                if not password or len(password) < 12:
                    return Response({'error': 'New employee requires a strong password (12+ chars).'}, status=status.HTTP_400_BAD_REQUEST)
                validate_password(password)
                user = User.objects.create_user(
                    email=email,
                    password=password,
                    full_name=full_name or email.split('@')[0],
                    is_verified=True,
                )
            membership, created = HotelMembership.objects.update_or_create(
                user=user,
                hotel_id=hotel_id,
                defaults={
                    'role': role,
                    'department': department,
                    'assigned_by': request.user,
                    'is_active': True,
                },
            )

        log_audit_event(
            action='EMPLOYEE_ROLE_ASSIGNED',
            category='ROLE',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=membership.hotel,
            resource_type='HotelMembership',
            resource_id=str(membership.id),
            details={'target_email': user.email, 'role': role.code, 'hotel_id': str(hotel_id)},
        )
        return Response(HotelMembershipSerializer(membership).data, status=status.HTTP_201_CREATED)


class HotelMembershipDetailView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'PATCH': 'employee.manage', 'DELETE': 'employee.manage'}

    def delete(self, request, pk):
        membership = HotelMembership.objects.filter(id=pk).first()
        if not membership:
            return Response({'error': 'Membership not found.'}, status=status.HTTP_404_NOT_FOUND)
        if not request.user.is_platform_super_admin and not request.user.has_permission_for_hotel('employee.manage', membership.hotel_id):
            return Response({'error': 'Unauthorized for this hotel.'}, status=status.HTTP_403_FORBIDDEN)
        membership.is_active = False
        membership.save(update_fields=['is_active'])
        log_audit_event(
            action='EMPLOYEE_ACCESS_REVOKED',
            category='ROLE',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=membership.hotel,
            resource_type='HotelMembership',
            resource_id=str(membership.id),
        )
        return Response({'message': 'Employee access revoked.'})


class RoleChangeRequestListCreateView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'employee.view', 'POST': 'role.assign'}

    def get(self, request):
        if request.user.is_platform_super_admin:
            qs = RoleChangeRequest.objects.all()
        else:
            hotel_ids = get_user_hotel_ids(request.user)
            qs = RoleChangeRequest.objects.filter(hotel_id__in=hotel_ids)
        qs = qs.select_related('requester', 'target_user', 'hotel', 'requested_role', 'reviewed_by')
        return Response(RoleChangeRequestSerializer(qs, many=True).data)

    def post(self, request):
        serializer = RoleChangeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        req_obj = serializer.save(requester=request.user)
        log_audit_event(
            action='ROLE_CHANGE_REQUEST_CREATED',
            category='ROLE',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=req_obj.hotel,
            resource_type='RoleChangeRequest',
            resource_id=str(req_obj.id),
        )
        return Response(RoleChangeRequestSerializer(req_obj).data, status=status.HTTP_201_CREATED)


class RoleChangeRequestReviewView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    required_permission = 'role.approve'

    def post(self, request, pk):
        req_obj = RoleChangeRequest.objects.filter(id=pk).select_related('target_user', 'requested_role', 'hotel').first()
        if not req_obj:
            return Response({'error': 'Role change request not found.'}, status=status.HTTP_404_NOT_FOUND)
        self.check_object_permissions(request, req_obj)
        if req_obj.status != 'PENDING':
            return Response({'error': 'This request has already been reviewed.'}, status=status.HTTP_400_BAD_REQUEST)

        # Separation of Duties (SoD): No single user can both request and approve, or approve their own role
        if req_obj.requester_id == request.user.id or req_obj.target_user_id == request.user.id:
            log_audit_event(
                action='SOD_VIOLATION_SELF_APPROVAL_BLOCKED',
                category='SECURITY',
                status='DENIED',
                request=request,
                actor=request.user,
                hotel=req_obj.hotel,
                resource_type='RoleChangeRequest',
                resource_id=str(req_obj.id),
            )
            create_security_alert(
                title='Separation of Duties (SoD) Violation Blocked',
                description=f'User {request.user.email} attempted to approve a role change request they initiated or targeted.',
                severity='HIGH',
                hotel=req_obj.hotel,
                actor_email=request.user.email,
                ip_address=get_client_ip(request),
            )
            return Response(
                {'error': 'Separation of Duties policy: You cannot approve your own role change request.'},
                status=status.HTTP_403_FORBIDDEN,
            )

        decision = request.data.get('decision', '').upper()
        note = sanitize_text(request.data.get('review_note', ''))
        if decision not in ('APPROVED', 'REJECTED'):
            return Response({'error': 'Decision must be APPROVED or REJECTED.'}, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            req_obj.status = decision
            req_obj.reviewed_by = request.user
            req_obj.reviewed_at = timezone.now()
            req_obj.review_note = note
            req_obj.save()

            if decision == 'APPROVED':
                HotelMembership.objects.update_or_create(
                    user=req_obj.target_user,
                    hotel=req_obj.hotel,
                    defaults={
                        'role': req_obj.requested_role,
                        'assigned_by': request.user,
                        'is_active': True,
                    },
                )

        log_audit_event(
            action=f'ROLE_CHANGE_REQUEST_{decision}',
            category='ROLE',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=req_obj.hotel,
            resource_type='RoleChangeRequest',
            resource_id=str(req_obj.id),
        )
        return Response(RoleChangeRequestSerializer(req_obj).data)


class RoleAccessReviewListCreateView(APIView):
    permission_classes = [IsAuthenticated, HasHotelPermission]
    permission_map = {'GET': 'employee.view', 'POST': 'role.approve'}

    def get(self, request):
        if request.user.is_platform_super_admin:
            qs = RoleAccessReview.objects.all()
        else:
            hotel_ids = get_user_hotel_ids(request.user)
            qs = RoleAccessReview.objects.filter(membership__hotel_id__in=hotel_ids)
        return Response(RoleAccessReviewSerializer(qs, many=True).data)

    def post(self, request):
        serializer = RoleAccessReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = serializer.validated_data['membership']
        if not request.user.is_platform_super_admin and not request.user.has_permission_for_hotel('role.approve', membership.hotel_id):
            return Response({'error': 'You cannot review access for this hotel.'}, status=status.HTTP_403_FORBIDDEN)
        review = serializer.save(reviewer=request.user)
        membership.last_reviewed_at = timezone.now()
        if review.decision == 'REVOKED':
            membership.is_active = False
        membership.save(update_fields=['last_reviewed_at', 'is_active'])
        log_audit_event(
            action=f'PERIODIC_ROLE_REVIEW_{review.decision}',
            category='ROLE',
            status='SUCCESS',
            request=request,
            actor=request.user,
            hotel=membership.hotel,
            resource_type='HotelMembership',
            resource_id=str(membership.id),
        )
        return Response(RoleAccessReviewSerializer(review).data, status=status.HTTP_201_CREATED)
