"""Crystal Core v1.0 -- Verifiable Self-Crystallization & Portable Verified Rule Exchange.

A tiny, zero-external-dependency primitive:
  Solve once with a proposer -> verify with a real oracle -> crystallize into a
  parametric template (Tier A) and localized deterministic repair lemmas (Tier B1)
  -> gate promotion on unseen disjoint probe parameters (Tier C)
  -> export/import content-addressed `.crystal.json` bundles verified locally before trust.

Includes all five static-audit fixes from the Gemini review:
1. `record_lemma_fail` retires only after >= 3 failures and fail_count > pass_count.
2. Proper SystemVerilog width interpolation (`{w}'d0`, `{w}'d1`) in formal counter harness.
3. `read_verilog -sv -formal` in SymbiYosys scripts.
4. Dynamic BMC `depth {d + 6}` and `==` equality in formal FIFO harness.
5. Unsigned 32-bit hex constant `32'h9E3779B1` in parity testbench.

Works natively on Windows with the real Python subprocess oracle (zero need for
iverilog/sby/link.exe); also supports `sv` and `rust` oracles when toolchains exist.
"""

from __future__ import annotations

import dataclasses
import difflib
import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

PARAM_RE = re.compile(r"@@([A-Z0-9_]+)@@")
CODE_BLOCK_RE = re.compile(r"```(?:[a-zA-Z0-9_+-]+)?\s*\n(.*?)```", re.DOTALL)
CRYSTAL_BUNDLE_VERSION = 1


@dataclasses.dataclass
class TaskSpec:
    task_id: str
    lang: str  # "python", "sv", or "rust"
    family: str
    contract_version: int
    port_schema: str
    params: Dict[str, int]
    probe_params: List[Dict[str, int]]
    prompt: str
    make_harness: Callable[[Dict[str, int]], str]
    make_formal: Optional[Callable[[Dict[str, int]], Tuple[str, str]]] = None

    def sig_hash(self) -> str:
        raw = f"{self.lang}|{self.family}|v{self.contract_version}|{self.port_schema}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclasses.dataclass
class OracleResult:
    passed: bool
    err_sig: str
    mce: str
    elapsed_ms: float
    sby_ran: bool = False
    sby_passed: bool = False


@dataclasses.dataclass
class RuleEntry:
    sig_hash: str
    lang: str
    family: str
    template: str
    status: str
    pass_count: int
    fail_count: int


@dataclasses.dataclass
class RepairLemma:
    lemma_id: int
    lang: str
    err_sig: str
    patch_json: str
    status: str
    pass_count: int
    fail_count: int


@dataclasses.dataclass
class TaskRecord:
    task_id: str
    lang: str
    family: str
    is_novel: bool
    tier: str  # "TIER_A_HIT", "CEGIS_PASS", "FAIL", "SKIPPED_NO_ORACLE"
    passed: bool
    llm_calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    oracle_ms: float
    llm_ms: float
    false_promotion: bool
    promoted_new_rule: bool
    cegis_rounds: int
    tier_b1_fixes: int
    b1_lemmas_learned: int
    sby_ran: bool
    sby_passed: bool
    last_err_sig: str


def check_toolchains() -> Dict[str, Optional[str]]:
    return {
        "python": sys.executable,
        "iverilog": shutil.which("iverilog"),
        "vvp": shutil.which("vvp"),
        "sby": shutil.which("sby"),
        "rustc": shutil.which("rustc"),
    }


def extract_code(text: str) -> str:
    match = CODE_BLOCK_RE.search(text)
    if match:
        return match.group(1).strip() + "\n"
    return text.strip() + "\n"


def render_template(template: str, params: Dict[str, int]) -> Optional[str]:
    """Substitutes @@KEY@@ safely without clashing with Python/SV/Rust braces or '$'."""
    out = template
    for key, val in params.items():
        out = out.replace(f"@@{key}@@", str(val))
    if PARAM_RE.search(out):
        return None
    return out


def _normalize_sig(text: str) -> str:
    cleaned = re.sub(r"[A-Za-z]:\\[^\s:]+|/tmp/[^\s:]+", "<TMP>", text)
    cleaned = re.sub(r"\b\d+\b", "<N>", cleaned)
    return hashlib.sha1(cleaned[:240].encode("utf-8")).hexdigest()[:10]


def make_python_mce(stderr: str, stdout: str) -> Tuple[str, str]:
    combined = (stderr + "\n" + stdout).strip()
    exc_match = re.search(r"([A-Za-z_][A-Za-z0-9_]*(?:Error|Exception)):[^\n]*", combined)
    lines = [
        ln.strip()
        for ln in combined.splitlines()
        if any(k in ln for k in ("Error", "Exception", "AssertionError", "Traceback", "assert"))
    ]
    mce = "\n".join(lines[-5:])[:600] if lines else combined[-600:]
    if exc_match:
        return exc_match.group(1), mce or exc_match.group(0)
    return _normalize_sig(mce or "py_fail"), mce or "Unknown Python oracle failure."


def make_sv_mce(stderr: str, stdout: str) -> Tuple[str, str]:
    lines = [
        ln.strip()
        for ln in (stderr + "\n" + stdout).splitlines()
        if any(k in ln for k in ("error", "Error", "syntax", "Unable to bind", "__ORACLE_FAIL__", "warning:"))
    ]
    if not lines:
        fallback = (stderr + "\n" + stdout).strip()
        mce = fallback[:600] if fallback else "Unknown Verilog compilation or simulation failure."
        return _normalize_sig(mce), mce
    hard = [ln for ln in lines if not ln.startswith("warning:") and "warning:" not in ln[:24]]
    picked = (hard or lines)[:6]
    mce = "\n".join(picked)[:600]
    return _normalize_sig(picked[0]), mce


