package sentinel_test

import rego.v1
import data.sentinel

target := {"agent_id": 1, "tool_name": "s1.read", "definition_hash": "abc", "action": "read", "resource": "F001"}

rule(effect) := object.union(target, {"effect": effect})

payload(rules) := object.union(target, {"rules": rules})

test_default_deny if {
    sentinel.decision == "DENY" with input as payload([])
}

test_exact_allow if {
    sentinel.decision == "ALLOW" with input as payload([rule("ALLOW")])
}

test_approval_precedence if {
    sentinel.decision == "REQUIRE_APPROVAL" with input as payload([rule("ALLOW"), rule("REQUIRE_APPROVAL")])
}

test_deny_precedence if {
    sentinel.decision == "DENY" with input as payload([rule("ALLOW"), rule("REQUIRE_APPROVAL"), rule("DENY")])
}

test_wrong_resource_denied if {
    data.sentinel.decision == "DENY" with input as object.union(payload([rule("ALLOW")]), {"resource": "F002"})
}

test_visibility if {
    sentinel.visible == {"s1.read"} with input as {"agent_id": 1, "rules": [rule("ALLOW")], "candidates": [target]}
}

test_denied_visibility if {
    sentinel.visible == set() with input as {"agent_id": 1, "rules": [rule("ALLOW"), rule("DENY")], "candidates": [target]}
}
