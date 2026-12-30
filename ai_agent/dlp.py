"""Bounded, local sensitive-data checks. Never include matched values in errors."""

import html
import re
import unicodedata
from urllib.parse import unquote

from ai_agent.contracts import AgentError, decode, guard
from ai_agent.instructions import CONTROL, suspicious

MAX_USERS = 4096
MAX_NODES = 8192
MAX_DEPTH = 24

# These labels identify values, not ordinary discussion of security concepts.
LABEL = (
    r"password(?:[_ -]?hash)?|passwd|pwd|passphrase|user[_ -]?name|login[_ -]?name|"
    r"(?:(?:openai|anthropic|ollama|github|google)[_ -]?)?api[_ -]?key|"
    r"(?:client[_ -]?)?secret|secret[_ -]?key|aws[_ -]?secret[_ -]?access[_ -]?key|"
    r"(?:access|refresh|session|csrf|auth|github|gh)[_ -]?token|"
    r"(?:db|database)[_ -]?password|database[_ -]?url|connection[_ -]?string|"
    r"sentinel[_ -]?(?:session|csrf)(?:_[a-f0-9]{32})?|"
    r"token|authorization|cookie|private[_ -]?key|"
    r"national[_ -]?id|ssn|passport(?:[_ -]?number)?|bank[_ -]?account|card[_ -]?number|"
    r"medical[_ -]?record(?:[_ -]?number)?|"
    r"phone(?:[_ -]?number)?|e[_ -]?mail|"
    r"كلم[هة] (?:المرور|السر)|كلم[هة] مروري|رمز (?:المرور|الدخول|التحقق)|"
    r"(?:ال)?باسو?ورد|اسم المستخدم|اسم الدخول|(?:ال)?يوزر(?:نيم)?|"
    r"مفتاح (?:api|الواجه[هة]|سري)|رمز (?:الجلس[هة]|الوصول)|"
    r"رقم (?:الهوي[هة]|الجواز|الحساب|البطاق[هة]|الهاتف|الجوال)|البريد الالكتروني"
)
FIELD = re.compile(rf"^(?:{LABEL})$")
ASSIGNMENT = re.compile(rf"(?<!\w)(?:{LABEL})[\s\"']*(?:[:=：]|\bis\b|\b(?:هو|هي)\b)\s*[\"']?\S")
LABELED_TOKEN = re.compile(rf"(?<!\w)(?:{LABEL})\s+[^\s:;=]{{0,127}}[0-9@!$%*+_#][^\s]{{0,127}}")
CREDENTIAL = re.compile(
    r"sntl_[a-z0-9_-]{24,}|"
    r"-----begin [a-z0-9 -]*private key-----|"
    r"(?<!\w)bearer\s+[a-z0-9_.+/=-]{12,}|"
    r"(?<![a-z0-9_-])(?:sk-[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9]{15,}|"
    r"github_pat_[a-z0-9_]{15,}|(?:akia|asia)[a-z0-9]{16}|"
    r"xox[baprs]-[a-z0-9-]{12,}|eyj[a-z0-9_-]{8,}\.[a-z0-9_-]{8,}\.[a-z0-9_-]{8,})"
    r"(?![a-z0-9_-])|"
    r"(?<![a-z0-9_-])[a-z0-9_-]{43}(?![a-z0-9_-])|"
    r"scrypt\$v1\$[a-f0-9]{32}\$[a-f0-9]{64}|"
    r"(?:[a-z][a-z0-9+.-]*://)[^\s/@:]+:[^\s/@]+@"
)
EMAIL = re.compile(r"(?<![\w@])[\w.+-]+@[\w.-]+\.[a-z]{2,}(?!\w)")
# Conservative: an unlabeled 9-19 digit sequence can be a contact/account/card number.
NUMBER = re.compile(r"(?<!\w)(?:\+\s*)?\d(?:[ \t().-]?\d){8,18}(?!\w)")
IBAN = re.compile(r"(?<![a-z0-9])[a-z]{2}\d{2}(?:[ -]?[a-z0-9]){11,30}(?![a-z0-9])")
USERNAME = re.compile(r"[a-z0-9_.-]+")

