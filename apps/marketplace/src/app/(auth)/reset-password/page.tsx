import type { Metadata } from "next";
import Link from "next/link";
import { resetPasswordAction } from "@/app/(auth)/actions";

export const metadata: Metadata = { title: "Reset password" };

const inputCls =
  "mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

const ERROR_TEXTS: Record<string, string> = {
  invalid: "This reset link is invalid. Request a new one below.",
  expired: "This reset link has expired — request a fresh one. Links last 30 minutes.",
  short: "New password must be at least 8 characters.",
  match: "New passwords don't match.",
};

export default async function ResetPasswordPage(props: PageProps<"/reset-password">) {
  const searchParams = await props.searchParams;

  const token = typeof searchParams.token === "string" ? searchParams.token : "";
  const errorCode = typeof searchParams.error === "string" ? searchParams.error : "";
  const errorMsg = ERROR_TEXTS[errorCode] ?? null;
  const hasToken = token.length >= 10;

  return (
    <>
      <h2 className="sr-only">Reset password</h2>
      <div className="rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-8 shadow-sm">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
            Choose a new password
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            {hasToken
              ? "Setting a new password signs out every other device."
              : "This link is missing or malformed."}
          </p>
        </div>

        {errorMsg && (
          <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
            {errorMsg}
          </div>
        )}

        {hasToken ? (
          <form action={resetPasswordAction} className="space-y-4">
            <input type="hidden" name="token" value={token} />
            <div>
              <label
                htmlFor="next"
                className="block text-sm font-medium text-ink-700 dark:text-ink-300"
              >
                New password
              </label>
              <input
                id="next"
                name="next"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                className={inputCls}
                placeholder="At least 8 characters"
              />
            </div>
            <div>
              <label
                htmlFor="confirm"
                className="block text-sm font-medium text-ink-700 dark:text-ink-300"
              >
                Confirm new password
              </label>
              <input
                id="confirm"
                name="confirm"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                className={inputCls}
                placeholder="Repeat it"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
            >
              Set new password
            </button>
          </form>
        ) : (
          <Link
            href="/forgot-password"
            className="inline-block text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
          >
            Request a new reset link →
          </Link>
        )}

        <p className="mt-6 text-center text-sm text-ink-500 dark:text-ink-400">
          <Link
            href="/login"
            className="font-medium text-brand-700 hover:underline dark:text-brand-300"
          >
            Back to sign in
          </Link>
        </p>
      </div>
    </>
  );
}
