import Link from "next/link";
import {
  ArrowRight,
  BadgeCheck,
  Braces,
  LineChart,
  Rocket,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { SearchBar } from "@/components/SearchBar";
import { AgentCard } from "@/components/AgentCard";
import { CategoryIcon, categoryChipClass } from "@/components/CategoryIcon";
import { Reveal } from "@/components/Reveal";
import { TiltCard } from "@/components/TiltCard";
import { StatCounter } from "@/components/StatCounter";
import { HeroTerminal } from "@/components/HeroTerminal";
import { HouseCrest } from "@/components/HouseCrest";
import { MouseGlow } from "@/components/MouseGlow";
import { MagneticButton } from "@/components/MagneticButton";
import { MiniBot } from "@/components/MiniBot";
import { getLocale, translate } from "@/lib/i18n";
import {
  getFeaturedAgents,
  getNewestAgents,
  getTrendingAgents,
  listCategories,
  getMarketplaceStats,
} from "@/lib/queries";
import { formatCompactNumber } from "@/lib/utils";

const steps = [
  {
    icon: Braces,
    title: "Structured manifest",
    body: "Sellers publish a validated manifest: capabilities, tools, permissions, models and install command.",
  },
  {
    icon: ShieldCheck,
    title: "Automated risk scoring",
    body: "Every manifest is scored for permission danger and data access. Buyers see a public security report.",
  },
  {
    icon: Terminal,
    title: "Try in the sandbox",
    body: "Run curated demos in a network-isolated container before you spend a cent.",
  },
  {
    icon: Rocket,
    title: "Install and ship",
    body: "One install command, versioned releases and a CLI that keeps listings in sync with your repo.",
  },
];

export default async function HomePage() {
  const [featured, trending, newest, categories, stats, locale] = await Promise.all([
    getFeaturedAgents(6),
    getTrendingAgents(8),
    getNewestAgents(6),
    listCategories(),
    getMarketplaceStats(),
    getLocale(),
  ]);
  const t = (key: string) => translate(locale, key);

  return (
    <div>
      {/* Hero */}
      <section className="relative overflow-hidden border-b border-ink-200 dark:border-ink-700 bg-gradient-to-b from-brand-50 via-canvas to-canvas dark:from-ink-900 dark:via-ink-950 dark:to-ink-950">
        <span
          className="orb orb-brand anim-float"
          style={{ width: 460, height: 460, top: -160, left: -140 }}
          aria-hidden
        />
        <span
          className="orb orb-blue anim-float-slow"
          style={{ width: 420, height: 420, top: -120, right: -160 }}
          aria-hidden
        />
        <span
          className="orb orb-cyan anim-float-slow"
          style={{ width: 320, height: 320, bottom: -180, left: "42%" }}
          aria-hidden
        />
        <MouseGlow />
        <span aria-hidden className="absolute left-[3%] top-24 hidden opacity-90 xl:block">
          <MiniBot pose="wave" signal size={92} className="anim-fade-up anim-delay-500" />
        </span>
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.35]"
          style={{
            backgroundImage:
              "linear-gradient(to right, rgba(18,189,99,0.09) 1px, transparent 1px), linear-gradient(to bottom, rgba(18,189,99,0.09) 1px, transparent 1px)",
            backgroundSize: "56px 56px",
            maskImage: "radial-gradient(ellipse 70% 60% at 50% 0%, black, transparent)",
          }}
          aria-hidden
        />
        <div className="relative mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-4xl">
            <div className="poster relative px-5 py-7 text-center sm:px-10 sm:py-9">
              <div className="poster-label flex items-start justify-between gap-4 text-left">
                <span>House of Saleha — the autonomous goods house</span>
                <span className="shrink-0 text-right">No. 01 · MMXXVI</span>
              </div>

              <div aria-hidden className="poster-word mt-4 sm:mt-5">
                Saleha
              </div>

              <HouseCrest className="absolute bottom-4 right-4 h-14 w-14 -rotate-6 [color:var(--poster-fg)] sm:bottom-7 sm:right-8 sm:h-24 sm:w-24" />

              <span className="anim-fade-up relative z-10 mt-5 inline-flex items-center gap-2 rounded-full border border-brand-200/80 bg-white/70 dark:border-brand-500/40 dark:bg-ink-900 px-3 py-1 text-xs font-medium text-brand-700 dark:text-brand-300 shadow-sm backdrop-blur">
                <BadgeCheck className="h-3.5 w-3.5" />
                {t("hero.badge")}
              </span>

              <h1 className="anim-fade-up anim-delay-150 relative z-10 mt-4 text-2xl font-semibold tracking-tight text-ink-950 dark:text-white sm:text-3xl">
                {t("hero.title1")}
                <span className="gradient-text block sm:inline">{t("hero.title2")}</span>
              </h1>

              <p className="anim-fade-up anim-delay-300 relative z-10 mx-auto mt-4 max-w-2xl text-sm leading-6 text-ink-600 dark:text-ink-300 sm:text-base sm:leading-7">
                {t("hero.subtitle")}
              </p>

              <div className="poster-label relative z-10 mt-6 flex justify-center sm:mt-7">
                <span className="max-w-xl pr-16 sm:pr-28">
                  Free to list · 85% to sellers · no fee to buyers — Saleha
                  marketplace
                </span>
              </div>
            </div>

            <div className="anim-fade-up anim-delay-500 mt-8 flex justify-center">
              <SearchBar large />
            </div>
            <div className="anim-fade-up anim-delay-500 mt-6 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-sm text-ink-500 dark:text-ink-400">
              <span>
                <strong className="text-ink-900 dark:text-ink-100">
                  <StatCounter value={stats.agents} />
                </strong>{" "}
                {t("hero.stat.agents")}
              </span>
              <span>
                <strong className="text-ink-900 dark:text-ink-100">
                  <StatCounter value={stats.sellers} />
                </strong>{" "}
                {t("hero.stat.sellers")}
              </span>
              <span>
                <strong className="text-ink-900 dark:text-ink-100">{formatCompactNumber(stats.downloads)}</strong>{" "}
                {t("hero.stat.installs")}
              </span>
              <span>
                <strong className="text-ink-900 dark:text-ink-100">
                  <StatCounter value={stats.reviews} />
                </strong>{" "}
                {t("hero.stat.reviews")}
              </span>
            </div>

            <HeroTerminal />
          </div>
        </div>
      </section>

      {/* Ticker */}
      <div className="marquee" aria-hidden>
        <div className="marquee-track">
          {[0, 1].map((copy) => (
            <span key={copy} className="marquee-item">
              <span>Manifest-verified</span>
              <span className="marquee-sep">✦</span>
              <span>Risk-scored</span>
              <span className="marquee-sep">✦</span>
              <span>Sandbox-tested</span>
              <span className="marquee-sep">✦</span>
              <span>One-command install</span>
              <span className="marquee-sep">✦</span>
              <span>Free to list</span>
              <span className="marquee-sep">✦</span>
              <span>Keep 85%</span>
              <span className="marquee-sep">✦</span>
            </span>
          ))}
        </div>
      </div>

      {/* Categories */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 01 — Departments</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-3 flex items-end justify-between">
          <div>
            <h2 className="text-xl font-semibold text-ink-950 dark:text-white">Browse by category</h2>
            <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
              Curated agents organised by the job they do.
            </p>
          </div>
          <Link href="/categories" className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">
            All categories
          </Link>
        </div>
        <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
          {categories.map((category, index) => (
            <Reveal key={category.id} delay={index * 60}>
              <Link
                href={`/categories/${category.slug}`}
                className="glass-card block h-full rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-4"
              >
                <div className={`flex h-9 w-9 items-center justify-center rounded-lg shadow-md ${categoryChipClass(category.slug)}`}>
                  <CategoryIcon slug={category.slug} className="h-4.5 w-4.5" />
                </div>
                <p className="mt-3 text-sm font-semibold text-ink-900 dark:text-ink-100">{category.name}</p>
                <p className="text-xs text-ink-500 dark:text-ink-400">
                  {category._count.agents} agent{category._count.agents === 1 ? "" : "s"}
                </p>
              </Link>
            </Reveal>
          ))}
        </div>
      </section>

      {/* Featured */}
      <section className="border-y border-ink-200 dark:border-ink-700 bg-ink-50 dark:bg-ink-800">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="flex items-center gap-4">
            <span className="eyebrow text-brand-700 dark:text-brand-300">§ 02 — Editor&apos;s selection</span>
            <span className="eyebrow-rule" />
          </div>
          <div className="mt-3 flex items-end justify-between">
            <div>
              <h2 className="text-xl font-semibold text-ink-950 dark:text-white">
                Featured agents<span className="fn-mark">1</span>
              </h2>
              <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
                Editor-picked, verified sellers with proven installs.
              </p>
            </div>
            <Link href="/browse?sort=rating" className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">
              View all
            </Link>
          </div>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {featured.map((agent, index) => (
              <Reveal key={agent.id} delay={index * 70}>
                <TiltCard className="h-full">
                  <AgentCard agent={agent} />
                </TiltCard>
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* How it works */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 03 — The trust pipeline</span>
          <span className="eyebrow-rule" />
        </div>
        <h2 className="mt-3 text-xl font-semibold text-ink-950 dark:text-white">How Saleha works</h2>
        <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
          A trust pipeline every listing must pass before buyers see it.
        </p>
        <div className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((step, index) => (
            <Reveal key={step.title} delay={index * 80}>
              <div className="relative h-full overflow-hidden rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-5 transition duration-300 hover:-translate-y-1 hover:border-brand-300 hover:shadow-xl hover:shadow-brand-100/50">
                <span className="absolute right-4 top-4 text-xs font-semibold text-ink-300">
                  0{index + 1}
                </span>
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-50 text-brand-700 transition duration-300 group-hover:bg-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
                  <step.icon className="h-5 w-5" />
                </span>
                <h3 className="mt-3 text-sm font-semibold text-ink-950 dark:text-white">{step.title}</h3>
                <p className="mt-1.5 text-sm leading-6 text-ink-500 dark:text-ink-400">{step.body}</p>
              </div>
            </Reveal>
          ))}
        </div>
      </section>

      {/* Trending */}
      <section className="border-t border-ink-200 dark:border-ink-700">
        <div className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
          <div className="flex items-center gap-4">
            <span className="eyebrow text-brand-700 dark:text-brand-300">§ 04 — The standings</span>
            <span className="eyebrow-rule" />
          </div>
          <div className="mt-3 flex items-end justify-between">
            <div>
              <h2 className="text-xl font-semibold text-ink-950 dark:text-white">
                Trending this week<span className="fn-mark">2</span>
              </h2>
              <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">Ranked by installs across the marketplace.</p>
            </div>
            <Link href="/leaderboard" className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">
              Leaderboard
            </Link>
          </div>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {trending.slice(0, 8).map((agent, index) => (
              <Reveal key={agent.id} delay={(index % 4) * 60}>
                <AgentCard agent={agent} />
              </Reveal>
            ))}
          </div>
        </div>
      </section>

      {/* Seller CTA */}
      <section className="relative overflow-hidden border-t border-ink-200 dark:border-ink-700 bg-ink-950">
        <span
          className="orb anim-float"
          style={{ width: 380, height: 380, top: -140, right: -80, background: "radial-gradient(circle at 30% 30%, rgba(18,189,99,0.5), transparent 70%)" }}
          aria-hidden
        />
        <span
          className="orb anim-float-slow"
          style={{ width: 320, height: 320, bottom: -160, left: -60, background: "radial-gradient(circle at 30% 30%, rgba(56,189,248,0.4), transparent 70%)" }}
          aria-hidden
        />
        <div className="relative mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-4 py-14 sm:px-6 md:flex-row md:items-center lg:px-8">
          <div>
            <div className="flex items-center gap-4">
              <span className="eyebrow text-brand-300">§ 05 — Open consignment</span>
              <span className="h-px flex-1 bg-gradient-to-r from-ink-700 to-transparent" />
            </div>
            <h2 className="mt-3 text-xl font-semibold text-white">
              Publish your agent.{" "}
              <span className="shimmer-text">Keep 85%.</span>
              <span className="fn-mark">3</span>
            </h2>
            <p className="mt-2 max-w-xl text-sm leading-6 text-ink-400">
              Free listings, zero upfront cost. Publish from the dashboard or the CLI with a
              single manifest file — versioning, risk scoring and analytics are automatic.
            </p>
          </div>
          <div className="flex gap-3">
            <MagneticButton
              href="/register"
              className="items-center gap-2 rounded-lg bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-500"
            >
              Start selling <ArrowRight className="h-4 w-4" />
            </MagneticButton>
            <Link
              href="/pricing"
              className="inline-flex items-center gap-2 rounded-lg border border-ink-700 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-ink-900"
            >
              <LineChart className="h-4 w-4" /> Pricing
            </Link>
          </div>
        </div>
      </section>

      {/* New arrivals */}
      <section className="mx-auto max-w-7xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="flex items-center gap-4">
          <span className="eyebrow text-brand-700 dark:text-brand-300">§ 06 — Fresh arrivals</span>
          <span className="eyebrow-rule" />
        </div>
        <div className="mt-3 flex items-end justify-between">
          <div>
            <h2 className="text-xl font-semibold text-ink-950 dark:text-white">New on Saleha</h2>
            <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">Fresh listings from the last drops.</p>
          </div>
          <Link href="/browse?sort=newest" className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">
            See newest
          </Link>
        </div>
        <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {newest.map((agent, index) => (
            <Reveal key={agent.id} delay={index * 70}>
              <TiltCard className="h-full">
                <AgentCard agent={agent} />
              </TiltCard>
            </Reveal>
          ))}
        </div>
      </section>

      {/* Footnotes */}
      <section className="border-t border-ink-200 dark:border-ink-700">
        <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
          <div className="flex items-center gap-4">
            <span className="eyebrow text-ink-500 dark:text-ink-400">Notes from the house</span>
            <span className="eyebrow-rule" />
          </div>
          <ol className="footnote-list mt-4 grid gap-1.5 sm:grid-cols-3">
            <li>
              <span className="fn-mark">1</span>&nbsp; Editor picks refresh daily from verified
              sellers with proven installs.
            </li>
            <li>
              <span className="fn-mark">2</span>&nbsp; Ranked by installs over a rolling seven-day
              window.
            </li>
            <li>
              <span className="fn-mark">3</span>&nbsp; Sellers keep 85% of every sale; buyers never
              pay a platform fee.
            </li>
          </ol>
        </div>
      </section>
    </div>
  );
}
