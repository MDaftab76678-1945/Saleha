import type { Metadata } from "next";
import Link from "next/link";
import { Check } from "lucide-react";
import { MagneticButton } from "@/components/MagneticButton";

export const metadata: Metadata = {
  title: "Pricing",
  description: "Free to list. 15% platform fee on sales. Featured placements optional.",
};

const buyerFeatures = [
  "Browse, search and sandbox-test every agent for free",
  "Public security report on every listing",
  "One-time or subscription licenses, buyer protection",
  "Versioned installs with changelogs",
];

const sellerFeatures = [
  "Unlimited free listings — no upfront cost",
  "Keep 85% of every sale (15% platform fee)",
  "Automated manifest validation and risk scoring",
  "CLI publishing, versioning and repo sync",
  "Sales analytics: views → installs → conversions",
  "Optional featured placement to boost discovery",
];

const plans = [
  {
    name: "Standard listing",
    price: "Free",
    blurb: "Everything you need to get discovered.",
    cta: "Start selling",
    href: "/register",
    featured: false,
    items: ["Unlimited listings", "85% revenue share", "Risk scoring included", "Registry API access"],
  },
  {
    name: "Featured placement",
    price: "$49",
    blurb: "One week at the top of category and search results.",
    cta: "Publish then boost",
    href: "/dashboard/agents/new",
    featured: true,
    items: [
      "All Standard listing features",
      "Top of category pages for 7 days",
      "Homepage rotation slot",
      "Featured badge on the card",
      "Priority in search ranking",
    ],
  },
  {
    name: "Usage-based billing",
    price: "2.9% + 30¢",
    blurb: "For metered agents — pay as your buyers use them.",
    cta: "Read the docs",
    href: "/docs",
    featured: false,
    items: ["Per-call metering", "Stripe-managed billing", "Usage dashboard", "Spending limits per buyer"],
  },
];

export default function PricingPage() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-2xl text-center">
        <p className="eyebrow text-brand-700 dark:text-brand-300">No. 03 — Terms of sale</p>
        <h1 className="mt-3 text-3xl font-semibold tracking-tight text-ink-950 dark:text-white">
          Free to list. Fair on every sale.
        </h1>
        <p className="mt-3 text-base leading-7 text-ink-600 dark:text-ink-300">
          Saleha only makes money when sellers do. Buyers never pay a platform fee.
        </p>
      </div>

      <div className="mt-12 grid gap-6 md:grid-cols-2">
        <div className="rounded-2xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-7">
          <h2 className="text-base font-semibold text-ink-950 dark:text-white">For buyers</h2>
          <ul className="mt-4 space-y-3">
            {buyerFeatures.map((feature) => (
              <li key={feature} className="flex gap-2.5 text-sm text-ink-600 dark:text-ink-300">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                {feature}
              </li>
            ))}
          </ul>
        </div>
        <div className="rounded-2xl border border-brand-200 bg-brand-50 p-7 dark:border-brand-500/30 dark:bg-brand-500/10">
          <h2 className="text-base font-semibold text-ink-950 dark:text-white">For sellers</h2>
          <ul className="mt-4 space-y-3">
            {sellerFeatures.map((feature) => (
              <li key={feature} className="flex gap-2.5 text-sm text-ink-700 dark:text-ink-300">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-brand-600" />
                {feature}
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="mt-12 grid gap-6 lg:grid-cols-3">
        {plans.map((plan) => (
          <div
            key={plan.name}
            className={`flex flex-col rounded-2xl p-7 ${
              plan.featured
                ? "gradient-border-animated shadow-lg"
                : "border border-ink-200 bg-white dark:border-ink-700 dark:bg-ink-900"
            }`}
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-semibold text-ink-950 dark:text-white">{plan.name}</h3>
              {plan.featured && (
                <span className="rounded-full bg-brand-600 px-2.5 py-0.5 text-[11px] font-semibold text-white">
                  Popular
                </span>
              )}
            </div>
            <p className="mt-4 text-3xl font-semibold text-ink-950 dark:text-white">{plan.price}</p>
            <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">{plan.blurb}</p>
            <ul className="mt-5 flex-1 space-y-2.5">
              {plan.items.map((item) => (
                <li key={item} className="flex gap-2.5 text-sm text-ink-600 dark:text-ink-300">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  {item}
                </li>
              ))}
            </ul>
            <MagneticButton
              href={plan.href}
              className={`mt-6 w-full justify-center rounded-lg px-4 py-2.5 text-center text-sm font-semibold transition ${
                plan.featured
                  ? "bg-brand-600 text-white hover:bg-brand-700"
                  : "border border-ink-300 text-ink-800 hover:bg-ink-50 dark:border-ink-600 dark:text-ink-200 dark:hover:bg-ink-800"
              }`}
            >
              {plan.cta}
            </MagneticButton>
          </div>
        ))}
      </div>

      <p className="mt-10 text-center text-sm text-ink-500 dark:text-ink-400">
        Questions about fees or payouts?{" "}
        <Link href="/docs" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
          Read the seller docs
        </Link>
      </p>
    </div>
  );
}
