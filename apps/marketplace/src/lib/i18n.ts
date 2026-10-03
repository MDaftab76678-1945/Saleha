import { cookies } from "next/headers";

export type Locale = "en" | "ur";

export const LOCALE_COOKIE = "saleha_locale";
export const LOCALES: Locale[] = ["en", "ur"];

type Dict = Record<string, string>;

const en: Dict = {
  "nav.browse": "Browse",
  "nav.categories": "Categories",
  "nav.skills": "Skills",
  "nav.mcp": "MCP",
  "nav.stack": "Stack",
  "nav.leaderboard": "Leaderboard",
  "nav.benchmarks": "Benchmarks",
  "nav.pricing": "Pricing",
  "nav.compose": "Compose",
  "auth.dashboard": "Dashboard",
  "auth.signIn": "Sign in",
  "auth.getStarted": "Get started",
  "auth.signOut": "Sign out",
  "auth.logIn": "Log in",
  "auth.register": "Register",
  "toggle.language": "اردو",
  "toggle.search": "Search",
  "hero.badge": "Manifest-verified · risk-scored · sandbox-tested",
  "hero.title1": "The marketplace for",
  "hero.title2": " autonomous AI agents",
  "hero.subtitle":
    "Discover production-ready agents you can inspect, run in a sandbox and install with one command — every listing ships with a security report.",
  "hero.stat.agents": "agents",
  "hero.stat.sellers": "sellers",
  "hero.stat.installs": "installs",
  "hero.stat.reviews": "reviews",
  "footer.tagline": "The marketplace for trusted, production-ready autonomous AI agents.",
  "footer.marketplace": "Marketplace",
  "footer.sellers": "Sellers",
  "footer.trust": "Trust",
  "footer.browse": "Browse agents",
  "footer.allCategories": "Categories",
  "footer.leaderboard": "Leaderboard",
  "footer.pricing": "Pricing",
  "footer.startSelling": "Start selling",
  "footer.publishAgent": "Publish an agent",
  "footer.docs": "CLI & API docs",
  "footer.security": "Security & risk scoring",
  "footer.registryApi": "Registry API",
  "footer.benchmarks": "Benchmarks",
  "footer.digestTitle": "Weekly marketplace digest",
  "footer.digestBlurb": "New agents, trust reports and movers — one email a week. Or grab the",
  "footer.rss": "RSS feed",
  "footer.placeholder": "you@company.com",
  "footer.subscribe": "Subscribe",
  "footer.joining": "Joining…",
  "footer.rights":
    "All agents are third-party software — review their risk reports before installing.",
};

const ur: Dict = {
  "nav.browse": "تلاش کریں",
  "nav.categories": "زمرے",
  "nav.skills": "سکیلز",
  "nav.mcp": "MCP",
  "nav.stack": "سٹیک",
  "nav.leaderboard": "لیڈر بورڈ",
  "nav.benchmarks": "بینچ مارکس",
  "nav.pricing": "قیمتیں",
  "nav.compose": "پائپ لائن",
  "auth.dashboard": "ڈیش بورڈ",
  "auth.signIn": "سائن ان",
  "auth.getStarted": "شروع کریں",
  "auth.signOut": "سائن آؤٹ",
  "auth.logIn": "لاگ ان",
  "auth.register": "رجسٹر",
  "toggle.language": "English",
  "toggle.search": "تلاش",
  "hero.badge": "مینیفیسٹ تصدیق شدہ · رسک اسکور · سینڈ باکس ٹیسٹ",
  "hero.title1": "خودمختار",
  "hero.title2": " AI ایجنٹس کی منڈی",
  "hero.subtitle":
    "پروڈکشن کے لیے تیار ایجنٹس دریافت کریں — جنہیں آپ چیک کر سکتے ہیں، سینڈ باکس میں چلا سکتے ہیں اور ایک کمانڈ سے انسٹال کر سکتے ہیں۔ ہر لسٹنگ کے ساتھ سیکیورٹی رپورٹ شامل ہے۔",
  "hero.stat.agents": "ایجنٹس",
  "hero.stat.sellers": "فروخت کنندگان",
  "hero.stat.installs": "انسٹالز",
  "hero.stat.reviews": "جائزے",
  "footer.tagline": "قابلِ اعتماد، پروڈکشن ریڈی خودمختار AI ایجنٹس کی منڈی۔",
  "footer.marketplace": "منڈی",
  "footer.sellers": "فروخت کنندگان",
  "footer.trust": "اعتماد",
  "footer.browse": "ایجنٹس دیکھیں",
  "footer.allCategories": "زمرے",
  "footer.leaderboard": "لیڈر بورڈ",
  "footer.pricing": "قیمتیں",
  "footer.startSelling": "فروخت شروع کریں",
  "footer.publishAgent": "ایجنٹ شائع کریں",
  "footer.docs": "CLI اور API ڈاکس",
  "footer.security": "سیکیورٹی اور رسک اسکورنگ",
  "footer.registryApi": "رجسٹری API",
  "footer.benchmarks": "بینچ مارکس",
  "footer.digestTitle": "ہفتہ وار منڈی خلاصہ",
  "footer.digestBlurb": "نئے ایجنٹس، ٹرسٹ رپورٹس اور تیزی سے بڑھتے ایجنٹس — ہفتہ وار ایک ای میل۔ یا حاصل کریں",
  "footer.rss": "RSS فیڈ",
  "footer.placeholder": "you@company.com",
  "footer.subscribe": "سبسکرائب",
  "footer.joining": "شامل ہو رہے ہیں…",
  "footer.rights":
    "تمام ایجنٹس بیرونی سافٹ ویر ہیں — انسٹال کرنے سے پہلے ان کی رسک رپورٹ دیکھیں۔",
};

const dictionaries: Record<Locale, Dict> = { en, ur };

export function isLocale(value: unknown): value is Locale {
  return value === "en" || value === "ur";
}

export async function getLocale(): Promise<Locale> {
  const store = await cookies();
  const value = store.get(LOCALE_COOKIE)?.value;
  return isLocale(value) ? value : "en";
}

export function translate(locale: Locale, key: string): string {
  return dictionaries[locale][key] ?? dictionaries.en[key] ?? key;
}
