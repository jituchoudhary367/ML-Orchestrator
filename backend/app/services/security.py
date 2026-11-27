import base64
import hashlib
import logging
from cryptography.fernet import Fernet, InvalidToken
from config import settings

logger = logging.getLogger(__name__)


def _get_fernet() -> Fernet:
    """Derive a deterministic 32-byte key via SHA-256 (avoids weak '*' padding)."""
    digest = hashlib.sha256(settings.ENCRYPTION_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def _get_legacy_fernet() -> Fernet:
    """Legacy '*' padded key derivation kept solely for decrypting pre-Phase-5 ciphertexts."""
    key_bytes = settings.ENCRYPTION_KEY.encode("utf-8")
    if len(key_bytes) < 32:
        key_bytes = key_bytes.ljust(32, b"*")
    else:
        key_bytes = key_bytes[:32]
    return Fernet(base64.urlsafe_b64encode(key_bytes))


_fernet = _get_fernet()
_legacy_fernet = _get_legacy_fernet()


def encrypt_api_key(plaintext: str) -> str:
    """Encrypt a plaintext API key for secure database storage."""
    if not plaintext:
        return ""
    try:
        return _fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")
    except Exception as e:
        logger.error(f"Failed to encrypt API key: {e}")
        return ""


def decrypt_api_key(encrypted: str) -> str:
    """Decrypt a securely stored API key from the database (with legacy migration fallback)."""
    if not encrypted:
        return ""
    token_bytes = encrypted.encode("utf-8")
    try:
        return _fernet.decrypt(token_bytes).decode("utf-8")
    except InvalidToken:
        try:
            return _legacy_fernet.decrypt(token_bytes).decode("utf-8")
        except Exception as e:
            logger.error(f"Failed to decrypt API key: {e}")
            return ""
    except Exception as e:
        logger.error(f"Failed to decrypt API key: {e}")
        return ""
