"use client";

import React from "react";
import { RefreshCw } from "lucide-react";
import { HistoryItem } from "./api";
import type { Route, ViewContext } from "./Studio";
import { Badge, Button, Card, CodeBlock, Empty, ErrorNote, PageHeader, Section, timeAgo, useTheme } from "./ui";

/** The backend's own task history: every run it recorded, newest first. */
export function HistoryView({ ctx, items, go, back, refresh }: {
  ctx: ViewContext; items: HistoryItem[]; go: (r: Route) => void; back?: () => void; refresh: () => void;
}) {
  const t = useTheme();
  return (
    <div>
      <PageHeader title="History" onBack={back} subtitle="Runs recorded by this Saleha installation, newest first."
        actions={<Button onClick={refresh}><RefreshCw size={15} strokeWidth={1.75} /> Refresh</Button>} />
      {!ctx.connected && <ErrorNote message="Not connected, so the history can't be read. Check Settings." />}
      {ctx.connected && items.length === 0 && <Empty title="No runs yet" hint="Fix a repository or ask an agent — runs show up here." />}
      {items.length > 0 && (
        <Card>
          {items.map((r, i) => (
            <button key={`${r.timestamp}-${i}`} onClick={() => go({ name: "historyItem", item: r })}
              style={{ width: "100%", display: "grid", gridTemplateColumns: "14px 1fr 160px 90px", gap: 12, alignItems: "center",
                padding: "12px 16px", border: "none", borderTop: i ? `1px solid ${t.borderSubtle}` : "none", background: "transparent",
                cursor: "pointer", textAlign: "left", fontFamily: "inherit", fontSize: 13.5, color: t.textMain }}>
              <span style={{ width: 8, height: 8, borderRadius: "50%", background: r.success ? t.accentGreen : t.accentRed }} />
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", color: t.textBright }}>{r.goal}</span>
              <span style={{ color: t.textDim, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{r.model}</span>
              <span style={{ color: t.textDim, textAlign: "right" }}>{timeAgo(r.timestamp)}</span>
            </button>
          ))}
        </Card>
      )}
    </div>
  );
}

export function HistoryItemView({ item, back }: { item: HistoryItem; back: () => void }) {
  const t = useTheme();
  return (
    <div>
      <PageHeader title="Run" subtitle={item.goal} onBack={back}
        actions={<Badge tone={item.success ? "ok" : "bad"}>{item.success ? "Succeeded" : "Failed"}</Badge>} />
      <Card style={{ padding: "6px 0" }}>
        {[["When", item.timestamp], ["Model", item.model], ["Attempts", item.attempts != null ? String(item.attempts) : ""]]
          .filter(([, v]) => v)
          .map(([k, v], i) => (
            <div key={k as string} style={{ display: "grid", gridTemplateColumns: "140px 1fr", padding: "9px 16px", fontSize: 13.5, borderTop: i ? `1px solid ${t.borderSubtle}` : "none" }}>
              <span style={{ color: t.textDim }}>{k}</span><span style={{ color: t.textBright }}>{v}</span>
            </div>
          ))}
      </Card>
      {item.error && <Section title="Error"><ErrorNote message={item.error} /></Section>}
      {item.code && <Section title="Code"><CodeBlock code={item.code} title="code" /></Section>}
    </div>
  );
}
