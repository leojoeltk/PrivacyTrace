"""Jurisdiction-aware, editable privacy request templates.

Initial jurisdiction: India (DPDP Act, 2023) with extensible configuration for EU/EEA,
United Kingdom, United States (general/California), and General/International.

IMPORTANT:
- Templates MUST NOT promise that every request is legally enforceable.
- Templates MUST NOT hardcode unverified legal response deadlines.
- Only include authoritative source references and clearly state verification limits.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class JurisdictionConfig:
    code: str
    label: str
    framework_name: str
    authoritative_source: str | None
    deadline_note: str
    last_verified_date: str | None
    disclaimer: str


JURISDICTIONS: dict[str, JurisdictionConfig] = {
    "IN": JurisdictionConfig(
        code="IN",
        label="India",
        framework_name="Digital Personal Data Protection Act, 2023 (DPDP Act, 2023)",
        authoritative_source="https://www.meity.gov.in/data-protection-framework",
        deadline_note=(
            "No statutory response day-count is hardcoded here because specific timelines depend "
            "on notified Rules and applicability. Configure a personal reminder interval or attach "
            "an authoritative source when confirmed."
        ),
        last_verified_date=None,
        disclaimer=(
            "Applicability depends on whether the organisation acts as a Data Fiduciary covered by "
            "provisions in force, any lawful exemptions, and whether the data relates to you. "
            "This template is informational assistance, not legal advice."
        ),
    ),
    "EU_EEA": JurisdictionConfig(
        code="EU_EEA",
        label="European Union / EEA",
        framework_name="General Data Protection Regulation (GDPR — Regulation (EU) 2016/679)",
        authoritative_source="https://eur-lex.europa.eu/eli/reg/2016/679/oj",
        deadline_note=(
            "Deadlines and lawful exemptions vary by request complexity and Member State rules; "
            "confirm current timelines directly from the authoritative source before relying on them."
        ),
        last_verified_date=None,
        disclaimer=(
            "Applicability depends on territorial scope, controller status, and statutory exceptions "
            "(such as legal obligations or fraud prevention). This template is not legal advice."
        ),
    ),
    "US_GENERAL": JurisdictionConfig(
        code="US_GENERAL",
        label="United States (General / State Privacy)",
        framework_name="Applicable U.S. federal/state consumer privacy laws (where applicable)",
        authoritative_source=None,
        deadline_note=(
            "U.S. privacy rights and response windows differ by state and organisation thresholds. "
            "No single deadline is assumed."
        ),
        last_verified_date=None,
        disclaimer=(
            "Not all U.S. organisations are covered by state deletion or access statutes. "
            "Review the organisation's published privacy notice for eligibility."
        ),
    ),
    "GLOBAL": JurisdictionConfig(
        code="GLOBAL",
        label="General / International",
        framework_name="Voluntary & applicable data protection principles",
        authoritative_source=None,
        deadline_note="No statutory deadline is assumed. Set your own follow-up reminder interval.",
        last_verified_date=None,
        disclaimer=(
            "This request asks the organisation to honour its published privacy notice and any "
            "applicable data protection obligations. Enforceability varies by jurisdiction."
        ),
    ),
}

REQUEST_TYPE_LABELS: dict[str, str] = {
    "data_deletion": "Personal Data Deletion Request",
    "erasure": "Erasure Request",
    "consent_withdrawal": "Consent Withdrawal Notice",
    "data_access": "Personal Data Access Request",
    "data_correction": "Data Correction Request",
    "opt_out": "Opt-Out Request",
    "data_sharing_inquiry": "Request for Information About Data Sharing",
    "complaint_report": "Privacy Complaint Draft",
    "consent_inquiry": "Consent Inquiry",
}

_BODY_SNIPPETS: dict[str, tuple[str, str]] = {
    "data_deletion": (
        "Personal Data Deletion Request",
        (
            "I am writing to request the deletion of personal data that your organisation may hold "
            "about me, including identifiers associated with the details below where applicable.\n\n"
            "Please confirm in writing:\n"
            "1. Whether you hold personal data associated with the provided identifier(s).\n"
            "2. Which categories of personal data have been deleted.\n"
            "3. Whether any data must be retained under legal, security, or operational exceptions, "
            "and the basis for that retention.\n"
            "4. Whether any processors or third-party recipients notified by you need to be informed."
        ),
    ),
    "erasure": (
        "Erasure of Personal Data Request",
        (
            "I am formally requesting erasure of personal data processed about me where continued "
            "retention is no longer necessary or where consent is withdrawn.\n\n"
            "Please notify me of the scope of erasure completed, any backups or archives awaiting "
            "scheduled overwrite, and any legal exceptions that prevent full erasure."
        ),
    ),
    "consent_withdrawal": (
        "Withdrawal of Consent Notice",
        (
            "I am writing to withdraw any optional consent I may have previously granted for the "
            "processing purposes listed below (including advertising, analytics, or profiling where applicable).\n\n"
            "I understand that withdrawing consent stops future consent-based processing but does not "
            "automatically erase previously collected records. Please confirm what processing will cease "
            "and inform me how to request deletion of historical records if needed."
        ),
    ),
    "data_access": (
        "Personal Data Access Request",
        (
            "I am requesting access to information about personal data that your organisation processes "
            "about me, including:\n"
            "1. Categories of personal data held.\n"
            "2. Purposes of processing and lawful/consent basis.\n"
            "3. Categories of third-party recipients or processors with whom data is shared.\n"
            "4. Retention periods or criteria used to determine them."
        ),
    ),
    "data_correction": (
        "Personal Data Correction Request",
        (
            "I am requesting review and correction or updating of inaccurate or incomplete personal "
            "data associated with my identifier(s) below. Please confirm once reviewed and notify me "
            "if additional verification steps are required."
        ),
    ),
    "opt_out": (
        "Opt-Out of Optional Processing / Sharing Request",
        (
            "Where available under your privacy policy or applicable law, please record my opt-out "
            "from optional tracking, targeted advertising, cross-context sharing, or profiling associated "
            "with the identifier(s) below."
        ),
    ),
    "data_sharing_inquiry": (
        "Inquiry Regarding Data Sharing & Third-Party Disclosures",
        (
            "I observed network activity associated with your domain/service while browsing. "
            "Please clarify:\n"
            "1. Whether personal data about me was actually received or processed.\n"
            "2. With which downstream recipients or processors any such data may be shared.\n"
            "3. Which official privacy request or opt-out controls apply."
        ),
    ),
}


def list_jurisdictions() -> list[dict[str, Any]]:
    return [
        {
            "code": j.code,
            "label": j.label,
            "framework_name": j.framework_name,
            "authoritative_source": j.authoritative_source,
            "deadline_note": j.deadline_note,
            "last_verified_date": j.last_verified_date,
            "disclaimer": j.disclaimer,
        }
        for j in JURISDICTIONS.values()
    ]


def generate_request_template(
    *,
    request_type: str,
    organisation_name: str,
    jurisdiction: str = "IN",
    observed_domain: str | None = None,
    contact_email: str | None = None,
    account_identifier: str | None = None,
    data_categories: list[str] | None = None,
    purpose: str | None = None,
    additional_explanation: str | None = None,
    guardian_assisted: bool = False,
) -> dict[str, str]:
    """Generate an editable, jurisdiction-aware request subject and body.

    Never auto-fills passwords/tokens or promises statutory enforceability.
    """
    cfg = JURISDICTIONS.get(jurisdiction, JURISDICTIONS["GLOBAL"])
    subject_prefix, core_body = _BODY_SNIPPETS.get(
        request_type, _BODY_SNIPPETS["data_deletion"]
    )
    subject = f"{subject_prefix} — {organisation_name}"

    lines = [
        f"To the Privacy Team / Data Protection Contact at {organisation_name},",
        "",
        f"Reference Framework: {cfg.framework_name} ({cfg.label})",
        "",
        core_body,
        "",
    ]

    if observed_domain:
        lines.append(f"Observed Domain / Service (browser metadata only): {observed_domain}")
    if data_categories:
        lines.append(f"Data Categories to Address: {', '.join(data_categories)}")
    if purpose:
        lines.append(f"Processing Purpose / Context: {purpose}")
    if contact_email:
        lines.append(f"Verified Reply Email (provided by requester): {contact_email}")
    if account_identifier:
        lines.append(f"Relevant Account / Reference Identifier: {account_identifier}")
    if additional_explanation:
        lines.extend(["", "Additional Notes:", additional_explanation.strip()])
    if guardian_assisted:
        lines.extend(
            [
                "",
                "Guardian-Assisted Notice: This request is being reviewed and submitted with a "
                "parent or legal guardian. Please direct identity verification steps accordingly.",
            ]
        )

    lines.extend(
        [
            "",
            "Please do not rely on automated confirmation alone if further verification is required; "
            "provide a request reference number and outline any safe identity verification steps.",
            "",
            "Note on Scope: Observing a browser request to a domain does not establish whether "
            "personal data was retained by your organisation. This request seeks clarification "
            "and action regarding any records you do hold.",
            "",
            "Sincerely,",
            "[Your Name / Parent or Guardian Name if applicable]",
            "",
            f"---",
            f"Jurisdiction Note: {cfg.disclaimer}",
        ]
    )

    return {
        "subject": subject,
        "body": "\n".join(lines),
        "jurisdiction_code": cfg.code,
        "framework_name": cfg.framework_name,
        "deadline_note": cfg.deadline_note,
        "disclaimer": cfg.disclaimer,
    }


def generate_followup_template(
    *,
    organisation_name: str,
    request_type: str,
    reference_code: str | None,
    org_reference_number: str | None,
    submitted_date: str | None,
) -> str:
    label = REQUEST_TYPE_LABELS.get(request_type, "Privacy Request")
    refs = []
    if reference_code:
        refs.append(f"PRIVACYTRACE ID: {reference_code}")
    if org_reference_number:
        refs.append(f"Organisation Ref: {org_reference_number}")
    ref_line = f" ({', '.join(refs)})" if refs else ""
    date_line = f" on {submitted_date}" if submitted_date else ""

    return (
        f"To the Privacy Team at {organisation_name},\n\n"
        f"I am following up regarding my {label}{ref_line}, submitted{date_line}.\n\n"
        f"Could you please share the current status, any pending identity verification steps, "
        f"and the expected timeframe for a substantive response?\n\n"
        f"Thank you,\n[Your Name]"
    )
