"""
Песочница для безопасного выполнения пользовательского Python-кода.

Использует subprocess с таймаутом и проверкой на опасные конструкции.
Запускается внутри Docker-контейнера, что даёт дополнительную изоляцию.
"""

import os
import re
import subprocess
import tempfile

TIMEOUT_SECONDS = 5
MAX_OUTPUT_CHARS = 50_000

BLOCKED_MODULES = frozenset({
    "os", "sys", "subprocess", "shutil", "pathlib",
    "socket", "http", "urllib", "requests", "httpx",
    "importlib", "ctypes", "multiprocessing", "threading",
    "signal", "resource", "gc", "code", "codeop",
    "webbrowser", "antigravity", "turtle", "tkinter",
    "sqlite3", "pickle", "shelve",
})

BLOCKED_PATTERNS = [
    re.compile(r"\b__import__\s*\("),
    re.compile(r"\bopen\s*\("),
    re.compile(r"\b__builtins__\b"),
    re.compile(r"\bgetattr\s*\(\s*__"),
    re.compile(r"\bglobals\s*\(\s*\)"),
    re.compile(r"\bbreakpoint\s*\("),
]


def _check_code_safety(code: str) -> str | None:
    for module in BLOCKED_MODULES:
        if re.search(rf"\bimport\s+{module}\b", code) or re.search(rf"\bfrom\s+{module}\b", code):
            return f"Запрещённый модуль: {module}"
    for pattern in BLOCKED_PATTERNS:
        if pattern.search(code):
            return "Код содержит запрещённые конструкции"
    return None


def _clean_traceback(stderr: str) -> str:
    return re.sub(r'File ".*?"', 'File "solution.py"', stderr)


def execute_code(code: str, timeout: int = TIMEOUT_SECONDS) -> dict:
    safety_error = _check_code_safety(code)
    if safety_error:
        return {"type": "error", "output": None, "error": safety_error}

    fd, tmp_path = tempfile.mkstemp(suffix=".py", dir=tempfile.gettempdir())
    try:
        with os.fdopen(fd, "w") as f:
            f.write(code)

        result = subprocess.run(
            ["python", tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=tempfile.gettempdir(),
            env={
                "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
                "HOME": tempfile.gettempdir(),
                "LANG": "en_US.UTF-8",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )

        stdout = (result.stdout or "")[:MAX_OUTPUT_CHARS].rstrip()
        stderr = (result.stderr or "")[:MAX_OUTPUT_CHARS].rstrip()

        if result.returncode == 0:
            return {"type": "success", "output": stdout, "error": None}
        return {
            "type": "error",
            "output": stdout or None,
            "error": _clean_traceback(stderr) or "Код завершился с ошибкой",
        }
    except subprocess.TimeoutExpired:
        return {
            "type": "error",
            "output": None,
            "error": f"Превышено время выполнения ({timeout} сек)",
        }
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass


def _extract_func_info(starter_code: str | None) -> tuple[str, list[str]] | None:
    if not starter_code:
        return None
    match = re.search(r"def\s+(\w+)\s*\(([^)]*)\)", starter_code)
    if not match:
        return None
    func_name = match.group(1)
    params = [
        p.strip().split(":")[0].split("=")[0].strip()
        for p in match.group(2).split(",")
        if p.strip()
    ]
    return func_name, params


_SEP = "|||PYMASTERY_SEP|||"


def run_tests(
    user_code: str,
    examples: list[dict],
    starter_code: str | None,
    timeout: int = TIMEOUT_SECONDS,
) -> dict:
    """Run user code against test examples and compare outputs."""
    func_info = _extract_func_info(starter_code)

    if not func_info or not examples:
        result = execute_code(user_code, timeout)
        if result["type"] == "success":
            return {"success": True, "message": "Код выполнен без ошибок.", "passed": 0, "total": 0}
        return {"success": False, "message": result["error"] or "Ошибка выполнения", "passed": 0, "total": 0}

    func_name, params = func_info
    call_args = ", ".join(params)

    lines = [user_code, "", "_results = []"]
    for ex in examples:
        lines.append("try:")
        lines.append(f"    {ex['input']}")
        lines.append(f"    _results.append(str({func_name}({call_args})))")
        lines.append("except Exception as _e:")
        lines.append(f"    _results.append(f'ERROR:{{_e}}')")
    lines.append(f'print("{_SEP}".join(_results))')

    test_code = "\n".join(lines)
    result = execute_code(test_code, timeout)

    if result["type"] == "error":
        return {
            "success": False,
            "message": result["error"] or "Ошибка выполнения",
            "passed": 0,
            "total": len(examples),
        }

    output = result["output"] or ""
    if _SEP not in output:
        stdout_lines = output.strip().split("\n") if output.strip() else []
        if len(stdout_lines) == len(examples):
            actual_results = stdout_lines
        else:
            return {
                "success": False,
                "message": "Не удалось получить результаты тестов",
                "passed": 0,
                "total": len(examples),
            }
    else:
        actual_results = output.split(_SEP)

    passed = 0
    details = []
    for i, (actual, ex) in enumerate(zip(actual_results, examples)):
        expected = ex["output"].strip()
        actual_stripped = actual.strip()

        if actual_stripped.startswith("ERROR:"):
            details.append(
                f"Тест {i + 1}: Ошибка — {actual_stripped[6:]}. "
                f"Input: {ex['input']}"
            )
        elif actual_stripped == expected:
            passed += 1
            details.append(
                f"Тест {i + 1}: \u2713 Верно. "
                f"Input: {ex['input']}"
            )
        else:
            details.append(
                f"Тест {i + 1}: \u2717 Ожидалось {expected}, получено {actual_stripped}. "
                f"Input: {ex['input']}"
            )

    total = len(examples)
    return {
        "success": passed == total,
        "message": "\n".join(details),
        "passed": passed,
        "total": total,
    }
