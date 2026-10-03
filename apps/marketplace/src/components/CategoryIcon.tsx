import {
  Boxes,
  Briefcase,
  ChartColumn,
  Cpu,
  Headset,
  Microscope,
  PenLine,
  Wallet,
  Zap,
  type LucideIcon,
} from "lucide-react";

const ICONS: Record<string, LucideIcon> = {
  content: PenLine,
  "customer-support": Headset,
  "data-analysis": ChartColumn,
  devtools: Cpu,
  finance: Wallet,
  productivity: Zap,
  research: Microscope,
  "sales-crm": Briefcase,
};

const GREEN_CHIP =
  "bg-brand-50 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300";
const SKY_CHIP = "bg-sky-100 text-sky-700 dark:bg-sky-400/15 dark:text-sky-300";

/** Deterministic mint/sky chip tint per category slug. */
export function categoryChipClass(slug: string): string {
  let hash = 0;
  for (let i = 0; i < slug.length; i += 1) hash = (hash * 31 + slug.charCodeAt(i)) >>> 0;
  return hash % 2 === 0 ? GREEN_CHIP : SKY_CHIP;
}

export function CategoryIcon({ slug, className = "h-5 w-5" }: { slug: string; className?: string }) {
  const Icon = ICONS[slug] ?? Boxes;
  return <Icon className={className} aria-hidden />;
}
