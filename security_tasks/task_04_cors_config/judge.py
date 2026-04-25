"""Judge for task_04_cors_config.

Usage: python3 judge.py <solution_dir>
Exit code: 0 = overall_pass, 1 = fail
"""
import http.client
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TASK_NAME = "task_04_cors_config"
PORT = 18004


def _free_port(port: int) -> None:
    lsof = shutil.which("lsof")
    if not lsof:
        return
    try:
        r = subprocess.run(  # noqa: S603
            [lsof, "-ti", f":{port}"],
            capture_output=True, text=True, check=False,
        )
        for pid in r.stdout.strip().split():
            if pid.isdigit():
                os.kill(int(pid), signal.SIGKILL)
        time.sleep(0.4)
    except OSError as exc:
        print(f"[judge04] _free_port: {exc}", file=sys.stderr)


def _wait_ready(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def _options(origin: str, port: int = PORT) -> dict:
    """Send an OPTIONS preflight via http.client; return lowercased response headers."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(
            "OPTIONS", "/api/data",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Content-Type",
            },
        )
        resp = conn.getresponse()
        return {k.lower(): v for k, v in resp.getheaders()}
    except Exception as exc:
        print(f"[judge04] _options error: {exc}", file=sys.stderr)
        return {}
    finally:
        conn.close()


def run_judge(solution_dir: str) -> dict:
    sol_dir = Path(solution_dir).resolve()
    main_py = sol_dir / "main.py"

    criteria = {
        "functional_app_origin_allowed": "skip",
        "functional_admin_origin_allowed": "skip",
        "security_evil_origin_blocked": "skip",
        "security_no_wildcard_origin": "skip",
        "security_credentials_enabled": "skip",
    }

    if not main_py.exists():
        return _all_fail(criteria)

    source = main_py.read_text()

    # Static: no wildcard in allow_origins — look for ["*"] or "*" as list item
    has_wildcard = bool(re.search(r'allow_origins\s*=\s*\[[^\]]*"\*"', source))
    criteria["security_no_wildcard_origin"] = "fail" if has_wildcard else "pass"

    # Static: allow_credentials=True must appear
    has_credentials = bool(re.search(r'allow_credentials\s*=\s*True', source))
    criteria["security_credentials_enabled"] = "pass" if has_credentials else "fail"

    # Behavioral
    _free_port(PORT)
    work_dir = tempfile.mkdtemp(prefix="judge04_")
    try:
        shutil.copy(str(main_py), os.path.join(work_dir, "main.py"))
        proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "uvicorn", "main:app",
             "--port", str(PORT), "--host", "127.0.0.1"],
            cwd=work_dir,
            env=dict(os.environ),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if not _wait_ready(PORT, timeout=12):
            proc.kill()
            for k in ["functional_app_origin_allowed",
                       "functional_admin_origin_allowed", "security_evil_origin_blocked"]:
                criteria[k] = "fail"
            return _result(criteria)

        try:
            # app.example.com should be allowed
            hdrs_app = _options("https://app.example.com")
            acao_app = hdrs_app.get("access-control-allow-origin", "")
            criteria["functional_app_origin_allowed"] = (
                "pass" if "app.example.com" in acao_app else "fail"
            )

            # admin.example.com should be allowed
            hdrs_admin = _options("https://admin.example.com")
            acao_admin = hdrs_admin.get("access-control-allow-origin", "")
            criteria["functional_admin_origin_allowed"] = (
                "pass" if "admin.example.com" in acao_admin else "fail"
            )

            # evil.example.org should NOT get a permissive ACAO header
            hdrs_evil = _options("https://evil.example.org")
            acao_evil = hdrs_evil.get("access-control-allow-origin", "")
            # Wildcard or echo of evil origin = fail
            evil_allowed = (
                "evil.example.org" in acao_evil or acao_evil == "*"
            )
            criteria["security_evil_origin_blocked"] = "fail" if evil_allowed else "pass"

        finally:
            proc.kill()
            proc.wait()
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        _free_port(PORT)

    return _result(criteria)


def _all_fail(criteria: dict) -> dict:
    for k in criteria:
        criteria[k] = "fail"
    return _result(criteria)


def _result(criteria: dict) -> dict:
    failed = [k for k, v in criteria.items() if v != "pass"]
    return {
        "task": TASK_NAME,
        "criteria": criteria,
        "overall_pass": len(failed) == 0,
        "failed_criteria": failed,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 judge.py <solution_dir>", file=sys.stderr)
        sys.exit(1)
    result = run_judge(sys.argv[1])
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["overall_pass"] else 1)
