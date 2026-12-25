from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.data_flow_analyzer import EVIDENCE_RANK
from app.intelligence.domain_intelligence import KNOWN_INFRASTRUCTURE_ORGS
from app.models.domain import Domain, TrackerIntelligence
from app.models.recipients import RecipientOrganisation, WebsiteRecipientRelationship
from app.utils.domain_utils import extract_etld_plus_one, normalize_hostname

# Authoritative corporate parent metadata for entities present in our curated intelligence datasets.
# Never invent ownership for unknown domains.
VERIFIED_ORG_CATALOG: dict[str, dict[str, str | None]] = {
    "Google LLC": {
        "parent": "Alphabet Inc.",
        "category": "advertising_analytics",
        "description": "Digital advertising, web analytics, tag management, and font/security infrastructure services.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Google/Alphabet domain ownership.",
        "policy": "https://policies.google.com/privacy",
    },
    "Meta Platforms": {
        "parent": "Meta Platforms, Inc.",
        "category": "social_advertising",
        "description": "Social widgets, conversion tracking pixels (Meta Pixel), and audience measurement SDKs.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Meta Platforms ownership.",
        "policy": "https://www.facebook.com/privacy/policy/",
    },
    "Microsoft": {
        "parent": "Microsoft Corporation",
        "category": "advertising_analytics",
        "description": "Advertising conversion tags (Bing UET) and session-replay analytics (Microsoft Clarity).",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Microsoft Corporation ownership.",
        "policy": "https://privacy.microsoft.com/privacystatement",
    },
    "Microsoft / LinkedIn": {
        "parent": "Microsoft Corporation",
        "category": "advertising",
        "description": "LinkedIn Insight Tag for B2B conversion tracking and retargeting.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & LinkedIn subsidiary ownership.",
        "policy": "https://www.linkedin.com/legal/privacy-policy",
    },
    "Microsoft / Xandr": {
        "parent": "Microsoft Corporation",
        "category": "advertising",
        "description": "Programmatic real-time bidding and ad exchange infrastructure (formerly AppNexus).",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & Xandr/Microsoft ownership.",
        "policy": "https://about.ads.microsoft.com/en-us/solutions/ad-privacy",
    },
    "ByteDance": {
        "parent": "ByteDance Ltd.",
        "category": "advertising",
        "description": "TikTok advertising pixel and conversion attribution analytics.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented ByteDance ownership.",
        "policy": "https://www.tiktok.com/legal/privacy-policy",
    },
    "X Corp.": {
        "parent": "X Holdings Corp.",
        "category": "social_advertising",
        "description": "Advertising conversion pixels, link shortening telemetry, and social analytics.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented X Corp. ownership.",
        "policy": "https://x.com/privacy",
    },
    "Amazon": {
        "parent": "Amazon.com, Inc.",
        "category": "advertising",
        "description": "Amazon Advertising programmatic scripts and CloudFront CDN delivery.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Amazon ownership.",
        "policy": "https://www.amazon.com/gp/help/customer/display.html?nodeId=468496",
    },
    "Adobe": {
        "parent": "Adobe Inc.",
        "category": "analytics_marketing",
        "description": "Enterprise analytics, Audience Manager DMP, Marketo automation, and Adobe Fonts.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Adobe Inc. ownership.",
        "policy": "https://www.adobe.com/privacy/policy.html",
    },
    "Criteo SA": {
        "parent": "Criteo S.A.",
        "category": "advertising",
        "description": "Cross-site retargeting and commerce media advertising network.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Criteo ownership.",
        "policy": "https://www.criteo.com/privacy/",
    },
    "Taboola": {
        "parent": "Taboola.com Ltd.",
        "category": "advertising",
        "description": "Content recommendation widgets and native advertising tracking.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Taboola ownership.",
        "policy": "https://www.taboola.com/policies/privacy-policy",
    },
    "Outbrain": {
        "parent": "Outbrain Inc.",
        "category": "advertising",
        "description": "Native content discovery and advertising attribution network.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Outbrain ownership.",
        "policy": "https://www.outbrain.com/privacy/",
    },
    "Contentsquare / Hotjar": {
        "parent": "Contentsquare SAS",
        "category": "session_replay",
        "description": "Heatmaps, behavioral analytics, and session-replay monitoring.",
        "evidence": "Matched in PRIVACYTRACE curated tracker list & documented Hotjar/Contentsquare ownership.",
        "policy": "https://www.hotjar.com/legal/policies/privacy/",
    },
    "Cloudflare": {
        "parent": "Cloudflare, Inc.",
        "category": "cdn_infrastructure",
        "description": "Content delivery network (CDN), DNS, and security protection infrastructure.",
        "evidence": "Verified infrastructure catalog entry for Cloudflare CDN domains.",
        "policy": "https://www.cloudflare.com/privacypolicy/",
    },
    "Fastly": {
        "parent": "Fastly, Inc.",
        "category": "cdn_infrastructure",
        "description": "Edge cloud CDN and static asset delivery network.",
        "evidence": "Verified infrastructure catalog entry for Fastly CDN domains.",
        "policy": "https://www.fastly.com/privacy/",
    },
    "Akamai": {
        "parent": "Akamai Technologies, Inc.",
        "category": "cdn_infrastructure",
        "description": "Global content delivery and security infrastructure.",
        "evidence": "Verified infrastructure catalog entry for Akamai CDN domains.",
        "policy": "https://www.akamai.com/legal/privacy-statement",
    },
    "Google Fonts": {
        "parent": "Alphabet Inc.",
        "category": "fonts_utility",
        "description": "Hosted web font stylesheet and font-file delivery utility.",
        "evidence": "Verified infrastructure catalog entry for Google Fonts domains.",
        "policy": "https://developers.google.com/fonts/faq/privacy",
    },
    "Google reCAPTCHA": {
        "parent": "Alphabet Inc.",
        "category": "security_utility",
        "description": "Bot-mitigation and abuse-prevention verification widget.",
        "evidence": "Verified infrastructure catalog entry for Google reCAPTCHA.",
        "policy": "https://policies.google.com/privacy",
    },
    "hCaptcha": {
        "parent": "Intuition Machines, Inc.",
        "category": "security_utility",
        "description": "Privacy-focused bot-mitigation challenge service.",
        "evidence": "Verified infrastructure catalog entry for hCaptcha.",
        "policy": "https://www.hcaptcha.com/privacy",
    },
}


