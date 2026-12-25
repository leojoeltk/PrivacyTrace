from dataclasses import dataclass, field
from typing import Iterable

from app.models.telemetry import CookieMetadata


@dataclass(frozen=True)
class CookieFinding:
    domain: str
    key_name: str
    storage_type: str
    is_third_party: bool
    risk_signals: list[str]
    severity: str  # informational | low | medium
    note: str


@dataclass(frozen=True)
class CookieIntelligenceReport:
    total_records: int
    third_party_count: int
    persistent_count: int
    long_lived_count: int  # > 180 days
    missing_secure_count: int
    missing_httponly_count: int
    samesite_none_count: int
    redacted_names_count: int
    findings: list[CookieFinding] = field(default_factory=list)
    disclaimer: str = (
        "Cookie attributes alone do not prove malicious tracking; e.g., non-HttpOnly cookies "
        "may legitimately support UI preferences or CSRF tokens. Raw cookie values are never stored."
    )


def analyze_cookies_metadata(
    records: Iterable[CookieMetadata],
    domain_names: dict[str, str] | None = None,
) -> CookieIntelligenceReport:
    rows = list(records)
    findings: list[CookieFinding] = []

    tp_count = 0
    persistent_count = 0
    long_lived = 0
    missing_secure = 0
    missing_httponly = 0
    samesite_none = 0
    redacted_count = 0

    for rec in rows:
        signals: list[str] = []
        if rec.was_name_redacted:
            redacted_count += 1
        if rec.is_third_party:
            tp_count += 1
            signals.append("third_party_scope")
        if not rec.is_session:
            persistent_count += 1
        if rec.lifetime_days is not None and rec.lifetime_days > 180:
            long_lived += 1
            signals.append(f"long_persistence_{int(rec.lifetime_days)}d")
        if rec.storage_type == "cookie":
            if rec.is_secure is False:
                missing_secure += 1
                signals.append("missing_secure_flag")
            if rec.is_http_only is False:
                missing_httponly += 1
                signals.append("missing_httponly_flag")
            if rec.same_site == "no_restriction":
                samesite_none += 1
                signals.append("samesite_none_cross_site")

        if not signals:
            continue

        # Nuanced severity: avoid screaming "high risk" for one missing attribute alone
        if rec.is_third_party and rec.same_site == "no_restriction" and (rec.lifetime_days or 0) > 30:
            severity = "medium"
            note = "Cross-site persistent third-party cookie configuration warrants review."
        elif rec.was_name_redacted and rec.is_secure is False:
            severity = "medium"
            note = "Sensitive-named cookie lacks Secure flag; may be exposed over unencrypted HTTP."
        elif len(signals) >= 2:
            severity = "low"
            note = "Multiple hygiene attributes observed; verify purpose against site functionality."
        else:
            severity = "informational"
            note = "Single configuration observation; not necessarily malicious."

        resolved_domain = (
            domain_names.get(str(rec.domain_id), str(rec.domain_id))
            if domain_names
            else str(rec.domain_id)
        )
        findings.append(
            CookieFinding(
                domain=resolved_domain,
                key_name=rec.key_name,
                storage_type=rec.storage_type,
                is_third_party=rec.is_third_party,
                risk_signals=signals,
                severity=severity,
                note=note,
            )
        )

    return CookieIntelligenceReport(
        total_records=len(rows),
        third_party_count=tp_count,
        persistent_count=persistent_count,
        long_lived_count=long_lived,
        missing_secure_count=missing_secure,
        missing_httponly_count=missing_httponly,
        samesite_none_count=samesite_none,
        redacted_names_count=redacted_count,
        findings=findings[:100],
    )
