"use client";

import React, { useEffect, useRef, useState } from "react";
import { FolderOpen, Play, RotateCcw } from "lucide-react";
import { FixJob, getJSON, postJSON } from "./api";
import type { ViewContext } from "./Studio";
import { Badge, Button, Card, CodeBlock, ErrorNote, Field, inputStyle, PageHeader, Section, Spinner, useTheme } from "./ui";

const REPO_KEY = "saleha.studio.lastRepo";

const VERDICT: Record<string, { tone: "ok" | "bad" | "warn" | "neutral"; label: string; note: string }> = {
  FIXED: { tone: "ok", label: "Fixed and proven", note: "The change is in your working tree. Review it, then commit." },
  FIXED_UNPROVEN: { tone: "warn", label: "Fixed, not proven", note: "The tests pass, but the proof could not run. The change is kept for you to check." },
  NOT_FIXED: { tone: "bad", label: "Not fixed", note: "No change could be proven. Everything Saleha tried was taken back out." },
  ALREADY_PASSING: { tone: "ok", label: "Already passing", note: "The tests pass. There is nothing to fix." },
  FLAKY: { tone: "warn", label: "Flaky tests", note: "The failure did not repeat on a re-run, so nothing was changed." },
  CANNOT_RUN: { tone: "bad", label: "Could not run", note: "See the reason below." },
};

