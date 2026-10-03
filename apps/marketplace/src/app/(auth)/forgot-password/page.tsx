import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getSession } from "@/lib/auth";
import { requestPasswordResetAction } from "@/app/(auth)/actions";

export const metadata: Metadata = { title: "Forgot password" };

const inputCls =
  "mt-1 w-full rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm outline-none transition focus:border-brand-500 focus:ring-2 focus:ring-brand-100";

export default async function ForgotPasswordPage(props: PageProps<"/forgot-password">) {
  const searchParams = await props.searchParams;
  if (await getSession()) redirect("/dashboard");

  const sent = searchParams.sent === "1";
  const link =
    typeof searchParams.link === "string" && searchParams.link.startsWith("/reset-password?")
      ? searchParams.link
      : null;

  return (
    <>
      <h2 className="sr-only">Forgot password</h2>
      <div className="rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-8 shadow-sm">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">
            {sent ? "Check your inbox" : "Reset your password"}
          </h1>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            {sent
              ? "If an account exists for that email, a reset link is on its way. It expires in 30 minutes."
              : "Enter your account email and we&apos;ll send a single-use reset link."}
          </p>
        </div>

        {sent ? (
          <>
            {link && (
              <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
                <p className="font-semibold">Dev mode — reset link</p>
                <p className="mt-1 text-xs">Email delivery isn&apos;t configured in this environment.</p>
                <Link
                  href={link}
                  className="mt-2 inline-block break-all font-mono text-xs font-medium text-amber-900 underline dark:text-amber-200"
                >
                  {link}
                </Link>
              </div>
            )}
            <div className="flex items-center justify-between">
              <Link
                href="/login"
                className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
              >
                ← Back to sign in
              </Link>
              <Link
                href="/forgot-password"
                className="text-sm font-medium text-ink-500 hover:underline dark:text-ink-400"
              >
                Try another email
              </Link>
            </div>
          </>
        ) : (
          <form action={requestPasswordResetAction} className="space-y-4">
            <div>
              <label
                htmlFor="email"
                className="block text-sm font-medium text-ink-700 dark:text-ink-300"
              >
                Email
              </label>
              <input
                id="email"
                name="email"
                type="email"
                required
                autoComplete="email"
                className={inputCls}
                placeholder="you@company.com"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-brand-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
            >
              Send reset link
            </button>
          </form>
        )}

        {!sent && (
          <p className="mt-6 text-center text-sm text-ink-500 dark:text-ink-400">
            Remembered it?{" "}
            <Link
              href="/login"
              className="font-medium text-brand-700 hover:underline dark:text-brand-300"
            >
              Sign in
            </Link>
          </p>
        )}
      </div>
    </>
  );
}
