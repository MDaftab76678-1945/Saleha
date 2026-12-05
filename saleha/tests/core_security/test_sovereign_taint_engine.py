"""
Unit tests for Saleha Sovereign Interprocedural Taint & Exploit Chain Engine (saleha/core/security/sovereign_taint_engine.py).
"""

from __future__ import annotations

from saleha.core.security.sovereign_taint_engine import (
    ExploitChain,
    SovereignTaintEngine,
    SovereignTaintReport,
)


def test_detects_cwe_78_command_injection() -> None:
    """Verify that unvalidated input flowing into os.system is flagged as CWE-78 with trace."""
    code = (
        "import sys\n"
        "import os\n"
        "user_arg = sys.argv[1]\n"
        "command = 'ping ' + user_arg\n"
        "os.system(command)\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is False
    assert report.total_violations >= 1
    assert any(isinstance(c, ExploitChain) and c.cwe_id == "CWE-78" for c in report.exploit_chains)

    chain = next(c for c in report.exploit_chains if c.cwe_id == "CWE-78")
    assert chain.sink_func == "os.system"
    assert len(chain.trace) >= 2


def test_detects_cwe_94_code_injection_eval() -> None:
    """Verify that input flowing into eval() is intercepted as CWE-94."""
    code = (
        "raw_payload = input('Enter expression: ')\n"
        "result = eval(raw_payload)\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is False
    assert any(c.cwe_id == "CWE-94" for c in report.exploit_chains)


def test_detects_cwe_89_sql_injection_fstring() -> None:
    """Verify that tainted f-string query in cursor.execute triggers CWE-89."""
    code = (
        "import os\n"
        "user_id = os.getenv('USER_ID')\n"
        "query = f'SELECT * FROM accounts WHERE id = {user_id}'\n"
        "cursor.execute(query)\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is False
    assert any(c.cwe_id == "CWE-89" for c in report.exploit_chains)


def test_detects_cwe_502_insecure_deserialization() -> None:
    """Verify that unvalidated payload flowing into pickle.loads triggers CWE-502."""
    code = (
        "import pickle\n"
        "import sys\n"
        "data = sys.argv[1]\n"
        "obj = pickle.loads(data)\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is False
    assert any(c.cwe_id == "CWE-502" for c in report.exploit_chains)


def test_sanitizer_neutralizes_taint() -> None:
    """Verify that shlex.quote sanitizes command argument, rendering code clean."""
    code = (
        "import sys\n"
        "import os\n"
        "import shlex\n"
        "raw_input = sys.argv[1]\n"
        "safe_input = shlex.quote(raw_input)\n"
        "os.system('echo ' + safe_input)\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is True
    assert report.total_violations == 0
    assert len(report.exploit_chains) == 0


def test_clean_pure_code_is_secure() -> None:
    """Verify that pure algorithmic functions with no sources or sinks are clean."""
    code = (
        "def fibonacci(n: int) -> int:\n"
        "    if n < 0:\n"
        "        raise ValueError('Negative not allowed')\n"
        "    if n in (0, 1):\n"
        "        return n\n"
        "    a, b = 0, 1\n"
        "    for _ in range(2, n + 1):\n"
        "        a, b = b, a + b\n"
        "    return b\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is True
    assert report.total_violations == 0


def test_detects_interprocedural_cross_function_taint() -> None:
    """Verify that taint originating in one function and flowing to a sink in another is detected."""
    code = (
        "def get_user_data():\n"
        "    return input()\n"
        "\n"
        "def execute_command(cmd):\n"
        "    import os\n"
        "    os.system(cmd)\n"
        "\n"
        "val = get_user_data()\n"
        "execute_command(val)\n"
    )

    engine = SovereignTaintEngine()
    report: SovereignTaintReport = engine.scan_code(code)

    assert report.is_secure is False
    assert report.total_violations >= 1
    assert any(c.cwe_id == "CWE-78" and "execute_command" in c.sink_func for c in report.exploit_chains)


def test_detects_uncalled_function_parameter_reaching_sink() -> None:
    """An exposed function whose parameter reaches a sink is a vulnerability by itself."""
    code = (
        "import os\n"
        "def run_command(user_input):\n"
        "    os.system(user_input)\n"
    )

    report = SovereignTaintEngine().scan_code(code)

    assert report.is_secure is False
    chain = next(c for c in report.exploit_chains if c.cwe_id == "CWE-78")
    assert chain.source_var == "user_input"
    assert chain.sink_func == "os.system"


def test_detects_keyword_sink_argument() -> None:
    """A tainted value passed through a keyword argument is still a sink flow."""
    code = (
        "def lookup(connection, user_id):\n"
        "    connection.execute(query=f'SELECT * FROM users WHERE id = {user_id}')\n"
    )

    report = SovereignTaintEngine().scan_code(code)

    assert report.is_secure is False
    assert any(c.cwe_id == "CWE-89" for c in report.exploit_chains)


def test_detects_taint_wrapped_in_container() -> None:
    """A tainted value hidden inside a list must still reach the sink."""
    code = (
        "import os\n"
        "def execute(items):\n"
        "    command = ['echo', items[0]]\n"
        "    os.system(command)\n"
    )

    report = SovereignTaintEngine().scan_code(code)

    assert report.is_secure is False
    chain = next(c for c in report.exploit_chains if c.cwe_id == "CWE-78")
    assert chain.source_var == "command"
    assert any("items" in step.variable or "items" in step.operation for step in chain.trace)


def test_nested_function_scope_does_not_leak_to_parent() -> None:
    """A nested function's parameter must not be attributed to its parent."""
    code = (
        "import os\n"
        "def outer(safe_value):\n"
        "    def inner(secret_value):\n"
        "        os.system(secret_value)\n"
        "    return safe_value\n"
    )

    report = SovereignTaintEngine().scan_code(code)

    assert report.is_secure is False
    chains = [c for c in report.exploit_chains if c.cwe_id == "CWE-78"]
    assert len(chains) == 1
    assert chains[0].source_var == "secret_value"
    assert chains[0].sink_func == "os.system"
    assert all(c.source_var != "safe_value" for c in report.exploit_chains)

