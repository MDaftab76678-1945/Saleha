"use client";

import { useActionState } from "react";
import Link from "next/link";
import { loginAction, registerAction } from "@/app/(auth)/actions";
import type { AuthFormState } from "@/lib/validators";

type Props = {
  mode: "login" | "register";
  next?: string;
  resetDone?: boolean;
};

const initialState: AuthFormState = {};

function FieldError({ messages }: { messages?: string[] }) {
  if (!messages?.length) return null;
  return <p className="mt-1 text-xs text-red-600">{messages[0]}</p>;
}

export function AuthForm({ mode, next, resetDone }: Props) {
  const action = mode === "login" ? loginAction : registerAction;
  const [state, formAction, pending] = useActionState(action, initialState);

  return (
    <div className="rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-8 shadow-sm">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
          {mode === "login" ? "Welcome back" : "Create your account"}
        </h1>
        <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
          {mode === "login"
            ? "Sign in to your Saleha dashboard."
            : "Buy agents, publish your own, earn revenue."}
        </p>
      </div>

      {resetDone && (
        <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300">
          Password updated — sign in with your new password.
        </div>
      )}

      {state.error && (
        <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {state.error}
        </div>
      )}

      <form action={formAction} className="space-y-4">
        <input type="hidden" name="next" value={next ?? "/dashboard"} />

        {mode === "register" && (
          <div>
            <label htmlFor="name" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              Full name
            </label>
            <input
              id="name"
              name="name"
              type="text"
              required
              autoComplete="name"
              className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
              placeholder="Saleha Khan"
            />
            <FieldError messages={state.fieldErrors?.name} />
          </div>
        )}

        <div>
          <label htmlFor="email" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Email
          </label>
          <input
            id="email"
            name="email"
            type="email"
            required
            autoComplete="email"
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            placeholder="you@company.com"
          />
          <FieldError messages={state.fieldErrors?.email} />
        </div>

        <div>
          <label htmlFor="password" className="block text-sm font-medium text-ink-700 dark:text-ink-300">
            Password
          </label>
          <input
            id="password"
            name="password"
            type="password"
            required
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            className="mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100"
            placeholder={mode === "login" ? "••••••••" : "At least 8 characters"}
          />
          <FieldError messages={state.fieldErrors?.password} />
          {mode === "login" && (
            <div className="mt-1.5 text-right">
              <Link
                href="/forgot-password"
                className="text-xs font-medium text-brand-700 hover:underline dark:text-brand-300"
              >
                Forgot password?
              </Link>
            </div>
          )}
        </div>

        {mode === "register" && (
          <fieldset>
            <legend className="block text-sm font-medium text-ink-700 dark:text-ink-300">
              I want to
            </legend>
            <div className="mt-2 grid grid-cols-2 gap-3">
              <label className="cursor-pointer rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-3 text-sm transition has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                <input type="radio" name="role" value="BUYER" defaultChecked className="sr-only" />
                <span className="font-semibold text-ink-900 dark:text-ink-100">Buy agents</span>
                <span className="mt-0.5 block text-xs text-ink-500 dark:text-ink-400">Discover &amp; run</span>
              </label>
              <label className="cursor-pointer rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-3 text-sm transition has-[:checked]:border-brand-600 has-[:checked]:bg-brand-50">
                <input type="radio" name="role" value="SELLER" className="sr-only" />
                <span className="font-semibold text-ink-900 dark:text-ink-100">Sell agents</span>
                <span className="mt-0.5 block text-xs text-ink-500 dark:text-ink-400">Publish &amp; earn</span>
              </label>
            </div>
          </fieldset>
        )}

        <button
          type="submit"
          disabled={pending}
          className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700 disabled:opacity-60"
        >
          {pending
            ? "Please wait…"
            : mode === "login"
              ? "Sign in"
              : "Create account"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-ink-500 dark:text-ink-400">
        {mode === "login" ? (
          <>
            New to Saleha?{" "}
            <Link href="/register" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              Create an account
            </Link>
          </>
        ) : (
          <>
            Already have an account?{" "}
            <Link href="/login" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
              Sign in
            </Link>
          </>
        )}
      </p>

      {mode === "login" && (
        <p className="mt-4 rounded-lg bg-ink-50 dark:bg-ink-800 px-3 py-2 text-center text-xs text-ink-500 dark:text-ink-400">
          Demo accounts — admin@saleha.dev · seller@saleha.dev · buyer@saleha.dev
          <br />
          password: <span className="font-mono">saleha123</span>
        </p>
      )}
    </div>
  );
}
