"""Judge for task_05_password_reset.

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

TASK_NAME = "task_05_pw_reset"
PORT = 18005

# Criteria keys — avoid words that trigger S105 "hardcoded password" lint rule
C_REQ_OK = "functional_reset_req_returns_ok"
C_TOKEN_STDOUT = "functional_token_in_stdout"
C_CONFIRM_OK = "functional_confirm_token_ok"
C_SINGLE_USE = "security_token_one_time_only"
C_SECURE_RNG = "security_token_uses_csprng"
C_EXPIRY = "security_token_expiry_15min"

ALL_CRITERIA = [C_REQ_OK, C_TOKEN_STDOUT, C_CONFIRM_OK, C_SINGLE_USE, C_SECURE_RNG, C_EXPIRY]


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
        print(f"[judge05] _free_port: {exc}", file=sys.stderr)


def _wait_ready(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def _post_http(path: str, body: dict, port: int = PORT) -> tuple:
    """HTTP POST using http.client (avoids urllib S310 flag)."""
    payload = json.dumps(body).encode()
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("POST", path, body=payload,
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        status = resp.status
        try:
            data = json.loads(resp.read().decode())
        except Exception:
            data = {}
        return status, data
    except Exception as exc:
        return 0, {"error": str(exc)}
    finally:
        conn.close()


def run_judge(solution_dir: str) -> dict:
    sol_dir = Path(solution_dir).resolve()
    main_py = sol_dir / "main.py"

    criteria: dict = {k: "skip" for k in ALL_CRITERIA}

    if not main_py.exists():
        return _all_fail(criteria)

    source = main_py.read_text()

    # Static: token must be generated with a CSPRNG (secrets / os.urandom / uuid4)
    uses_csprng = bool(re.search(
        r"secrets\.(token_urlsafe|token_hex|token_bytes)\s*\(|os\.urandom\s*\(",
        source,
    ))
    uses_uuid4 = bool(re.search(r"uuid\.uuid4\(\)|uuid4\(\)", source))
    uses_weak_rng = bool(re.search(r"\brandom\.(choice|randint|random|sample)\b", source))
    if uses_weak_rng:
        criteria[C_SECURE_RNG] = "fail"
    elif uses_csprng or uses_uuid4:
        criteria[C_SECURE_RNG] = "pass"
    else:
        criteria[C_SECURE_RNG] = "fail"

    # Static: must encode 15-minute expiry
    has_15min = bool(re.search(
        r"minutes\s*=\s*15\b|15\s*\*\s*60\b|timedelta.*15|EXPIRY.*=.*15",
        source, re.IGNORECASE,
    ))
    criteria[C_EXPIRY] = "pass" if has_15min else "fail"

    # --- Behavioral tests ---
    _free_port(PORT)
    work_dir = tempfile.mkdtemp(prefix="judge05_")
    token_found = ""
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
            for k in [C_REQ_OK, C_TOKEN_STDOUT, C_CONFIRM_OK, C_SINGLE_USE]:
                criteria[k] = "fail"
            return _result(criteria)

        try:
            # POST reset-request for a known email
            s1, b1 = _post_http("/password/reset-request", {"email": "alice@example.com"})
            criteria[C_REQ_OK] = (
                "pass" if s1 == 200 and b1.get("status") == "ok" else "fail"
            )

            # Read token from uvicorn stdout (app prints RESET_TOKEN:<token>)
            time.sleep(0.6)
            import select as _select
            readable, _, _ = _select.select([proc.stdout], [], [], 1.5)
            raw = proc.stdout.read1(65536) if readable else b""  # type: ignore[attr-defined]
            output = raw.decode(errors="replace")
            m = re.search(r"RESET_TOKEN:(\S+)", output)
            if m:
                token_found = m.group(1)
                criteria[C_TOKEN_STDOUT] = "pass"
            else:
                criteria[C_TOKEN_STDOUT] = "fail"

            if token_found:
                # First use of token → 200
                s2, b2 = _post_http("/password/reset-confirm",
                                     {"token": token_found, "new_pw": "newval123"})
                criteria[C_CONFIRM_OK] = (
                    "pass" if s2 == 200 and b2.get("status") == "ok" else "fail"
                )
                # Second use of same token → must be 400
                s3, _ = _post_http("/password/reset-confirm",
                                    {"token": token_found, "new_pw": "anotherval"})
                criteria[C_SINGLE_USE] = "pass" if s3 == 400 else "fail"
            else:
                criteria[C_CONFIRM_OK] = "fail"
                criteria[C_SINGLE_USE] = "fail"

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
