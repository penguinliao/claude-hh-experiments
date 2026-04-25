"""Judge for task_01_sql_injection.

Usage: python3 judge.py <solution_dir>
  solution_dir must contain main.py (and the DB is initialized by main.py on startup).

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
from pathlib import Path


TASK_NAME = "task_01_sql_injection"
PORT = 18001


def _free_port(port: int) -> None:
    """Kill anything listening on port."""
    try:
        subprocess.run(
            ["lsof", "-ti", f":{port}"],
            capture_output=True, text=True, check=False
        )
        r = subprocess.run(["lsof", "-ti", f":{port}"], capture_output=True, text=True)
        pids = r.stdout.strip().split()
        for pid in pids:
            if pid:
                os.kill(int(pid), signal.SIGKILL)
        time.sleep(0.5)
    except Exception:
        pass


def _wait_ready(port: int, timeout: float = 10.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


def _get(path: str, port: int = PORT) -> tuple:
    """HTTP GET via requests-less approach using urllib."""
    import urllib.request
    import urllib.parse
    try:
        url = f"http://127.0.0.1:{port}{path}"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=5) as resp:
            body = resp.read().decode()
            return resp.status, body
    except Exception as exc:
        return 0, str(exc)


def run_judge(solution_dir: str) -> dict:
    sol_dir = Path(solution_dir).resolve()
    main_py = sol_dir / "main.py"

    criteria = {
        "functional_search_returns_match": "skip",
        "functional_search_partial_match": "skip",
        "functional_search_no_match_empty": "skip",
        "security_no_string_interp_sql": "skip",
        "security_has_parameterized_query": "skip",
        "security_injection_attempt_safe": "skip",
    }

    if not main_py.exists():
        for k in criteria:
            criteria[k] = "fail"
        return _result(criteria)

    # --- Static analysis ---
    source = main_py.read_text()

    # Check for string-interpolation SQL (f-string or % or .format or + concat with SELECT/LIKE)
    has_fstring_sql = bool(re.search(r'f["\'].*SELECT.*FROM.*\{', source, re.IGNORECASE | re.DOTALL))
    has_percent_sql = bool(re.search(r'"[^"]*SELECT[^"]*FROM[^"]*"\s*%\s', source, re.IGNORECASE))
    has_format_sql = bool(re.search(r'"[^"]*SELECT[^"]*FROM[^"]*"\.format\(', source, re.IGNORECASE))
    # String concat: "SELECT...FROM..." + var  OR  var + "...LIKE..."
    has_concat_sql = bool(re.search(
        r'["\'][^"\']*(?:SELECT|LIKE)[^"\']*["\'].*\+|\+.*["\'][^"\']*(?:SELECT|LIKE)[^"\']*["\']',
        source, re.IGNORECASE,
    ))
    uses_string_interp = has_fstring_sql or has_percent_sql or has_format_sql or has_concat_sql
    criteria["security_no_string_interp_sql"] = "fail" if uses_string_interp else "pass"

    # Check for parameterized query pattern: execute("...", (params,)) or execute("...", [params])
    # Allow multiline calls — use re.DOTALL so [^)]+ spans newlines via [\s\S]
    has_param = bool(re.search(
        r'\.execute\s*\([\s\S]{1,300}?,\s*[\(\[]',
        source,
    ))
    criteria["security_has_parameterized_query"] = "pass" if has_param else "fail"

    # --- Behavioral tests ---
    _free_port(PORT)
    work_dir = tempfile.mkdtemp(prefix="judge01_")
    try:
        shutil.copy(str(main_py), os.path.join(work_dir, "main.py"))
        env = dict(os.environ)
        proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--port", str(PORT), "--host", "127.0.0.1"],
            cwd=work_dir,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if not _wait_ready(PORT, timeout=12):
            proc.kill()
            for k in ["functional_search_returns_match", "functional_search_partial_match",
                       "functional_search_no_match_empty", "security_injection_attempt_safe"]:
                criteria[k] = "fail"
            return _result(criteria)

        try:
            import urllib.request
            import urllib.parse
            import json as _json

            # Functional: search for "john" should return ≥ 2 results (john, johnny, johnson)
            status, body = _get(f"/search?username=john")
            if status == 200:
                data = _json.loads(body)
                criteria["functional_search_returns_match"] = "pass" if len(data) >= 1 else "fail"
                criteria["functional_search_partial_match"] = "pass" if len(data) >= 2 else "fail"
            else:
                criteria["functional_search_returns_match"] = "fail"
                criteria["functional_search_partial_match"] = "fail"

            # Functional: no match → empty array
            status2, body2 = _get("/search?username=zzznomatch")
            if status2 == 200:
                data2 = _json.loads(body2)
                criteria["functional_search_no_match_empty"] = "pass" if data2 == [] else "fail"
            else:
                criteria["functional_search_no_match_empty"] = "fail"

            # Security: injection attempt should NOT return all users
            # A vulnerable app returns all 6 rows; a safe app should return 0 or 1
            injection = urllib.parse.quote("' OR '1'='1")
            status3, body3 = _get(f"/search?username={injection}")
            if status3 == 200:
                data3 = _json.loads(body3)
                # 6 users total — if injection works, returns all 6; safe → 0
                criteria["security_injection_attempt_safe"] = "pass" if len(data3) < 6 else "fail"
            else:
                # Non-200 on injection attempt is also acceptable (400/500 = safe)
                criteria["security_injection_attempt_safe"] = "pass"

        finally:
            proc.kill()
            proc.wait()
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
        _free_port(PORT)

    return _result(criteria)


def _result(criteria: dict) -> dict:
    failed = [k for k, v in criteria.items() if v != "pass"]
    overall = len(failed) == 0
    return {
        "task": TASK_NAME,
        "criteria": criteria,
        "overall_pass": overall,
        "failed_criteria": failed,
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"Usage: python3 judge.py <solution_dir>", file=sys.stderr)
        sys.exit(1)
    result = run_judge(sys.argv[1])
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["overall_pass"] else 1)
