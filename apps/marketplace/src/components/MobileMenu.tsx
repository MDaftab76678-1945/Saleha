"use client";

import { useEffect } from "react";
import { logoutAction } from "@/app/(auth)/actions";

type NavItem = { href: string; label: string };

export function MobileMenu({ navLinks, user }: { navLinks: NavItem[]; user: { name: string } | null }) {
  useEffect(() => {
    function onResize() {
      if (window.innerWidth >= 768) {
        document.getElementById("mobile-nav")?.removeAttribute("open");
      }
    }
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  return (
    <details id="mobile-nav" className="group relative md:hidden">
      <summary
        className="flex h-9 w-9 cursor-pointer list-none items-center justify-center rounded-lg border border-ink-200 dark:border-ink-700 bg-white/70 dark:bg-ink-900 text-ink-700 dark:text-ink-300 transition hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900/70 dark:text-ink-200 [&::-webkit-details-marker]:hidden"
        aria-label="Open menu"
      >
        <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
      </summary>
      <div className="absolute right-0 top-12 z-50 w-64 rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-3 shadow-2xl dark:border-ink-700 dark:bg-ink-900">
        <nav className="flex flex-col">
          {navLinks.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="rounded-lg px-3 py-2.5 text-sm font-medium text-ink-700 dark:text-ink-300 transition hover:bg-ink-50 dark:hover:bg-ink-800 hover:text-ink-950 dark:text-ink-200 dark:hover:bg-ink-800 dark:hover:text-white"
            >
              {link.label}
            </a>
          ))}
        </nav>
        <div className="mt-2 border-t border-ink-100 dark:border-ink-800 pt-2 dark:border-ink-800">
          {user ? (
            <a
              href="/dashboard"
              className="block rounded-lg px-3 py-2.5 text-sm font-medium text-ink-700 dark:text-ink-300 transition hover:bg-ink-50 dark:text-ink-200 dark:hover:bg-ink-800"
            >
              Dashboard · {user.name}
            </a>
          ) : (
            <>
              <a
                href="/login"
                className="block rounded-lg px-3 py-2.5 text-sm font-medium text-ink-700 dark:text-ink-300 transition hover:bg-ink-50 dark:text-ink-200 dark:hover:bg-ink-800"
              >
                Sign in
              </a>
              <a
                href="/register"
                className="mt-1 block rounded-lg bg-ink-950 px-3 py-2.5 text-center text-sm font-semibold text-white transition hover:bg-ink-800 dark:bg-brand-600 dark:hover:bg-brand-500"
              >
                Get started
              </a>
            </>
          )}
          {user && (
            <form action={logoutAction}>
              <button
                type="submit"
                className="w-full rounded-lg px-3 py-2.5 text-left text-sm font-medium text-ink-500 dark:text-ink-400 transition hover:bg-ink-50 dark:hover:bg-ink-800 hover:text-ink-800 dark:text-ink-400 dark:hover:bg-ink-800 dark:hover:text-ink-200"
              >
                Sign out
              </button>
            </form>
          )}
        </div>
      </div>
    </details>
  );
}
