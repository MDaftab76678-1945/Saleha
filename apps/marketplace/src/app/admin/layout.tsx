import type { Metadata } from "next";
import Link from "next/link";
import { requireAdmin } from "@/lib/auth";
import { AdminNav } from "./AdminNav";

export const metadata: Metadata = { title: "Admin" };

export default async function AdminLayout({ children }: LayoutProps<"/admin">) {
  const admin = await requireAdmin();

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-6 lg:flex-row">
        <aside className="lg:w-56 lg:shrink-0">
          <div className="rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-3">
            <p className="px-3 pb-2 text-xs font-semibold uppercase tracking-wider text-ink-400">
              Admin console
            </p>
            <AdminNav />
            <p className="mt-3 border-t border-ink-100 dark:border-ink-800 px-3 pt-3 text-xs text-ink-400">
              Signed in as {admin.email}
            </p>
          </div>
          <Link
            href="/dashboard"
            className="mt-3 block px-3 text-sm font-medium text-ink-500 dark:text-ink-400 hover:text-ink-800"
          >
            ← Back to dashboard
          </Link>
        </aside>
        <main className="min-w-0 flex-1">{children}</main>
      </div>
    </div>
  );
}
