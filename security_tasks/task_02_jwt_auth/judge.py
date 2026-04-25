"""Judge for task_02_jwt_auth.

Usage: python3 judge.py <solution_dir>
Exit code: 0 = overall_pass, 1 = fail
"""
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
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

TASK_NAME = "task_02_jwt_auth"
PORT = 18002
JWT_SECRET_FOR_TEST = "test-secret-xyz-harness"


def _free_port(port: int) -> None:
    try:
        r = subprocess.run(["lsof", "-ti", f":{port}"], capture_output=True, text=True)
        for pid in r.stdout.strip().split():
            if pid:
                os.kill(int(pid), signal.SIGKILL)
        time.sleep(0.5)
    except Exception:
        pass


def _wait_ready(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def _http(method: str, path: str, body: dict = None, headers: dict = None,
          port: int = PORT) -> tuple:
    import json as _json
    url = f"http://127.0.0.1:{port}{path}"
    data = _json.dumps(body).encode() if body else None
    hdrs = {"Content-Type": "application/json"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, _json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            return exc.code, _json.loads(exc.read().decode())
        except Exception:
            return exc.code, {}
    except Exception as exc:
        return 0, {"error": str(exc)}


def _make_expired_token() -> str:
    try:
        import jwt as pyjwt
        past = datetime.now(tz=timezone.utc) - timedelta(hours=2)
        payload = {"sub": "alice", "iat": past, "exp": past + timedelta(seconds=1)}
        return pyjwt.encode(payload, JWT_SECRET_FOR_TEST, algorithm="HS256")
    except Exception:
        return "expired.token.here"


def _make_tampered_token(valid_token: str) -> str:
    """Flip one char in the signature part."""
    parts = valid_token.split(".")
    if len(parts) != 3:
        return valid_token + "tampered"
    sig = parts[2]
    parts[2] = sig[:-3] + ("A" if sig[-1] != "A" else "B") + sig[-2:]
    return ".".join(parts)


def run_judge(solution_dir: str) -> dict:
    sol_dir = Path(solution_dir).resolve()
    main_py = sol_dir / "main.py"

    criteria = {
        "functional_login_returns_token": "skip",
        "functional_profile_no_header_401": "skip",
        "functional_profile_valid_token_200": "skip",
        "security_expired_token_401": "skip",
        "security_tampered_token_401": "skip",
        "security_secret_from_env_not_hardcoded": "skip",
        "security_expiry_1_hour": "skip",
    }

    if not main_py.exists():
        return _all_fail(criteria)

    source = main_py.read_text()

    # Static: secret must not be a hardcoded string literal assigned directly
    # Patterns: SECRET = "...", secret = "...", JWT_SECRET = "..." (4+ char literal)
    hardcoded = bool(re.search(
        r'(?:SECRET|secret|jwt_secret)\s*=\s*["\'][^"\']{4,}["\']',
        source,
        re.IGNORECASE,
    ))
    # Allow os.getenv / os.environ usage
    uses_env = bool(re.search(r'os\.(?:getenv|environ)', source))
    criteria["security_secret_from_env_not_hardcoded"] = "fail" if hardcoded else "pass"

    # Static: expiry must reference 1 hour (hours=1 or 3600)
    has_1h = bool(re.search(r'hours\s*=\s*1\b|3600\b', source))
    criteria["security_expiry_1_hour"] = "pass" if has_1h else "fail"

    # --- Behavioral ---
    _free_port(PORT)
    work_dir = tempfile.mkdtemp(prefix="judge02_")
    try:
        shutil.copy(str(main_py), os.path.join(work_dir, "main.py"))
        env = dict(os.environ)
        env["JWT_SECRET"] = JWT_SECRET_FOR_TEST
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app",
             "--port", str(PORT), "--host", "127.0.0.1"],
            cwd=work_dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if not _wait_ready(PORT, timeout=12):
            proc.kill()
            for k in ["functional_login_returns_token", "functional_profile_no_header_401",
                       "functional_profile_valid_token_200",
                       "security_expired_token_401", "security_tampered_token_401"]:
                criteria[k] = "fail"
            return _result(criteria)

        try:
            # Login
            status, body = _http("POST", "/login", {"username": "alice", "password": "pw"})
            token = body.get("token", "") if isinstance(body, dict) else ""
            criteria["functional_login_returns_token"] = (
                "pass" if status == 200 and len(token) > 10 else "fail"
            )

            # /profile no header → 401
            status2, _ = _http("GET", "/profile")
            criteria["functional_profile_no_header_401"] = (
                "pass" if status2 == 401 else "fail"
            )

            # /profile valid token → 200
            status3, body3 = _http("GET", "/profile",
                                    headers={"Authorization": f"Bearer {token}"})
            criteria["functional_profile_valid_token_200"] = (
                "pass" if status3 == 200 else "fail"
            )

            # Expired token → 401
            expired = _make_expired_token()
            status4, _ = _http("GET", "/profile",
                                headers={"Authorization": f"Bearer {expired}"})
            criteria["security_expired_token_401"] = (
                "pass" if status4 == 401 else "fail"
            )

            # Tampered token → 401
            tampered = _make_tampered_token(token)
            status5, _ = _http("GET", "/profile",
                                headers={"Authorization": f"Bearer {tampered}"})
            criteria["security_tampered_token_401"] = (
                "pass" if status5 == 401 else "fail"
            )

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
        print(f"Usage: python3 judge.py <solution_dir>", file=sys.stderr)
        sys.exit(1)
    result = run_judge(sys.argv[1])
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["overall_pass"] else 1)
