import ipaddress
import re
from urllib.parse import urlsplit

MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "gov.uk", "ac.uk",
    "com.au", "net.au", "org.au",
    "co.in", "net.in", "org.in", "gov.in",
    "co.jp", "ne.jp", "or.jp",
    "com.br", "com.mx", "co.nz", "co.za",
    "com.sg", "com.hk", "co.kr", "com.tr",
}

SENSITIVE_NAME_RE = re.compile(
    r"(passw(or)?d|pwd|secret|token|auth|session|sess|phpsessid|jsessionid|"
    r"aspsessionid|sid|jwt|oauth|bearer|csrf|xsrf|api[-_]?key|refresh|credential|card|cvv|ssn|pan)",
    re.IGNORECASE,
)


def normalize_hostname(raw: str) -> str:
    return raw.strip().lower().strip(".")


def extract_etld_plus_one(hostname: str) -> str:
    host = normalize_hostname(hostname)
    if not host:
        return ""
    try:
        ipaddress.ip_address(host)
        return host
    except ValueError:
        pass
    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host
    last_two = f"{parts[-2]}.{parts[-1]}"
    if last_two in MULTI_PART_SUFFIXES and len(parts) >= 3:
        return f"{parts[-3]}.{last_two}"
    return last_two


def is_third_party_domain(first_party_host: str, target_host: str) -> bool:
    fp = extract_etld_plus_one(first_party_host)
    target = extract_etld_plus_one(target_host)
    if not fp or not target:
        return False
    return fp != target


def sanitize_url(raw_url: str) -> str:
    """Strips query strings and fragments to guarantee raw params never persist."""
    try:
        parsed = urlsplit(raw_url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return "[invalid-url]"
        return f"{parsed.scheme}://{parsed.netloc.lower()}{parsed.path or '/'}"
    except Exception:
        return "[invalid-url]"


def redact_key_name(name: str) -> tuple[str, bool]:
    if SENSITIVE_NAME_RE.search(name):
        return "[REDACTED_SENSITIVE]", True
    return name[:120], False


def candidate_parent_domains(hostname: str) -> list[str]:
    host = normalize_hostname(hostname)
    parts = host.split(".")
    return [".".join(parts[i:]) for i in range(len(parts) - 1)] if len(parts) >= 2 else [host]
