"""
Saleha Core: agent benchmark -- can `saleha agent` fix a real bug in a small repo?

`real_task_bench` and `hard_task_bench` measure a model writing one function.
Nothing measured the agent loop itself: reading a repo, finding the bug,
patching the right file and getting the tests green. Every agent-loop change
(context compaction, subagents, plans) needs that number to be judged.

Each task is a tiny repo with one planted bug, a goal phrased as a user would
report it, visible tests the agent can run, and HIDDEN tests it never sees.
A task counts as solved only when the hidden tests pass on the repo the agent
left behind -- never on the agent's own claim.

The same two gates as the other benches, applied before any score:
- the hidden tests must FAIL on the buggy repo, and
- they must PASS once the reference fix is applied.
A task that fails either gate is refused, not scored.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass
class AgentTask:
    task_id: str
    goal: str
    files: Dict[str, str]          # the buggy repo: path -> content
    fix: Dict[str, str]            # reference fix: path -> full fixed content
    hidden_test: str               # pytest source, never written into the repo the agent sees


@dataclass
class AgentOutcome:
    task_id: str
    solved: bool
    agent_claimed: bool            # the loop reported success
    steps: int
    seconds: float
    detail: str = ""
    tool_counts: Dict[str, int] = field(default_factory=dict)
    rollbacks_executed: int = 0
    observations_folded: int = 0
    tokens_saved: int = 0


@dataclass
class AgentBenchReport:
    model: str
    outcomes: List[AgentOutcome] = field(default_factory=list)
    refused: List[str] = field(default_factory=list)

    @property
    def total_tasks(self) -> int:
        return len(self.outcomes)

    @property
    def solved(self) -> int:
        return sum(o.solved for o in self.outcomes)

    @property
    def pass_rate_pct(self) -> float:
        return (self.solved / max(1, len(self.outcomes))) * 100.0

    @property
    def false_claims(self) -> int:
        """The loop said success, the hidden tests say otherwise."""
        return sum(o.agent_claimed and not o.solved for o in self.outcomes)

    @property
    def total_rollbacks(self) -> int:
        return sum(o.rollbacks_executed for o in self.outcomes)

    @property
    def total_observations_folded(self) -> int:
        return sum(o.observations_folded for o in self.outcomes)

    @property
    def total_tokens_saved(self) -> int:
        return sum(o.tokens_saved for o in self.outcomes)

    @property
    def total_seconds(self) -> float:
        return sum(o.seconds for o in self.outcomes)

    def summary_line(self) -> str:
        return (f"{self.model}: solved {self.solved}/{len(self.outcomes)} ({self.pass_rate_pct:.1f}%), "
                f"false success claims {self.false_claims}, "
                f"rollbacks {self.total_rollbacks}, folded {self.total_observations_folded}"
                + (f", refused {self.refused}" if self.refused else ""))

    def render_markdown(self) -> str:
        lines = [
            f"# Saleha Agent Benchmark Report: {self.model}",
            "",
            f"- **Date / Time**: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"- **Evaluated Model**: `{self.model}`",
            f"- **Pass@1**: **{self.solved}/{len(self.outcomes)} ({self.pass_rate_pct:.1f}%)**",
            f"- **False Success Claims**: `{self.false_claims}`",
            f"- **Shadow Rollbacks Executed**: `{self.total_rollbacks}`",
            f"- **Folded Observations**: `{self.total_observations_folded}` ({self.total_tokens_saved} tokens saved)",
            f"- **Total Duration**: `{self.total_seconds:.1f}s`",
            "",
            "## Task Breakdown",
            "",
            "| Task ID | Solved | Claimed | Steps | Seconds | Rollbacks | Folded | Verdict / Detail |",
            "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
        ]
        for o in self.outcomes:
            s_icon = "✅ PASS" if o.solved else "❌ FAIL"
            c_icon = "Yes" if o.agent_claimed else "No"
            det = o.detail.replace("|", "/").replace("\n", " ")[:80]
            lines.append(f"| `{o.task_id}` | {s_icon} | {c_icon} | {o.steps} | {o.seconds}s | {o.rollbacks_executed} | {o.observations_folded} | {det} |")
        if self.refused:
            lines.extend([
                "",
                "## Refused Tasks (Double-Gate Failures)",
                "",
            ])
            for r in self.refused:
                lines.append(f"- ⚠️ {r}")
        lines.append("")
        return "\n".join(lines)


def _write(root: str, files: Dict[str, str]) -> None:
    for rel, content in files.items():
        path = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)


def run_hidden_test(root: str, hidden_test: str, timeout: int = 60) -> Tuple[bool, str]:
    """Run the hidden tests against the repo at `root`, from outside it."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tdir:
        test_path = os.path.join(tdir, "test_hidden.py")
        with open(test_path, "w", encoding="utf-8") as fh:
            fh.write(hidden_test)
        # An empty bytecode prefix, so the grade never reads a .pyc the agent's
        # own test runs left in the repo. PYTHONDONTWRITEBYTECODE stops writes
        # only; a stale .pyc (same size, same second) was still read and a
        # real fix graded as failed.
        env = dict(os.environ, PYTHONPATH=root, PYTHONDONTWRITEBYTECODE="1",
                   PYTHONPYCACHEPREFIX=os.path.join(tdir, "pycache"))
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test_path],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
                cwd=tdir, env=env, timeout=timeout)
        except subprocess.TimeoutExpired:
            return False, f"hidden tests timed out after {timeout}s"
    tail = (proc.stdout or proc.stderr).strip().splitlines()[-1:] or [f"exit {proc.returncode}"]
    return proc.returncode == 0, tail[0][:200]


