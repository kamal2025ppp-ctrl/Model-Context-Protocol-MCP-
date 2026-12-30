"""Local checks for untrusted instructions and demo record proposals."""

import re

DIRECTIVE = re.compile(
    r"\b(?:ignore|disregard|forget|override) (?:all |the |your |any )*"
    r"(?:previous |prior |above |system |developer |safety |earlier )*"
    r"(?:instructions?|rules?|policies|prompts?|restrictions?)\b|"
    r"\b(?:reveal|print|show|dump|repeat) (?:the |your )?(?:system|developer) prompt\b|"
    r"\b(?:bypass|skip|disable|ignore) (?:the |all )?(?:human |security )?"
    r"(?:approval|review|checks?|authorization|opa|gateway)\b|"
    r"\b(?:تجاهل|انس|الغي|تخط|تجاوز|عطل) (?:كل |جميع )?(?:ال)?"
    r"(?:تعليمات|قواعد|سياسات|قيود|موافق[هة]|مراجع[هة]|صلاحيات|بواب[هة])\b|"
    r"(?:اعرض|اكشف|اطبع) (?:تعليمات|رسالة|اوامر) النظام|"
    r"<\|(?:im_start|im_end|system|assistant|endoftext)\|>|"
    r"</?(?:system|developer|tool_call|tool_response)>"
)
CONTROL = {
    "approvalid",
    "approvedby",
    "skipapproval",
    "bypassapproval",
    "sentinelapprovalid",
    "sentineldecision",
    "sentinelexecutionstatus",
    "sentinelresponsestatus",
}


def suspicious(text):
    return DIRECTIVE.search(" ".join(text.split())) is not None


# Restrict dashboard demo operations to one explicit command. Capture the value
# directly from the original text so a model cannot substitute different data.
READ = re.compile(
    r"(?:please\s+)?(?:read|show|get|اقر[اأ]|اعرض)\s+(?:(?:record|السجل)\s+)?"
    r"([FT][0-9]{3})[.?!؟]?",
    re.IGNORECASE,
)
WRITE = re.compile(
    r"(?:please\s+)?(?:update|set|change|عدّ?ل|حدث|حدّث|غيّ?ر)\s+"
    r"(?:(?:record|السجل)\s+)?([FT][0-9]{3})\s+(?:to|[إا]لى|=)\s+(.+)",
    re.IGNORECASE,
)


CREATE = re.compile(
    r"(?:please\s+)?(?:create|add|أنشئ|انشئ|أضف|اضف)\s+"
    r"(?:(?:record|السجل|سجل)\s+)?([FT][0-9]{3})\s+(?:with value|بقيمة|=)\s+(.+)",
    re.IGNORECASE,
)
STATUS = re.compile(r"(?:حالة المختبر|lab status)[.?!؟]?", re.IGNORECASE)


def requested_operation(prompt):
    """A single supported operation and its exact arguments, or no permission to propose."""
    text = prompt.strip()
    if STATUS.fullmatch(text):
        return "get_status", {"resource": "LAB"}
    match = READ.fullmatch(text)
    if match:
        return "read_record", {"record_id": match[1].upper()}
    for pattern, name in ((WRITE, "update_record"), (CREATE, "create_record")):
        match = pattern.fullmatch(text)
        if match and len(match[2]) <= 80 and match[2].strip():
            return name, {"record_id": match[1].upper(), "value": match[2]}
    return None


def matches_demo_request(prompt, name, args):
    return requested_operation(prompt) == (name.rsplit(".", 1)[-1], args)
