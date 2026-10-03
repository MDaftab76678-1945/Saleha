"use client";

import { useActionState, useState } from "react";
import { Check, Copy, KeyRound, Trash2 } from "lucide-react";
import { createApiKeyAction, revokeApiKeyAction, type ApiKeyState } from "./actions";
import { formatDate } from "@/lib/utils";

type Key = {
  id: string;
  name: string;
  keyPrefix: string;
  rateLimitPerMin: number;
  dailySpendCapCents: number | null;
  spentTodayCents: number;
  createdAt: Date;
  lastUsedAt: Date | null;
};

const initialState: ApiKeyState = {};

export function ApiKeysManager({ keys }: { keys: Key[] }) {
  const [state, formAction, pending] = useActionState(createApiKeyAction, initialState);
  const [copied, setCopied] = useState(false);

  async function copySecret() {
    if (!state.secret) return;
    try {
      await navigator.clipboard.writeText(state.secret);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      // clipboard unavailable
    }
  }

  return (
    <div className="mt-6 space-y-6">
      {state.secret && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
          <p className="text-sm font-semibold text-amber-900">
            Copy your API key now — it is shown only once.
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <code className="min-w-0 flex-1 truncate rounded-lg bg-white dark:bg-ink-900 px-3 py-2 font-mono text-xs text-ink-800 dark:text-ink-200">
              {state.secret}
            </code>
            <button
              type="button"
              onClick={copySecret}
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3 py-2 text-xs font-semibold text-white hover:bg-amber-700"
            >
              {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>
        </div>
      )}

      <form action={formAction} className="flex flex-wrap items-end gap-3 rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4">
        <div className="min-w-48 flex-1">
          <label htmlFor="key-name" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Key name
          </label>
          <input
            id="key-name"
            name="name"
            required
            placeholder="CLI on my laptop"
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />
        </div>
        <div className="min-w-40">
          <label htmlFor="key-rate" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Req/min
          </label>
          <input
            id="key-rate"
            name="rateLimit"
            type="number"
            min={1}
            max={10000}
            defaultValue={60}
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />
        </div>
        <div className="min-w-44">
          <label htmlFor="key-cap" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Daily cap (USD)
          </label>
          <input
            id="key-cap"
            name="dailyCap"
            type="number"
            min={0}
            step="0.5"
            placeholder="0 = unlimited"
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
          />
        </div>
        <button
          type="submit"
          disabled={pending}
          className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-60"
        >
          <KeyRound className="h-4 w-4" />
          {pending ? "Creating…" : "Generate key"}
        </button>
      </form>

      {keys.length === 0 ? (
        <p className="rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-10 text-center text-sm text-ink-500 dark:text-ink-400">
          No keys yet. Generate one for the Saleha CLI or the registry API.
        </p>
      ) : (
        <ul className="divide-y divide-ink-100 overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900">
          {keys.map((key) => (
            <li key={key.id} className="flex items-center justify-between gap-3 px-4 py-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-ink-900 dark:text-ink-100">{key.name}</p>
                <code className="font-mono text-xs text-ink-500 dark:text-ink-400">
                  {key.keyPrefix}…
                  <span className="text-ink-400"> created {formatDate(new Date(key.createdAt))}</span>
                </code>
                <p className="mt-0.5 text-[11px] text-ink-400">
                  {key.rateLimitPerMin}/min
                  {key.dailySpendCapCents !== null
                    ? ` · spent $${(key.spentTodayCents / 100).toFixed(2)} of $${(key.dailySpendCapCents / 100).toFixed(2)} today`
                    : " · no daily cap"}
                </p>
              </div>
              <form action={revokeApiKeyAction}>
                <input type="hidden" name="id" value={key.id} />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-1.5 text-xs font-medium text-red-600 hover:bg-red-50"
                >
                  <Trash2 className="h-3.5 w-3.5" /> Revoke
                </button>
              </form>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
