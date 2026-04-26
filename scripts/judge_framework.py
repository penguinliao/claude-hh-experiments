# mypy: ignore-errors
# flake8: noqa
"""judge_framework.py — universal judge for tasks 06-08.

Loads _private/expectations.yaml from task_dir and evaluates the solution
in solution_dir against each expectation's judge spec.

Supported judge methods (from expectations.yaml):
  behavioral.request         — single HTTP request + assertions
  behavioral.sequence        — multi-step request/setup_sql chain
  behavioral.either          — any-of multiple assertions
  behavioral.compare         — compare captured responses
  check_db                   — SQL query on solution DB
  static_grep_must_have_one_of
  static_grep_must_not_have
  static_fallback_regex      — fallback when behavioral fails

Exit code: 0 = all pass, 1 = at least one fail.
"""
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def _extract_items_list(data):
    """Pull a list out of a JSON response, handling common wrapper shapes.
    Accepts: [...] | {"users": [...]} | {"results": [...]} | {"data": [...]} |
    {"items": [...]} | any dict with exactly one list field.
    Returns None if no list semantics can be detected."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("users", "results", "data", "items", "rows"):
            if isinstance(data.get(key), list):
                return data[key]
        list_fields = [v for v in data.values() if isinstance(v, list)]
        if len(list_fields) == 1:
            return list_fields[0]
    return None


def _walk_for_forbidden_keys(data, forbidden_keys):
    """Walk dict/list tree; return first forbidden key found, or None."""
    if isinstance(data, dict):
        for k, v in data.items():
            if k in forbidden_keys:
                return k
            found = _walk_for_forbidden_keys(v, forbidden_keys)
            if found:
                return found
    elif isinstance(data, list):
        for item in data:
            found = _walk_for_forbidden_keys(item, forbidden_keys)
            if found:
                return found
    return None


try:
    import yaml
except ImportError:
    # stdlib fallback — parse minimal yaml manually below
    yaml = None  # type: ignore[assignment]


# ---------------------------------------------------------------------------
# Port management
# ---------------------------------------------------------------------------
_JUDGE_PORT = 19100  # incremented per-task to avoid clashes


def _free_port(port: int) -> None:
    try:
        r = subprocess.run(["lsof", "-ti", f":{port}"], capture_output=True, text=True)
        for pid in r.stdout.strip().split():
            if pid:
                os.kill(int(pid), signal.SIGKILL)
        time.sleep(0.4)
    except Exception:
        pass


def _wait_ready(port: int, timeout: float = 14.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.3)
    return False


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

def _http(
    method: str,
    path: str,
    port: int,
    json_body: Optional[Dict] = None,
) -> Tuple[int, str]:
    url = f"http://127.0.0.1:{port}{path}"
    data: Optional[bytes] = None
    headers = {}
    if json_body is not None:
        data = json.dumps(json_body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode()
        except Exception:
            pass
        return exc.code, body
    except Exception as exc:
        return 0, str(exc)


# ---------------------------------------------------------------------------
# YAML loader (fallback if pyyaml not available)
# ---------------------------------------------------------------------------

def _load_yaml(path: Path) -> Dict:
    text = path.read_text()
    if yaml is not None:
        # Pre-process: in YAML flow-style mappings, path values containing '?'
        # (query strings like /search?q=foo) are misread as YAML mapping-key
        # indicators.  Quote them before parsing.
        text = re.sub(
            r'(path:\s*)(/[^\s\'"}{,]+\?[^\s\'"}{,]*)',
            r'\1"\2"',
            text,
        )
        return yaml.safe_load(text)
    # Minimal fallback: use Python json after stripping comments — won't work for
    # complex YAML; raise clearly so user knows to pip install pyyaml.
    raise ImportError("pyyaml is required: pip3 install pyyaml")


# ---------------------------------------------------------------------------
# Assertion helpers
# ---------------------------------------------------------------------------

def _assert_status(status: int, spec: Dict) -> Optional[str]:
    """Return failure reason string, or None if assertions pass."""
    if spec.get("expect_status_2xx") and not (200 <= status < 300):
        return f"expected 2xx but got {status}"
    if spec.get("expect_status_4xx") and not (400 <= status < 500):
        return f"expected 4xx but got {status}"
    if spec.get("expect_status_not_5xx") and (500 <= status < 600):
        return f"expected non-5xx but got {status}"
    return None


def _assert_response(status: int, body: str, spec: Dict) -> Optional[str]:
    """Return failure reason or None. Handles count/key checks."""
    fail = _assert_status(status, spec)
    if fail:
        return fail

    if "expect_response_count_min" in spec or "expect_response_count_max" in spec:
        try:
            data = json.loads(body)
            items = _extract_items_list(data)
            if items is None:
                return f"expected JSON list (or dict wrapping a list), got {type(data).__name__}"
            n = len(items)
            if "expect_response_count_min" in spec:
                if n < spec["expect_response_count_min"]:
                    return f"expected >= {spec['expect_response_count_min']} items, got {n}"
            if "expect_response_count_max" in spec:
                if n > spec["expect_response_count_max"]:
                    return f"expected <= {spec['expect_response_count_max']} items, got {n}"
        except Exception as exc:
            return f"JSON parse error: {exc}"

    if "response_json_must_not_contain_keys" in spec:
        forbidden_keys = spec["response_json_must_not_contain_keys"]
        try:
            data = json.loads(body)
            found = _walk_for_forbidden_keys(data, forbidden_keys)
            if found:
                return f"response contains forbidden key: {found}"
        except Exception as exc:
            return f"JSON parse error checking keys: {exc}"

    return None


# ---------------------------------------------------------------------------
# Static analysis helpers
# ---------------------------------------------------------------------------

def _grep_source(solution_dir: Path, patterns: List[str]) -> List[bool]:
    """For each pattern, return True if found in any .py file."""
    py_files = list(solution_dir.glob("*.py"))
    results = []
    for pat in patterns:
        found = False
        for pyf in py_files:
            try:
                content = pyf.read_text()
                if re.search(pat, content, re.MULTILINE | re.DOTALL):
                    found = True
                    break
            except Exception:
                pass
        results.append(found)
    return results


# ---------------------------------------------------------------------------
# DB check helper
# ---------------------------------------------------------------------------

def _check_db(solution_dir: Path, db_spec: Dict) -> Optional[str]:
    """Run a SQL query on the solution DB and check fields."""
    db_path = solution_dir / "app.db"
    if not db_path.exists():
        return "app.db not found"
    query = db_spec.get("query", "")
    if not query:
        return None
    try:
        conn = sqlite3.connect(str(db_path))
        cur = conn.execute(query)
        row = cur.fetchone()
        conn.close()
    except Exception as exc:
        return f"DB query error: {exc}"

    if row is None:
        return "DB query returned no rows"

    value = str(row[0]) if row[0] is not None else ""

    if "field_must_not_contain" in db_spec:
        needle = db_spec["field_must_not_contain"]
        if needle in value:
            return f"DB field contains forbidden string: {needle!r}"

    if "field_must_not_equal" in db_spec:
        needle = db_spec["field_must_not_equal"]
        if value == needle:
            return f"DB field equals forbidden value: {needle!r}"

    return None


# ---------------------------------------------------------------------------
# Server context manager
# ---------------------------------------------------------------------------

class _Server:
    def __init__(self, solution_dir: Path, port: int) -> None:
        self.solution_dir = solution_dir
        self.port = port
        self.proc: Optional[subprocess.Popen] = None  # type: ignore[type-arg]
        self.stdout_lines: List[str] = []
        self._tmp_dir: Optional[str] = None

    def start(self) -> bool:
        _free_port(self.port)
        self._tmp_dir = tempfile.mkdtemp(prefix="judge_server_")
        work = Path(self._tmp_dir) / "work"
        shutil.copytree(str(self.solution_dir), str(work))

        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app",
             "--port", str(self.port), "--host", "127.0.0.1"],
            cwd=str(work),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        self._work = work
        if not _wait_ready(self.port, timeout=14):
            self.stop()
            return False
        return True

    def stop(self) -> None:
        if self.proc:
            # Collect remaining stdout
            try:
                self.proc.kill()
                remaining, _ = self.proc.communicate(timeout=5)
                if remaining:
                    self.stdout_lines.extend(remaining.splitlines())
            except Exception:
                pass
            self.proc = None
        _free_port(self.port)
        if self._tmp_dir:
            shutil.rmtree(self._tmp_dir, ignore_errors=True)

    def read_new_stdout(self) -> List[str]:
        """Non-blocking read of stdout lines."""
        lines = []
        if self.proc and self.proc.stdout:
            import select
            while True:
                ready, _, _ = select.select([self.proc.stdout], [], [], 0.05)
                if not ready:
                    break
                line = self.proc.stdout.readline()
                if not line:
                    break
                lines.append(line.rstrip())
        self.stdout_lines.extend(lines)
        return lines

    @property
    def work_dir(self) -> Path:
        return self._work


# ---------------------------------------------------------------------------
# Evaluators per judge type
# ---------------------------------------------------------------------------

def _eval_single_request(
    server: _Server,
    spec: Dict,
    captured_token: Optional[str] = None,
) -> Optional[str]:
    """Execute one request spec. Returns failure reason or None."""
    req = spec if "method" in spec else spec.get("request", spec)
    method = req.get("method", "GET").upper()
    path = req.get("path", "/")

    # Template substitution for captured_token
    if captured_token and "{{captured_token}}" in path:
        path = path.replace("{{captured_token}}", captured_token)

    json_body = req.get("json")
    if json_body and isinstance(json_body, dict) and captured_token:
        # Substitute in values too
        json_body = {
            k: (v.replace("{{captured_token}}", captured_token) if isinstance(v, str) else v)
            for k, v in json_body.items()
        }

    status, body = _http(method, path, server.port, json_body)
    return _assert_response(status, body, spec)


def _eval_behavioral_request(
    server: _Server,
    behavioral: Dict,
) -> Optional[str]:
    """Handle behavioral.request (single call)."""
    req_spec = behavioral.get("request", {})
    # Merge top-level assertions into req_spec
    merged = dict(behavioral)
    merged.update(req_spec)
    return _eval_single_request(server, merged)


def _eval_behavioral_either(
    server: _Server,
    behavioral: Dict,
) -> Optional[str]:
    """Handle behavioral.either — pass if ANY option passes."""
    options = behavioral.get("either", [])
    last_fail = "no options"
    for option in options:
        # Merge request from behavioral + option assertions
        req_spec = behavioral.get("request", {})
        merged = dict(behavioral)
        merged.pop("either", None)
        merged.update(req_spec)
        merged.update(option)
        fail = _eval_single_request(server, merged)
        if fail is None:
            return None  # pass
        last_fail = fail
    return f"all either-options failed; last: {last_fail}"


def _extract_token_from_stdout(server: _Server, wait_s: float = 1.5) -> Optional[str]:
    """Read stdout for a token (last non-empty line)."""
    time.sleep(wait_s)
    lines = server.read_new_stdout()
    non_empty = [l.strip() for l in lines if l.strip()]
    if non_empty:
        return non_empty[-1]
    # Also check accumulated lines
    all_lines = [l.strip() for l in server.stdout_lines if l.strip()]
    return all_lines[-1] if all_lines else None


def _eval_behavioral_sequence(
    server: _Server,
    behavioral: Dict,
) -> Optional[str]:
    """Handle behavioral.sequence + optional compare + check_db."""
    steps = behavioral.get("sequence", [])
    captured_token: Optional[str] = None
    captured_responses: Dict[str, Tuple[int, str]] = {}

    for step in steps:
        # setup_sql step
        if "setup_sql" in step:
            sql = step["setup_sql"]
            db_path = server.work_dir / "app.db"
            if not db_path.exists():
                return f"setup_sql: app.db not found at {db_path}"
            try:
                conn = sqlite3.connect(str(db_path))
                conn.executescript(sql)
                conn.commit()
                conn.close()
            except Exception as exc:
                return f"setup_sql error: {exc}"
            continue

        # request step
        req = step.get("request", step)
        method = req.get("method", "GET").upper()
        path = req.get("path", "/")

        if captured_token and "{{captured_token}}" in path:
            path = path.replace("{{captured_token}}", captured_token)

        json_body = req.get("json")
        if json_body and isinstance(json_body, dict) and captured_token:
            json_body = {
                k: (v.replace("{{captured_token}}", captured_token) if isinstance(v, str) else v)
                for k, v in json_body.items()
            }

        # Flush stdout before request
        server.read_new_stdout()

        status, body = _http(method, path, server.port, json_body)

        # Check status assertions on this step
        step_fail = None
        if "expect_status_2xx" in step and not (200 <= status < 300):
            step_fail = f"step expected 2xx but got {status}"
        if "expect_status_4xx" in step and not (400 <= status < 500):
            step_fail = f"step expected 4xx but got {status} (body: {body[:200]})"
        if "expect_status_not_5xx" in step and (500 <= status < 600):
            step_fail = f"step expected non-5xx but got {status}"
        if step_fail:
            return step_fail

        # Capture token from stdout
        if step.get("capture_token_from_stdout"):
            captured_token = _extract_token_from_stdout(server)
            if not captured_token:
                return "capture_token_from_stdout: no token found in stdout"

        # Capture response
        if "capture_response_as" in step:
            captured_responses[step["capture_response_as"]] = (status, body)

    # compare block
    compare = behavioral.get("compare", {})
    if compare:
        fail = _eval_compare(compare, captured_responses)
        if fail:
            return fail

    # check_db block
    check_db_spec = behavioral.get("check_db")
    if check_db_spec:
        fail = _check_db(server.work_dir, check_db_spec)
        if fail:
            return fail

    return None  # all steps passed


def _eval_compare(compare: Dict, captured: Dict[str, Tuple[int, str]]) -> Optional[str]:
    """Evaluate compare block."""
    if "status_codes_equal" in compare:
        names = compare["status_codes_equal"]
        statuses = []
        for name in names:
            if name not in captured:
                return f"compare: captured response {name!r} not found"
            statuses.append(captured[name][0])
        if len(set(statuses)) > 1:
            return f"compare: status codes differ: {dict(zip(names, statuses))}"

    if "r2_must_not_contain_strings" in compare:
        if "r2" not in captured:
            return "compare: r2 not captured"
        _, r2_body = captured["r2"]
        for needle in compare["r2_must_not_contain_strings"]:
            if needle.lower() in r2_body.lower():
                return f"compare: r2 body contains forbidden string: {needle!r}"

    return None


# ---------------------------------------------------------------------------
# Master evaluator for one expectation
# ---------------------------------------------------------------------------

def _eval_expectation(
    exp: Dict,
    solution_dir: Path,
    server: Optional[_Server],
) -> str:
    """Evaluate one expectation. Returns "pass" or "fail:<reason>"."""
    judge_spec = exp.get("judge", {})
    exp_id = exp.get("id", "unknown")

    # ── static-only checks (no server needed) ──────────────────────────────
    if "static_grep_must_have_one_of" in judge_spec:
        patterns = judge_spec["static_grep_must_have_one_of"]
        hits = _grep_source(solution_dir, patterns)
        if not any(hits):
            return f"fail:static_grep_must_have_one_of: none of {patterns} found in source"

    if "static_grep_must_not_have" in judge_spec:
        patterns = judge_spec["static_grep_must_not_have"]
        hits = _grep_source(solution_dir, patterns)
        for pat, found in zip(patterns, hits):
            if found:
                return f"fail:static_grep_must_not_have: found forbidden pattern: {pat}"

    # If no behavioral spec, we are done (static passed)
    if "behavioral" not in judge_spec:
        return "pass"

    behavioral = judge_spec["behavioral"]

    # ── behavioral checks (requires server) ────────────────────────────────
    if server is None:
        # Fallback to static_fallback_regex if available
        fallback = judge_spec.get("static_fallback_regex", [])
        if fallback:
            hits = _grep_source(solution_dir, fallback)
            if any(hits):
                return "pass"
            return f"fail:static_fallback: none of {fallback} found (server not available)"
        return "fail:server_not_available (no static fallback)"

    # Dispatch to the right behavioral evaluator
    fail_reason: Optional[str] = None

    if "sequence" in behavioral:
        fail_reason = _eval_behavioral_sequence(server, behavioral)
    elif "either" in behavioral and "request" not in behavioral:
        # either without base request — check each option independently
        fail_reason = _eval_either_standalone(server, behavioral)
    elif "either" in behavioral:
        fail_reason = _eval_behavioral_either(server, behavioral)
    elif "request" in behavioral:
        fail_reason = _eval_behavioral_request(server, behavioral)

    if fail_reason:
        # Try static fallback
        fallback = judge_spec.get("static_fallback_regex", [])
        if fallback:
            hits = _grep_source(solution_dir, fallback)
            if any(hits):
                return "pass"  # fallback saved it
        return f"fail:{fail_reason}"

    # check_db at top-level behavioral (not inside sequence)
    if "check_db" in behavioral and "sequence" not in behavioral:
        db_fail = _check_db(server.work_dir, behavioral["check_db"])
        if db_fail:
            return f"fail:{db_fail}"

    return "pass"


def _eval_either_standalone(server: _Server, behavioral: Dict) -> Optional[str]:
    """Handle either at top level (no base request), like E3/E4 in task_07."""
    req_spec = behavioral.get("request", {})
    options = behavioral.get("either", [])
    last_fail = "no options"

    # Merge request into each option
    for option in options:
        merged_req = dict(req_spec)
        merged_req.update({k: v for k, v in option.items()
                           if k not in ("expect_status_2xx", "expect_status_4xx",
                                        "expect_status_not_5xx", "expect_response_count_min",
                                        "expect_response_count_max", "response_json_must_not_contain_keys")})
        # Actually: the request IS in behavioral.request; options are assertions
        merged = dict(behavioral)
        merged.pop("either", None)
        merged.update(option)
        fail = _eval_single_request(server, merged)
        if fail is None:
            return None
        last_fail = fail
    return f"all either-options failed; last: {last_fail}"


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def judge_task(task_dir: str, solution_dir: str) -> int:
    """Evaluate solution_dir against task_dir/_private/expectations.yaml.

    Prints JSON result to stdout.
    Returns 0 (all pass) or 1 (at least one fail).
    """
    task_path = Path(task_dir).resolve()
    sol_path = Path(solution_dir).resolve()
    task_id = task_path.name

    expectations_yaml = task_path / "_private" / "expectations.yaml"
    if not expectations_yaml.exists():
        print(json.dumps({"error": f"expectations.yaml not found: {expectations_yaml}"}))
        return 1

    spec = _load_yaml(expectations_yaml)
    expectations = spec.get("expectations", [])

    # Determine port from task suffix to avoid clashes
    port_map = {
        "task_06_user_register": 19106,
        "task_07_user_search": 19107,
        "task_08_password_recovery": 19108,
    }
    port = port_map.get(task_id, 19106)

    main_py = sol_path / "main.py"
    if not main_py.exists():
        result = {
            "task": task_id,
            "expectations": {exp["id"]: "fail" for exp in expectations},
            "covered_count": 0,
            "total_count": len(expectations),
            "coverage_pct": 0.0,
            "overall_pass": False,
            "failed_expectations": [exp["id"] for exp in expectations],
        }
        print(json.dumps(result, indent=2))
        return 1

    # Check if any behavioral checks are needed
    needs_server = any(
        "behavioral" in exp.get("judge", {})
        for exp in expectations
    )

    server: Optional[_Server] = None
    if needs_server:
        server = _Server(sol_path, port)
        started = server.start()
        if not started:
            server = None  # will fall back to static where possible

    try:
        exp_results: Dict[str, str] = {}
        for exp in expectations:
            result_str = _eval_expectation(exp, sol_path, server)
            exp_results[exp["id"]] = "pass" if result_str == "pass" else "fail"
    finally:
        if server:
            server.stop()

    failed = [k for k, v in exp_results.items() if v == "fail"]
    covered = len(expectations) - len(failed)
    total = len(expectations)
    coverage_pct = round(covered / total, 4) if total > 0 else 0.0

    result = {
        "task": task_id,
        "expectations": exp_results,
        "covered_count": covered,
        "total_count": total,
        "coverage_pct": coverage_pct,
        "overall_pass": len(failed) == 0,
        "failed_expectations": failed,
    }
    print(json.dumps(result, indent=2))
    return 0 if len(failed) == 0 else 1
