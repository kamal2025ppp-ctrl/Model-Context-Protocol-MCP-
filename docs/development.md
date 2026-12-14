# Development environment

## Windows 11
Install Python 3.12 (including the Windows py launcher) and Git. From a PowerShell window in the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File scripts/bootstrap.ps1
powershell -NoProfile -ExecutionPolicy RemoteSigned -File scripts/check.ps1
```

Scripts use the virtual environment interpreter directly; activation is unnecessary. Install OPA 1.x separately using the official release for your OS, verify the published checksum, and put the binary on PATH. CI initially uses OPA 1.23.0. Do not start a network-accessible OPA service during bootstrap.

## Linux

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
python -m ruff check app tests
python -m ruff format --check app tests
python -m compileall -q app tests
python -m pytest -q
opa version
opa eval --fail --format=raw '1 + 1 == 2'
```

GitHub Actions checks every push/pull request and supports manual runs. First successful runs establish a compatibility baseline; exact dependency locks and security review follow. Tests here check infrastructure only, not gateway behavior. Swagger and the real `/mcp` endpoint will be introduced during implementation. No Node.js, Docker or dashboard dependencies are needed now.
