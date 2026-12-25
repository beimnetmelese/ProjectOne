"""
Production-ready CAPTCHA service:
- Supports Google reCAPTCHA v2/v3 via RECAPTCHA_SECRET_KEY when configured.
- Uses an HMAC-signed distorted alphanumeric PNG image CAPTCHA (Pillow) as a
  zero-dependency local/offline anti-bot challenge.
"""
import base64
import hashlib
import hmac
import io
import json
import secrets
import time
import urllib.parse
import urllib.request
from django.conf import settings
from PIL import Image, ImageDraw, ImageFilter, ImageFont

CAPTCHA_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'


def _render_captcha_image(code: str) -> str:
    width, height = 220, 72
    img = Image.new('RGB', (width, height), (248, 250, 252))
    draw = ImageDraw.Draw(img)

    # Background interference lines
    for _ in range(7):
        x1, y1 = secrets.randbelow(width), secrets.randbelow(height)
        x2, y2 = secrets.randbelow(width), secrets.randbelow(height)
        color = (148 + secrets.randbelow(60), 163 + secrets.randbelow(50), 184 + secrets.randbelow(50))
        draw.line([(x1, y1), (x2, y2)], fill=color, width=2)

    # Background noise dots
    for _ in range(180):
        x, y = secrets.randbelow(width), secrets.randbelow(height)
        dot_color = (100 + secrets.randbelow(100), 116 + secrets.randbelow(100), 139 + secrets.randbelow(100))
        draw.point((x, y), fill=dot_color)

    try:
        font = ImageFont.truetype('arial.ttf', 34)
    except Exception:
        font = ImageFont.load_default(size=30)

    x_cursor = 18
    for ch in code:
        y_offset = 12 + secrets.randbelow(14)
        char_color = (15 + secrets.randbelow(45), 23 + secrets.randbelow(60), 42 + secrets.randbelow(80))
        draw.text((x_cursor, y_offset), ch, font=font, fill=char_color)
        x_cursor += 32

    img = img.filter(ImageFilter.SMOOTH)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    return f'data:image/png;base64,{b64}'


def generate_captcha_challenge() -> dict:
    code = ''.join(secrets.choice(CAPTCHA_ALPHABET) for _ in range(6))
    nonce = secrets.token_hex(8)
    ts = int(time.time())
    payload = f'{nonce}:{ts}:{code}'
    sig = hmac.new(
        settings.CAPTCHA_HMAC_SECRET.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()
    token = f'{nonce}:{ts}:{sig}'
    return {
        'mode': 'image',
        'challenge_token': token,
        'image_data_url': _render_captcha_image(code),
        'expires_in_seconds': 300,
    }


def _verify_google_recaptcha(recaptcha_token: str) -> bool:
    secret = getattr(settings, 'RECAPTCHA_SECRET_KEY', '')
    if not secret or not recaptcha_token:
        return False
    data = urllib.parse.urlencode({'secret': secret, 'response': recaptcha_token}).encode('utf-8')
    req = urllib.request.Request('https://www.google.com/recaptcha/api/siteverify', data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            result = json.loads(resp.read().decode('utf-8'))
        if not result.get('success'):
            return False
        score = result.get('score')
        if score is not None and float(score) < getattr(settings, 'RECAPTCHA_MIN_SCORE', 0.5):
            return False
        return True
    except Exception:
        return False


def verify_captcha_challenge(challenge_token: str, user_answer: str) -> bool:
    # If Google reCAPTCHA is configured and client sent a recaptcha response token
    if getattr(settings, 'RECAPTCHA_SECRET_KEY', '') and user_answer == '__RECAPTCHA__':
        return _verify_google_recaptcha(challenge_token)

    if not challenge_token or not user_answer:
        return False
    parts = challenge_token.split(':')
    if len(parts) != 3:
        return False
    nonce, ts_str, sig = parts
    try:
        ts = int(ts_str)
    except ValueError:
        return False

    if int(time.time()) - ts > 300:
        return False

    normalized = str(user_answer).strip().upper()
    payload = f'{nonce}:{ts}:{normalized}'
    expected_sig = hmac.new(
        settings.CAPTCHA_HMAC_SECRET.encode('utf-8'),
        payload.encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(sig, expected_sig)