def make_sby_mce(stderr: str, stdout: str) -> Tuple[str, str]:
    combined = stderr + "\n" + stdout
    lines = [
        ln.strip()
        for ln in combined.splitlines()
        if any(k in ln for k in ("Assert failed", "ERROR", "syntax error", "counterexample", "step "))
    ]
    picked = lines[:6] if lines else combined.strip().splitlines()[-6:]
    mce = ("[SymbiYosys Formal Failure]\n" + "\n".join(picked))[:600]
    anchor = next(
        (ln for ln in picked if "Assert failed" in ln or "ERROR" in ln),
        picked[0] if picked else "sby_fail",
    )
    return "SBY_" + _normalize_sig(anchor), mce


def make_rust_mce(stderr: str, stdout: str) -> Tuple[str, str]:
    combined = stderr + "\n" + stdout
    code_match = re.search(r"error\[(E\d{4})\]:[^\n]*", combined)
    lines = [
        ln.strip()
        for ln in combined.splitlines()
        if any(k in ln for k in ("error", "panicked at", "left:", "right:", "assertion", "FAILED"))
    ]
    mce = "\n".join(lines[:6])[:600] if lines else combined.strip()[:600]
    if code_match:
        return code_match.group(1), mce or code_match.group(0)
    return _normalize_sig(mce or "rust_fail"), mce or "Unknown rustc or test failure."


# ---------------------------------------------------------------------------
# Fixed SystemVerilog Formal & Simulation Helpers (Gemini Dry-Run Fixes)
# ---------------------------------------------------------------------------


def sv_parity_tb(p: Dict[str, int]) -> str:
    w = p["WIDTH"]
    return f"""`timescale 1ns/1ps
module tb;
    logic [{w - 1}:0] data_in;
    logic parity_out;
    parity_gen dut(.data_in(data_in), .parity_out(parity_out));
    integer i;
    initial begin
        for (i = 0; i < 16; i = i + 1) begin
            data_in = i * 32'h9E3779B1;
            #1;
            if (parity_out !== (^data_in)) begin
                $display("__ORACLE_FAIL__ w={w} d=%0h got=%b exp=%b", data_in, parity_out, ^data_in);
                $finish;
            end
        end
        data_in = {{{w}{{1'b1}}}}; #1;
        if (parity_out !== (^data_in)) begin $display("__ORACLE_FAIL__ all1"); $finish; end
        $display("__ORACLE_PASS__");
        $finish;
    end
endmodule
"""


def sv_counter_formal(p: Dict[str, int]) -> Tuple[str, str]:
    w = p["WIDTH"]
    formal_sv = f"""module formal_top (
    input wire clk,
    input wire rst_n,
    input wire en
);
    wire [{w - 1}:0] count;
    up_counter dut(.clk(clk), .rst_n(rst_n), .en(en), .count(count));

    reg f_past_valid = 1'b0;
    always @(posedge clk)
        f_past_valid <= 1'b1;

    always @(posedge clk) begin
        if (!f_past_valid) begin
            assume (!rst_n);
        end else if (!$past(rst_n)) begin
            p_reset_zero: assert (count == {w}'d0);
        end else if ($past(en)) begin
            p_inc_mod: assert (count == ($past(count) + {w}'d1));
        end else begin
            p_hold: assert (count == $past(count));
        end
    end
endmodule
"""
    sby_cfg = """[options]
mode bmc
depth 16

[engines]
smtbmc

[script]
read_verilog -sv -formal dut.sv
read_verilog -sv -formal formal_top.sv
prep -top formal_top

[files]
dut.sv
formal_top.sv
"""
    return formal_sv, sby_cfg


def sv_fifo_formal(p: Dict[str, int]) -> Tuple[str, str]:
    w, d = p["WIDTH"], p["DEPTH"]
    formal_sv = f"""module formal_top (
    input wire clk,
    input wire rst_n,
    input wire wr_en,
    input wire [{w - 1}:0] wr_data,
    input wire rd_en
);
    wire [{w - 1}:0] rd_data;
    wire full;
    wire empty;
    sync_fifo dut(.clk(clk), .rst_n(rst_n), .wr_en(wr_en), .wr_data(wr_data),
                  .rd_en(rd_en), .rd_data(rd_data), .full(full), .empty(empty));

    reg [{w - 1}:0] ref_mem [0:{d - 1}];
    integer ref_wptr = 0;
    integer ref_rptr = 0;
    integer ref_cnt = 0;
    reg [{w - 1}:0] ref_rdata = {w}'d0;
    reg ref_has_read = 1'b0;
    reg f_past_valid = 1'b0;
    always @(posedge clk)
        f_past_valid <= 1'b1;

    wire do_wr = wr_en && !full;
    wire do_rd = rd_en && !empty;
    always @(posedge clk) begin
        if (!f_past_valid) assume (!rst_n);
        assume (!(wr_en && rd_en && full));
        if (!rst_n) begin
            ref_wptr <= 0; ref_rptr <= 0; ref_cnt <= 0; ref_has_read <= 1'b0;
        end else begin
            if (do_wr) begin
                ref_mem[ref_wptr] <= wr_data;
                ref_wptr <= (ref_wptr + 1 == {d}) ? 0 : (ref_wptr + 1);
            end
            if (do_rd) begin
                ref_rdata <= ref_mem[ref_rptr];
                ref_rptr <= (ref_rptr + 1 == {d}) ? 0 : (ref_rptr + 1);
                ref_has_read <= 1'b1;
            end
            case ({{do_wr, do_rd}})
                2'b10: ref_cnt <= ref_cnt + 1;
                2'b01: ref_cnt <= ref_cnt - 1;
                default: ref_cnt <= ref_cnt;
            endcase
        end
        if (f_past_valid) begin
            p_flags_mutex: assert (!(full && empty));
            p_full_exact:  assert (full == (ref_cnt == {d}));
            p_empty_exact: assert (empty == (ref_cnt == 0));
            if (ref_has_read) p_data_order: assert (rd_data == ref_rdata);
        end
    end
endmodule
"""
    sby_cfg = f"""[options]
mode bmc
depth {d + 6}

[engines]
smtbmc

[script]
read_verilog -sv -formal dut.sv
read_verilog -sv -formal formal_top.sv
prep -top formal_top

[files]
dut.sv
formal_top.sv
"""
    return formal_sv, sby_cfg