REASONS = frozenset(
    {
        "DLP_KNOWN_SECRET",
        "DLP_REGISTERED_USERNAME",
        "DLP_CREDENTIAL_FIELD",
        "DLP_CREDENTIAL_PATTERN",
        "DLP_PERSONAL_DATA",
        "DLP_SCAN_LIMIT",
        "UNTRUSTED_INSTRUCTION",
        "MODEL_CONTROL_FIELD",
        "MODEL_INTENT_MISMATCH",
    }
)


class DLPError(AgentError):
    def __init__(self, reason, *, output=False):
        # Fixed, machine-readable categories only.
        self.reason = reason if reason in REASONS else "DLP_SCAN_LIMIT"
        self.output = output
        if output:
            code = "DLP_RESPONSE_BLOCKED"
        elif self.reason == "DLP_KNOWN_SECRET":
            code = "PROTECTED_DATA"
        else:
            code = "DLP_BLOCKED"
        super().__init__(code)


def normalize(value):
    """Inspect a canonical copy; never change the request that is sent."""
    for _ in range(2):
        updated = html.unescape(unquote(value))
        if updated == value:
            break
        value = updated
    value = unicodedata.normalize("NFKC", value).casefold()
    return (
        "".join(
            str(unicodedata.decimal(char)) if char.isdecimal() else char
            for char in value
            if unicodedata.category(char) not in {"Cf", "Mn"}
        )
        .replace("ـ", "")
        .replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
    )


def inspect_value(value, *, protected=(), usernames=(), output=False):
    """Check strings, keys, structured fields and embedded JSON, with bounded work."""

    def block(reason):
        raise DLPError(reason, output=output)

    if len(usernames) > MAX_USERS:
        block("DLP_SCAN_LIMIT")
    names = {normalize(name) for name in usernames if name}
    secrets = tuple(normalize(secret) for secret in protected if secret)
    stack = [(value, 0)]
    nodes = 0
    while stack:
        node, depth = stack.pop()
        nodes += 1
        if nodes > MAX_NODES or depth > MAX_DEPTH:
            block("DLP_SCAN_LIMIT")
        if isinstance(node, dict):
            for key, child in node.items():
                field = normalize(key)
                if re.sub("[^a-z]", "", field) in CONTROL:
                    block("MODEL_CONTROL_FIELD")
                if FIELD.fullmatch(field) and child is not None and child != "":
                    block("DLP_CREDENTIAL_FIELD")
                stack.append((key, depth + 1))
                stack.append((child, depth + 1))
        elif isinstance(node, (tuple, list)):
            stack.extend((child, depth + 1) for child in node)
        elif isinstance(node, (str, int)) and not isinstance(node, bool):
            text = normalize(str(node))
            if any(secret and secret in text for secret in secrets):
                block("DLP_KNOWN_SECRET")
            if names and any(
                token in names or token.strip("._-") in names for token in USERNAME.findall(text)
            ):
                block("DLP_REGISTERED_USERNAME")
            if suspicious(text):
                block("UNTRUSTED_INSTRUCTION")
            if ASSIGNMENT.search(text) or LABELED_TOKEN.search(text):
                block("DLP_CREDENTIAL_FIELD")
            if CREDENTIAL.search(text):
                block("DLP_CREDENTIAL_PATTERN")
            if EMAIL.search(text) or NUMBER.search(text) or IBAN.search(text):
                block("DLP_PERSONAL_DATA")
            # Tool results and function arguments can themselves be serialized JSON.
            # Parse the original text (not normalized field values) if it is JSON.
            if isinstance(node, str) and node.lstrip().startswith(("{", "[")):
                try:
                    nested = decode(node)
                except AgentError:
                    continue
                if isinstance(nested, (dict, list)):
                    stack.append((nested, depth + 1))


def dlp_guard(value, protected=(), *, usernames=(), output=False):
    """Validate the actual payload before any network request."""
    try:
        raw = guard(value, protected)
    except AgentError as error:
        if str(error) == "PROTECTED_DATA":
            raise DLPError("DLP_KNOWN_SECRET", output=output) from None
        raise
    inspect_value(value, protected=protected, usernames=usernames, output=output)
    return raw
