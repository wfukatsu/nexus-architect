"""Security masking scanner for report output files.

Detects unmasked credentials, API keys, private keys, and database connection secrets
in generated reports before they are committed or saved, preventing accidental secret leakage.
Excludes common placeholder tokens, dummy values, and template variables.
"""
import re
import sys
from typing import List, Dict, Any

# Values that represent deliberate placeholders, templates, or documentation examples
PLACEHOLDER_WORDS = {
    "password", "passwd", "changeme", "dummy", "test", "example", "sample",
    "secret", "redacted", "placeholder", "fake", "your-api-key", "your_api_key",
    "your-password", "your_password", "your-token", "your_token", "admin", "root",
    "none", "null", "true", "false", "undefined", "xxx", "xxxx", "xxxxx"
}

# Words that mark a value as a placeholder when they are one of its delimited tokens
# (`example-api-key`, `db.example.com`, `your_token`), not when they are merely inside it: a real
# secret can contain `example` (`Xexample9Kq2Lm`).
PLACEHOLDER_MARKS = {"example", "dummy", "placeholder", "redacted", "your"}
_TOKEN_DELIMITERS = re.compile(r"[-_.:/@\s]+")


def is_placeholder(val: str) -> bool:
    """Return True if val looks like an intentional placeholder or template variable."""
    s = val.strip()
    if not s:
        return True
    s_lower = s.lower()
    if s_lower in PLACEHOLDER_WORDS:
        return True
    # Variables: <...>, ＜...＞, [...], {...}, ${...}, $(...), %...%
    if (s.startswith("<") and s.endswith(">")) or \
       (s.startswith("＜") and s.endswith("＞")) or \
       (s.startswith("[") and s.endswith("]")) or \
       (s.startswith("${") and s.endswith("}")) or \
       (s.startswith("$(") and s.endswith(")")) or \
       (s.startswith("{") and s.endswith("}")) or \
       (s.startswith("%") and s.endswith("%")):
        return True
    # Masked characters like *** or xxx
    if all(c in "*xX.-_" for c in s):
        return True
    # A placeholder word, or a run of x / * (`sk_live_xxxxxxxx`), as one delimited token.
    for token in _TOKEN_DELIMITERS.split(s_lower):
        if token in PLACEHOLDER_MARKS or (len(token) >= 3 and set(token) <= set("x*")):
            return True
    return False

_SECRET_KEY = (r"(?:api[_-]?key|client[_-]?secret|secret[_-]?key|account[_-]?key|password|passwd|pwd"
               r"|access[_-]?token|auth[_-]?token"
               r"|パスワード|秘密鍵|アクセスキー|トークン|シークレット)")
# An `output_language: ja` report writes the separator full-width (`パスワード：…`, `password＝…`).
_SEP = r"[:=：＝]"


def _mixed(val: str) -> bool:
    """True when val holds both an ASCII letter and a digit — the shape of a generated secret.

    ASCII only: str.isalpha() is true for kana and kanji, and Japanese prose after a key
    (`トークン：有効期限は30日間`) is not a secret.
    """
    return any(c.isascii() and c.isalpha() for c in val) and any(c.isascii() and c.isdigit() for c in val)


def _quoted(val: str) -> str:
    """The value without the backslash that escapes its closing quote, or "" when what is left is
    shorter than the pattern's minimum."""
    val = val.rstrip("\\")
    return val if len(val) >= 8 else ""


