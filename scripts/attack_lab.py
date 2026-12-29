"""Run fixed defensive regression tests and report observed outcomes locally."""
import json
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUITE = "tests/security/test_security_assessment.py::SecurityAssessment"
SCENARIOS = {
    "access-control": "test_role_endpoint_matrix_and_rogue_database_grant",
    "session-isolation": "test_browser_sessions_and_agents_are_independently_scoped",
    "credential-revocation": "test_bearer_rotation_rejects_old_credentials_and_session",
    "header-validation": "test_ambiguous_security_headers_are_rejected",
    "inference-revocation": "test_revocation_during_inference_suppresses_model_response",
    "approval-isolation": "test_approval_session_and_cooldown_owner_boundaries",
}


def run_scenario(name):
    started = time.monotonic()
    status = "ERROR"
    with tempfile.TemporaryDirectory(prefix="sentinel-lab-") as directory:
        report = Path(directory) / "result.xml"
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q",
                 f"{SUITE}::{SCENARIOS[name]}", f"--junitxml={report}"],
                cwd=ROOT, capture_output=True, timeout=120, check=False,
            )
            cases = ET.parse(report).getroot().findall(".//testcase")
            if len(cases) == 1 and cases[0].get("name") == SCENARIOS[name]:
                case = cases[0]
                if case.find("error") is not None:
                    status = "ERROR"
                elif case.find("skipped") is not None:
                    status = "NOT TESTED"
                elif case.find("failure") is not None and result.returncode == 1:
                    status = "FAILED"
                elif result.returncode == 0 and len(case) == 0:
                    status = "PASSED"
                elif result.returncode == 0 and case.find("failure") is None:
                    status = "PASSED"
        except (OSError, subprocess.TimeoutExpired, ET.ParseError):
            pass
    return {
        "scenario": name,
        "status": status,
        "duration_ms": round((time.monotonic() - started) * 1000),
    }


def main():
    results = [run_scenario(name) for name in SCENARIOS]
    print(json.dumps({"scope": "local defensive regression", "results": results}, indent=2))
    return 0 if all(item["status"] == "PASSED" for item in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
