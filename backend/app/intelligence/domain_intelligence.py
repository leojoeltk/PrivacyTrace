from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.repositories.domain_repo import DomainRepository
from app.utils.domain_utils import (
    extract_etld_plus_one,
    is_third_party_domain,
    normalize_hostname,
)

# Common infrastructure / font / CDN services — avoids falsely flagging benign 3P domains as trackers
KNOWN_INFRASTRUCTURE_ORGS: dict[str, tuple[str, str]] = {
    "cloudflare.com": ("cdn_infrastructure", "Cloudflare"),
    "cdnjs.cloudflare.com": ("cdn_infrastructure", "Cloudflare"),
    "jsdelivr.net": ("cdn_infrastructure", "jsDelivr"),
    "unpkg.com": ("cdn_infrastructure", "UNPKG"),
    "fastly.net": ("cdn_infrastructure", "Fastly"),
    "akamaihd.net": ("cdn_infrastructure", "Akamai"),
    "cloudfront.net": ("cdn_infrastructure", "Amazon CloudFront"),
    "fonts.googleapis.com": ("fonts_utility", "Google Fonts"),
    "fonts.gstatic.com": ("fonts_utility", "Google Fonts"),
    "use.typekit.net": ("fonts_utility", "Adobe Fonts"),
    "recaptcha.net": ("security_utility", "Google reCAPTCHA"),
    "hcaptcha.com": ("security_utility", "hCaptcha"),
}


@dataclass(frozen=True)
class DomainProfile:
    domain_name: str
    parent_domain: str
    organization: str | None
    category: str
    is_third_party: bool | None
    is_known_tracker: bool
    tracker_name: str | None
    tracker_severity: int | None
    intelligence_source: str
    detection_confidence: float
    explanation: str


def analyze_domain(
    db: Session,
    target_hostname: str,
    first_party_hostname: str | None = None,
) -> DomainProfile:
    fqdn = normalize_hostname(target_hostname)
    parent = extract_etld_plus_one(fqdn)
    is_tp = (
        is_third_party_domain(first_party_hostname, fqdn)
        if first_party_hostname
        else None
    )

    repo = DomainRepository(db)
    tracker = repo.match_tracker(fqdn)

    if tracker:
        return DomainProfile(
            domain_name=fqdn,
            parent_domain=parent,
            organization=tracker.owner_company or tracker.tracker_name,
            category=tracker.tracker_category,
            is_third_party=is_tp,
            is_known_tracker=True,
            tracker_name=tracker.tracker_name,
            tracker_severity=tracker.severity_weight,
            intelligence_source=f"{tracker.source_list} (v{tracker.list_version})",
            detection_confidence=0.95 if fqdn == parent else 0.90,
            explanation=(
                f"Matched known {tracker.tracker_category} service '{tracker.tracker_name}' "
                f"in intelligence source '{tracker.source_list}'."
            ),
        )

    # Check known benign CDN / font / utility infrastructure
    for infra_host, (infra_cat, infra_org) in KNOWN_INFRASTRUCTURE_ORGS.items():
        if fqdn == infra_host or fqdn.endswith(f".{infra_host}"):
            return DomainProfile(
                domain_name=fqdn,
                parent_domain=parent,
                organization=infra_org,
                category=infra_cat,
                is_third_party=is_tp,
                is_known_tracker=False,
                tracker_name=None,
                tracker_severity=None,
                intelligence_source="privacytrace_infrastructure_catalog",
                detection_confidence=0.80,
                explanation=(
                    f"Recognized as infrastructure/utility service ({infra_org}); "
                    "not classified as a tracker solely due to third-party status."
                ),
            )

    return DomainProfile(
        domain_name=fqdn,
        parent_domain=parent,
        organization=None,
        category="unknown",
        is_third_party=is_tp,
        is_known_tracker=False,
        tracker_name=None,
        tracker_severity=None,
        intelligence_source="none",
        detection_confidence=0.30,
        explanation=(
            "Domain not listed in active tracker intelligence datasets. "
            "Third-party communication alone does not indicate tracking or personal data sharing."
        ),
    )
