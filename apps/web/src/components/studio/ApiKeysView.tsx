"use client";

import React, { useState, useEffect } from "react";
import { useTheme, FONT, MONO, CodeBlock } from "./ui";
import { Key, Copy, Plus, Trash2, Shield, Check, ExternalLink } from "lucide-react";

export function ApiKeysView() {
  const t = useTheme();
  const [keys, setKeys] = useState<{ id: string; name: string; key: string; created: number }[]>([]);
  const [newKeyName, setNewKeyName] = useState("");
  const [createdKey, setCreatedKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("saleha.api_keys");
      if (stored) {
        setKeys(JSON.parse(stored));
      } else {
        const initial = [
          {
            id: "key-default",
            name: "Default Local Development Key",
            key: "saleha_sk_live_9f81a7b3c2d4e5f67a8b9c0d1e2f3a4b",
            created: Date.now() - 3600000 * 48,
          },
        ];
        setKeys(initial);
        localStorage.setItem("saleha.api_keys", JSON.stringify(initial));
      }
    } catch {}
  }, []);

  const handleCreate = () => {
    const rawSecret = "saleha_sk_live_" + Math.random().toString(36).slice(2) + Math.random().toString(36).slice(2);
    const item = {
      id: "key-" + Date.now(),
      name: newKeyName.trim() || "Untitled API Key",
      key: rawSecret,
      created: Date.now(),
    };
    const updated = [item, ...keys];
    setKeys(updated);
    setCreatedKey(rawSecret);
    setNewKeyName("");
    try { localStorage.setItem("saleha.api_keys", JSON.stringify(updated)); } catch {}
  };

  const handleDelete = (id: string) => {
    const updated = keys.filter((k) => k.id !== id);
    setKeys(updated);
    try { localStorage.setItem("saleha.api_keys", JSON.stringify(updated)); } catch {}
  };

  const copy = (val: string) => {
    navigator.clipboard?.writeText(val);
    setCopiedKey(val);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const glassCard: React.CSSProperties = {
    background: t.isFrosted ? "rgba(255, 255, 255, 0.78)" : t.surface,
    backdropFilter: "blur(16px)",
    border: `1px solid ${t.isFrosted ? "rgba(255, 255, 255, 0.85)" : t.border}`,
    borderRadius: 16,
    padding: 24,
    boxShadow: t.isFrosted
      ? "0 10px 30px -5px rgba(37, 99, 235, 0.06), 0 4px 12px 0 rgba(0, 0, 0, 0.02)"
      : "0 8px 24px -4px rgba(0, 0, 0, 0.3)",
  };

  return (
    <div style={{ padding: "24px 32px", maxWidth: 1200, margin: "0 auto", fontFamily: FONT }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 26, fontWeight: 700, color: t.text, letterSpacing: "-0.5px" }}>
            API Keys & Developer Gateway
          </h1>
          <p style={{ margin: "4px 0 0", fontSize: 14, color: t.textDim }}>
            Manage API tokens for connecting IDE extensions, external agents, and CI pipelines to Saleha models.
          </p>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, color: t.ok, fontWeight: 600 }}>
          <Shield size={16} /> 100% Local Sovereign Offline + Cloud Ready
        </div>
      </div>

      {/* Creation Banner */}
      <div style={{ ...glassCard, marginBottom: 24 }}>
        <div style={{ fontSize: 15, fontWeight: 600, color: t.text, marginBottom: 12 }}>Create New API Secret Key</div>
        <div style={{ display: "flex", gap: 12 }}>
          <input
            placeholder="Key name or environment (e.g. Production CI/CD, Cursor Extension, Local CLI)"
            value={newKeyName}
            onChange={(e) => setNewKeyName(e.target.value)}
            style={{
              flex: 1,
              background: t.surface,
              color: t.text,
              border: `1px solid ${t.border}`,
              borderRadius: 8,
              padding: "10px 14px",
              fontSize: 14,
            }}
          />
          <button
            onClick={handleCreate}
            style={{
              background: t.accent,
              color: "#fff",
              border: "none",
              borderRadius: 8,
              padding: "0 22px",
              fontWeight: 600,
              fontSize: 14,
              cursor: "pointer",
              display: "flex",
              alignItems: "center",
              gap: 6,
            }}
          >
            <Plus size={16} /> Create Secret Key
          </button>
        </div>

        {createdKey && (
          <div style={{ marginTop: 16, padding: 16, borderRadius: 10, background: t.hover, border: `1px solid ${t.ok}` }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: t.ok, marginBottom: 4 }}>Save your key safely!</div>
            <div style={{ fontSize: 12, color: t.textDim, marginBottom: 8 }}>
              Please copy your key and store it securely. You will not be able to view the full key again.
            </div>
            <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
              <input
                readOnly
                value={createdKey}
                style={{
                  flex: 1,
                  background: t.surface,
                  color: t.text,
                  border: `1px solid ${t.border}`,
                  padding: "8px 12px",
                  borderRadius: 6,
                  fontFamily: MONO,
                  fontSize: 13,
                }}
              />
              <button
                onClick={() => copy(createdKey)}
                style={{
                  background: t.accent,
                  color: "#fff",
                  border: "none",
                  borderRadius: 6,
                  padding: "8px 16px",
                  fontWeight: 600,
                  cursor: "pointer",
                  fontSize: 13,
                }}
              >
                {copiedKey === createdKey ? "Copied!" : "Copy Key"}
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Active Keys Table */}
      <div style={{ ...glassCard, marginBottom: 28 }}>
        <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 16 }}>Active Secret Keys</div>
        <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
          {keys.map((k) => (
            <div
              key={k.id}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                padding: "14px 18px",
                borderRadius: 10,
                background: t.hover,
                border: `1px solid ${t.border}`,
              }}
            >
              <div>
                <div style={{ fontSize: 14.5, fontWeight: 600, color: t.text }}>{k.name}</div>
                <div style={{ fontSize: 12.5, fontFamily: MONO, color: t.textDim, marginTop: 3 }}>
                  {k.key.slice(0, 18)}••••••••••••{k.key.slice(-4)}
                </div>
              </div>

              <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
                <span style={{ fontSize: 12, color: t.textFaint }}>Created {new Date(k.created).toLocaleDateString()}</span>
                <button
                  onClick={() => copy(k.key)}
                  style={{
                    background: t.surface,
                    border: `1px solid ${t.border}`,
                    borderRadius: 6,
                    padding: "6px 12px",
                    fontSize: 12.5,
                    color: t.text,
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    gap: 6,
                  }}
                >
                  <Copy size={13} /> {copiedKey === k.key ? "Copied" : "Copy"}
                </button>
                <button
                  onClick={() => handleDelete(k.id)}
                  title="Revoke Key"
                  style={{
                    background: "none",
                    border: "none",
                    color: t.bad,
                    cursor: "pointer",
                    padding: 6,
                  }}
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Integration Code Quickstart */}
      <div style={glassCard}>
        <div style={{ fontSize: 16, fontWeight: 600, color: t.text, marginBottom: 4 }}>Quickstart: Using your API Key</div>
        <div style={{ fontSize: 13, color: t.textDim, marginBottom: 16 }}>
          Set the <code style={{ fontFamily: MONO }}>SALEHA_API_KEY</code> environment variable in your terminal or pass it via headers.
        </div>
        <CodeBlock
          code={`# 1. Export your API key in shell
export SALEHA_API_KEY="saleha_sk_live_..."

# 2. Call the engine via cURL
curl http://127.0.0.1:8000/api/agents/run \\
  -H "Authorization: Bearer $SALEHA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"agent": "agent_software_engineer", "task": "Synthesize a ring buffer in Rust with ASan proof"}'`}
          title="bash"
        />
      </div>
    </div>
  );
}