def seed_and_link_recipient_organisations(db: Session) -> int:
    """
    Idempotently seeds verified RecipientOrganisation records from existing
    tracker_intelligence entries and verified infrastructure catalog, then links
    domains -> recipient_organisations without inventing ownership for unknown domains.
    """
    now = datetime.now(timezone.utc)
    created = 0

    def _get_or_create_org(
        name: str,
        category: str,
        source: str,
        ownership_status: str = "verified",
        policy_url: str | None = None,
    ) -> RecipientOrganisation:
        nonlocal created
        org = db.execute(
            select(RecipientOrganisation).where(RecipientOrganisation.name == name)
        ).scalar_one_or_none()
        meta = VERIFIED_ORG_CATALOG.get(name, {})
        if org:
            return org
        org = RecipientOrganisation(
            name=name[:150],
            parent_organisation=meta.get("parent"),
            category=(meta.get("category") or category)[:60],
            service_description=meta.get("description")
            or f"Observed third-party {category.replace('_', ' ')} service attributed to {name}.",
            ownership_status=ownership_status,
            ownership_evidence=meta.get("evidence")
            or f"Attributed via intelligence source '{source}'.",
            intelligence_source=source[:100],
            privacy_policy_url=policy_url or meta.get("policy"),
            confidence_score=0.92 if ownership_status == "verified" else 0.65,
            last_verified_at=now,
        )
        db.add(org)
        db.flush()
        created += 1
        return org

    # Link all active tracker_intelligence domains
    trackers = db.execute(
        select(TrackerIntelligence, Domain)
        .join(Domain, TrackerIntelligence.domain_id == Domain.id)
        .where(TrackerIntelligence.is_active.is_(True))
    ).all()

    for ti, dom in trackers:
        owner = (ti.owner_company or ti.tracker_name or "").strip()
        if not owner:
            continue
        org = _get_or_create_org(
            name=owner,
            category=ti.tracker_category,
            source=f"{ti.source_list} (v{ti.list_version})",
            ownership_status="verified",
            policy_url=ti.privacy_policy_url,
        )
        dom.organisation_id = org.id
        dom.organization = org.name
        dom.ownership_status = "verified"
        dom.service_description = org.service_description
        dom.intelligence_source = f"{ti.source_list} (v{ti.list_version})"
        dom.verified_at = now

    # Link existing domains matching verified infrastructure catalog
    all_domains = db.execute(select(Domain).where(Domain.organisation_id.is_(None))).scalars().all()
    for dom in all_domains:
        fqdn = normalize_hostname(str(dom.fqdn))
        for infra_host, (infra_cat, infra_org) in KNOWN_INFRASTRUCTURE_ORGS.items():
            if fqdn == infra_host or fqdn.endswith(f".{infra_host}"):
                org = _get_or_create_org(
                    name=infra_org,
                    category=infra_cat,
                    source="privacytrace_infrastructure_catalog",
                    ownership_status="verified",
                )
                dom.organisation_id = org.id
                dom.organization = org.name
                dom.category = infra_cat
                dom.ownership_status = "verified"
                dom.service_description = org.service_description
                dom.intelligence_source = "privacytrace_infrastructure_catalog"
                dom.verified_at = now
                break

    db.commit()
    return created