PATTERNS = [
    {
        "name": "AWS Access Key ID",
        "regex": re.compile(r"\b(AKIA[0-9A-Z]{16})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "AWS Secret Access Key",
        "regex": re.compile(r"(?i)(?<![A-Za-z0-9])aws[_-]?secret[_-]?access[_-]?key\\*[\"']?\s*" + _SEP + r"\s*\\*[\"']?([A-Za-z0-9/+=]{40})(?![A-Za-z0-9/+=])"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Private Key Block",
        "regex": re.compile(r"-----BEGIN\s+[A-Z0-9_\s-]+PRIVATE\s+KEY-----"),
        "extract": lambda m: m.group(0),
    },
    {
        "name": "GitHub Token",
        "regex": re.compile(r"\b((?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{82})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Slack Token",
        "regex": re.compile(r"\b(xox[baprs]-[0-9A-Za-z-]{10,})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Anthropic API Key",
        "regex": re.compile(r"\b(sk-ant-[A-Za-z0-9_-]{20,})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "OpenAI API Key",
        "regex": re.compile(r"\b(sk-[A-Za-z0-9]{20,})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "GitLab Personal Access Token",
        "regex": re.compile(r"\b(glpat-[A-Za-z0-9_-]{20,})(?![A-Za-z0-9_-])"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Stripe Live Key",
        "regex": re.compile(r"\b((?:sk|rk)_live_[A-Za-z0-9]{16,})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Google API Key",
        "regex": re.compile(r"\b(AIza[0-9A-Za-z-_]{35})\b"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Database URI Credential",
        "regex": re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis):\/\/[^:\s\/]+:([^@\s\/]+)@"),
        "extract": lambda m: m.group(1),
    },
    {
        # Oracle thin-driver URL with inline credentials: jdbc:oracle:thin:user/password@host…
        "name": "Database URI Credential",
        "regex": re.compile(r"(?i)\bjdbc:oracle:thin:[^/\s@:\"']+/([^@\s\"']+)@"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "JSON Web Token",
        "regex": re.compile(r"(?<![A-Za-z0-9_-])(eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,})"),
        "extract": lambda m: m.group(1),
    },
    {
        "name": "Bearer Token",
        "regex": re.compile(r"(?i)\bauthorization\\*[\"']?\s*" + _SEP + r"\s*\\*[\"']?bearer\s+([A-Za-z0-9._~+/=-]{20,})"),
        "extract": lambda m: m.group(1),
    },
    {
        # A quoted value: `password: "…"`, `DB_PASSWORD='…'`, `"client_secret": "…"`. The keyword is
        # anchored on a non-alphanumeric rather than \b, which does not hold after `_`
        # (MYSQL_PASSWORD), and the key may carry its own closing quote (JSON). The value is ASCII:
        # a quoted Japanese phrase after a Japanese key (`トークン: "有効期限は三十日"`) is prose.
        # The quotes may be escaped: a JSON review quotes a source line as `password = \"…\"`.
        "name": "Hardcoded Secret / Password Assignment",
        "regex": re.compile(r"(?i)(?<![A-Za-z0-9])" + _SECRET_KEY + r"\\*[\"']?\s*" + _SEP + r"\s*\\*[\"']((?:(?![\"'])[\x21-\x7e]){8,})[\"']"),
        "extract": lambda m: _quoted(m.group(1)),
    },
    {
        # An unquoted value: YAML `password: s3cr3t…`, an env line, `Password=…;` in a connection
        # string. Prose follows these keywords far more often than a secret does ("password: must
        # be rotated"), so the value has to mix letters and digits to count.
        "name": "Hardcoded Secret / Password Assignment",
        "regex": re.compile(r"(?i)(?<![A-Za-z0-9])" + _SECRET_KEY + r"\s*" + _SEP + r"\s*((?:(?![\"'\s;&,<>\[\]{}()$%`|])[\x21-\x7e]){8,})"),
        "extract": lambda m: m.group(1) if _mixed(m.group(1)) else "",
    },
]

def mask_preview(val: str) -> str:
    """Describe a secret without repeating any of it.

    The preview is printed to stderr, which the hook feeds back into the transcript: a prefix and
    a suffix of an eight-character password are most of the password.
    """
    return "%d characters, masked" % len(val)

def scan_text(text: str) -> List[Dict[str, Any]]:
    """Scan text line by line for exposed secrets.
    
    Returns a list of violation dicts with keys:
    - line_number: int (1-based)
    - rule_name: str
    - preview: str
    """
    violations = []
    lines = text.splitlines()
    for idx, line in enumerate(lines, 1):
        seen = set()
        for pat in PATTERNS:
            for match in pat["regex"].finditer(line):
                secret = pat["extract"](match)
                if not secret or is_placeholder(secret):
                    continue
                # Two patterns can describe one value (a quoted and an unquoted assignment).
                if (pat["name"], secret) in seen:
                    continue
                seen.add((pat["name"], secret))
                violations.append({
                    "line_number": idx,
                    "rule_name": pat["name"],
                    "preview": mask_preview(secret),
                })
    return violations

def scan_file(file_path: str) -> List[Dict[str, Any]]:
    """Scan a file on disk."""
    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            return scan_text(fh.read())
    except Exception as e:
        return [{"line_number": 0, "rule_name": "ReadError", "preview": str(e)}]
