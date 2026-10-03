import Link from "next/link";
import { Languages } from "lucide-react";
import { getCurrentUser } from "@/lib/auth";
import { logoutAction } from "@/app/(auth)/actions";
import { setLocaleAction } from "@/app/locale/actions";
import { getLocale, translate } from "@/lib/i18n";
import { ThemeToggle } from "@/components/ThemeToggle";
import { CommandPalette } from "@/components/CommandPalette";
import { MobileMenu } from "@/components/MobileMenu";
import { RoboLogo } from "@/components/RoboLogo";

const navKeys = [
  { href: "/browse", key: "nav.browse" },
  { href: "/categories", key: "nav.categories" },
  { href: "/skills", key: "nav.skills" },
  { href: "/mcp", key: "nav.mcp" },
  { href: "/stack", key: "nav.stack" },
  { href: "/compose", key: "nav.compose" },
  { href: "/leaderboard", key: "nav.leaderboard" },
  { href: "/benchmarks", key: "nav.benchmarks" },
  { href: "/pricing", key: "nav.pricing" },
];

export async function Header() {
  const [user, locale] = await Promise.all([getCurrentUser(), getLocale()]);
  const t = (key: string) => translate(locale, key);
  const navLinks = navKeys.map((link) => ({ href: link.href, label: t(link.key) }));
  const nextLocale = locale === "en" ? "ur" : "en";

  return (
    <header className="sticky top-0 z-40 border-b border-ink-200/70 dark:border-ink-700 bg-canvas/75 dark:bg-surface-dark/75 shadow-[0_4px_24px_-16px_rgba(30,27,24,0.28)] backdrop-blur-xl supports-[backdrop-filter]:bg-canvas/65 dark:border-ink-800 dark:shadow-black/20">
      <div className="mx-auto flex h-16 max-w-7xl items-center gap-8 px-4 sm:px-6 lg:px-8">
        <Link href="/" className="group flex items-center gap-2.5">
          <RoboLogo
            size={32}
            className="drop-shadow-[0_2px_8px_rgba(18,189,99,0.45)] transition duration-300 group-hover:rotate-6 group-hover:scale-105"
          />
          <span className="font-display text-lg font-medium tracking-[-0.01em] text-ink-950 dark:text-white">
            Saleha
          </span>
        </Link>

        <nav className="hidden items-center gap-6 md:flex">
          {navLinks.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="relative text-sm font-medium text-ink-600 dark:text-ink-300 transition hover:text-ink-950 dark:text-ink-300 dark:hover:text-white"
            >
              {link.label}
              <span className="absolute -bottom-1.5 left-0 h-0.5 w-0 rounded-full bg-gradient-to-r from-brand-500 to-brand-700 transition-all duration-300 hover:w-full" />
            </Link>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2 sm:gap-3">
          <CommandPalette />
          <ThemeToggle />
          <form action={setLocaleAction}>
            <input type="hidden" name="locale" value={nextLocale} />
            <button
              type="submit"
              aria-label="Switch language"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-ink-200 bg-white/70 px-2.5 text-xs font-semibold text-ink-600 transition hover:border-brand-300 hover:text-brand-700 dark:border-ink-700 dark:bg-ink-900/70 dark:text-ink-300"
            >
              <Languages className="h-3.5 w-3.5" />
              {t("toggle.language")}
            </button>
          </form>
          <MobileMenu navLinks={navLinks} user={user ? { name: user.name } : null} />
          {user ? (
            <>
              <Link
                href="/dashboard"
                className="hidden text-sm font-medium text-ink-600 dark:text-ink-300 transition hover:text-ink-950 dark:hover:text-white sm:block"
              >
                {t("auth.dashboard")}
              </Link>
              <span className="hidden items-center gap-2 rounded-full border border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800 py-1 pl-1 pr-3 text-sm sm:flex">
                {user.img ? (
                  // eslint-disable-next-line @next/next/no-img-element -- arbitrary user-supplied avatar URLs
                  <img
                    src={user.img}
                    alt=""
                    width={24}
                    height={24}
                    className="h-6 w-6 rounded-full object-cover"
                  />
                ) : (
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white">
                    {user.name.charAt(0).toUpperCase()}
                  </span>
                )}
                <span className="max-w-32 truncate font-medium text-ink-800 dark:text-ink-200">
                  {user.name}
                </span>
              </span>
              <form action={logoutAction}>
                <button
                  type="submit"
                  className="rounded-lg px-3 py-2 text-sm font-medium text-ink-500 dark:text-ink-400 transition hover:bg-ink-100 dark:hover:bg-ink-800 hover:text-ink-800"
                >
                  {t("auth.signOut")}
                </button>
              </form>
            </>
          ) : (
            <>
              <Link
                href="/login"
                className="rounded-lg px-3 py-2 text-sm font-medium text-ink-600 dark:text-ink-300 transition hover:bg-ink-50 dark:hover:bg-ink-800 hover:text-ink-950 dark:hover:text-white"
              >
                {t("auth.signIn")}
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-700"
              >
                {t("auth.getStarted")}
              </Link>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
