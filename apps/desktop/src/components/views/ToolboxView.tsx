import React, { useState, useEffect } from "react";
import { Wrench, Terminal, Play, RotateCw, Search, Lock } from "lucide-react";
import { fetchToolsList, postJSON } from "../../services/api";

interface ToolItem {
  name: string;
  description: string;
  params: { name: string; type: string; description: string; required: boolean }[];
}

const SAMPLE_CODE = `import platform, sys
print("Python", sys.version.split()[0], "on", platform.system())
print(sum(range(10)))`;

/** The tools the engine's agents can call, and a box that runs code in the engine's sandbox. */
export function ToolboxView() {
  const [tools, setTools] = useState<ToolItem[]>([]);
  const [loadError, setLoadError] = useState("");
  const [loaded, setLoaded] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [selected, setSelected] = useState<string>("");
  const [code, setCode] = useState(SAMPLE_CODE);
  const [run, setRun] = useState<{ running: boolean; ok?: boolean; output?: string; tier?: string; ms?: number } | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const live = await fetchToolsList();
        const mapped: ToolItem[] = live.map((t: any) => {
          const props = t.parameters?.properties || {};
          const required: string[] = t.parameters?.required || [];
          return {
            name: t.name || t.function?.name || "tool",
            description: t.description || t.function?.description || "",
            params: Object.entries(props).map(([name, p]: [string, any]) => ({
              name, type: p.type || "any", description: p.description || "", required: required.includes(name),
            })),
          };
        });
        setTools(mapped);
        setSelected(mapped[0]?.name || "");
      } catch (err: any) {
        setLoadError(err.message);
      }
      setLoaded(true);
    })();
  }, []);

  const runCode = async () => {
    setRun({ running: true });
    const start = performance.now();
    try {
      const r = await postJSON<{ success: boolean; output: string; error: string; sandbox_tier: string }>(
        "/api/sandbox/execute", { code, language: "python", prefer_docker: true }, 60000);
      setRun({ running: false, ok: r.success, output: [r.output, r.error].filter(Boolean).join("\n") || "(no output)", tier: r.sandbox_tier, ms: Math.round(performance.now() - start) });
    } catch (err: any) {
      setRun({ running: false, ok: false, output: err.message, ms: Math.round(performance.now() - start) });
    }
  };

  const q = searchQuery.toLowerCase();
  const filteredTools = tools.filter((t) => t.name.toLowerCase().includes(q) || t.description.toLowerCase().includes(q));
  const tool = tools.find((t) => t.name === selected);

  return (
    <div className="view-page-container">
      <div className="view-header">
        <div>
          <h2 className="view-title">Toolbox & sandbox</h2>
          <p className="view-subtitle">The tools Saleha's agents can call, as registered in the engine, and a sandbox to run Python in.</p>
        </div>
      </div>

      <div className="toolbox-layout-grid">
        <div className="toolbox-list-pane">
          <div className="search-bar-box">
            <Search size={15} />
            <input type="text" className="search-input" placeholder="Search tools…" value={searchQuery} onChange={(e) => setSearchQuery(e.target.value)} />
          </div>

          <div className="tools-cards-scroll">
            {loadError && <div className="table-empty-notice">Could not read the tool registry: {loadError}</div>}
            {loaded && !loadError && tools.length === 0 && <div className="table-empty-notice">The engine has no tools registered.</div>}
            {filteredTools.map((t) => (
              <div key={t.name} className={`tool-registry-card ${selected === t.name ? "selected" : ""}`} onClick={() => setSelected(t.name)}>
                <div className="card-top-row">
                  <div className="tool-title-row">
                    <Wrench size={15} className="text-accent" />
                    <span className="tool-card-name">{t.name}</span>
                  </div>
                  <span className="tool-cat-pill">{t.params.length} param{t.params.length === 1 ? "" : "s"}</span>
                </div>
                <p className="tool-card-desc">{t.description}</p>
              </div>
            ))}
          </div>

          {tool && (
            <div className="section-card" style={{ marginTop: 12 }}>
              <h3 className="section-title">{tool.name}</h3>
              <p className="section-desc">{tool.description}</p>
              {tool.params.length === 0 ? <p className="section-desc">No parameters.</p> : (
                <div className="tool-params-table">
                  {tool.params.map((p) => (
                    <div key={p.name} className="tool-param-row">
                      <code>{p.name}</code>
                      <span className="tool-cat-pill">{p.type}{p.required ? " · required" : ""}</span>
                      <span className="text-dim">{p.description}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="tool-runner-pane">
          <div className="section-card">
            <div className="section-card-header">
              <div className="header-left">
                <Terminal size={18} className="text-cyan" />
                <h3 className="section-title">Run Python in the sandbox</h3>
              </div>
              {run?.tier && <span className="sandbox-jail-badge"><Lock size={12} /> Ran in: {run.tier}</span>}
            </div>

            <p className="section-desc">
              The engine runs this in Docker when Docker is available, otherwise in a separate process. The result says which one was used.
            </p>

            <textarea className="code-editor-input" rows={8} value={code} onChange={(e) => setCode(e.target.value)} spellCheck={false} />

            <div className="sandbox-run-action-bar">
              <button className="action-btn-primary" onClick={runCode} disabled={run?.running || !code.trim()}>
                {run?.running ? <><RotateCw size={15} className="spinning" /><span>Running…</span></> : <><Play size={15} /><span>Run</span></>}
              </button>
            </div>

            {run && !run.running && (
              <div className="tool-terminal-output-box" style={{ marginTop: 16 }}>
                <div className="terminal-header">
                  <span className={run.ok ? "text-ok" : "text-danger"}>{run.ok ? "Finished" : "Failed"}</span>
                  <span>{run.ms} ms</span>
                </div>
                <pre className="terminal-body-code">{run.output}</pre>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
