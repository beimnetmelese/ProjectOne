"""
Real WebAuthn / FIDO2 Passkey & Biometric Authentication helper using `cryptography`.
Supports ES256 (ECDSA P-256 + SHA-256) registration and assertion verification.
"""
import base64
import hashlib
import json
import secrets
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.core import signing


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def b64url_decode(val: str) -> bytes:
    padding = '=' * ((4 - len(val) % 4) % 4)
    return base64.urlsafe_b64decode(val + padding)


def get_rp_id(request) -> str:
    origin = request.META.get('HTTP_ORIGIN', '')
    if origin:
        parsed = urlparse(origin)
        if parsed.hostname:
            return parsed.hostname
    host = request.get_host().split(':')[0]
    return host or 'localhost'


def generate_registration_options(user, request) -> dict:
    challenge_bytes = secrets.token_bytes(32)
    challenge_b64 = b64url_encode(challenge_bytes)
    rp_id = get_rp_id(request)
    challenge_token = signing.dumps(
        {'challenge': challenge_b64, 'user_id': str(user.id), 'rp_id': rp_id},
        salt='webauthn-reg',
    )
    return {
        'challenge_token': challenge_token,
        'publicKey': {
            'challenge': challenge_b64,
            'rp': {'name': 'AureliaStay', 'id': rp_id},
            'user': {
                'id': b64url_encode(str(user.id).encode('utf-8')),
                'name': user.email,
                'displayName': user.full_name,
            },
            'pubKeyCredParams': [{'type': 'public-key', 'alg': -7}],  # ES256
            'timeout': 60000,
            'attestation': 'none',
            'authenticatorSelection': {
                'residentKey': 'preferred',
                'userVerification': 'preferred',
            },
        },
    }


def verify_registration_response(
    *,
    user,
    challenge_token: str,
    credential_id: str,
    client_data_b64: str,
    public_key_spki_b64: str,
    request,
) -> tuple[bool, str]:
    try:
        signed_data = signing.loads(challenge_token, salt='webauthn-reg', max_age=300)
    except Exception:
        return False, 'WebAuthn registration challenge expired.'

    if signed_data.get('user_id') != str(user.id):
        return False, 'Challenge user mismatch.'

    try:
        client_data = json.loads(b64url_decode(client_data_b64).decode('utf-8'))
    except Exception:
        return False, 'Invalid clientDataJSON.'

    if client_data.get('type') != 'webauthn.create':
        return False, 'Invalid WebAuthn ceremony type.'
    if client_data.get('challenge') != signed_data.get('challenge'):
        return False, 'Challenge mismatch.'

    origin = request.META.get('HTTP_ORIGIN', '')
    if origin and client_data.get('origin') != origin:
        return False, 'Origin mismatch.'

    if not credential_id or not public_key_spki_b64:
        return False, 'Missing credential ID or public key.'

    try:
        pub_bytes = b64url_decode(public_key_spki_b64)
        pub_key = serialization.load_der_public_key(pub_bytes)
        if not isinstance(pub_key, ec.EllipticCurvePublicKey):
            return False, 'Unsupported key algorithm; ES256 (P-256) required.'
    except Exception:
        return False, 'Invalid public key encoding.'

    return True, ''


def generate_authentication_options(user, request) -> dict:
    challenge_bytes = secrets.token_bytes(32)
    challenge_b64 = b64url_encode(challenge_bytes)
    rp_id = get_rp_id(request)
    challenge_token = signing.dumps(
        {'challenge': challenge_b64, 'user_id': str(user.id), 'rp_id': rp_id},
        salt='webauthn-auth',
    )
    return {
        'challenge_token': challenge_token,
        'publicKey': {
            'challenge': challenge_b64,
            'rpId': rp_id,
            'timeout': 60000,
            'userVerification': 'preferred',
            'allowCredentials': [
                {'type': 'public-key', 'id': user.biometric_credential_id}
            ],
        },
    }


def verify_authentication_response(
    *,
    user,
    challenge_token: str,
    credential_id: str,
    client_data_b64: str,
    authenticator_data_b64: str,
    signature_b64: str,
    request,
) -> tuple[bool, str]:
    try:
        signed_data = signing.loads(challenge_token, salt='webauthn-auth', max_age=300)
    except Exception:
        return False, 'Biometric challenge expired.'

    if signed_data.get('user_id') != str(user.id):
        return False, 'Challenge user mismatch.'
    if credential_id != user.biometric_credential_id:
        return False, 'Credential ID does not match enrolled passkey.'

    try:
        client_data_raw = b64url_decode(client_data_b64)
        client_data = json.loads(client_data_raw.decode('utf-8'))
        auth_data = b64url_decode(authenticator_data_b64)
        signature = b64url_decode(signature_b64)
    except Exception:
        return False, 'Malformed WebAuthn assertion payload.'

    if client_data.get('type') != 'webauthn.get':
        return False, 'Invalid WebAuthn assertion type.'
    if client_data.get('challenge') != signed_data.get('challenge'):
        return False, 'Challenge mismatch.'

    origin = request.META.get('HTTP_ORIGIN', '')
    if origin and client_data.get('origin') != origin:
        return False, 'Origin mismatch.'

    # Verify RP ID hash (first 32 bytes of authenticatorData) and User Present flag (bit 0 of byte 32)
    if len(auth_data) < 37:
        return False, 'Invalid authenticatorData length.'
    expected_rp_hash = hashlib.sha256(signed_data['rp_id'].encode('utf-8')).digest()
    if auth_data[:32] != expected_rp_hash:
        return False, 'RP ID hash mismatch.'
    if (auth_data[32] & 0x01) == 0:
        return False, 'User presence flag not set.'

    # Verify ES256 signature over (authenticatorData || sha256(clientDataJSON))
    try:
        pub_key = serialization.load_der_public_key(b64url_decode(user.biometric_public_key))
        signed_payload = auth_data + hashlib.sha256(client_data_raw).digest()
        pub_key.verify(signature, signed_payload, ec.ECDSA(hashes.SHA256()))
    except Exception:
        return False, 'Biometric signature verification failed.'

    return True, ''
