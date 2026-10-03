"use client";

import { useActionState, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, CheckCircle2, FileJson, Wand2 } from "lucide-react";
import {
  analyzeManifestAction,
  createAgentAction,
  updateAgentAction,
  type AgentFormState,
} from "./actions";

type Category = { id: string; name: string };

export type AgentInitial = {
  id: string;
  name: string;
  tagline: string;
  description: string;
  categoryId: string;
  pricing: "FREE" | "FIXED" | "SUBSCRIPTION";
  priceDollars: string;
  pricePer1kDollars?: string;
  pricePerCallDollars?: string;
  installCommand: string;
  repoUrl: string;
  tags: string;
  manifestRaw: string;
};

const initialState: AgentFormState = {};

function FieldError({ messages }: { messages?: string[] }) {
  if (!messages?.length) return null;
  return <p className="mt-1 text-xs text-red-600">{messages[0]}</p>;
}

export function AgentForm({
  categories,
  initial,
}: {
  categories: Category[];
  initial?: AgentInitial;
}) {
  const router = useRouter();
  const isEdit = Boolean(initial);
  const [analysis, analyzeFormAction, analyzePending] = useActionState(
    analyzeManifestAction,
    undefined
  );
  const [state, formAction, pending] = useActionState(
    isEdit ? updateAgentAction : createAgentAction,
    initialState
  );
  const [showManifest, setShowManifest] = useState(Boolean(initial?.manifestRaw));
  const fileRef = useRef<HTMLInputElement>(null);

  const analysisFormRef = useRef<HTMLFormElement>(null);
  const metaFormRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (!analysis?.ok) return;
    const form = metaFormRef.current;
    if (!form) return;
    const fields = ["name", "tagline", "description", "installCommand", "repoUrl", "tags"];
    for (const field of fields) {
      const input = form.elements.namedItem(field) as HTMLInputElement | HTMLTextAreaElement | null;
      const value = analysis.suggestion[field as keyof typeof analysis.suggestion];
      if (input && typeof value === "string" && value) input.value = value;
    }
    setShowManifest(true);
  }, [analysis]);

  function handleFile(file: File | undefined) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const textarea = analysisFormRef.current?.elements.namedItem(
        "manifestRaw"
      ) as HTMLTextAreaElement | null;
      if (textarea) textarea.value = String(reader.result ?? "");
      setShowManifest(true);
      analysisFormRef.current?.requestSubmit();
    };
    reader.readAsText(file);
  }

  return (
    <div className="space-y-6">
      {/* Manifest panel */}
      <form ref={analysisFormRef} action={analyzeFormAction} className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ink-900 dark:text-ink-100">
              <FileJson className="h-4 w-4 text-brand-600" />
              Manifest <span className="font-normal text-ink-400">(optional)</span>
            </h2>
            <p className="mt-1 text-xs text-ink-500 dark:text-ink-400">
              Paste <code className="font-mono">saleha.yaml</code> or JSON — we validate it,
              autofill the form and run risk scoring.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <label className="cursor-pointer rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-1.5 text-xs font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800">
              Upload file
              <input
                ref={fileRef}
                type="file"
                accept=".yaml,.yml,.json"
                className="sr-only"
                onChange={(event) => handleFile(event.target.files?.[0])}
              />
            </label>
            <button
              type="submit"
              disabled={analyzePending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-ink-950 px-3 py-1.5 text-xs font-semibold text-white hover:bg-ink-800 disabled:opacity-60"
            >
              <Wand2 className="h-3.5 w-3.5" />
              {analyzePending ? "Validating…" : "Validate & autofill"}
            </button>
          </div>
        </div>

        <textarea
          name="manifestRaw"
          rows={showManifest ? 10 : 3}
          placeholder={"name: My Agent\nversion: 0.1.0\ndescription: What it does, in one sentence minimum...\nauthor: you\nruntime: node\ninstall:\n  command: npx my-agent"}
          className="mt-3 w-full rounded-lg border border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 p-3 font-mono text-xs leading-5 outline-none focus:border-brand-500 focus:bg-white"
          onFocus={() => setShowManifest(true)}
          defaultValue={initial?.manifestRaw ?? ""}
        />

        {analysis && !analysis.ok && (
          <div className="mt-3 flex gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs text-red-700">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <div>
              <p className="font-semibold">Manifest has errors:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-4">
                {analysis.errors.slice(0, 6).map((error) => (
                  <li key={error}>{error}</li>
                ))}
              </ul>
            </div>
          </div>
        )}

        {analysis?.ok && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-xs text-emerald-800">
            <CheckCircle2 className="h-4 w-4 shrink-0" />
            <span className="font-semibold">Valid manifest — form autofilled.</span>
            <span>
              Risk: <strong>{analysis.risk.level}</strong> ({analysis.risk.score}/100)
            </span>
            {analysis.risk.notes.length > 0 && (
              <span className="text-emerald-700">{analysis.risk.notes.slice(0, 2).join(" · ")}</span>
            )}
          </div>
        )}
      </form>

      {/* Metadata form */}
      <form
        ref={metaFormRef}
        action={formAction}
        className="space-y-5 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5"
      >
        {isEdit && initial && <input type="hidden" name="agentId" value={initial.id} />}

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="name" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Agent name
            </label>
            <input
              id="name"
              name="name"
              required
              defaultValue={initial?.name ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="Inbox Zero Hero"
            />
            <FieldError messages={state.fieldErrors?.name} />
          </div>

          <div>
            <label htmlFor="categoryId" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Category
            </label>
            <select
              id="categoryId"
              name="categoryId"
              required
              defaultValue={initial?.categoryId ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm outline-none focus:border-brand-500"
            >
              <option value="" disabled>
                Select a category
              </option>
              {categories.map((category) => (
                <option key={category.id} value={category.id}>
                  {category.name}
                </option>
              ))}
            </select>
            <FieldError messages={state.fieldErrors?.categoryId} />
          </div>
        </div>

        <div>
          <label htmlFor="tagline" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Tagline
          </label>
          <input
            id="tagline"
            name="tagline"
            required
            maxLength={140}
            defaultValue={initial?.tagline ?? ""}
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            placeholder="One line that sells the outcome, not the tech"
          />
          <FieldError messages={state.fieldErrors?.tagline} />
        </div>

        <div>
          <label htmlFor="description" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Description
          </label>
          <textarea
            id="description"
            name="description"
            required
            rows={8}
            defaultValue={initial?.description ?? ""}
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm leading-6 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            placeholder="What it does, how it works, who it is for. Markdown-style ## headings and - lists render on the listing page."
          />
          <FieldError messages={state.fieldErrors?.description} />
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="installCommand" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Install command
            </label>
            <input
              id="installCommand"
              name="installCommand"
              required
              defaultValue={initial?.installCommand ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 font-mono text-xs outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="npx my-agent"
            />
            <FieldError messages={state.fieldErrors?.installCommand} />
          </div>

          <div>
            <label htmlFor="repoUrl" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Repository URL <span className="font-normal text-ink-400">(optional)</span>
            </label>
            <input
              id="repoUrl"
              name="repoUrl"
              type="url"
              defaultValue={initial?.repoUrl ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="https://github.com/you/agent"
            />
            <FieldError messages={state.fieldErrors?.repoUrl} />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          <div>
            <label htmlFor="pricing" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Pricing
            </label>
            <select
              id="pricing"
              name="pricing"
              defaultValue={initial?.pricing ?? "FREE"}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm outline-none focus:border-brand-500"
            >
              <option value="FREE">Free</option>
              <option value="FIXED">One-time</option>
              <option value="SUBSCRIPTION">Subscription (monthly)</option>
            </select>
          </div>

          <div>
            <label htmlFor="price" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Price (USD)
            </label>
            <input
              id="price"
              name="price"
              inputMode="decimal"
              defaultValue={initial?.priceDollars ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="29"
            />
            <FieldError messages={state.fieldErrors?.price} />
          </div>

          <div>
            <label
              htmlFor="pricePer1k"
              className="block text-sm font-medium text-ink-700 dark:text-ink-300"
            >
              Token price <span className="font-normal text-ink-400">/ 1k tokens</span>
            </label>
            <input
              id="pricePer1k"
              name="pricePer1k"
              inputMode="decimal"
              defaultValue={initial?.pricePer1kDollars ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="0 = flat price only"
            />
          </div>

          <div>
            <label
              htmlFor="pricePerCall"
              className="block text-sm font-medium text-ink-700 dark:text-ink-300"
            >
              Per-invoke price <span className="font-normal text-ink-400">(x402)</span>
            </label>
            <input
              id="pricePerCall"
              name="pricePerCall"
              inputMode="decimal"
              defaultValue={initial?.pricePerCallDollars ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="0.50 = x402 on"
            />
          </div>

          <div>
            <label htmlFor="tags" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Tags <span className="font-normal text-ink-400">(comma separated)</span>
            </label>
            <input
              id="tags"
              name="tags"
              defaultValue={initial?.tags ?? ""}
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="email, triage, gmail"
            />
          </div>
        </div>

        {state.error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {state.error}
          </div>
        )}

        <div className="flex flex-wrap items-center gap-3 border-t border-ink-100 dark:border-ink-800 pt-4">
          <button
            type="submit"
            disabled={pending}
            className="rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:opacity-60"
          >
            {pending ? "Saving…" : isEdit ? "Save changes" : "Save as draft"}
          </button>
          <button
            type="button"
            onClick={() => router.push("/dashboard/agents")}
            className="rounded-lg border border-ink-300 dark:border-ink-600 px-4 py-2.5 text-sm font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
          >
            Cancel
          </button>
          <p className="text-xs text-ink-400">
            Drafts are private until you submit them for review.
          </p>
        </div>
      </form>
    </div>
  );
}
