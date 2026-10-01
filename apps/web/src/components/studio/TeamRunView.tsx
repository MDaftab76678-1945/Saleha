"use client";

import React, { useEffect, useRef, useState } from "react";
import { postJSON, TeamResult } from "./api";
import type { ViewContext } from "./Studio";
import { Badge, Card, CodeBlock, ErrorNote, PageHeader, Section, Spinner, useTheme } from "./ui";

/** A goal handed to the agent team (/api/v2/swarm/execute): its stages and the code it produced. */
export function TeamRunView({ ctx, goal, back, onDone }: {
  ctx: ViewContext; goal: string; back: () => void; onDone: () => void;
}) {
  const t = useTheme();
  const [result, setResult] = useState<TeamResult | null>(null);
  const [error, setError] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return;   // StrictMode runs effects twice in development
    started.current = true;
    const t0 = Date.now();
    const tick = setInterval(() => setElapsed(Math.round((Date.now() - t0) / 1000)), 1000);
    postJSON<TeamResult>(ctx.connection, "/api/v2/swarm/execute", { goal })
      .then((r) => { setResult(r); onDone(); })
      .catch((e) => setError(e.message))
      .finally(() => clearInterval(tick));
    return () => clearInterval(tick);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div>
      <PageHeader title="Team run" subtitle={goal} onBack={back}
        actions={result ? <Badge tone={result.success ? "ok" : "bad"}>{result.success ? "Succeeded" : "Did not succeed"}</Badge> : undefined} />

      {!result && !error && <Spinner label={`The team is working… ${elapsed}s`} />}
      {error && <ErrorNote message={error} />}

      {result && (
        <>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Badge tone={result.tests_passed ? "ok" : "bad"}>{result.tests_passed ? "Tests passed" : "Tests failed"}</Badge>
            <Badge tone={result.security_clean ? "ok" : "warn"}>{result.security_clean ? "No security findings" : "Security findings"}</Badge>
            <Badge>{(result.total_duration_ms / 1000).toFixed(1)}s</Badge>
          </div>

          <Section title="Stages">
            <Card>
              {result.stages.map((s, i) => (
                <div key={s.stage_id || i} style={{ display: "grid", gridTemplateColumns: "180px 110px 1fr 70px", gap: 12, alignItems: "baseline",
                  padding: "11px 16px", borderTop: i ? `1px solid ${t.borderSubtle}` : "none", fontSize: 13.5 }}>
                  <span style={{ fontWeight: 600, color: t.textBright }}>{s.agent_role}</span>
                  <span style={{ color: /pass|done|complete|success/i.test(s.status) ? t.accentGreen : /fail|error/i.test(s.status) ? t.accentRed : t.textDim }}>{s.status}</span>
                  <span style={{ color: t.textMain }}>{s.output_summary}</span>
                  <span style={{ color: t.textDim, textAlign: "right" }}>{(s.duration_ms / 1000).toFixed(1)}s</span>
                </div>
              ))}
            </Card>
          </Section>

          {result.final_code && (
            <Section title="Code">
              <CodeBlock code={result.final_code} title="final code" />
            </Section>
          )}
        </>
      )}
    </div>
  );
}