export function FixView({ ctx, back, pickFolder, onDone }: {
  ctx: ViewContext; back?: () => void; pickFolder?: () => Promise<string | null>; onDone: () => void;
}) {
  const t = useTheme();
  const [repo, setRepo] = useState("");
  const [useModel, setUseModel] = useState(true);
  const [harden, setHarden] = useState(false);
  const [jobId, setJobId] = useState("");
  const [job, setJob] = useState<FixJob | null>(null);
  const [error, setError] = useState("");
  const logEnd = useRef<HTMLDivElement | null>(null);

  useEffect(() => { try { setRepo(window.localStorage.getItem(REPO_KEY) || ""); } catch { /* ignore */ } }, []);

  useEffect(() => {
    if (!jobId) return;
    let alive = true;
    const poll = async () => {
      try {
        const j = await getJSON<FixJob>(ctx.connection, `/api/fix/${jobId}`);
        if (!alive) return;
        setJob(j);
        if (j.status === "running") setTimeout(poll, 800);
        else onDone();
      } catch (e: any) {
        if (alive) setError(e.message);
      }
    };
    poll();
    return () => { alive = false; };
  }, [jobId]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { logEnd.current?.scrollIntoView({ block: "nearest" }); }, [job?.events.length]);

  const start = async () => {
    setError(""); setJob(null);
    try { window.localStorage.setItem(REPO_KEY, repo.trim()); } catch { /* ignore */ }
    try {
      const r = await postJSON<{ job_id: string }>(ctx.connection, "/api/fix", {
        repo: repo.trim(), model: ctx.model || undefined, no_model: !useModel, harden,
      });
      setJobId(r.job_id);
    } catch (e: any) {
      setError(e.message);
    }
  };

  const browse = async () => {
    if (!pickFolder) return;
    const p = await pickFolder();
    if (p) setRepo(p);
  };

  const running = job?.status === "running" || (!!jobId && !job);
  const res = job?.result;
  const v = res ? VERDICT[res.verdict] || { tone: "neutral" as const, label: res.verdict, note: "" } : null;

  return (
    <div>
      <PageHeader title="Fix failing tests" onBack={back}
        subtitle="Saleha runs your tests, finds the lines most likely at fault, tries small fixes and asks a local model if it needs to. A change is kept only when its proof receipt says PROVEN." />

      {!running && !res && (
        <Card style={{ padding: 22 }}>
          <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
            <Field label="Repository folder" hint="A git repository on this machine with a failing test. Commit or stash your changes first — Saleha needs a clean tree so it can take its own changes back.">
              <div style={{ display: "flex", gap: 8 }}>
                <input value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="C:\\code\\my-project  or  /home/me/my-project"
                  style={inputStyle(t)} onKeyDown={(e) => { if (e.key === "Enter" && repo.trim()) start(); }} />
                {pickFolder && <Button onClick={browse}><FolderOpen size={15} strokeWidth={1.75} /> Browse</Button>}
              </div>
            </Field>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              <label style={{ display: "flex", gap: 10, alignItems: "flex-start", fontSize: 14, color: t.textMain, cursor: "pointer" }}>
                <input type="checkbox" checked={useModel} onChange={(e) => setUseModel(e.target.checked)} style={{ marginTop: 3 }} />
                <span><b style={{ color: t.textBright, fontWeight: 600 }}>Ask a local model if the small edits don't work</b><br />
                  <span style={{ color: t.textDim, fontSize: 13 }}>Uses {ctx.model || "Saleha's default model (qwen2.5-coder:3b)"} through Ollama. Off: small edits only, no model needed.</span></span>
              </label>
              <label style={{ display: "flex", gap: 10, alignItems: "flex-start", fontSize: 14, color: t.textMain, cursor: "pointer" }}>
                <input type="checkbox" checked={harden} onChange={(e) => setHarden(e.target.checked)} style={{ marginTop: 3 }} />
                <span><b style={{ color: t.textBright, fontWeight: 600 }}>Harden the tests</b><br />
                  <span style={{ color: t.textDim, fontSize: 13 }}>If your tests would also accept a slightly wrong fix, write a test that tells them apart.</span></span>
              </label>
            </div>
            {error && <ErrorNote message={error} />}
            <div><Button variant="primary" onClick={start} disabled={!repo.trim() || !ctx.connected}><Play size={15} strokeWidth={2} /> Fix tests</Button></div>
          </div>
        </Card>
      )}

      {(running || job) && (
        <>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, marginBottom: 14 }}>
            <div style={{ fontSize: 13.5, color: t.textDim, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{job?.repo || repo}</div>
            {running ? <Spinner label={`Working… ${job ? job.seconds.toFixed(0) : 0}s`} /> : v && <Badge tone={v.tone}>{v.label}</Badge>}
          </div>

          {job?.status === "error" && <ErrorNote message={job.error} />}

          {res && v && (
            <Card style={{ padding: "16px 18px", marginBottom: 6 }}>
              <div style={{ fontSize: 15, fontWeight: 600, color: t.textBright }}>{v.note}</div>
              <div style={{ fontSize: 13.5, color: t.textMain, marginTop: 6, lineHeight: 1.55 }}>{res.reason}</div>
              {res.changed_files?.length > 0 && (
                <div style={{ fontSize: 13, color: t.textDim, marginTop: 8 }}>Changed: {res.changed_files.join(", ")}</div>
              )}
            </Card>
          )}

          {res?.diff && <Section title="The change"><CodeBlock code={res.diff} title="diff" /></Section>}
          {res?.receipt_markdown && <Section title="Proof receipt"><CodeBlock code={res.receipt_markdown} title="receipt" /></Section>}

          <Section title="Progress">
            <Card style={{ padding: "10px 0", maxHeight: 360, overflowY: "auto" }}>
              {(job?.events || []).map((e, i) => (
                <div key={i} style={{ display: "grid", gridTemplateColumns: "54px 92px 1fr", gap: 10, padding: "5px 16px", fontSize: 13 }}>
                  <span style={{ color: t.textDim }}>{e.t.toFixed(1)}s</span>
                  <span style={{ color: t.textBright, fontWeight: 600 }}>{e.stage}</span>
                  <span style={{ color: t.textMain, wordBreak: "break-word" }}>{e.message}</span>
                </div>
              ))}
              {(!job || job.events.length === 0) && <div style={{ padding: "6px 16px", fontSize: 13, color: t.textDim }}>Starting…</div>}
              <div ref={logEnd} />
            </Card>
          </Section>

          {!running && (
            <div style={{ marginTop: 18 }}>
              <Button onClick={() => { setJobId(""); setJob(null); }}><RotateCcw size={15} strokeWidth={1.75} /> Fix another</Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
