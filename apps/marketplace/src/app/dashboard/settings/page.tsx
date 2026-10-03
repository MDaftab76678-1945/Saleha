import type { Metadata } from "next";
import Link from "next/link";
import { requireUser } from "@/lib/auth";
import { prisma } from "@/lib/db";
import {
  changeEmailAction,
  changePasswordAction,
  deleteAccountAction,
  saveProfileAction,
  signOutOtherDevicesAction,
} from "./actions";

export const metadata: Metadata = { title: "Settings" };

const inputCls =
  "w-full rounded-lg border border-ink-300 px-3 py-2 text-sm text-ink-800 placeholder:text-ink-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100 dark:border-ink-600 dark:bg-ink-950 dark:text-ink-100";
const capCls = "mb-1 block text-xs font-medium text-ink-500 dark:text-ink-400";
const cardCls =
  "mt-4 rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900";
const primaryBtn =
  "rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700";
const secondaryBtn =
  "rounded-lg border border-ink-300 px-4 py-2 text-sm font-semibold text-ink-700 transition hover:bg-ink-50 dark:border-ink-600 dark:text-ink-200 dark:hover:bg-ink-800";

const ERROR_TEXTS: Record<string, string> = {
  profile: "We couldn't save that — check the name (2–60 characters) and the URL fields.",
  "password-short": "New password must be at least 8 characters.",
  "password-match": "New passwords don't match.",
  "bad-password": "Current password is incorrect.",
  "email-format": "Enter a valid email address.",
  "email-taken": "That email is already in use.",
  "confirm-match": "Confirmation doesn't match your account email.",
  "has-listings":
    "Delete your active listings first — buyers' purchase history depends on them.",
  "last-admin": "You're the last admin — promote another admin before deleting this account.",
};

function param(searchParams: Record<string, unknown>, key: string): string {
  const value = searchParams[key];
  return typeof value === "string" ? value : "";
}

function Eyebrow({ label, danger = false }: { label: string; danger?: boolean }) {
  return (
    <div className="flex items-center gap-4">
      <span
        className={
          danger
            ? "eyebrow text-red-600 dark:text-red-400"
            : "eyebrow text-brand-700 dark:text-brand-300"
        }
      >
        {label}
      </span>
      <span className="eyebrow-rule" />
    </div>
  );
}

