import hashlib
import hmac
import json
import pyotp
import re
import time
from datetime import timedelta
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.conf import settings
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.captcha import generate_captcha_challenge
from accounts.models import Role, RoleChangeRequest, User
from accounts.webauthn import b64url_encode
from bookings.models import Reservation
from hotels.models import Hotel, Room
from security.models import AuditLog, BackupRecord, SecurityAlert
from security.services import create_encrypted_backup, verify_audit_chain, verify_backup_restoration


class PlatformSecurityAndFunctionalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')

    def setUp(self):
        cache.clear()
        self.client = APIClient(enforce_csrf_checks=True)
        # Obtain CSRF cookie
        self.client.get('/api/auth/csrf/')
        self.csrf_token = self.client.cookies['csrftoken'].value

    def _post(self, url, data=None):
        return self.client.post(
            url,
            data or {},
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
        )

    def _make_captcha(self):
        nonce = 'testnonce'
        ts = int(time.time())
        code = 'AB34CD'
        sig = hmac.new(
            settings.CAPTCHA_HMAC_SECRET.encode('utf-8'),
            f'{nonce}:{ts}:{code}'.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()
        return f'{nonce}:{ts}:{sig}', code

    def _login(self, email, password):
        captcha_token, captcha_answer = self._make_captcha()
        res = self._post('/api/auth/login/', {
            'email': email,
            'password': password,
            'captcha_token': captcha_token,
            'captcha_answer': captcha_answer,
        })
        if 'csrftoken' in self.client.cookies:
            self.csrf_token = self.client.cookies['csrftoken'].value
        return res

    def test_login_requires_valid_captcha(self):
        res = self._post('/api/auth/login/', {
            'email': 'guest@aureliastay.com',
            'password': 'CustomerGuest!2026#',
            'captcha_token': 'bad',
            'captcha_answer': 'WRONG',
        })
        self.assertEqual(res.status_code, 400)

    def test_argon2id_hashing_and_password_policy(self):
        user = User.objects.get(email='guest@aureliastay.com')
        self.assertTrue(user.password.startswith('argon2$'))

        # Create a signed image CAPTCHA challenge with a known code via hmac
        import hmac, time
        from django.conf import settings
        nonce = 'testnonce'
        ts = int(time.time())
        code = 'AB34CD'
        sig = hmac.new(
            settings.CAPTCHA_HMAC_SECRET.encode('utf-8'),
            f'{nonce}:{ts}:{code}'.encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()
        challenge_token = f'{nonce}:{ts}:{sig}'

        # Also verify generate_captcha_challenge returns a real PNG image data URL
        img_challenge = generate_captcha_challenge()
        self.assertTrue(img_challenge['image_data_url'].startswith('data:image/png;base64,'))

        # Weak password (<12 chars) rejected
        res_weak = self._post('/api/auth/register/', {
            'email': 'newguest@example.com',
            'full_name': 'New Guest',
            'password': 'Short1!',
            'captcha_token': challenge_token,
            'captcha_answer': code,
        })
        self.assertEqual(res_weak.status_code, 400)

        # Strong password accepted, sends 6-digit OTP email
        mail.outbox.clear()
        res_ok = self._post('/api/auth/register/', {
            'email': 'newguest@example.com',
            'full_name': 'New Guest',
            'password': 'VeryStrong!Pass2026',
            'captcha_token': challenge_token,
            'captcha_answer': code,
        })
        self.assertEqual(res_ok.status_code, 201)
        self.assertEqual(len(mail.outbox), 1)
        otp_match = re.search(r'\b(\d{6})\b', mail.outbox[0].body)
        self.assertIsNotNone(otp_match)
        otp = otp_match.group(1)

        res_unverified = self._login('newguest@example.com', 'VeryStrong!Pass2026')
        self.assertEqual(res_unverified.status_code, 403)

        res_verify = self._post('/api/auth/verify-email/', {'email': 'newguest@example.com', 'otp': otp})
        self.assertEqual(res_verify.status_code, 200)

        res_login = self._login('newguest@example.com', 'VeryStrong!Pass2026')
        self.assertEqual(res_login.status_code, 200)
        self.assertIn('access_token', self.client.cookies)
        self.assertTrue(self.client.cookies['access_token']['httponly'])

    def test_webauthn_biometric_passkey_flow(self):
        self._login('guest@aureliastay.com', 'CustomerGuest!2026#')
        reg_opts = self.client.post(
            '/api/auth/biometric/register-options/',
            {},
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(reg_opts.status_code, 200)

        # Generate real ECDSA P-256 passkey keypair
        priv_key = ec.generate_private_key(ec.SECP256R1())
        pub_der = priv_key.public_key().public_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        cred_id = b64url_encode(b'test-passkey-id-01')
        client_data_reg = b64url_encode(json.dumps({
            'type': 'webauthn.create',
            'challenge': reg_opts.data['publicKey']['challenge'],
            'origin': 'http://localhost:5173',
        }).encode('utf-8'))

        reg_verify = self.client.post(
            '/api/auth/biometric/register-verify/',
            {
                'challenge_token': reg_opts.data['challenge_token'],
                'credential_id': cred_id,
                'client_data_json': client_data_reg,
                'public_key': b64url_encode(pub_der),
            },
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(reg_verify.status_code, 200)
        self._post('/api/auth/logout/')

        # Biometric Login
        auth_opts = self.client.post(
            '/api/auth/biometric/login-options/',
            {'email': 'guest@aureliastay.com'},
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(auth_opts.status_code, 200)

        client_data_raw = json.dumps({
            'type': 'webauthn.get',
            'challenge': auth_opts.data['publicKey']['challenge'],
            'origin': 'http://localhost:5173',
        }).encode('utf-8')
        rp_hash = hashlib.sha256(b'localhost').digest()
        auth_data = rp_hash + bytes([0x01]) + b'\x00\x00\x00\x01'
        sig = priv_key.sign(auth_data + hashlib.sha256(client_data_raw).digest(), ec.ECDSA(hashes.SHA256()))

        auth_verify = self.client.post(
            '/api/auth/biometric/login-verify/',
            {
                'email': 'guest@aureliastay.com',
                'challenge_token': auth_opts.data['challenge_token'],
                'credential_id': cred_id,
                'client_data_json': b64url_encode(client_data_raw),
                'authenticator_data': b64url_encode(auth_data),
                'signature': b64url_encode(sig),
            },
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(auth_verify.status_code, 200)
        self.assertIn('access_token', self.client.cookies)

    def test_brute_force_lockout_and_alert(self):
        for _ in range(5):
            res = self._login('guest@aureliastay.com', 'WrongPassword!123')
            self.assertEqual(res.status_code, 401)

        res_locked = self._login('guest@aureliastay.com', 'CustomerGuest!2026#')
        self.assertEqual(res_locked.status_code, 423)
        self.assertTrue(
            SecurityAlert.objects.filter(
                actor_email='guest@aureliastay.com',
                title__icontains='Lockout',
            ).exists()
        )

    def test_csrf_enforced_on_cookie_auth(self):
        res = self._login('guest@aureliastay.com', 'CustomerGuest!2026#')
        self.assertEqual(res.status_code, 200)
        # Missing X-CSRFToken header must be rejected
        res_no_csrf = self.client.post('/api/auth/logout/', {}, format='json')
        self.assertEqual(res_no_csrf.status_code, 403)

    def test_mfa_enrollment_and_login_flow(self):
        self._login('guest@aureliastay.com', 'CustomerGuest!2026#')
        enroll = self._post('/api/auth/mfa/enroll/')
        self.assertEqual(enroll.status_code, 200)
        secret = enroll.data['secret']

        code = pyotp.TOTP(secret).now()
        confirm = self._post('/api/auth/mfa/confirm/', {'code': code})
        self.assertEqual(confirm.status_code, 200)
        self.assertEqual(len(confirm.data['backup_codes']), 8)

        self._post('/api/auth/logout/')

        login_step1 = self._login('guest@aureliastay.com', 'CustomerGuest!2026#')
        self.assertEqual(login_step1.status_code, 200)
        self.assertTrue(login_step1.data['mfa_required'])

        login_step2 = self._post('/api/auth/mfa/verify-login/', {
            'mfa_token': login_step1.data['mfa_token'],
            'code': pyotp.TOTP(secret).now(),
        })
        self.assertEqual(login_step2.status_code, 200)
        self.assertIn('access_token', self.client.cookies)

    def test_multi_hotel_isolation(self):
        # Login as Grand Aurelia Admin
        self._login('admin.aurelia@aureliastay.com', 'HotelAdmin!2026#')
        azure = Hotel.objects.get(slug='azure-cliff-resort-spa')
        azure_room = Room.objects.filter(hotel=azure).first()

        # Attempt cross-hotel room status update -> must be denied (403 or 404)
        res = self.client.patch(
            f'/api/hotels/rooms/{azure_room.id}/',
            {'status': 'MAINTENANCE'},
            format='json',
            HTTP_X_CSRFTOKEN=self.csrf_token,
        )
        self.assertIn(res.status_code, (403, 404))

        # Attempt cross-hotel query param -> must be denied (403)
        res_query = self.client.get(f'/api/bookings/hotel-reservations/?hotel_id={azure.id}')
        self.assertEqual(res_query.status_code, 403)

    def test_separation_of_duties_on_role_change_request(self):
        # Manager requested promotion for Receptionist in seed_data
        req_obj = RoleChangeRequest.objects.filter(status='PENDING').first()
        self.assertIsNotNone(req_obj)

        # Requester (manager) tries to approve their own request -> BLOCKED (403)
        self._login('manager.aurelia@aureliastay.com', 'Manager!2026#')
        res_self = self._post(f'/api/auth/role-requests/{req_obj.id}/review/', {'decision': 'APPROVED'})
        self.assertEqual(res_self.status_code, 403)

        # Hotel Admin (different user) approves -> ALLOWED (200)
        self._login('admin.aurelia@aureliastay.com', 'HotelAdmin!2026#')
        res_admin = self._post(f'/api/auth/role-requests/{req_obj.id}/review/', {'decision': 'APPROVED'})
        self.assertEqual(res_admin.status_code, 200)
        self.assertEqual(res_admin.data['status'], 'APPROVED')

    def test_tamper_evident_audit_chain_and_encrypted_backup(self):
        chain = verify_audit_chain()
        self.assertTrue(chain['valid'])
        self.assertGreater(chain['total_records'], 0)

        log = AuditLog.objects.first()
        with self.assertRaises(PermissionError):
            log.action = 'TAMPERED'
            log.save()
        with self.assertRaises(PermissionError):
            log.delete()

        backup = create_encrypted_backup(notes='Unit test backup')
        self.assertIsInstance(backup, BackupRecord)
        verify_res = verify_backup_restoration(backup)
        self.assertTrue(verify_res['valid'])
        self.assertTrue(verify_res['checksum_verified'])

    def test_customer_booking_and_encrypted_guest_id(self):
        self._login('guest@aureliastay.com', 'CustomerGuest!2026#')
        hotel = Hotel.objects.get(slug='kigali-emerald-boutique')
        rt = hotel.room_types.first()
        check_in = (timezone.now().date() + timedelta(days=10)).isoformat()
        check_out = (timezone.now().date() + timedelta(days=12)).isoformat()

        res = self._post('/api/bookings/reservations/', {
            'hotel': str(hotel.id),
            'room_type': str(rt.id),
            'guest_name': 'Liam Mercer',
            'guest_email': 'guest@aureliastay.com',
            'guest_id_number': 'PASS99887766',
            'check_in_date': check_in,
            'check_out_date': check_out,
            'num_guests': 2,
            'payment_method': 'CARD',
            'card_last4': '4242',
        })
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data['guest_id_masked'], '********7766')
        self.assertEqual(float(res.data['total_price']), float(rt.base_price) * 2)
        db_res = Reservation.objects.get(id=res.data['id'])
        self.assertEqual(db_res.guest_id_number_encrypted, 'PASS99887766')
