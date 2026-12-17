# Sentinel Graphite — phase 1
Approved reference: dark graphite Arabic SOC dashboard with restrained green, red and amber, compact hierarchy and flat, precise panels.

Implementation modifies the existing Vue components and CSS only. Existing font stack retained after checking the repository (no bundled font files). No font downloads or dependency changes. Shared tokens support dark/light, RTL/LTR, responsive layout, accessible interaction states and numeric alignment. Dashboard uses grouped metrics, 12-column editorial grid, real activity tables and the existing six charts. No synthetic risk score, global search, production status, or notification count is added because the API does not supply those features. Historical demo records remain visibly labelled as test data.

Existing API requests, routes, credentials, database, policies and authorization are unchanged. Visual phase does not certify every business workflow. CI screenshots and browser tests use an independent database. Manual comparison in the user's actual Codespace remains necessary before final visual acceptance.

## Reference alignment refinement
The approved layout is represented by one six-metric headline strip, an activity chart and decision ring with real counts/percentages, adjacent events and tool-call tables, and supporting operational indicators. Remaining metrics, audit activity and charts remain available below. Arabic desktop keeps the reference's left sidebar while content and controls retain RTL direction; mobile retains the logical RTL drawer. No production status or policy-compliance percentage is invented. Existing font stack and dependencies remain unchanged.

## SOC reference v2
The latest supplied screenshot takes precedence over the previous six-metric strip. Desktop Arabic mirrors the shell to the right; English uses the left. The dashboard uses compact overview, real severity distribution instead of an unsupported risk score, top tools, recent events, decisions, server status, pending approvals and audit timeline. Optional API reads respect existing permissions. No invented production status, hourly history, trend percentages or risk scoring. Browser tests assert both desktop sidebar positions and Arabic phone width.
