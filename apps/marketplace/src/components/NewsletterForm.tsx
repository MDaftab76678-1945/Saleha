"use client";

import { useActionState } from "react";
import { Check, Mail } from "lucide-react";
import { subscribeNewsletterAction, type NewsletterState } from "@/app/newsletter/actions";

const initialState: NewsletterState = { ok: false, message: "" };

export function NewsletterForm({
  placeholder,
  submitLabel,
  pendingLabel,
}: {
  placeholder: string;
  submitLabel: string;
  pendingLabel: string;
}) {
  const [state, formAction, pending] = useActionState(subscribeNewsletterAction, initialState);

  if (state.ok) {
    return (
      <p className="flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-sm font-medium text-emerald-300">
        <Check className="h-4 w-4" /> {state.message}
      </p>
    );
  }

  return (
    <form action={formAction} className="flex w-full max-w-md flex-wrap items-center gap-2">
      <label className="relative min-w-0 flex-1">
        <span className="sr-only">Email address</span>
        <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-500" />
        <input
          type="email"
          name="email"
          required
          placeholder={placeholder}
          className="w-full rounded-lg border border-ink-700 bg-ink-900 py-2.5 pl-9 pr-3 text-sm text-ink-100 placeholder:text-ink-500 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/30"
        />
      </label>
      <button
        type="submit"
        disabled={pending}
        className="rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:opacity-60"
      >
        {pending ? pendingLabel : submitLabel}
      </button>
      {state.message && (
        <p className="w-full text-xs text-red-600 dark:text-red-400">{state.message}</p>
      )}
    </form>
  );
}