export default async function SettingsPage(props: PageProps<"/dashboard/settings">) {
  const searchParams = await props.searchParams;
  const user = await requireUser("/dashboard/settings");
  const profile = await prisma.user.findUnique({
    where: { id: user.sub },
    select: { name: true, bio: true, website: true, image: true, twitter: true, github: true },
  });
  const listingCount = await prisma.agent.count({ where: { sellerId: user.sub } });

  const saved = param(searchParams, "saved") === "1";
  const security = param(searchParams, "security") === "1";
  const account = param(searchParams, "account") === "1";
  const sessions = param(searchParams, "sessions") === "1";
  const errorMsg = ERROR_TEXTS[param(searchParams, "error")] ?? null;

  const green =
    "mt-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-300";

  return (
    <div className="max-w-3xl">
      <h1 className="text-xl font-semibold tracking-tight text-ink-950 dark:text-white">
        Settings
      </h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        Your account, security and everything tied to it.
      </p>

      {errorMsg && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
          {errorMsg}
        </div>
      )}
      {saved && <div className={green}>Profile saved.</div>}
      {security && (
        <div className={green}>
          Password updated. Every other device has been signed out.
        </div>
      )}
      {account && <div className={green}>Email updated.</div>}
      {sessions && <div className={green}>Signed out of all other devices.</div>}

      {/* Profile */}
      <section className="mt-8">
        <Eyebrow label="Profile" />
        <form action={saveProfileAction} className={cardCls}>
          <label className="block text-sm">
            <span className={capCls}>Display name</span>
            <input
              name="name"
              required
              minLength={2}
              maxLength={60}
              defaultValue={profile?.name ?? user.name}
              className={inputCls}
            />
          </label>

          <label className="mt-4 block text-sm">
            <span className={capCls}>Avatar URL</span>
            <input
              name="image"
              type="url"
              placeholder="https://yoursite.dev/avatar.png"
              defaultValue={profile?.image ?? ""}
              className={inputCls}
            />
          </label>

          <label className="mt-4 block text-sm">
            <span className={capCls}>Website</span>
            <input
              name="website"
              type="url"
              placeholder="https://yoursite.dev"
              defaultValue={profile?.website ?? ""}
              className={inputCls}
            />
          </label>

          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="block text-sm">
              <span className={capCls}>Twitter / X handle</span>
              <input
                name="twitter"
                placeholder="saleha_ai"
                maxLength={40}
                defaultValue={profile?.twitter ?? ""}
                className={inputCls}
              />
            </label>
            <label className="block text-sm">
              <span className={capCls}>GitHub handle</span>
              <input
                name="github"
                placeholder="saleha"
                maxLength={40}
                defaultValue={profile?.github ?? ""}
                className={inputCls}
              />
            </label>
          </div>

          <label className="mt-4 block text-sm">
            <span className={capCls}>Bio</span>
            <textarea
              name="bio"
              rows={4}
              maxLength={500}
              placeholder="What do you build? Which problems do your agents solve?"
              defaultValue={profile?.bio ?? ""}
              className={inputCls}
            />
          </label>

          <div className="mt-5 flex items-center justify-between gap-3">
            <p className="text-xs text-ink-400">Signed in as {user.email}.</p>
            <button type="submit" className={primaryBtn}>
              Save profile
            </button>
          </div>
        </form>
      </section>

      {/* Account */}
      <section className="mt-10">
        <Eyebrow label="Account" />
        <form action={changeEmailAction} className={cardCls}>
          <p className="text-sm text-ink-600 dark:text-ink-300">
            Your sign-in email — used for receipts and security alerts.
          </p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="block text-sm">
              <span className={capCls}>New email</span>
              <input name="next-email" type="email" required placeholder="you@example.com" className={inputCls} />
            </label>
            <label className="block text-sm">
              <span className={capCls}>Confirm password</span>
              <input name="current-password" type="password" required autoComplete="current-password" className={inputCls} />
            </label>
          </div>
          <div className="mt-5 flex justify-end">
            <button type="submit" className={primaryBtn}>
              Update email
            </button>
          </div>
        </form>
      </section>

      {/* Security */}
      <section className="mt-10">
        <Eyebrow label="Security" />
        <div className={cardCls}>
          <form action={changePasswordAction}>
            <p className="text-sm text-ink-600 dark:text-ink-300">
              Changing your password signs out every other device.
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-3">
              <label className="block text-sm">
                <span className={capCls}>Current password</span>
                <input name="current" type="password" required autoComplete="current-password" className={inputCls} />
              </label>
              <label className="block text-sm">
                <span className={capCls}>New password</span>
                <input name="next" type="password" required minLength={8} autoComplete="new-password" className={inputCls} />
              </label>
              <label className="block text-sm">
                <span className={capCls}>Confirm new password</span>
                <input name="confirm" type="password" required minLength={8} autoComplete="new-password" className={inputCls} />
              </label>
            </div>
            <div className="mt-5 flex justify-end">
              <button type="submit" className={primaryBtn}>
                Change password
              </button>
            </div>
          </form>

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-ink-200 pt-5 dark:border-ink-700">
            <div>
              <p className="text-sm font-medium text-ink-900 dark:text-ink-100">
                Signed in as {user.email}
              </p>
              <p className="text-xs text-ink-400">Sessions last 7 days.</p>
            </div>
            <form action={signOutOtherDevicesAction}>
              <button type="submit" className={secondaryBtn}>
                Sign out all other devices
              </button>
            </form>
          </div>
        </div>
      </section>

      {/* Developer */}
      <section className="mt-10">
        <Eyebrow label="Developer" />
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          {[
            { href: "/dashboard/api-keys", title: "API keys", body: "Create and revoke sk_ keys." },
            { href: "/dashboard/webhooks", title: "Webhooks", body: "Endpoints, secrets, retries." },
            { href: "/dashboard/gateway", title: "Gateway", body: "Connected inbox channels." },
          ].map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-xl border border-ink-200 bg-white p-4 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md dark:border-ink-700 dark:bg-ink-900"
            >
              <p className="text-sm font-semibold text-ink-950 dark:text-white">{item.title}</p>
              <p className="mt-1 text-xs text-ink-500 dark:text-ink-400">{item.body}</p>
            </Link>
          ))}
        </div>
      </section>

      {/* Danger zone */}
      <section className="mt-10">
        <Eyebrow label="Danger zone" danger />
        <form
          action={deleteAccountAction}
          className="mt-4 rounded-2xl border border-red-200 bg-red-50/50 p-6 dark:border-red-500/25 dark:bg-red-500/[0.06]"
        >
          <h2 className="text-sm font-semibold text-red-900 dark:text-red-200">
            Delete this account
          </h2>
          <p className="mt-1 text-sm leading-6 text-red-700 dark:text-red-300/90">
            Permanently removes your profile, reviews, API keys and connected services. This
            cannot be undone.
            {listingCount > 0 && (
              <>
                {" "}
                <strong>
                  You currently have {listingCount} listing{listingCount === 1 ? "" : "s"} —
                  delete them first.
                </strong>
              </>
            )}
          </p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="block text-sm">
              <span className={capCls}>Type your email to confirm</span>
              <input
                name="confirm-email"
                type="email"
                required
                placeholder={user.email}
                className={inputCls}
              />
            </label>
            <label className="block text-sm">
              <span className={capCls}>Account password</span>
              <input
                name="password"
                type="password"
                required
                autoComplete="current-password"
                className={inputCls}
              />
            </label>
          </div>
          <div className="mt-5 flex justify-end">
            <button
              type="submit"
              className="rounded-lg bg-red-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-red-700"
            >
              Delete account
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