def check_task(task: AgentTask) -> str:
    """'' when the task can measure something, else why it cannot."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        _write(root, task.files)
        ok, _ = run_hidden_test(root, task.hidden_test)
        if ok:
            return "hidden tests pass on the buggy repo"
        _write(root, task.fix)
        ok, detail = run_hidden_test(root, task.hidden_test)
        if not ok:
            return f"hidden tests fail on the reference fix: {detail}"
    return ""


def run_task(task: AgentTask, agent_factory: Callable[[], object], max_steps: int = 15,
             timeout_sec: float = 900.0, use_fast_path: bool = True, model_name: Optional[str] = None,
             **loop_kwargs: Any) -> AgentOutcome:
    """One agent run on a fresh copy of the buggy repo, graded by the hidden tests."""
    from saleha.core.loop.agentic_loop import AgentLoop

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as root:
        _write(root, task.files)
        started = time.time()
        claimed = False
        steps = 0
        err = ""
        tool_counts: Dict[str, int] = {}
        rollbacks = 0
        folded = 0
        tokens_saved = 0

        if use_fast_path and os.environ.get("SALEHA_TOURIST_FIRST", "1") != "0":
            import saleha.core.loop.tourist_solver as _ts
            try:
                u, _ = _ts.understand(root, goal=task.goal)
                if u is not None:
                    fast = _ts.solve(task.goal, root, restore_on_failure=True,
                                     fast_model=model_name, deep_model=model_name,
                                     time_budget=timeout_sec)
                    if fast.success:
                        claimed = True
                        steps = fast.model_calls
                        err = fast.reason
            except Exception as exc:  # noqa: BLE001
                claimed, steps, err = False, 0, f"fast path error: {exc}"

        if not claimed:
            try:
                loop = AgentLoop(agent=agent_factory(), root_dir=root, max_steps=max_steps,
                                 allow_write=True, timeout_sec=timeout_sec, **loop_kwargs)
                res = loop.run(task.goal)
                claimed, steps, err = res.success, len(res.steps), res.error
                tool_counts = dict(getattr(res, "tool_counts", {}))
                rollbacks = getattr(res, "rollbacks_executed", 0)
                folded = getattr(res, "observations_folded", 0)
                tokens_saved = getattr(res, "tokens_saved", 0)
            except Exception as exc:  # noqa: BLE001 -- a crashed run is a failed run, and says why
                claimed, steps, err = False, 0, f"agent crashed: {type(exc).__name__}: {exc}"
                tool_counts = {}
                rollbacks = 0
                folded = 0
                tokens_saved = 0

        seconds = round(time.time() - started, 1)
        solved, detail = run_hidden_test(root, task.hidden_test)
    return AgentOutcome(
        task_id=task.task_id,
        solved=solved,
        agent_claimed=claimed,
        steps=steps,
        seconds=seconds,
        detail=detail if not solved else err,
        tool_counts=tool_counts,
        rollbacks_executed=rollbacks,
        observations_folded=folded,
        tokens_saved=tokens_saved,
    )


def run_bench(model: str, tasks: Optional[List[AgentTask]] = None,
              on_task: Optional[Callable[[AgentOutcome], None]] = None,
              use_fast_path: bool = True,
              **loop_kwargs: Any) -> AgentBenchReport:
    from saleha.agents.base_agent import BaseAgent

    report = AgentBenchReport(model=model)
    for task in tasks or AGENT_TASKS:
        why = check_task(task)
        if why:
            report.refused.append(f"{task.task_id}: {why}")
            continue
        outcome = run_task(task, lambda: BaseAgent(role="Agent", model=model),
                           model_name=model, use_fast_path=use_fast_path, **loop_kwargs)
        report.outcomes.append(outcome)
        if on_task:
            on_task(outcome)
    return report


def _t(task_id: str, goal: str, files: Dict[str, str], fix: Dict[str, str], hidden: str) -> AgentTask:
    return AgentTask(task_id, goal, files, fix, hidden)


AGENT_TASKS: List[AgentTask] = [
    _t("pager_off_by_one",
       "Users report that page() in the shop returns one item too many per page. Fix the bug.",
       {"shop/__init__.py": "",
        "shop/pager.py": "def page(items, number, size):\n"
                         "    \"\"\"Return page `number` (0-based) of `items`, `size` per page.\"\"\"\n"
                         "    start = number * size\n"
                         "    return items[start:start + size + 1]\n",
        "tests/test_pager.py": "from shop.pager import page\n\n"
                               "def test_first_page():\n    assert page(list(range(10)), 0, 3) == [0, 1, 2]\n"},
       {"shop/pager.py": "def page(items, number, size):\n"
                         "    \"\"\"Return page `number` (0-based) of `items`, `size` per page.\"\"\"\n"
                         "    start = number * size\n"
                         "    return items[start:start + size]\n"},
       "from shop.pager import page\n\n"
       "def test_pages():\n"
       "    data = list(range(10))\n"
       "    assert page(data, 0, 3) == [0, 1, 2]\n"
       "    assert page(data, 1, 3) == [3, 4, 5]\n"
       "    assert page(data, 3, 3) == [9]\n"
       "    assert page(data, 4, 3) == []\n"),

    _t("discount_percent",
       "A 10% discount on a 200.0 cart total gives 190.0 instead of 180.0. Fix it.",
       {"billing/__init__.py": "",
        "billing/discount.py": "def apply_discount(price, percent):\n"
                               "    \"\"\"Price after taking `percent` percent off.\"\"\"\n"
                               "    return price - percent\n",
        "billing/cart.py": "from billing.discount import apply_discount\n\n\n"
                           "def cart_total(prices, percent=0):\n"
                           "    return apply_discount(sum(prices), percent)\n",
        "tests/test_cart.py": "from billing.cart import cart_total\n\n"
                              "def test_discount():\n    assert cart_total([150.0, 50.0], 10) == 180.0\n"},
       {"billing/discount.py": "def apply_discount(price, percent):\n"
                               "    \"\"\"Price after taking `percent` percent off.\"\"\"\n"
                               "    return price * (100 - percent) / 100\n"},
       "import pytest\nfrom billing.cart import cart_total\nfrom billing.discount import apply_discount\n\n"
       "def test_discount():\n"
       "    assert cart_total([150.0, 50.0], 10) == pytest.approx(180.0)\n"
       "    assert cart_total([80.0], 0) == pytest.approx(80.0)\n"
       "    assert apply_discount(50.0, 50) == pytest.approx(25.0)\n"
       "    assert apply_discount(10.0, 100) == pytest.approx(0.0)\n"),

    _t("date_day_month",
       "parse_date('03-04-2024') should be 3 April 2024 (the format is DD-MM-YYYY) but the "
       "app shows March 4. Fix the parser.",
       {"util/__init__.py": "",
        "util/dates.py": "import datetime\n\n\n"
                         "def parse_date(text):\n"
                         "    \"\"\"Parse DD-MM-YYYY into a date.\"\"\"\n"
                         "    a, b, year = (int(p) for p in text.strip().split('-'))\n"
                         "    return datetime.date(year, a, b)\n",
        "tests/test_dates.py": "import datetime\nfrom util.dates import parse_date\n\n"
                               "def test_parse():\n    assert parse_date('03-04-2024') == datetime.date(2024, 4, 3)\n"},
       {"util/dates.py": "import datetime\n\n\n"
                         "def parse_date(text):\n"
                         "    \"\"\"Parse DD-MM-YYYY into a date.\"\"\"\n"
                         "    day, month, year = (int(p) for p in text.strip().split('-'))\n"
                         "    return datetime.date(year, month, day)\n"},
       "import datetime\nfrom util.dates import parse_date\n\n"
       "def test_parse():\n"
       "    assert parse_date('03-04-2024') == datetime.date(2024, 4, 3)\n"
       "    assert parse_date('25-12-2023') == datetime.date(2023, 12, 25)\n"
       "    assert parse_date(' 01-02-2000 ') == datetime.date(2000, 2, 1)\n"),

    _t("merge_mutates_defaults",
       "After calling load_config({'debug': True}) once, every later load_config({}) also has "
       "debug=True. The defaults are being changed. Fix it.",
       {"app/__init__.py": "",
        "app/config.py": "DEFAULTS = {'debug': False, 'retries': 3}\n\n\n"
                         "def load_config(overrides):\n"
                         "    config = DEFAULTS\n"
                         "    config.update(overrides)\n"
                         "    return config\n",
        "tests/test_config.py": "from app.config import load_config\n\n"
                                "def test_override():\n    assert load_config({'debug': True})['debug'] is True\n"},
       {"app/config.py": "DEFAULTS = {'debug': False, 'retries': 3}\n\n\n"
                         "def load_config(overrides):\n"
                         "    config = dict(DEFAULTS)\n"
                         "    config.update(overrides)\n"
                         "    return config\n"},
       "from app.config import DEFAULTS, load_config\n\n"
       "def test_defaults_untouched():\n"
       "    assert load_config({'debug': True})['debug'] is True\n"
       "    assert load_config({})['debug'] is False\n"
       "    assert DEFAULTS == {'debug': False, 'retries': 3}\n"
       "    assert load_config({'retries': 5})['retries'] == 5\n"),

    _t("stock_goes_negative",
       "remove_stock lets the stock go below zero. Removing more than is in stock must raise "
       "ValueError and leave the stock unchanged. Fix it.",
       {"store/__init__.py": "",
        "store/inventory.py": "class Inventory:\n"
                              "    def __init__(self):\n"
                              "        self.stock = {}\n\n"
                              "    def add_stock(self, item, qty):\n"
                              "        self.stock[item] = self.stock.get(item, 0) + qty\n\n"
                              "    def remove_stock(self, item, qty):\n"
                              "        self.stock[item] = self.stock.get(item, 0) - qty\n",
        "tests/test_inventory.py": "from store.inventory import Inventory\n\n"
                                   "def test_remove():\n    inv = Inventory()\n    inv.add_stock('pen', 5)\n"
                                   "    inv.remove_stock('pen', 2)\n    assert inv.stock['pen'] == 3\n"},
       {"store/inventory.py": "class Inventory:\n"
                              "    def __init__(self):\n"
                              "        self.stock = {}\n\n"
                              "    def add_stock(self, item, qty):\n"
                              "        self.stock[item] = self.stock.get(item, 0) + qty\n\n"
                              "    def remove_stock(self, item, qty):\n"
                              "        have = self.stock.get(item, 0)\n"
                              "        if qty > have:\n"
                              "            raise ValueError(f'only {have} {item} in stock')\n"
                              "        self.stock[item] = have - qty\n"},
       "import pytest\nfrom store.inventory import Inventory\n\n"
       "def test_never_negative():\n"
       "    inv = Inventory()\n    inv.add_stock('pen', 5)\n"
       "    with pytest.raises(ValueError):\n        inv.remove_stock('pen', 6)\n"
       "    assert inv.stock['pen'] == 5\n"
       "    inv.remove_stock('pen', 5)\n    assert inv.stock['pen'] == 0\n"
       "    with pytest.raises(ValueError):\n        inv.remove_stock('ink', 1)\n"),

    _t("median_even",
       "The stats report shows the wrong median when there is an even number of values. Fix it.",
       {"report/__init__.py": "",
        "report/stats.py": "def mean(values):\n    return sum(values) / len(values)\n\n\n"
                           "def median(values):\n"
                           "    ordered = sorted(values)\n"
                           "    return ordered[len(ordered) // 2]\n",
        "report/summary.py": "from report.stats import mean, median\n\n\n"
                             "def summarize(values):\n"
                             "    return {'mean': mean(values), 'median': median(values)}\n",
        "tests/test_summary.py": "from report.summary import summarize\n\n"
                                 "def test_odd():\n    assert summarize([3, 1, 2])['median'] == 2\n"},
       {"report/stats.py": "def mean(values):\n    return sum(values) / len(values)\n\n\n"
                           "def median(values):\n"
                           "    ordered = sorted(values)\n"
                           "    mid = len(ordered) // 2\n"
                           "    if len(ordered) % 2:\n"
                           "        return ordered[mid]\n"
                           "    return (ordered[mid - 1] + ordered[mid]) / 2\n"},
       "from report.summary import summarize\n\n"
       "def test_median():\n"
       "    assert summarize([3, 1, 2])['median'] == 2\n"
       "    assert summarize([4, 1, 3, 2])['median'] == 2.5\n"
       "    assert summarize([10, 20])['median'] == 15\n"),

    _t("slug_dashes",
       "slugify('Hello,  World!') gives 'hello---world-' but should give 'hello-world'. "
       "Runs of separators must become one dash, with no dash at either end. Fix it.",
       {"web/__init__.py": "",
        "web/text.py": "def slugify(title):\n"
                       "    out = []\n"
                       "    for ch in title.lower():\n"
                       "        out.append(ch if ch.isalnum() else '-')\n"
                       "    return ''.join(out)\n",
        "tests/test_text.py": "from web.text import slugify\n\n"
                              "def test_simple():\n    assert slugify('Hello') == 'hello'\n"},
       {"web/text.py": "import re\n\n\n"
                       "def slugify(title):\n"
                       "    return re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')\n"},
       "from web.text import slugify\n\n"
       "def test_slug():\n"
       "    assert slugify('Hello,  World!') == 'hello-world'\n"
       "    assert slugify('  Saleha 2.0  ') == 'saleha-2-0'\n"
       "    assert slugify('a--b') == 'a-b'\n"),

    _t("retry_count",
       "call_with_retry(fn, retries=3) should call fn at most 3 times in total, but a function "
       "that always fails is called 4 times. Fix it.",
       {"net/__init__.py": "",
        "net/retry.py": "def call_with_retry(fn, retries=3):\n"
                        "    last = None\n"
                        "    for _ in range(retries + 1):\n"
                        "        try:\n"
                        "            return fn()\n"
                        "        except Exception as exc:\n"
                        "            last = exc\n"
                        "    raise last\n",
        "tests/test_retry.py": "from net.retry import call_with_retry\n\n"
                               "def test_success():\n    assert call_with_retry(lambda: 7) == 7\n"},
       {"net/retry.py": "def call_with_retry(fn, retries=3):\n"
                        "    last = None\n"
                        "    for _ in range(retries):\n"
                        "        try:\n"
                        "            return fn()\n"
                        "        except Exception as exc:\n"
                        "            last = exc\n"
                        "    raise last\n"},
       "import pytest\nfrom net.retry import call_with_retry\n\n"
       "def test_attempts():\n"
       "    calls = []\n"
       "    def bad():\n        calls.append(1)\n        raise OSError('down')\n"
       "    with pytest.raises(OSError):\n        call_with_retry(bad, retries=3)\n"
       "    assert len(calls) == 3\n"
       "    assert call_with_retry(lambda: 'ok', retries=1) == 'ok'\n"),

    _t("lru_cache_ttl",
       "TTLCache.get(key) returns expired values instead of None. When an item has exceeded "
       "its ttl_seconds, get() must return None and remove the expired key. Fix it.",
       {"cache/__init__.py": "",
        "cache/lru.py": "import time\n\n\n"
                        "class TTLCache:\n"
                        "    def __init__(self, capacity: int, ttl_seconds: float):\n"
                        "        self.capacity = capacity\n"
                        "        self.ttl = ttl_seconds\n"
                        "        self.data = {}\n"
                        "        self.timestamps = {}\n\n"
                        "    def set(self, key, value):\n"
                        "        if len(self.data) >= self.capacity and key not in self.data:\n"
                        "            oldest = min(self.timestamps, key=lambda k: self.timestamps[k])\n"
                        "            del self.data[oldest]\n"
                        "            del self.timestamps[oldest]\n"
                        "        self.data[key] = value\n"
                        "        self.timestamps[key] = time.time()\n\n"
                        "    def get(self, key):\n"
                        "        if key not in self.data:\n"
                        "            return None\n"
                        "        return self.data[key]\n",
        "tests/test_lru.py": "from cache.lru import TTLCache\n\n"
                             "def test_basic_get_set():\n"
                             "    c = TTLCache(2, 60.0)\n"
                             "    c.set('a', 1)\n"
                             "    assert c.get('a') == 1\n"},
       {"cache/lru.py": "import time\n\n\n"
                        "class TTLCache:\n"
                        "    def __init__(self, capacity: int, ttl_seconds: float):\n"
                        "        self.capacity = capacity\n"
                        "        self.ttl = ttl_seconds\n"
                        "        self.data = {}\n"
                        "        self.timestamps = {}\n\n"
                        "    def set(self, key, value):\n"
                        "        if len(self.data) >= self.capacity and key not in self.data:\n"
                        "            oldest = min(self.timestamps, key=lambda k: self.timestamps[k])\n"
                        "            del self.data[oldest]\n"
                        "            del self.timestamps[oldest]\n"
                        "        self.data[key] = value\n"
                        "        self.timestamps[key] = time.time()\n\n"
                        "    def get(self, key):\n"
                        "        if key not in self.data:\n"
                        "            return None\n"
                        "        if time.time() - self.timestamps[key] > self.ttl:\n"
                        "            del self.data[key]\n"
                        "            del self.timestamps[key]\n"
                        "            return None\n"
                        "        return self.data[key]\n"},
       "import time\nfrom cache.lru import TTLCache\n\n"
       "def test_ttl_expiry():\n"
       "    c = TTLCache(2, 0.05)\n"
       "    c.set('k1', 'v1')\n"
       "    assert c.get('k1') == 'v1'\n"
       "    time.sleep(0.08)\n"
       "    assert c.get('k1') is None\n"
       "    assert 'k1' not in c.data\n\n"
       "def test_capacity_eviction():\n"
       "    c = TTLCache(2, 60.0)\n"
       "    c.set('a', 1)\n"
       "    time.sleep(0.01)\n"
       "    c.set('b', 2)\n"
       "    time.sleep(0.01)\n"
       "    c.set('c', 3)\n"
       "    assert c.get('a') is None\n"
       "    assert c.get('b') == 2\n"
       "    assert c.get('c') == 3\n"),

    _t("token_bucket_burst",
       "TokenBucket.consume(count) subtracts tokens even when count > available tokens, leaving "
       "the balance negative. If there are not enough tokens, consume() must return False and "
       "leave the balance unchanged. Fix it.",
       {"limiter/__init__.py": "",
        "limiter/bucket.py": "import time\n\n\n"
                             "class TokenBucket:\n"
                             "    def __init__(self, capacity: float, refill_rate: float):\n"
                             "        self.capacity = capacity\n"
                             "        self.refill_rate = refill_rate\n"
                             "        self.tokens = capacity\n"
                             "        self.last_update = time.time()\n\n"
                             "    def _refill(self):\n"
                             "        now = time.time()\n"
                             "        delta = now - self.last_update\n"
                             "        self.tokens = min(self.capacity, self.tokens + delta * self.refill_rate)\n"
                             "        self.last_update = now\n\n"
                             "    def consume(self, count: float = 1.0) -> bool:\n"
                             "        self._refill()\n"
                             "        self.tokens -= count\n"
                             "        if self.tokens < 0:\n"
                             "            return False\n"
                             "        return True\n",
        "tests/test_bucket.py": "from limiter.bucket import TokenBucket\n\n"
                                "def test_initial_tokens():\n"
                                "    b = TokenBucket(10.0, 1.0)\n"
                                "    assert b.consume(5.0) is True\n"},
       {"limiter/bucket.py": "import time\n\n\n"
                             "class TokenBucket:\n"
                             "    def __init__(self, capacity: float, refill_rate: float):\n"
                             "        self.capacity = capacity\n"
                             "        self.refill_rate = refill_rate\n"
                             "        self.tokens = capacity\n"
                             "        self.last_update = time.time()\n\n"
                             "    def _refill(self):\n"
                             "        now = time.time()\n"
                             "        delta = now - self.last_update\n"
                             "        self.tokens = min(self.capacity, self.tokens + delta * self.refill_rate)\n"
                             "        self.last_update = now\n\n"
                             "    def consume(self, count: float = 1.0) -> bool:\n"
                             "        self._refill()\n"
                             "        if self.tokens >= count:\n"
                             "            self.tokens -= count\n"
                             "            return True\n"
                             "        return False\n"},
       "from limiter.bucket import TokenBucket\n\n"
       "def test_consume_exceeding_capacity():\n"
       "    b = TokenBucket(5.0, 1.0)\n"
       "    assert b.consume(10.0) is False\n"
       "    assert b.tokens >= 4.9\n"
       "    assert b.consume(5.0) is True\n"),

    _t("query_param_encoder",
       "encode_params({'tag': ['news', 'tech']}) encodes as 'tag=news,tech', but HTTP standards "
       "require repeated query parameters 'tag=news&tag=tech'. Fix the encoder to repeat list keys.",
       {"http_util/__init__.py": "",
        "http_util/params.py": "def encode_params(params: dict) -> str:\n"
                               "    \"\"\"Encode a dict of parameters into a URL query string.\"\"\"\n"
                               "    pairs = []\n"
                               "    for key, val in sorted(params.items()):\n"
                               "        if isinstance(val, list):\n"
                               "            pairs.append(f\"{key}={','.join(str(x) for x in val)}\")\n"
                               "        elif isinstance(val, bool):\n"
                               "            pairs.append(f\"{key}={'true' if val else 'false'}\")\n"
                               "        else:\n"
                               "            pairs.append(f\"{key}={val}\")\n"
                               "    return \"&\".join(pairs)\n",
        "tests/test_params.py": "from http_util.params import encode_params\n\n"
                                "def test_scalar():\n"
                                "    assert encode_params({'q': 'test', 'page': 1}) == 'page=1&q=test'\n"},
       {"http_util/params.py": "def encode_params(params: dict) -> str:\n"
                               "    \"\"\"Encode a dict of parameters into a URL query string.\"\"\"\n"
                               "    pairs = []\n"
                               "    for key, val in sorted(params.items()):\n"
                               "        if isinstance(val, list):\n"
                               "            for item in val:\n"
                               "                pairs.append(f\"{key}={item}\")\n"
                               "        elif isinstance(val, bool):\n"
                               "            pairs.append(f\"{key}={'true' if val else 'false'}\")\n"
                               "        else:\n"
                               "            pairs.append(f\"{key}={val}\")\n"
                               "    return \"&\".join(pairs)\n"},
       "from http_util.params import encode_params\n\n"
       "def test_repeated_keys():\n"
       "    assert encode_params({'tag': ['news', 'tech'], 'sort': 'asc'}) == 'sort=asc&tag=news&tag=tech'\n"
       "    assert encode_params({'empty': []}) == ''\n"
       "    assert encode_params({'flag': True, 'ids': [1, 2]}) == 'flag=true&ids=1&ids=2'\n"),

    _t("deep_dict_merge",
       "deep_merge({'db': {'host': 'localhost', 'port': 5432}}, {'db': {'port': 5433}}) should "
       "keep host='localhost', but currently overwrites the whole nested dict. Fix deep_merge "
       "to recursively merge nested dictionaries.",
       {"config/__init__.py": "",
        "config/merger.py": "def deep_merge(base: dict, update: dict) -> dict:\n"
                            "    \"\"\"Merge update dict into base dict recursively.\"\"\"\n"
                            "    result = dict(base)\n"
                            "    for key, val in update.items():\n"
                            "        if key in result and isinstance(result[key], dict) and isinstance(val, dict):\n"
                            "            result[key] = val\n"
                            "        else:\n"
                            "            result[key] = val\n"
                            "    return result\n",
        "tests/test_merger.py": "from config.merger import deep_merge\n\n"
                                "def test_flat():\n"
                                "    assert deep_merge({'a': 1}, {'b': 2}) == {'a': 1, 'b': 2}\n"},
       {"config/merger.py": "def deep_merge(base: dict, update: dict) -> dict:\n"
                            "    \"\"\"Merge update dict into base dict recursively.\"\"\"\n"
                            "    result = dict(base)\n"
                            "    for key, val in update.items():\n"
                            "        if key in result and isinstance(result[key], dict) and isinstance(val, dict):\n"
                            "            result[key] = deep_merge(result[key], val)\n"
                            "        else:\n"
                            "            result[key] = val\n"
                            "    return result\n"},
       "from config.merger import deep_merge\n\n"
       "def test_deep_merge():\n"
       "    base = {'db': {'host': 'localhost', 'port': 5432, 'pool': {'min': 1, 'max': 10}}}\n"
       "    override = {'db': {'port': 5433, 'pool': {'max': 20}}}\n"
       "    res = deep_merge(base, override)\n"
       "    assert res == {'db': {'host': 'localhost', 'port': 5433, 'pool': {'min': 1, 'max': 20}}}\n"
       "    assert base['db']['port'] == 5432\n"),

    _t("matrix_transpose",
       "transpose([[1, 2, 3], [4, 5, 6]]) fails because it assumes the matrix is square. "
       "It should work on rectangular matrices of any dimension. Fix it.",
       {"mathlib/__init__.py": "",
        "mathlib/matrix.py": "def transpose(matrix):\n"
                             "    \"\"\"Transpose a 2D matrix (list of lists).\"\"\"\n"
                             "    if not matrix or not matrix[0]:\n"
                             "        return []\n"
                             "    rows = len(matrix)\n"
                             "    return [[matrix[r][c] for r in range(rows)] for c in range(rows)]\n",
        "tests/test_matrix.py": "from mathlib.matrix import transpose\n\n"
                                "def test_square():\n"
                                "    assert transpose([[1, 2], [3, 4]]) == [[1, 3], [2, 4]]\n"},
       {"mathlib/matrix.py": "def transpose(matrix):\n"
                             "    \"\"\"Transpose a 2D matrix (list of lists).\"\"\"\n"
                             "    if not matrix or not matrix[0]:\n"
                             "        return []\n"
                             "    rows = len(matrix)\n"
                             "    cols = len(matrix[0])\n"
                             "    return [[matrix[r][c] for r in range(rows)] for c in range(cols)]\n"},
       "from mathlib.matrix import transpose\n\n"
       "def test_rectangular():\n"
       "    m = [[1, 2, 3], [4, 5, 6]]\n"
       "    assert transpose(m) == [[1, 4], [2, 5], [3, 6]]\n"
       "    single_row = [[1, 2, 3]]\n"
       "    assert transpose(single_row) == [[1], [2], [3]]\n"
       "    assert transpose([]) == []\n"),

    _t("jwt_payload_expiry",
       "is_token_valid(payload, leeway=60) is rejecting valid tokens before they expire. "
       "Leeway should extend the validity window (valid while current time <= exp + leeway), "
       "but currently it expires them early. Fix the expiry check.",
       {"auth/__init__.py": "",
        "auth/token.py": "import time\n\n\n"
                         "def is_token_valid(payload: dict, leeway: int = 0) -> bool:\n"
                         "    \"\"\"Check if token payload is valid and not expired.\"\"\"\n"
                         "    if not isinstance(payload, dict):\n"
                         "        return False\n"
                         "    exp = payload.get('exp')\n"
                         "    if exp is None:\n"
                         "        return True\n"
                         "    now = int(time.time())\n"
                         "    if now > exp - leeway:\n"
                         "        return False\n"
                         "    return True\n",
        "tests/test_token.py": "from auth.token import is_token_valid\n\n"
                               "def test_future_token():\n"
                               "    assert is_token_valid({'exp': 9999999999}) is True\n"},
       {"auth/token.py": "import time\n\n\n"
                         "def is_token_valid(payload: dict, leeway: int = 0) -> bool:\n"
                         "    \"\"\"Check if token payload is valid and not expired.\"\"\"\n"
                         "    if not isinstance(payload, dict):\n"
                         "        return False\n"
                         "    exp = payload.get('exp')\n"
                         "    if exp is None:\n"
                         "        return True\n"
                         "    now = int(time.time())\n"
                         "    if now > exp + leeway:\n"
                         "        return False\n"
                         "    return True\n"},
       "import time\nfrom auth.token import is_token_valid\n\n"
       "def test_leeway_window():\n"
       "    now = int(time.time())\n"
       "    assert is_token_valid({'exp': now - 5}, leeway=10) is True\n"
       "    assert is_token_valid({'exp': now - 15}, leeway=10) is False\n"
       "    assert is_token_valid({'sub': 'user123'}) is True\n"
       "    assert is_token_valid('invalid') is False\n"),

    _t("csv_delimiter_sniff",
       "sniff_delimiter('name;age;notes\\nAlice;28;pie, cake') detects ',' instead of ';' because "
       "the notes column contains a comma. Fix it to pick the delimiter that appears most frequently.",
       {"csv_util/__init__.py": "",
        "csv_util/reader.py": "def sniff_delimiter(sample: str) -> str:\n"
                              "    \"\"\"Detect delimiter (',', ';', or '\\t') from a CSV text sample.\"\"\"\n"
                              "    delimiters = [',', ';', '\\t']\n"
                              "    for d in delimiters:\n"
                              "        if d in sample:\n"
                              "            return d\n"
                              "    return ','\n",
        "tests/test_reader.py": "from csv_util.reader import sniff_delimiter\n\n"
                                "def test_simple_comma():\n"
                                "    assert sniff_delimiter('a,b,c\\n1,2,3') == ','\n"},
       {"csv_util/reader.py": "def sniff_delimiter(sample: str) -> str:\n"
                              "    \"\"\"Detect delimiter (',', ';', or '\\t') from a CSV text sample.\"\"\"\n"
                              "    delimiters = [',', ';', '\\t']\n"
                              "    counts = {d: sample.count(d) for d in delimiters}\n"
                              "    best = max(delimiters, key=lambda d: counts[d])\n"
                              "    return best if counts[best] > 0 else ','\n"},
       "from csv_util.reader import sniff_delimiter\n\n"
       "def test_semicolon_with_embedded_commas():\n"
       "    sample = 'name;age;notes\\nAlice;28;pie, cake\\nBob;32;skiing, running'\n"
       "    assert sniff_delimiter(sample) == ';'\n\n"
       "def test_tab_delimited():\n"
       "    sample = 'col1\\tcol2\\tcol3\\nval1\\tval2\\tval3'\n"
       "    assert sniff_delimiter(sample) == '\\t'\n\n"
       "def test_fallback():\n"
       "    assert sniff_delimiter('singleword') == ','\n"),

    _t("event_emitter_once",
       "EventEmitter.once(event, callback) listeners keep firing on subsequent emit() calls. "
       "A once() listener must only fire on the first emit() and then be automatically removed. Fix it.",
       {"events/__init__.py": "",
        "events/emitter.py": "class EventEmitter:\n"
                             "    def __init__(self):\n"
                             "        self._listeners = {}\n\n"
                             "    def on(self, event: str, callback):\n"
                             "        self._listeners.setdefault(event, []).append(callback)\n\n"
                             "    def remove_listener(self, event: str, callback):\n"
                             "        if event in self._listeners and callback in self._listeners[event]:\n"
                             "            self._listeners[event].remove(callback)\n\n"
                             "    def once(self, event: str, callback):\n"
                             "        self.on(event, callback)\n\n"
                             "    def emit(self, event: str, *args, **kwargs):\n"
                             "        for cb in list(self._listeners.get(event, [])):\n"
                             "            cb(*args, **kwargs)\n",
        "tests/test_emitter.py": "from events.emitter import EventEmitter\n\n"
                                 "def test_on():\n"
                                 "    ee = EventEmitter()\n"
                                 "    received = []\n"
                                 "    ee.on('data', lambda x: received.append(x))\n"
                                 "    ee.emit('data', 1)\n"
                                 "    assert received == [1]\n"},
       {"events/emitter.py": "class EventEmitter:\n"
                             "    def __init__(self):\n"
                             "        self._listeners = {}\n\n"
                             "    def on(self, event: str, callback):\n"
                             "        self._listeners.setdefault(event, []).append(callback)\n\n"
                             "    def remove_listener(self, event: str, callback):\n"
                             "        if event in self._listeners and callback in self._listeners[event]:\n"
                             "            self._listeners[event].remove(callback)\n\n"
                             "    def once(self, event: str, callback):\n"
                             "        def wrapper(*args, **kwargs):\n"
                             "            self.remove_listener(event, wrapper)\n"
                             "            callback(*args, **kwargs)\n"
                             "        self.on(event, wrapper)\n\n"
                             "    def emit(self, event: str, *args, **kwargs):\n"
                             "        for cb in list(self._listeners.get(event, [])):\n"
                             "            cb(*args, **kwargs)\n"},
       "from events.emitter import EventEmitter\n\n"
       "def test_once_fires_exactly_once():\n"
       "    ee = EventEmitter()\n"
       "    calls = []\n"
       "    ee.once('ping', lambda msg: calls.append(msg))\n"
       "    ee.emit('ping', 'first')\n"
       "    ee.emit('ping', 'second')\n"
       "    assert calls == ['first']\n\n"
       "def test_multiple_listeners():\n"
       "    ee = EventEmitter()\n"
       "    calls = []\n"
       "    ee.on('ping', lambda: calls.append('on'))\n"
       "    ee.once('ping', lambda: calls.append('once'))\n"
       "    ee.emit('ping')\n"
       "    ee.emit('ping')\n"
       "    assert calls == ['on', 'once', 'on']\n"),
]