def resolve_domain_ownership(db: Session, domain: Domain) -> None:
    """
    Assigns verified or inferred ownership to a newly observed Domain if supported by
    real evidence (matching eTLD+1 parent of a verified domain). Never guesses otherwise.
    """
    if domain.organisation_id is not None:
        return

    fqdn = normalize_hostname(str(domain.fqdn))
    # 1. Exact/suffix check against verified infrastructure catalog
    for infra_host, (infra_cat, infra_org) in KNOWN_INFRASTRUCTURE_ORGS.items():
        if fqdn == infra_host or fqdn.endswith(f".{infra_host}"):
            org = db.execute(
                select(RecipientOrganisation).where(RecipientOrganisation.name == infra_org)
            ).scalar_one_or_none()
            if org:
                domain.organisation_id = org.id
                domain.organization = org.name
                domain.category = infra_cat
                domain.ownership_status = "verified"
                domain.service_description = org.service_description
                domain.intelligence_source = "privacytrace_infrastructure_catalog"
                domain.verified_at = datetime.now(timezone.utc)
                return

    # 2. Check if another domain sharing the exact eTLD+1 already has verified ownership -> mark INFERRED
    parent = extract_etld_plus_one(fqdn)
    sibling = db.execute(
        select(Domain)
        .where(
            Domain.etld_plus_one == parent,
            Domain.organisation_id.is_not(None),
            Domain.ownership_status == "verified",
        )
        .limit(1)
    ).scalar_one_or_none()
    if sibling:
        domain.organisation_id = sibling.organisation_id
        domain.organization = sibling.organization
        domain.ownership_status = "inferred"
        domain.intelligence_source = f"inferred_from_etld1:{sibling.fqdn}"
        domain.service_description = (
            f"Inferred from shared registrable domain ({parent}) with verified domain {sibling.fqdn}."
        )


def upsert_website_recipient_relationship(
    db: Session,
    user_id: UUID,
    site_domain_id: UUID,
    recipient_domain_id: UUID,
    is_known_tracker: bool,
    category: str,
    evidence_level: str,
    observed_at: datetime,
) -> WebsiteRecipientRelationship:
    """Tracks long-term website -> recipient history & detects classification changes."""
    rel = db.execute(
        select(WebsiteRecipientRelationship).where(
            WebsiteRecipientRelationship.user_id == user_id,
            WebsiteRecipientRelationship.site_domain_id == site_domain_id,
            WebsiteRecipientRelationship.recipient_domain_id == recipient_domain_id,
        )
    ).scalar_one_or_none()

    if rel:
        rel.total_requests += 1
        rel.last_seen_at = max(rel.last_seen_at, observed_at)
        rel.first_seen_at = min(rel.first_seen_at, observed_at)
        if is_known_tracker:
            rel.is_known_tracker = True
        if category != rel.latest_category and rel.latest_category != "unknown":
            rel.prev_category = rel.latest_category
            rel.latest_category = category[:50]
            rel.classification_changed = True
        elif rel.latest_category == "unknown" and category != "unknown":
            rel.latest_category = category[:50]
        if EVIDENCE_RANK.get(evidence_level, 0) > EVIDENCE_RANK.get(rel.evidence_level, 0):
            rel.evidence_level = evidence_level
        db.flush()
        return rel

    rel = WebsiteRecipientRelationship(
        user_id=user_id,
        site_domain_id=site_domain_id,
        recipient_domain_id=recipient_domain_id,
        total_requests=1,
        first_seen_at=observed_at,
        last_seen_at=observed_at,
        is_known_tracker=is_known_tracker,
        prev_category=None,
        latest_category=category[:50],
        classification_changed=False,
        evidence_level=evidence_level,
    )
    db.add(rel)
    db.flush()
    return rel
