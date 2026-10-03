import Link from "next/link";
import { Rss } from "lucide-react";
import { NewsletterForm } from "@/components/NewsletterForm";
import { RoboLogo } from "@/components/RoboLogo";
import { getLocale, translate } from "@/lib/i18n";

export async function Footer() {
  const locale = await getLocale();
  const t = (key: string) => translate(locale, key);

  return (
    <footer className="border-t border-ink-800 bg-ink-950">
      <div className="mx-auto grid max-w-7xl gap-8 px-4 py-14 sm:grid-cols-2 sm:px-6 lg:grid-cols-4 lg:px-8">
        <div>
          <div className="flex items-center gap-2.5">
            <RoboLogo size={28} />
            <span className="font-display text-base font-medium tracking-[-0.01em] text-white">
              Saleha
            </span>
          </div>
          <p className="mt-3 text-sm leading-6 text-ink-400">{t("footer.tagline")}</p>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-ink-100">{t("footer.marketplace")}</h3>
          <ul className="mt-3 space-y-2 text-sm text-ink-400">
            <li><Link href="/browse" className="transition hover:text-white">{t("footer.browse")}</Link></li>
            <li><Link href="/categories" className="transition hover:text-white">{t("footer.allCategories")}</Link></li>
            <li><Link href="/leaderboard" className="transition hover:text-white">{t("footer.leaderboard")}</Link></li>
            <li><Link href="/pricing" className="transition hover:text-white">{t("footer.pricing")}</Link></li>
          </ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-ink-100">{t("footer.sellers")}</h3>
          <ul className="mt-3 space-y-2 text-sm text-ink-400">
            <li><Link href="/register" className="transition hover:text-white">{t("footer.startSelling")}</Link></li>
            <li><Link href="/dashboard/agents/new" className="transition hover:text-white">{t("footer.publishAgent")}</Link></li>
            <li><Link href="/docs" className="transition hover:text-white">{t("footer.docs")}</Link></li>
          </ul>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-ink-100">{t("footer.trust")}</h3>
          <ul className="mt-3 space-y-2 text-sm text-ink-400">
            <li><Link href="/security" className="transition hover:text-white">{t("footer.security")}</Link></li>
            <li><Link href="/docs/registry-api" className="transition hover:text-white">{t("footer.registryApi")}</Link></li>
            <li><Link href="/benchmarks" className="transition hover:text-white">{t("footer.benchmarks")}</Link></li>
          </ul>
        </div>
      </div>
      <div className="border-t border-ink-800">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-5 px-4 py-7 sm:px-6 lg:px-8">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-semibold text-ink-100">
              {t("footer.digestTitle")}
              <a
                href="/rss.xml"
                aria-label="RSS feed"
                className="text-ink-500 transition hover:text-brand-400"
              >
                <Rss className="h-3.5 w-3.5" />
              </a>
            </h3>
            <p className="mt-1 text-xs leading-5 text-ink-500">
              {t("footer.digestBlurb")}{" "}
              <a href="/rss.xml" className="font-medium text-brand-300 transition hover:text-brand-200 hover:underline">
                {t("footer.rss")}
              </a>
              .
            </p>
          </div>
          <NewsletterForm
            placeholder={t("footer.placeholder")}
            submitLabel={t("footer.subscribe")}
            pendingLabel={t("footer.joining")}
          />
        </div>
      </div>
      <div className="border-t border-ink-800 py-6">
        <p className="mx-auto max-w-7xl px-4 text-xs text-ink-500 sm:px-6 lg:px-8">
          © {new Date().getFullYear()} Saleha. {t("footer.rights")}
        </p>
      </div>
    </footer>
  );
}
