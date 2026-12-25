"""
Secure file/image upload validation: allow-listed extensions, size limit,
Pillow image verification, and randomized UUID filename generation.
"""
import os
import uuid
from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def validate_uploaded_image(uploaded_file):
    if not uploaded_file:
        return
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError('Unsupported image format. Allowed formats: JPG, JPEG, PNG, WEBP.')

    if uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
        raise ValidationError('Image file size must not exceed 5 MB.')

    # Verify actual image binary content using Pillow
    try:
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        img.verify()
        uploaded_file.seek(0)
    except Exception:
        raise ValidationError('Uploaded file is not a valid image.')

    # Rename file to a safe randomized UUID to prevent path traversal or filename collisions
    uploaded_file.name = f'{uuid.uuid4().hex}{ext}'
