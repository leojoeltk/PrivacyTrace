from dataclasses import dataclass, field
import re
from typing import Any

SENSITIVE_PARAM_NAMES = {
    "email": "email_address",
    "e-mail": "email_address",
    "mail": "email_address",
    "user_email": "email_address",
    "phone": "phone_number",
    "tel": "phone_number",
    "mobile": "phone_number",
    "msisdn": "phone_number",
    "dob": "date_of_birth",
    "birthdate": "date_of_birth",
    "ssn": "national_id",
    "aadhaar": "national_id",
    "passport": "national_id",
    "address": "postal_address",
    "street": "postal_address",
    "fullname": "personal_name",
    "full_name": "personal_name",
    "fname": "personal_name",
    "lname": "personal_name",
}

IDENTIFIER_PARAM_RE = re.compile(
    r"(uid|user[_-]?id|visitor[_-]?id|anon[_-]?id|device[_-]?id|client[_-]?id|ga[_-]?id|fbclid|gclid|distinct[_-]?id)",
    re.IGNORECASE,
)

# Strictly prohibited parameter categories — redacted immediately and never echoed
PROHIBITED_SECRET_RE = re.compile(
    r"(passw(or)?d|pwd|cvv|cvc|card[_-]?num|ccnum|pin|secret|auth|bearer|jwt|oauth|api[_-]?key)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PiiExposureFinding:
    evidence_level: str  # unverified | tracking_detected | potential_pii_transmission | confirmed_pii_transmission | data_storage_confirmed
    confidence_score: float
    categories: list[str] = field(default_factory=list)
    redacted_param_names: list[str] = field(default_factory=list)
    description: str = ""
    visibility_limitation: str = (
        "Chrome MV3 only exposes observable URL metadata and declared indicators; "
        "encrypted HTTPS request bodies and server-side processing cannot be inspected."
    )


def analyze_request_pii_exposure(
    is_third_party: bool,
    is_known_tracker: bool,
    query_param_names: list[str],
    identifier_indicators: list[dict[str, Any]],
) -> PiiExposureFinding:
    """
    Privacy-preserving personal information exposure classifier.
    Never treats a plain third-party request as proof of personal data leakage.
    """
    if not is_third_party:
        return PiiExposureFinding(
            evidence_level="unverified",
            confidence_score=0.20,
            description="First-party request; excluded from third-party personal data exposure claims.",
        )

    categories: set[str] = set()
    redacted_params: list[str] = []

    for raw_name in query_param_names:
        low = raw_name.strip().lower()
        if PROHIBITED_SECRET_RE.search(low):
            redacted_params.append("[REDACTED_SENSITIVE]")
            continue
        if low in SENSITIVE_PARAM_NAMES:
            categories.add(SENSITIVE_PARAM_NAMES[low])
            redacted_params.append(low)
        elif IDENTIFIER_PARAM_RE.search(low):
            categories.add("personal_identifier")
            redacted_params.append(low)

    # 1. Direct observable identifier indicators (already redacted to SHA-256 prefix by extension)
    direct_types = [
        i.get("pattern_type") or i.get("patternType")
        for i in identifier_indicators
        if (i.get("pattern_type") or i.get("patternType")) in ("email_pattern", "phone_pattern")
    ]
    token_types = [
        i.get("pattern_type") or i.get("patternType")
        for i in identifier_indicators
        if (i.get("pattern_type") or i.get("patternType")) in ("uuid_token", "long_hex_token")
    ]

    if direct_types:
        for dt in direct_types:
            categories.add("email_address" if dt == "email_pattern" else "phone_number")
        return PiiExposureFinding(
            evidence_level="confirmed_pii_transmission",
            confidence_score=0.92,
            categories=sorted(categories),
            redacted_param_names=sorted(set(redacted_params))[:20],
            description=(
                "Direct observable personal identifier pattern (email/phone) detected in outbound "
                "third-party URL query metadata. Raw value was redacted/hashed prior to storage."
            ),
        )

    # 2. Potential PII transmission: sensitive param name or persistent-style token/UUID
    if token_types or (categories & {"email_address", "phone_number", "date_of_birth", "national_id", "postal_address", "personal_name"}):
        return PiiExposureFinding(
            evidence_level="potential_pii_transmission",
            confidence_score=0.72 if is_known_tracker else 0.58,
            categories=sorted(categories or {"tracking_token"}),
            redacted_param_names=sorted(set(redacted_params))[:20],
            description=(
                "Sensitive parameter name or persistent-style token observed in third-party request metadata. "
                "Treated as potential exposure because encrypted payloads and server usage are not visible."
            ),
        )

    # 3. Known tracker without observable PII indicator -> tracking_detected only!
    if is_known_tracker:
        return PiiExposureFinding(
            evidence_level="tracking_detected",
            confidence_score=0.88,
            categories=sorted(categories),
            redacted_param_names=sorted(set(redacted_params))[:20],
            description=(
                "Communication with a known tracker domain observed. "
                "No personal identifier was directly observable in URL metadata."
            ),
        )

    # 4. Unknown third-party request -> honestly marked unverified
    return PiiExposureFinding(
        evidence_level="unverified",
        confidence_score=0.25,
        categories=sorted(categories),
        redacted_param_names=sorted(set(redacted_params))[:20],
        description=(
            "Third-party request observed without known tracker match or observable personal identifier. "
            "Insufficient browser evidence to claim tracking or personal data disclosure."
        ),
    )
