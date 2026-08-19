import base64
import logging
from cryptography.fernet import Fernet
from config import settings

logger = logging.getLogger(__name__)

# Ensure the key is exactly 32 url-safe base64-encoded bytes for Fernet
# We derive it if the provided key is not the right format.
def _get_fernet() -> Fernet:
    key_bytes = settings.ENCRYPTION_KEY.encode('utf-8')
    # Pad or truncate to 32 bytes and b64 encode
    if len(key_bytes) < 32:
        key_bytes = key_bytes.ljust(32, b'*')
    else:
        key_bytes = key_bytes[:32]
    fernet_key = base64.urlsafe_b64encode(key_bytes)
    return Fernet(fernet_key)

_fernet = _get_fernet()

def encrypt_api_key(plaintext: str) -> str:
    """Encrypt a plaintext API key for secure database storage."""
    if not plaintext:
        return ""
    try:
        return _fernet.encrypt(plaintext.encode('utf-8')).decode('utf-8')
    except Exception as e:
        logger.error(f"Failed to encrypt API key: {e}")
        return ""

def decrypt_api_key(encrypted: str) -> str:
    """Decrypt a securely stored API key from the database."""
    if not encrypted:
        return ""
    try:
        return _fernet.decrypt(encrypted.encode('utf-8')).decode('utf-8')
    except Exception as e:
        logger.error(f"Failed to decrypt API key: {e}")
        return ""
