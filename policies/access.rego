package sentinel

import rego.v1

matches(r) if {
    r.agent_id == input.agent_id
    r.tool_name == input.tool_name
    r.definition_hash == input.definition_hash
    r.action == input.action
    r.resource == input.resource
}

denied if {
    some r in input.rules
    matches(r)
    r.effect == "DENY"
}

needs_approval if {
    some r in input.rules
    matches(r)
    r.effect == "REQUIRE_APPROVAL"
}

allowed if {
    some r in input.rules
    matches(r)
    r.effect == "ALLOW"
}

decision := "DENY" if denied
else := "REQUIRE_APPROVAL" if needs_approval
else := "ALLOW" if allowed
else := "DENY"

blocked_rule(rule) if {
    some r in input.rules
    r.agent_id == rule.agent_id
    r.tool_name == rule.tool_name
    r.definition_hash == rule.definition_hash
    r.action == rule.action
    r.resource == rule.resource
    r.effect == "DENY"
}

visible := {r.tool_name |
    some r in input.rules
    r.agent_id == input.agent_id
    r.effect in {"ALLOW", "REQUIRE_APPROVAL"}
    not blocked_rule(r)
    some c in input.candidates
    c.tool_name == r.tool_name
    c.definition_hash == r.definition_hash
    c.action == r.action
}