# ---------------------------------------------------------------------------
# Multi-Language Real Execution Oracles (Python, SV/SymbiYosys, Rust)
# ---------------------------------------------------------------------------


def run_sby_oracle(
    code: str,
    task: TaskSpec,
    params: Dict[str, int],
    require_sby: bool = False,
) -> Tuple[bool, str, str, float, bool]:
    if task.make_formal is None:
        return True, "", "", 0.0, False
    t0 = time.perf_counter()
    if not shutil.which("sby"):
        if require_sby:
            return False, "NO_SBY", "sby not found in PATH (--require-sby enabled).", 0.0, False
        return True, "", "", 0.0, False

    formal_sv, sby_cfg = task.make_formal(params)
    try:
        with tempfile.TemporaryDirectory(prefix="crystal_sby_") as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "dut.sv").write_text(code, encoding="utf-8")
            (tmp_path / "formal_top.sv").write_text(formal_sv, encoding="utf-8")
            (tmp_path / "task.sby").write_text(sby_cfg, encoding="utf-8")
            proc = subprocess.run(
                ["sby", "-f", "task.sby"],
                cwd=str(tmp_path),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                shell=False,
                timeout=25,
            )
            elapsed = (time.perf_counter() - t0) * 1000.0
            combined = proc.stdout + "\n" + proc.stderr
            if proc.returncode == 0 and "DONE (PASS" in combined:
                return True, "", "", elapsed, True
            sig, mce = make_sby_mce(proc.stderr, proc.stdout)
            return False, sig, mce, elapsed, True
    except subprocess.TimeoutExpired:
        return (
            False,
            "SBY_TIMEOUT",
            "[SymbiYosys Formal Failure] BMC timed out (25s).",
            (time.perf_counter() - t0) * 1000.0,
            True,
        )


