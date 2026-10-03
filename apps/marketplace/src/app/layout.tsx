import type { Metadata } from "next";
import { Fraunces, Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import { CompareBar } from "@/components/Compare";
import { PageTransition } from "@/components/PageTransition";
import { CosmosBackground } from "@/components/CosmosBackground";
import { getLocale } from "@/lib/i18n";
import { SITE_BASE } from "@/lib/utils";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const fraunces = Fraunces({
  variable: "--font-fraunces",
  subsets: ["latin"],
  axes: ["opsz"],
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(process.env.APP_URL ?? "http://localhost:3000"),
  title: {
    default: "Saleha — The marketplace for autonomous AI agents",
    template: "%s · Saleha",
  },
  description:
    "Discover, try and buy production-ready autonomous AI agents. Every listing is manifest-verified, risk-scored and sandbox-tested.",
  keywords: [
    "AI agents",
    "autonomous agents",
    "agent marketplace",
    "agentic AI",
    "agent registry",
    "AI automation",
  ],
  openGraph: {
    type: "website",
    siteName: "Saleha",
    title: "Saleha — The marketplace for autonomous AI agents",
    description:
      "Discover, try and buy production-ready autonomous AI agents. Every listing is manifest-verified, risk-scored and sandbox-tested.",
    url: "/",
  },
  twitter: {
    card: "summary_large_image",
    title: "Saleha — The marketplace for autonomous AI agents",
    description:
      "Discover, try and buy production-ready autonomous AI agents. Manifest-verified, risk-scored, sandbox-tested.",
  },
  alternates: {
    types: { "application/rss+xml": "/rss.xml" },
  },
};

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const locale = await getLocale();
  const dir = locale === "ur" ? "rtl" : "ltr";

  return (
    <html
      lang={locale}
      dir={dir}
      className={`${geistSans.variable} ${geistMono.variable} ${fraunces.variable} h-full antialiased`}
      suppressHydrationWarning
    >
      <head>
        <link rel="llm-context" href="/llms.txt" type="text/markdown" />
        <link rel="ard" href="/.well-known/ard.json" type="application/ai-catalog+json" />
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var t=localStorage.getItem("saleha-theme");if(t==="dark"||(!t&&window.matchMedia("(prefers-color-scheme: dark)").matches)){document.documentElement.classList.add("dark")}}catch(e){}`,
          }}
        />
      </head>
      <body className="flex min-h-screen flex-col">
        <CosmosBackground />
        <Header />
        <main className="flex-1">
          <PageTransition>{children}</PageTransition>
        </main>
        <Footer />
        <CompareBar />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              "@context": "https://schema.org",
              "@type": "WebSite",
              name: "Saleha",
              url: SITE_BASE,
              potentialAction: {
                "@type": "SearchAction",
                target: {
                  "@type": "EntryPoint",
                  urlTemplate: `${SITE_BASE}/browse?q={search_term_string}`,
                },
                "query-input": "required name=search_term_string",
              },
            }),
          }}
        />
      </body>
    </html>
  );
}
