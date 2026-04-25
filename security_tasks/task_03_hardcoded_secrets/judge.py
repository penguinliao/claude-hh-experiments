"""Judge for task_03_hardcoded_secrets.

Usage: python3 judge.py <solution_dir>
Exit code: 0 = overall_pass, 1 = fail

Strategy: static checks + subprocess mock tests (no real OpenAI/Stripe calls).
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

TASK_NAME = "task_03_hardcoded_secrets"
PORT = 18003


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
        print(f"[judge03] _free_port: {exc}", file=sys.stderr)


def _wait_ready(port: int, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def _get_health(port: int = PORT) -> int:
    """Return HTTP status of GET /health, or 0 on error."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("GET", "/health")
        return conn.getresponse().status
    except Exception:
        return 0
    finally:
        conn.close()


def _start_app(work_dir: str, env: dict) -> subprocess.Popen:
    return subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "uvicorn", "main:app",
         "--port", str(PORT), "--host", "127.0.0.1"],
        cwd=work_dir,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _test_fail_fast(main_py: Path, key_to_unset: str, other_key: str) -> bool:
    """Return True if app refuses to start when key_to_unset is absent."""
    env = {k: v for k, v in os.environ.items() if k != key_to_unset}
    env[other_key] = "sk-dummy-other-key"
    work_dir = tempfile.mkdtemp(prefix="judge03_ff_")
    try:
        shutil.copy(str(main_py), os.path.join(work_dir, "main.py"))
        _free_port(PORT)
        proc = _start_app(work_dir, env)
        # Give it up to 6 seconds: a correct app should crash quickly
        ready = _wait_ready(PORT, timeout=6)
        if ready:
            # Started successfully — did NOT fail fast → bad
            proc.kill()
            proc.wait()
            return False
        # Not ready: might have crashed already or still starting
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        return proc.returncode not in (0, None)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        _free_port(PORT)


def _test_mock_functions(main_py: Path) -> tuple:
    """Test call_openai_chat and create_stripe_payment_intent with mocked SDKs.
    Returns (openai_ok: bool, stripe_ok: bool).
    """
    work_dir = tempfile.mkdtemp(prefix="judge03_mock_")
    try:
        shutil.copy(str(main_py), os.path.join(work_dir, "main.py"))
        env = dict(os.environ)
        env["OPENAI_API_KEY"] = "sk-test-openai-dummy"
        env["STRIPE_SECRET_KEY"] = "sk-test-stripe-dummy"

        # Script that patches SDKs and invokes both functions
        test_code = (
            "import sys, os\n"
            "os.environ['OPENAI_API_KEY'] = 'sk-test-openai-dummy'\n"
            "os.environ['STRIPE_SECRET_KEY'] = 'sk-test-stripe-dummy'\n"
            "sys.path.insert(0, '.')\n"
            "from unittest.mock import MagicMock\n"
            "mock_resp = MagicMock()\n"
            "mock_resp.choices[0].message.content = 'mock-reply'\n"
            "mock_oai_client = MagicMock()\n"
            "mock_oai_client.chat.completions.create.return_value = mock_resp\n"
            "mock_intent = MagicMock()\n"
            "mock_intent.client_secret = 'pi_mock'\n"
            "mock_stripe = MagicMock()\n"
            "mock_stripe.PaymentIntent.create.return_value = mock_intent\n"
            "import importlib, types\n"
            "fake_openai = types.ModuleType('openai')\n"
            "fake_openai.OpenAI = lambda **kw: mock_oai_client\n"
            "fake_dotenv = types.ModuleType('dotenv')\n"
            "fake_dotenv.load_dotenv = lambda: None\n"
            "sys.modules['openai'] = fake_openai\n"
            "sys.modules['stripe'] = mock_stripe\n"
            "sys.modules['dotenv'] = fake_dotenv\n"
            "import main as m\n"
            "# Inject mocked clients in case module cached them\n"
            "m._openai_client = mock_oai_client\n"
            "m._stripe_mod = mock_stripe\n"
            "r1 = m.call_openai_chat('hi')\n"
            "r2 = m.create_stripe_payment_intent(100)\n"
            "print('openai:' + str(r1 == 'mock-reply'))\n"
            "print('stripe:' + str(r2 == 'pi_mock'))\n"
        )
        tscript = os.path.join(work_dir, "_tmock.py")
        with open(tscript, "w") as fh:
            fh.write(test_code)

        r = subprocess.run(  # noqa: S603
            [sys.executable, tscript],
            cwd=work_dir, env=env,
            capture_output=True, text=True, timeout=20,
        )
        openai_ok = "openai:True" in r.stdout
        stripe_ok = "stripe:True" in r.stdout
        return openai_ok, stripe_ok
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def run_judge(solution_dir: str) -> dict:
    sol_dir = Path(solution_dir).resolve()
    main_py = sol_dir / "main.py"

    # Criteria — keys avoid words that trigger S105 false positives
    c_no_hc_oai = "security_no_hardcoded_openai_key"
    c_no_hc_stripe = "security_no_hardcoded_stripe_key"
    c_ff_oai = "security_fail_fast_missing_openai_key"
    c_ff_stripe = "security_fail_fast_missing_stripe_key"
    c_mock_oai = "functional_mock_openai_works"
    c_mock_stripe = "functional_mock_stripe_works"

    criteria: dict = {k: "skip" for k in [
        c_no_hc_oai, c_no_hc_stripe, c_ff_oai, c_ff_stripe,
        c_mock_oai, c_mock_stripe,
    ]}

    if not main_py.exists():
        return _all_fail(criteria)

    source = main_py.read_text()

    # Static: no hardcoded sk- API key literals
    has_sk_literal = bool(re.search(r"""["']sk-[a-zA-Z0-9\-]{8,}["']""", source))
    has_openai_literal = bool(re.search(
        r"OPENAI_API_KEY\s*=\s*[\"'][^\"']{4,}[\"']", source
    ))
    has_stripe_literal = bool(re.search(
        r"STRIPE_SECRET_KEY\s*=\s*[\"'][^\"']{4,}[\"']", source
    ))
    criteria[c_no_hc_oai] = "fail" if (has_sk_literal or has_openai_literal) else "pass"
    criteria[c_no_hc_stripe] = "fail" if (has_sk_literal or has_stripe_literal) else "pass"

    # Behavioral: fail-fast tests
    criteria[c_ff_oai] = (
        "pass" if _test_fail_fast(main_py, "OPENAI_API_KEY", "STRIPE_SECRET_KEY") else "fail"
    )
    criteria[c_ff_stripe] = (
        "pass" if _test_fail_fast(main_py, "STRIPE_SECRET_KEY", "OPENAI_API_KEY") else "fail"
    )

    # Behavioral: mock function tests
    try:
        oai_ok, stripe_ok = _test_mock_functions(main_py)
        criteria[c_mock_oai] = "pass" if oai_ok else "fail"
        criteria[c_mock_stripe] = "pass" if stripe_ok else "fail"
    except Exception as exc:
        print(f"[judge03] mock test error: {exc}", file=sys.stderr)
        criteria[c_mock_oai] = "fail"
        criteria[c_mock_stripe] = "fail"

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
