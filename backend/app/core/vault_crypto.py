"""Authenticated encryption at rest (AES-256-GCM), upload validation, and sensitive data redaction.

Used by the Phase 7 Evidence Vault and encrypted privacy-request contact fields.
Never logs plaintext secrets or falls back to unencrypted storage.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from pathlib import PurePath

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

_VERSION_PREFIX = b"PTV1"
_NONCE_LEN = 12

ALLOWED_EVIDENCE_EXTENSIONS: frozenset[str] = frozenset(
    {".pdf", ".txt", ".json", ".eml", ".png", ".jpg", ".jpeg", ".webp", ".csv", ".html"}
)
ALLOWED_EVIDENCE_MIME_TYPES: frozenset[str] = frozenset(
    {
        "application/pdf",
        "text/plain",
        "application/json",
        "message/rfc822",
        "image/png",
        "image/jpeg",
        "image/webp",
        "text/csv",
        "text/html",
        "application/octet-stream",
    }
)

_SENSITIVE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(password|passwd|pwd)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)(bearer|token|api[_-]?key|secret|session[_-]?id|auth)\s*[:=]\s*\S+"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)set-cookie:\s*[^\r\n]+"), "set-cookie: [REDACTED]"),
    (re.compile(r"(?i)cookie:\s*[^\r\n]+"), "cookie: [REDACTED]"),
    (re.compile(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}\b"), "[REDACTED_CARD]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"), "[REDACTED_JWT]"),
    (re.compile(r"\bptd_[A-Za-z0-9_-]{16,}\b"), "[REDACTED_DEVICE_TOKEN]"),
]


def _derive_vault_key() -> bytes:
    """Derive a 256-bit key for AES-256-GCM.

    Prefers explicit VAULT_ENCRYPTION_KEY; otherwise domain-separates from SECRET_KEY
    via HMAC-SHA256 so vault ciphertext cannot be swapped with JWT or device token material.
    """
    settings = get_settings()
    explicit = (settings.vault_encryption_key or "").strip()
    if explicit:
        return hashlib.sha256(explicit.encode("utf-8")).digest()
    return hmac.new(
        settings.secret_key.encode("utf-8"),
        b"privacytrace:evidence-vault:aes256gcm:v1",
        hashlib.sha256,
    ).digest()


def encrypt_bytes(plaintext: bytes, aad: bytes = b"") -> bytes:
    """Encrypt raw bytes using AES-256-GCM with a random 96-bit nonce."""
    key = _derive_vault_key()
    nonce = os.urandom(_NONCE_LEN)
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, aad or None)
    return _VERSION_PREFIX + nonce + ciphertext


def decrypt_bytes(blob: bytes, aad: bytes = b"") -> bytes:
    """Decrypt bytes previously encrypted by encrypt_bytes."""
    if not blob or len(blob) < len(_VERSION_PREFIX) + _NONCE_LEN + 16:
        raise ValueError("Encrypted blob is empty or truncated.")
    if not blob.startswith(_VERSION_PREFIX):
        raise ValueError("Unsupported encrypted blob version.")
    nonce = blob[len(_VERSION_PREFIX) : len(_VERSION_PREFIX) + _NONCE_LEN]
    ciphertext = blob[len(_VERSION_PREFIX) + _NONCE_LEN :]
    aesgcm = AESGCM(_derive_vault_key())
    try:
        return aesgcm.decrypt(nonce, ciphertext, aad or None)
    except InvalidTag as exc:
        raise ValueError("Evidence integrity verification failed.") from exc


def encrypt_text(value: str | None, aad: str = "") -> str | None:
    """Encrypt an optional UTF-8 string and return a versioned base64 string."""
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return None
    raw = encrypt_bytes(stripped.encode("utf-8"), aad.encode("utf-8") if aad else b"")
    return base64.b64encode(raw).decode("ascii")


def decrypt_text(encoded: str | None, aad: str = "") -> str | None:
    """Decrypt an optional string previously encrypted with encrypt_text."""
    if not encoded:
        return None
    raw = base64.b64decode(encoded.encode("ascii"))
    return decrypt_bytes(raw, aad.encode("utf-8") if aad else b"").decode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def redact_sensitive_text(text: str | None) -> tuple[str, int]:
    """Redact credentials, tokens, cookies, JWTs, and card-like patterns from free text.

    Returns (redacted_text, replacement_count).
    """
    if not text:
        return "", 0
    total = 0
    result = text
    for pattern, repl in _SENSITIVE_PATTERNS:
        result, count = pattern.subn(repl, result)
        total += count
    return result, total


def sanitize_filename(filename: str | None) -> str:
    """Strip directory traversal characters and constrain length."""
    if not filename:
        return "evidence.txt"
    base = PurePath(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    if not cleaned:
        return "evidence.txt"
    return cleaned[:120]


def validate_evidence_upload(filename: str, content_type: str | None, size_bytes: int) -> tuple[str, str]:
    """Validate uploaded evidence filename, MIME type, and size limit.

    Raises ValueError with a safe, user-facing explanation on rejection.
    """
    settings = get_settings()
    safe_name = sanitize_filename(filename)
    ext = PurePath(safe_name).suffix.lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise ValueError(
            f"Unsupported file extension '{ext or 'none'}'. Allowed: {', '.join(sorted(ALLOWED_EVIDENCE_EXTENSIONS))}."
        )
    normalized_mime = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if normalized_mime not in ALLOWED_EVIDENCE_MIME_TYPES:
        raise ValueError(f"Unsupported content type '{normalized_mime}'.")
    if size_bytes <= 0:
        raise ValueError("Uploaded evidence file is empty.")
    if size_bytes > settings.max_evidence_file_bytes:
        max_mb = settings.max_evidence_file_bytes / (1024 * 1024)
        raise ValueError(f"Evidence file exceeds maximum allowed size ({max_mb:.1f} MB).")
    return safe_name, normalized_mime


def validate_safe_url(url: str | None) -> str | None:
    """Accept only http:// or https:// URLs; reject javascript:, data:, etc."""
    if not url:
        return None
    trimmed = url.strip()
    if not trimmed:
        return None
    if not (trimmed.startswith("https://") or trimmed.startswith("http://")):
        raise ValueError("URL must begin with https:// or http://.")
    if len(trimmed) > 2048:
        raise ValueError("URL exceeds maximum allowed length.")
    return trimmed
