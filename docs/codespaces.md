# MCP Sentinel — Run directly on GitHub

[Open in GitHub Codespaces](https://codespaces.new/kamal2025ppp-ctrl/Model-Context-Protocol-MCP-)

Sign in to the GitHub account with repository access, select main and click Create codespace. No download is needed. The dev container installs Python/Node dependencies, verifies and installs OPA 1.23.0, builds Vue, creates an isolated SQLite test database and starts the actual FastAPI + MCP demo service. Open the forwarded port 8000 in the Ports tab (Open in Browser). Keep its visibility **Private**; do not make it Public or Organization-visible. Codespaces provides the authenticated HTTPS forwarding endpoint; the Python service listens on loopback.

The user accounts are demo-admin, demo-security, demo-approver, demo-auditor, demo-operator. In the Codespaces terminal, retrieve your randomly generated local demo password:

```bash
grep 'Demo password:' data/codespaces-demo.log | tail -1
```

All five accounts use that initial demo password; change passwords individually if desired. The log is private, ignored by Git, and retained in the workspace. Do not commit, share, or upload it. Data and changes are persisted in data/demo-codespaces while the Codespace exists. On restart, the launcher resumes the database; do not delete the directory unless you intentionally want to discard the test database. Start again with bash .devcontainer/start.sh if necessary. The dashboard marks historical fixture rows as synthetic demo data; live calls are processed by the real gateway.

The Codespace is a development/test environment, not a public production deployment. GitHub account eligibility, available quota and billing rules apply. Stop the Codespace when finished; deleting it deletes its uncommitted test state. The forwarded URL is unique to the created Codespace. No public tunnel, GitHub Pages or unauthenticated server is configured.

## تشغيل المشروع من المتصفح

1. افتح رابط Codespaces أعلاه واضغط Create codespace.
2. بعد تجهيز البيئة، افتح تبويب Ports، ثم المنفذ 8000 باستخدام Open in Browser. أبقِ Visibility على Private.
3. استخرج كلمة المرور من Terminal بالأمر أعلاه. استخدم demo-admin أو أحد حسابات الأدوار الأخرى.
4. عند العودة إلى Codespace نفسه تبقى قاعدة الاختبار والتعديلات محفوظة.

If a first-time initialization fails, the launcher preserves its incomplete directory as data/demo-codespaces-incomplete-* and creates a fresh isolated demo on the next attempt. Completed demo directories are resumed, not replaced. The Python executable path in a local profile preserves virtual-environment symlinks so the child uses its installed MCP dependencies.

The forwarding proxy can rewrite a browser Origin to http://localhost:8000. In explicit Codespaces demo mode only, administrative routes accept that exact loopback origin (or 127.0.0.1:8000) if Referer starts with the configured external HTTPS origin followed by a slash and Sec-Fetch-Site is same-origin. Other origins and missing evidence remain denied. CSRF token checks are unchanged. MCP ingress and ordinary local mode retain their original strict checks. See the GitHub community report at https://github.com/orgs/community/discussions/147513.
