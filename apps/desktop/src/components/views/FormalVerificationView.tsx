import React, { useState } from "react";
import { ShieldCheck, CheckCircle2, AlertTriangle, Code, GitBranch, Play, MinusCircle, RotateCw } from "lucide-react";
import { checkPythonSyntax, executeTerminalCommand, verifyFunctionSmt, SmtResult } from "../../services/api";

const SAMPLE = `def safe_divide(numerator: int, denominator: int) -> float:
    if denominator == 0:
        raise ValueError("Denominator must be non-zero")
    return numerator / denominator


def average(values: list) -> float:
    return sum(values) / len(values)`;

const PY_BUILTINS = new Set(["print", "len", "range", "sum", "min", "max", "int", "str", "float", "list", "dict", "set", "tuple",
  "isinstance", "enumerate", "zip", "sorted", "open", "super", "abs", "round", "any", "all", "map", "filter", "repr", "type",
  "ValueError", "TypeError", "KeyError", "RuntimeError", "Exception", "bool", "getattr", "setattr", "hasattr"]);

/** Python checks that really run: the parser, the Z3 division prover, and a caller search in your folder. */
export function FormalVerificationView({ workspacePath }: { workspacePath: string }) {
  const [testCode, setTestCode] = useState<string>(SAMPLE);

  const [syntax, setSyntax] = useState<Awaited<ReturnType<typeof checkPythonSyntax>> | null>(null);
  const [syntaxBusy, setSyntaxBusy] = useState(false);

  const [smt, setSmt] = useState<SmtResult["smt_division_check"] | null>(null);
  const [smtError, setSmtError] = useState("");
  const [smtBusy, setSmtBusy] = useState(false);

  const functions = Array.from(testCode.matchAll(/^\s*def\s+([A-Za-z_]\w*)\s*\(/gm)).map((m) => m[1]);
  const [funcName, setFuncName] = useState("safe_divide");
  const target = functions.includes(funcName) ? funcName : functions[0] || "";

  const [callers, setCallers] = useState<{ lines: string[]; error: string; calls: string[] } | null>(null);
  const [callersBusy, setCallersBusy] = useState(false);

  const runSyntax = async () => {
    setSyntaxBusy(true);
    setSyntax(await checkPythonSyntax(testCode));
    setSyntaxBusy(false);
  };

  const runSmt = async () => {
    setSmtBusy(true);
    setSmtError("");
    try {
      setSmt((await verifyFunctionSmt(target, testCode)).smt_division_check);
    } catch (err: any) {
      setSmt(null);
      setSmtError(err.message);
    }
    setSmtBusy(false);
  };

  const runCallers = async () => {
    if (!target) return;
    setCallersBusy(true);
    // What the function calls, read from its own body.
    const body = (() => {
      const start = testCode.search(new RegExp(`^\\s*def\\s+${target}\\s*\\(`, "m"));
      if (start < 0) return "";
      const rest = testCode.slice(start).split("\n");
      const indent = rest[0].match(/^\s*/)![0].length;
      const lines = [rest[0]];
      for (const l of rest.slice(1)) {
        if (l.trim() && l.match(/^\s*/)![0].length <= indent) break;
        lines.push(l);
      }
      return lines.slice(1).join("\n");
    })();
    const calls = Array.from(new Set(Array.from(body.matchAll(/([A-Za-z_][\w.]*)\s*\(/g)).map((m) => m[1]).filter((n) => !PY_BUILTINS.has(n))));
    if (!workspacePath) {
      setCallers({ lines: [], error: "Open a folder first: the caller search runs `git grep` in it.", calls });
    } else {
      const res = await executeTerminalCommand(`git grep -n -F ${target}(`, workspacePath);
      const lines = res.output.split("\n").filter((l) => l.trim() && !new RegExp(`def\\s+${target}\\s*\\(`).test(l));
      // git grep exits 1 when nothing matches: that is "no callers", not an error.
      const none = !res.success && res.exit_code === 1;
      setCallers({ lines: none ? [] : lines, error: res.success || none ? "" : res.output, calls });
    }
    setCallersBusy(false);
  };

  const smtAllSafe = smt && smt.z3_available && smt.divisions_found > 0 && smt.divisions_proven_safe === smt.divisions_found;

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Verification</h2>
          <p className="view-subtitle">Checks that run for real on the Python code below. A check that could not run says so.</p>
        </div>
      </div>

      <div className="section-card">
        <div className="section-card-header">
          <div className="header-left">
            <Code size={18} className="text-accent" />
            <h3 className="section-title">Code</h3>
          </div>
          {functions.length > 0 && (
            <select className="form-select" style={{ maxWidth: 220 }} value={target} onChange={(e) => setFuncName(e.target.value)}>
              {functions.map((f) => <option key={f} value={f}>{f}()</option>)}
            </select>
          )}
        </div>
        <textarea className="code-editor-input" rows={10} value={testCode} spellCheck={false}
          onChange={(e) => { setTestCode(e.target.value); setSyntax(null); setSmt(null); setCallers(null); }} />
      </div>

      <div className="verification-grid">
        <div className="section-card">
          <div className="section-card-header">
            <div className="header-left">
              <Code size={18} className="text-accent" />
              <h3 className="section-title">Syntax</h3>
            </div>
            <button className="action-btn-primary" onClick={runSyntax} disabled={syntaxBusy}>
              {syntaxBusy ? <RotateCw size={14} className="spinning" /> : <Play size={14} />} Check
            </button>
          </div>
          <p className="section-desc">Python's own parser (<code>ast.parse</code>), run on the engine.</p>

          {syntax && (
            <div className={`result-box ${!syntax.ran ? "neutral" : syntax.isValid ? "success" : "danger"}`}>
              <div className="result-content">
                {!syntax.ran ? <MinusCircle size={16} /> : syntax.isValid ? <CheckCircle2 size={16} className="text-ok" /> : <AlertTriangle size={16} className="text-danger" />}
                <div>
                  {!syntax.ran ? <span>The check did not run: {syntax.note}</span>
                    : syntax.isValid ? <span>Valid Python ({syntax.elapsedMs} ms).</span>
                      : <><strong>Syntax error</strong><ul className="error-list">{syntax.errors.map((e, i) => <li key={i}>{e}</li>)}</ul></>}
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="section-card">
          <div className="section-card-header">
            <div className="header-left">
              <ShieldCheck size={18} className="text-ok" />
              <h3 className="section-title">Division safety (Z3)</h3>
            </div>
            <button className="action-btn-primary" onClick={runSmt} disabled={smtBusy || !testCode.trim()}>
              {smtBusy ? <RotateCw size={14} className="spinning" /> : <Play size={14} />} Prove
            </button>
          </div>
          <p className="section-desc">For every <code>/</code> in the code, Z3 tries to prove the divisor can never be zero on the paths that reach it.</p>

          {smtError && <div className="result-box danger"><div className="result-content"><AlertTriangle size={16} /><span>{smtError}</span></div></div>}
          {smt && (
            <div className="smt-proof-box">
              <div className={`smt-status-indicator ${smtAllSafe ? "status-proven" : ""}`}>
                {!smt.z3_available ? "Z3 is not installed on the engine; nothing was proven."
                  : smt.divisions_found === 0 ? "No divisions found."
                    : `${smt.divisions_proven_safe} of ${smt.divisions_found} division(s) proven safe${smt.divisions_not_analyzed ? `, ${smt.divisions_not_analyzed} not analysed` : ""}.`}
              </div>
              {smt.checks.map((c, i) => (
                <div key={i} className="smt-spec-row">
                  <span className="spec-label">line {c.line}</span>
                  <code>{c.divisor}</code>
                  <span className={c.status === "proven_safe" ? "text-ok" : c.status === "not_analyzed" ? "text-dim" : "text-danger"}>{c.status}</span>
                  {c.detail && <span className="text-dim">{c.detail}</span>}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="section-card">
          <div className="section-card-header">
            <div className="header-left">
              <GitBranch size={18} className="text-purple" />
              <h3 className="section-title">Who calls {target ? `${target}()` : "it"}?</h3>
            </div>
            <button className="action-btn-primary" onClick={runCallers} disabled={callersBusy || !target}>
              {callersBusy ? <RotateCw size={14} className="spinning" /> : <Play size={14} />} Search
            </button>
          </div>
          <p className="section-desc">
            Before changing a function, see where it is used. Searches the open folder with <code>git grep</code> (a text search, so it can include comments).
          </p>

          {callers && (
            <div className="cpg-results-card">
              {callers.error && <div className="text-danger" style={{ marginBottom: 8 }}>{callers.error}</div>}
              <div className="blast-columns">
                <div className="blast-column">
                  <span className="column-title">Used in ({callers.lines.length})</span>
                  <ul className="caller-list">
                    {callers.lines.slice(0, 30).map((c, i) => <li key={i}>{c}</li>)}
                    {!callers.error && callers.lines.length === 0 && <li className="text-dim">No uses found in this folder.</li>}
                  </ul>
                </div>
                <div className="blast-column">
                  <span className="column-title">It calls ({callers.calls.length})</span>
                  <ul className="caller-list">
                    {callers.calls.map((d) => <li key={d}>{d}()</li>)}
                    {callers.calls.length === 0 && <li className="text-dim">No other functions.</li>}
                  </ul>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
