# OPA / Rego

access.rego is the fixed reviewed Rego v1 program. Policy administrators manage typed rule data, not executable source. OPA CLI evaluates the exact program and snapshot using stdin. No network-facing OPA server is required for this prototype. Default DENY; matching DENY overrides REQUIRE_APPROVAL, which overrides ALLOW. No wildcards. See docs/policies.md.