def _run_python_oracle(code: str, harness: str, tmp_path: Path, t0: float) -> OracleResult:
    script = tmp_path / "check.py"
    script.write_text(code + "\n\n" + harness + "\n", encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, "-I", str(script)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    elapsed = (time.perf_counter() - t0) * 1000.0
    if proc.returncode == 0:
        return OracleResult(True, "", "", elapsed)
    sig, mce = make_python_mce(proc.stderr, proc.stdout)
    return OracleResult(False, sig, mce, elapsed)


def _run_sv_oracle(code: str, task: TaskSpec, params: Dict[str, int], tmp_path: Path, t0: float, require_sby: bool) -> OracleResult:
    if not (shutil.which("iverilog") and shutil.which("vvp")):
        return OracleResult(False, "NO_IVERILOG", "iverilog/vvp not found in PATH", 0.0)
    dut_file = tmp_path / "dut.sv"
    tb_file = tmp_path / "tb.sv"
    sim_bin = tmp_path / "sim.vvp"
    dut_file.write_text(code, encoding="utf-8")
    tb_file.write_text(task.make_harness(params), encoding="utf-8")
    comp = subprocess.run(
        ["iverilog", "-g2012", "-o", str(sim_bin), str(tb_file), str(dut_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    if comp.returncode != 0:
        sig, mce = make_sv_mce(comp.stderr, comp.stdout)
        return OracleResult(False, sig, mce, (time.perf_counter() - t0) * 1000.0)
    sim = subprocess.run(
        ["vvp", str(sim_bin)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    sim_elapsed = (time.perf_counter() - t0) * 1000.0
    if not (sim.returncode == 0 and "__ORACLE_PASS__" in sim.stdout and "__ORACLE_FAIL__" not in sim.stdout):
        sig, mce = make_sv_mce(sim.stderr, sim.stdout)
        return OracleResult(False, sig, mce, sim_elapsed)
    sby_ok, sby_sig, sby_mce, sby_ms, sby_ran = run_sby_oracle(code, task, params, require_sby=require_sby)
    total_ms = sim_elapsed + sby_ms
    if not sby_ok:
        return OracleResult(False, sby_sig, sby_mce, total_ms, sby_ran=sby_ran, sby_passed=False)
    return OracleResult(True, "", "", total_ms, sby_ran=sby_ran, sby_passed=sby_ran)


def _run_rust_oracle(code: str, harness: str, tmp_path: Path, t0: float) -> OracleResult:
    if not shutil.which("rustc"):
        return OracleResult(False, "NO_RUSTC", "rustc not found in PATH", 0.0)
    src_file = tmp_path / "lib.rs"
    test_bin = tmp_path / ("test_bin.exe" if sys.platform == "win32" else "test_bin")
    src_file.write_text(code + "\n\n" + harness, encoding="utf-8")
    comp = subprocess.run(
        ["rustc", "--edition=2021", "--test", str(src_file), "-o", str(test_bin)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=15,
    )
    if comp.returncode != 0:
        sig, mce = make_rust_mce(comp.stderr, comp.stdout)
        return OracleResult(False, sig, mce, (time.perf_counter() - t0) * 1000.0)
    run = subprocess.run(
        [str(test_bin), "--test-threads=1"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        shell=False,
        timeout=10,
    )
    elapsed = (time.perf_counter() - t0) * 1000.0
    if run.returncode == 0:
        return OracleResult(True, "", "", elapsed)
    sig, mce = make_rust_mce(run.stderr, run.stdout)
    return OracleResult(False, sig, mce, elapsed)


def run_oracle(
    code: str,
    task: TaskSpec,
    params: Dict[str, int],
    require_sby: bool = False,
) -> OracleResult:
    t0 = time.perf_counter()
    try:
        with tempfile.TemporaryDirectory(prefix="crystal_") as tmp:
            tmp_path = Path(tmp)
            if task.lang == "python":
                return _run_python_oracle(code, task.make_harness(params), tmp_path, t0)
            if task.lang == "sv":
                return _run_sv_oracle(code, task, params, tmp_path, t0, require_sby)
            if task.lang == "rust":
                return _run_rust_oracle(code, task.make_harness(params), tmp_path, t0)
            return OracleResult(False, "BAD_LANG", f"Unsupported lang: {task.lang}", 0.0)
    except subprocess.TimeoutExpired:
        return OracleResult(
            False,
            "TIMEOUT",
            "Oracle timed out (possible infinite loop or missing exit).",
            (time.perf_counter() - t0) * 1000.0,
        )


# ---------------------------------------------------------------------------
# Tier B1: Deterministic Repair Lemma Induction & Application
# ---------------------------------------------------------------------------


def induce_repair_lemma(prev_code: str, new_code: str) -> Optional[str]:
    """Extracts a safe, localized, number-free deterministic rewrite from a verified fix."""
    old_lines = prev_code.splitlines(keepends=True)
    new_lines = new_code.splitlines(keepends=True)
    matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
    non_equal = [op for op in matcher.get_opcodes() if op[0] != "equal"]
    if len(non_equal) != 1:
        return None
    tag, i1, i2, j1, j2 = non_equal[0]

    if tag == "insert" and i1 == 0 and (j2 - j1) == 1:
        ins = new_lines[j1].strip()
        if not ins or len(ins) > 120 or any(ch.isdigit() for ch in ins):
            return None
        spec = json.dumps({"kind": "prepend_line", "line": new_lines[j1]})
        return spec if apply_repair_lemma(spec, prev_code) == new_code else None

    if tag == "replace" and (i2 - i1) == 1 and (j2 - j1) == 1:
        old_ln = old_lines[i1].strip()
        new_ln = new_lines[j1].strip()
        if not old_ln or not new_ln or len(old_ln) > 160 or len(new_ln) > 160:
            return None
        old_nums = set(re.findall(r"\b\d+\b", old_ln))
        new_nums = set(re.findall(r"\b\d+\b", new_ln))
        if new_nums - old_nums:
            return None
        prefix = 0
        min_len = min(len(old_ln), len(new_ln))
        while prefix < min_len and old_ln[prefix] == new_ln[prefix]:
            prefix += 1
        suffix = 0
        while (
            suffix < (min_len - prefix)
            and old_ln[len(old_ln) - 1 - suffix] == new_ln[len(new_ln) - 1 - suffix]
        ):
            suffix += 1
        ctx_left = old_ln[max(0, prefix - 12) : prefix]
        ctx_right = old_ln[len(old_ln) - suffix : min(len(old_ln), len(old_ln) - suffix + 12)]
        old_sub = ctx_left + old_ln[prefix : len(old_ln) - suffix] + ctx_right
        new_sub = ctx_left + new_ln[prefix : len(new_ln) - suffix] + ctx_right
        if len(old_sub) < 3 or old_sub == new_sub:
            return None
        spec = json.dumps({"kind": "substr", "old": old_sub, "new": new_sub})
        return spec if apply_repair_lemma(spec, prev_code) == new_code else None

    return None


def apply_repair_lemma(patch_json: str, code: str) -> Optional[str]:
    try:
        data = json.loads(patch_json)
    except json.JSONDecodeError:
        return None
    kind = data.get("kind")
    if kind == "prepend_line":
        line = data.get("line", "")
        if not line or code.startswith(line):
            return None
        return line + code
    if kind == "substr":
        old_sub = data.get("old", "")
        new_sub = data.get("new", "")
        if not old_sub or old_sub not in code:
            return None
        patched = code.replace(old_sub, new_sub)
        return patched if patched != code else None
    return None


# ---------------------------------------------------------------------------
# SQLite RuleStore + Portable Content-Addressed `.crystal.json` Exchange
# ---------------------------------------------------------------------------


def _bundle_digest(payload: Dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


class RuleStore:
    def __init__(self, db_path: str | Path) -> None:
        self.conn = sqlite3.connect(str(db_path))
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rules (
                sig_hash TEXT PRIMARY KEY,
                lang TEXT NOT NULL,
                family TEXT NOT NULL,
                template TEXT NOT NULL,
                status TEXT NOT NULL,
                pass_count INTEGER NOT NULL DEFAULT 0,
                fail_count INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS repair_lemmas (
                lemma_id INTEGER PRIMARY KEY AUTOINCREMENT,
                lang TEXT NOT NULL,
                err_sig TEXT NOT NULL,
                patch_json TEXT NOT NULL,
                status TEXT NOT NULL,
                pass_count INTEGER NOT NULL DEFAULT 1,
                fail_count INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                UNIQUE(lang, err_sig, patch_json)
            )
            """
        )
        self.conn.commit()

    def get_active(self, sig_hash: str) -> Optional[RuleEntry]:
        row = self.conn.execute(
            "SELECT sig_hash, lang, family, template, status, pass_count, fail_count "
            "FROM rules WHERE sig_hash = ? AND status = 'ACTIVE'",
            (sig_hash,),
        ).fetchone()
        return RuleEntry(*row) if row else None

    def list_active_rules(self) -> List[RuleEntry]:
        rows = self.conn.execute(
            "SELECT sig_hash, lang, family, template, status, pass_count, fail_count "
            "FROM rules WHERE status = 'ACTIVE' ORDER BY sig_hash ASC"
        ).fetchall()
        return [RuleEntry(*r) for r in rows]

    def promote(self, sig_hash: str, lang: str, family: str, template: str) -> None:
        self.conn.execute(
            """
            INSERT INTO rules (sig_hash, lang, family, template, status, pass_count, fail_count, created_at)
            VALUES (?, ?, ?, ?, 'ACTIVE', 1, 0, ?)
            ON CONFLICT(sig_hash) DO UPDATE SET
                template = excluded.template,
                status = 'ACTIVE',
                created_at = excluded.created_at
            """,
            (sig_hash, lang, family, template, time.time()),
        )
        self.conn.commit()

    def record_pass(self, sig_hash: str) -> None:
        self.conn.execute("UPDATE rules SET pass_count = pass_count + 1 WHERE sig_hash = ?", (sig_hash,))
        self.conn.commit()

    def record_fail(self, sig_hash: str) -> None:
        self.conn.execute(
            "UPDATE rules SET fail_count = fail_count + 1, status = 'RETIRED' WHERE sig_hash = ?",
            (sig_hash,),
        )
        self.conn.commit()

    def get_active_lemmas(self, lang: str, err_sig: str) -> List[RepairLemma]:
        rows = self.conn.execute(
            "SELECT lemma_id, lang, err_sig, patch_json, status, pass_count, fail_count "
            "FROM repair_lemmas WHERE lang = ? AND err_sig = ? AND status = 'ACTIVE' "
            "ORDER BY pass_count DESC, lemma_id DESC",
            (lang, err_sig),
        ).fetchall()
        return [RepairLemma(*r) for r in rows]

    def list_active_lemmas(self) -> List[RepairLemma]:
        rows = self.conn.execute(
            "SELECT lemma_id, lang, err_sig, patch_json, status, pass_count, fail_count "
            "FROM repair_lemmas WHERE status = 'ACTIVE' ORDER BY lemma_id ASC"
        ).fetchall()
        return [RepairLemma(*r) for r in rows]

    def promote_lemma(self, lang: str, err_sig: str, patch_json: str) -> bool:
        cur = self.conn.execute(
            """
            INSERT INTO repair_lemmas (lang, err_sig, patch_json, status, pass_count, fail_count, created_at)
            VALUES (?, ?, ?, 'ACTIVE', 1, 0, ?)
            ON CONFLICT(lang, err_sig, patch_json) DO NOTHING
            """,
            (lang, err_sig, patch_json, time.time()),
        )
        self.conn.commit()
        return cur.rowcount > 0

    def record_lemma_pass(self, lemma_id: int) -> None:
        self.conn.execute("UPDATE repair_lemmas SET pass_count = pass_count + 1 WHERE lemma_id = ?", (lemma_id,))
        self.conn.commit()

    def record_lemma_fail(self, lemma_id: int) -> None:
        # Gemini fix: only retire after >= 3 failures AND failures exceed successes.
        self.conn.execute(
            """
            UPDATE repair_lemmas
            SET fail_count = fail_count + 1,
                status = CASE
                    WHEN (fail_count + 1) >= 3 AND (fail_count + 1) > pass_count THEN 'RETIRED'
                    ELSE status
                END
            WHERE lemma_id = ?
            """,
            (lemma_id,),
        )
        self.conn.commit()

    def export_bundle(self, out_path: str | Path) -> str:
        """Exports active verified rules and repair lemmas as a SHA-256 hashed bundle."""
        payload = {
            "version": CRYSTAL_BUNDLE_VERSION,
            "rules": [
                {
                    "sig_hash": r.sig_hash,
                    "lang": r.lang,
                    "family": r.family,
                    "template": r.template,
                }
                for r in self.list_active_rules()
            ],
            "repair_lemmas": [
                {
                    "lang": lm.lang,
                    "err_sig": lm.err_sig,
                    "patch_json": lm.patch_json,
                }
                for lm in self.list_active_lemmas()
            ],
        }
        digest = _bundle_digest(payload)
        envelope = {"bundle_sha256": digest, "payload": payload}
        target = Path(out_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(envelope, indent=2, sort_keys=True), encoding="utf-8")
        return digest

    def import_bundle(
        self,
        bundle_path: str | Path,
        verify_rule_fn: Optional[Callable[[Dict[str, str]], bool]] = None,
    ) -> Dict[str, int]:
        """Imports a `.crystal.json` bundle only if SHA-256 matches and optional local oracle passes."""
        envelope = json.loads(Path(bundle_path).read_text(encoding="utf-8"))
        payload = envelope["payload"]
        claimed = str(envelope["bundle_sha256"])
        actual = _bundle_digest(payload)
        if claimed != actual:
            raise ValueError(f"Crystal bundle SHA-256 mismatch: {claimed} != {actual}")

        rules_accepted = 0
        rules_rejected = 0
        for item in payload.get("rules", []):
            if verify_rule_fn is not None and not verify_rule_fn(item):
                rules_rejected += 1
                continue
            self.promote(item["sig_hash"], item["lang"], item["family"], item["template"])
            rules_accepted += 1

        lemmas_added = 0
        for lm in payload.get("repair_lemmas", []):
            if self.promote_lemma(lm["lang"], lm["err_sig"], lm["patch_json"]):
                lemmas_added += 1

        return {
            "rules_accepted": rules_accepted,
            "rules_rejected": rules_rejected,
            "lemmas_added": lemmas_added,
        }

    def close(self) -> None:
        self.conn.close()


# ---------------------------------------------------------------------------
# LLM Client & CrystalEngine
# ---------------------------------------------------------------------------


class LLMClient:
    def __init__(self, provider: str, endpoint: str, model: str, timeout_s: int = 120) -> None:
        self.provider = provider
        self.endpoint = endpoint
        self.model = model
        self.timeout_s = timeout_s

    def generate(self, prompt: str) -> Tuple[str, int, int, float]:
        t0 = time.perf_counter()
        if self.provider == "ollama":
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.1},
            }
            req = urllib.request.Request(
                self.endpoint,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
            except urllib.error.URLError as exc:
                raise RuntimeError(f"Ollama endpoint failed ({self.endpoint}): {exc}") from exc
            text = data.get("response", "")
            p_tok = int(data.get("prompt_eval_count") or max(1, len(prompt) // 4))
            c_tok = int(data.get("eval_count") or max(1, len(text) // 4))
            return text, p_tok, c_tok, (time.perf_counter() - t0) * 1000.0
        raise ValueError(f"Unsupported provider: {self.provider}")


class CrystalEngine:
    def __init__(
        self,
        llm: Any,
        store: RuleStore,
        k_max: int = 3,
        require_sby: bool = False,
        enable_tier_b1: bool = True,
        enable_ast_lifting: bool = False,
    ) -> None:
        self.llm = llm
        self.store = store
        self.k_max = k_max
        self.require_sby = require_sby
        self.enable_tier_b1 = enable_tier_b1
        self.enable_ast_lifting = enable_ast_lifting

    def _build_initial_prompt(self, task: TaskSpec) -> str:
        return (
            f"Write ONLY the complete {task.lang} implementation inside a single fenced code block "
            f"```{task.lang} ... ``` with no explanation.\n\nContract:\n{task.prompt}\n"
        )

    def _build_cegis_prompt(self, task: TaskSpec, prev_code: str, mce: str) -> str:
        return (
            f"Fix the {task.lang} code using ONLY the minimal counterexample. "
            f"Return ONLY corrected code inside ```{task.lang} ... ```.\n\n"
            f"Contract:\n{task.prompt}\n\nMinimal Counterexample:\n{mce}\n\n"
            f"Previous Code:\n```{task.lang}\n{prev_code.strip()}\n```\n"
        )

    def _build_crystallize_prompt(self, task: TaskSpec, verified_code: str) -> str:
        mapping = ", ".join(f"{k}={v} -> @@{k}@@" for k, v in task.params.items())
        return (
            f"Generalize this verified {task.lang} code by replacing exact parameter values with "
            f"placeholders: {mapping}. Return ONLY the template inside ```{task.lang} ... ```.\n\n"
            f"Verified Code:\n```{task.lang}\n{verified_code.strip()}\n```\n"
        )

    def _try_tier_a(
        self,
        task: TaskSpec,
        sig: str,
        enable_crystallization: bool,
    ) -> Tuple[Optional[RuleEntry], Optional[TaskRecord], float, bool, str]:
        is_novel = not bool(task.params)
        rule = self.store.get_active(sig) if (enable_crystallization and not is_novel) else None
        if rule is None:
            return None, None, 0.0, False, ""

        rendered = render_template(rule.template, task.params)
        if rendered is not None:
            res = run_oracle(rendered, task, task.params, require_sby=self.require_sby)
            if res.passed:
                self.store.record_pass(sig)
                rec = TaskRecord(
                    task_id=task.task_id,
                    lang=task.lang,
                    family=task.family,
                    is_novel=False,
                    tier="TIER_A_HIT",
                    passed=True,
                    llm_calls=0,
                    prompt_tokens=0,
                    completion_tokens=0,
                    total_tokens=0,
                    oracle_ms=res.elapsed_ms,
                    llm_ms=0.0,
                    false_promotion=False,
                    promoted_new_rule=False,
                    cegis_rounds=0,
                    tier_b1_fixes=0,
                    b1_lemmas_learned=0,
                    sby_ran=res.sby_ran,
                    sby_passed=res.sby_passed,
                    last_err_sig="",
                )
                return rule, rec, res.elapsed_ms, False, ""
            self.store.record_fail(sig)
            return rule, None, res.elapsed_ms, True, res.err_sig

        self.store.record_fail(sig)
        return rule, None, 0.0, True, ""

    def _try_tier_b1(
        self,
        task: TaskSpec,
        candidate: str,
        err_sig: str,
    ) -> Tuple[bool, str, float, bool]:
        oracle_ms = 0.0
        sby_ran = False
        for lemma in self.store.get_active_lemmas(task.lang, err_sig):
            patched = apply_repair_lemma(lemma.patch_json, candidate)
            if patched is None:
                continue
            res = run_oracle(patched, task, task.params, require_sby=self.require_sby)
            oracle_ms += res.elapsed_ms
            sby_ran = sby_ran or res.sby_ran
            if res.passed:
                self.store.record_lemma_pass(lemma.lemma_id)
                return True, patched, oracle_ms, sby_ran
            self.store.record_lemma_fail(lemma.lemma_id)
        return False, candidate, oracle_ms, sby_ran

    def _verify_candidate_template(self, task: TaskSpec, tmpl: str) -> Tuple[bool, float]:
        oracle_ms = 0.0
        if not all(f"@@{k}@@" in tmpl for k in task.params):
            return False, oracle_ms
        for probe in [task.params] + task.probe_params:
            probe_code = render_template(tmpl, probe)
            if probe_code is None:
                return False, oracle_ms
            p_res = run_oracle(probe_code, task, probe, require_sby=self.require_sby)
            oracle_ms += p_res.elapsed_ms
            if not p_res.passed:
                return False, oracle_ms
        return True, oracle_ms

    def _try_tier_c_promote(
        self,
        task: TaskSpec,
        sig: str,
        candidate: str,
    ) -> Tuple[bool, int, int, int, float, float]:
        """Attempts 0-LLM AST derived-constant lifting before falling back to LLM Tier C."""
        oracle_ms = 0.0
        if self.enable_ast_lifting and task.lang == "python":
            from saleha.core.rsi.crystal_advanced import lift_constants_with_derived

            lifted = lift_constants_with_derived(candidate, task.params)
            if lifted is not None:
                ok, oms = self._verify_candidate_template(task, lifted)
                oracle_ms += oms
                if ok:
                    self.store.promote(sig, task.lang, task.family, lifted)
                    return True, 0, 0, 0, 0.0, oracle_ms

        c_raw, cp_tok, cc_tok, c_dt = self.llm.generate(self._build_crystallize_prompt(task, candidate))
        tmpl = extract_code(c_raw)
        ok, oms = self._verify_candidate_template(task, tmpl)
        oracle_ms += oms
        if ok:
            self.store.promote(sig, task.lang, task.family, tmpl)
        return ok, 1, cp_tok, cc_tok, c_dt, oracle_ms

    def solve_task(self, task: TaskSpec, enable_crystallization: bool = True) -> TaskRecord:
        is_novel = not bool(task.params)
        sig = task.sig_hash()
        rule, hit_rec, oracle_ms, false_promotion, last_err_sig = self._try_tier_a(
            task, sig, enable_crystallization
        )
        if hit_rec is not None:
            return hit_rec

        llm_calls = p_tok = c_tok = rounds = tier_b1_fixes = b1_learned = 0
        llm_ms = 0.0
        candidate = last_mce = ""
        passed = promoted = sby_ran = sby_passed = False

        for k in range(1, self.k_max + 1):
            if k >= 2 and enable_crystallization and self.enable_tier_b1 and last_err_sig:
                ok_b1, patched, b1_ms, b1_sby = self._try_tier_b1(task, candidate, last_err_sig)
                oracle_ms += b1_ms
                sby_ran = sby_ran or b1_sby
                if ok_b1:
                    candidate = patched
                    passed = True
                    tier_b1_fixes += 1
                    sby_passed = b1_sby
                    break

            rounds = k
            prev_cand, prev_sig = candidate, last_err_sig
            prompt = (
                self._build_initial_prompt(task)
                if k == 1
                else self._build_cegis_prompt(task, candidate, last_mce)
            )
            raw, pt, ct, dt = self.llm.generate(prompt)
            llm_calls += 1
            p_tok += pt
            c_tok += ct
            llm_ms += dt
            candidate = extract_code(raw)

            res = run_oracle(candidate, task, task.params, require_sby=self.require_sby)
            oracle_ms += res.elapsed_ms
            sby_ran = sby_ran or res.sby_ran
            if res.err_sig in ("NO_IVERILOG", "NO_RUSTC", "NO_SBY"):
                return TaskRecord(
                    task.task_id, task.lang, task.family, is_novel, "SKIPPED_NO_ORACLE",
                    False, llm_calls, p_tok, c_tok, p_tok + c_tok, oracle_ms, llm_ms,
                    false_promotion, False, rounds, tier_b1_fixes, b1_learned,
                    sby_ran, False, res.err_sig,
                )
            if res.passed:
                passed = True
                sby_passed = res.sby_passed
                if k >= 2 and enable_crystallization and self.enable_tier_b1 and prev_sig:
                    lemma_json = induce_repair_lemma(prev_cand, candidate)
                    if lemma_json and self.store.promote_lemma(task.lang, prev_sig, lemma_json):
                        b1_learned += 1
                break
            last_err_sig, last_mce = res.err_sig, res.mce

        if (
            passed
            and enable_crystallization
            and not is_novel
            and len(task.probe_params) >= 2
            and (rule is None or false_promotion)
        ):
            promoted, c_calls, cp, cc, cdt, oms = self._try_tier_c_promote(task, sig, candidate)
            llm_calls += c_calls
            p_tok += cp
            c_tok += cc
            llm_ms += cdt
            oracle_ms += oms

        return TaskRecord(
            task.task_id, task.lang, task.family, is_novel,
            "CEGIS_PASS" if passed else "FAIL",
            passed, llm_calls, p_tok, c_tok, p_tok + c_tok,
            oracle_ms, llm_ms, false_promotion, promoted,
            rounds, tier_b1_fixes, b1_learned, sby_ran, sby_passed,
            "" if passed else last_err_sig,
        )


def run_python_crystal_smoke() -> Dict[str, Any]:
    """Runs all 6 live assertions with the real Python subprocess oracle (works on Windows)."""

    class _ScriptedProposer:
        def __init__(self, responses: List[str]) -> None:
            self.responses = list(responses)

        def generate(self, prompt: str) -> Tuple[str, int, int, float]:
            text = self.responses.pop(0)
            return f"```python\n{text}\n```", 100, 40, 1.0

    def _clamp_harness(p: Dict[str, int]) -> str:
        hi = p["LIMIT"]
        return (
            f"assert clamp_val(0) == 0\n"
            f"assert clamp_val({hi - 1}) == {hi - 1}\n"
            f"assert clamp_val({hi + 10}) == {hi}\n"
            f"assert clamp_val(-5) == 0\n"
        )

    with tempfile.TemporaryDirectory(prefix="crystal_smoke_") as tmp:
        db = Path(tmp) / "smoke.sqlite"
        bundle_path = Path(tmp) / "verified.crystal.json"
        store = RuleStore(db)
        try:
            buggy = "def clamp_val(x):\n    hi = 4\n    return max(0, x.clamp_to(hi))\n"
            fixed = "def clamp_val(x):\n    hi = 4\n    return max(0, min(x, hi))\n"
            good_tmpl = "def clamp_val(x):\n    hi = @@LIMIT@@\n    return max(0, min(x, hi))\n"
            bad_tmpl = "def clamp_val(x):\n    # @@LIMIT@@\n    return max(0, min(x, 6))\n"

            # 1. CEGIS + Tier B1 learn + Tier C promote
            t1 = TaskSpec("c_4", "python", "clamp", 1, "int->int", {"LIMIT": 4}, [{"LIMIT": 7}, {"LIMIT": 13}], "clamp", _clamp_harness)
            r1 = CrystalEngine(_ScriptedProposer([buggy, fixed, good_tmpl]), store).solve_task(t1)
            assert r1.passed and r1.b1_lemmas_learned == 1 and r1.promoted_new_rule

            # 2. Tier A zero-LLM hit on unseen LIMIT=25
            t2 = TaskSpec("c_25", "python", "clamp", 1, "int->int", {"LIMIT": 25}, [], "clamp", _clamp_harness)
            r2 = CrystalEngine(_ScriptedProposer([]), store).solve_task(t2)
            assert r2.tier == "TIER_A_HIT" and r2.llm_calls == 0 and r2.total_tokens == 0

            # 3. Tier B1 zero-LLM repair reuse on another family with different LIMIT=8
            buggy_8 = "def clamp_val(x):\n    hi = 8\n    return max(0, x.clamp_to(hi))\n"
            t3 = TaskSpec("c_8_b1", "python", "clamp_other", 1, "int->int", {"LIMIT": 8}, [], "clamp", _clamp_harness)
            r3 = CrystalEngine(_ScriptedProposer([buggy_8]), store).solve_task(t3)
            assert r3.passed and r3.tier_b1_fixes == 1 and r3.llm_calls == 1

            # 4. Tier C rejects cheating comment placeholder template
            fixed_6 = "def clamp_val(x):\n    return max(0, min(x, 6))\n"
            t4 = TaskSpec("c_6_bad", "python", "clamp_bad", 1, "int->int", {"LIMIT": 6}, [{"LIMIT": 7}, {"LIMIT": 13}], "clamp", _clamp_harness)
            r4 = CrystalEngine(_ScriptedProposer([fixed_6, bad_tmpl]), store).solve_task(t4)
            assert r4.passed and not r4.promoted_new_rule

            # 5. Poisoned Tier A rule auto-retires and falls back to CEGIS
            t5 = TaskSpec("c_16_fp", "python", "clamp_fp", 1, "int->int", {"LIMIT": 16}, [], "clamp", _clamp_harness)
            store.promote(t5.sig_hash(), "python", "clamp_fp", "def clamp_val(x):\n    return 0\n")
            fixed_16 = "def clamp_val(x):\n    return max(0, min(x, 16))\n"
            r5 = CrystalEngine(_ScriptedProposer([fixed_16]), store).solve_task(t5)
            assert r5.passed and r5.false_promotion and store.get_active(t5.sig_hash()) is None

            # 6. Portable `.crystal.json` export + SHA-256 verified import into fresh store
            digest = store.export_bundle(bundle_path)
            fresh = RuleStore(Path(tmp) / "fresh.sqlite")
            try:
                imp = fresh.import_bundle(bundle_path)
                assert imp["rules_accepted"] == 1 and imp["lemmas_added"] == 1
            finally:
                fresh.close()
        finally:
            store.close()

    return {
        "all_6_checks_passed": True,
        "tier_a_zero_tokens": r2.total_tokens == 0,
        "tier_b1_reused": r3.tier_b1_fixes == 1,
        "probe_rejected_cheat": not r4.promoted_new_rule,
        "auto_retired_poison": r5.false_promotion,
        "bundle_sha256": digest[:16],
        "imported_rules": imp["rules_accepted"],
        "imported_lemmas": imp["lemmas_added"],
    }
