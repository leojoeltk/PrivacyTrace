"""Idempotent enrichment of existing RecipientOrganisation rows with verified public URLs.

STRICT INTEGRITY RULE:
- Only populate publicly documented official websites, privacy policy URLs, privacy request
  portals, and consent/ad-settings portals.
- NEVER invent unverified DPO/privacy email addresses!
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.recipients import RecipientOrganisation

PUBLIC_ORG_RIGHTS_URLS: dict[str, dict[str, str | None]] = {
    "Google LLC": {
        "legal_entity_name": "Google LLC (Alphabet Inc.)",
        "official_website_url": "https://about.google/",
        "privacy_policy_url": "https://policies.google.com/privacy",
        "privacy_policy_source": "Official Google Privacy Policy",
        "privacy_request_url": "https://myaccount.google.com/data-and-privacy",
        "consent_management_url": "https://myadcenter.google.com/",
    },
    "Meta Platforms": {
        "legal_entity_name": "Meta Platforms, Inc.",
        "official_website_url": "https://about.meta.com/",
        "privacy_policy_url": "https://www.facebook.com/privacy/policy/",
        "privacy_policy_source": "Official Meta Privacy Policy",
        "privacy_request_url": "https://www.facebook.com/privacy/center/",
        "consent_management_url": "https://accountscenter.facebook.com/ad_preferences",
    },
    "Microsoft": {
        "legal_entity_name": "Microsoft Corporation",
        "official_website_url": "https://www.microsoft.com/",
        "privacy_policy_url": "https://privacy.microsoft.com/privacystatement",
        "privacy_policy_source": "Official Microsoft Privacy Statement",
        "privacy_request_url": "https://account.microsoft.com/privacy",
        "consent_management_url": "https://account.microsoft.com/privacy/ad-settings",
    },
    "Microsoft / LinkedIn": {
        "legal_entity_name": "LinkedIn Corporation",
        "official_website_url": "https://www.linkedin.com/",
        "privacy_policy_url": "https://www.linkedin.com/legal/privacy-policy",
        "privacy_policy_source": "Official LinkedIn Privacy Policy",
        "privacy_request_url": "https://www.linkedin.com/mypreferences/d/download-my-data",
        "consent_management_url": "https://www.linkedin.com/mypreferences/d/categories/ads",
    },
    "Amazon": {
        "legal_entity_name": "Amazon.com, Inc.",
        "official_website_url": "https://www.amazon.com/",
        "privacy_policy_url": "https://www.amazon.com/gp/help/customer/display.html?nodeId=468496",
        "privacy_policy_source": "Official Amazon Privacy Notice",
        "privacy_request_url": "https://www.amazon.com/hz/privacy-central/data-requests/preview.html",
        "consent_management_url": "https://www.amazon.com/adprefs",
    },
    "Adobe": {
        "legal_entity_name": "Adobe Inc.",
        "official_website_url": "https://www.adobe.com/",
        "privacy_policy_url": "https://www.adobe.com/privacy/policy.html",
        "privacy_policy_source": "Official Adobe Privacy Policy",
        "privacy_request_url": "https://www.adobe.com/privacy/opt-out.html",
        "consent_management_url": "https://www.adobe.com/privacy/opt-out.html",
    },
    "ByteDance": {
        "legal_entity_name": "ByteDance Ltd. / TikTok",
        "official_website_url": "https://www.tiktok.com/",
        "privacy_policy_url": "https://www.tiktok.com/legal/privacy-policy",
        "privacy_policy_source": "Official TikTok Privacy Policy",
        "privacy_request_url": "https://www.tiktok.com/privacy/overview/en",
        "consent_management_url": "https://www.tiktok.com/setting/ads",
    },
    "X Corp.": {
        "legal_entity_name": "X Corp.",
        "official_website_url": "https://x.com/",
        "privacy_policy_url": "https://x.com/privacy",
        "privacy_policy_source": "Official X Privacy Policy",
        "privacy_request_url": "https://help.x.com/forms/privacy",
        "consent_management_url": "https://x.com/settings/privacy_and_safety",
    },
    "Cloudflare": {
        "legal_entity_name": "Cloudflare, Inc.",
        "official_website_url": "https://www.cloudflare.com/",
        "privacy_policy_url": "https://www.cloudflare.com/privacypolicy/",
        "privacy_policy_source": "Official Cloudflare Privacy Policy",
        "privacy_request_url": "https://www.cloudflare.com/trust-hub/privacy-and-data-protection/",
        "consent_management_url": None,
    },
    "Criteo SA": {
        "legal_entity_name": "Criteo S.A.",
        "official_website_url": "https://www.criteo.com/",
        "privacy_policy_url": "https://www.criteo.com/privacy/",
        "privacy_policy_source": "Official Criteo Privacy Policy",
        "privacy_request_url": "https://www.criteo.com/privacy/disable-criteo-services-on-internet-browsers/",
        "consent_management_url": "https://www.criteo.com/privacy/disable-criteo-services-on-internet-browsers/",
    },
    "Taboola": {
        "legal_entity_name": "Taboola.com Ltd.",
        "official_website_url": "https://www.taboola.com/",
        "privacy_policy_url": "https://www.taboola.com/policies/privacy-policy",
        "privacy_policy_source": "Official Taboola Privacy Policy",
        "privacy_request_url": "https://www.taboola.com/policies/privacy-policy#opt-out",
        "consent_management_url": "https://www.taboola.com/policies/privacy-policy#opt-out",
    },
    "Outbrain": {
        "legal_entity_name": "Outbrain Inc.",
        "official_website_url": "https://www.outbrain.com/",
        "privacy_policy_url": "https://www.outbrain.com/privacy/",
        "privacy_policy_source": "Official Outbrain Privacy Policy",
        "privacy_request_url": "https://my.outbrain.com/recommendations-settings/home",
        "consent_management_url": "https://my.outbrain.com/recommendations-settings/home",
    },
}


def enrich_organisation_rights_urls(db: Session) -> int:
    """Fill missing official public rights URLs without overwriting user edits."""
    updated = 0
    for name, info in PUBLIC_ORG_RIGHTS_URLS.items():
        org = db.execute(
            select(RecipientOrganisation).where(RecipientOrganisation.name == name)
        ).scalar_one_or_none()
        if not org:
            continue
        changed = False
        for field, val in info.items():
            if val is not None and not getattr(org, field):
                setattr(org, field, val)
                changed = True
        if changed:
            updated += 1
    if updated:
        db.commit()
    return updated
