import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ExternalLink, Package } from "lucide-react";
import { AgentCard } from "@/components/AgentCard";
import { getSeller } from "@/lib/queries";
import { formatDate } from "@/lib/utils";

export async function generateMetadata(props: PageProps<"/sellers/[id]">): Promise<Metadata> {
  const params = await props.params;
  const seller = await getSeller(params.id);
  if (!seller) return { title: "Seller not found" };
  return { title: `${seller.name} — seller profile`, description: seller.bio ?? undefined };
}

export default async function SellerPage(props: PageProps<"/sellers/[id]">) {
  const params = await props.params;
  const seller = await getSeller(params.id);
  if (!seller) notFound();

  const totalDownloads = seller.agents.reduce((sum, agent) => sum + agent.downloads, 0);

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <header className="flex flex-col gap-5 border-b border-ink-200 dark:border-ink-700 pb-8 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-4">
          {seller.image ? (
            // eslint-disable-next-line @next/next/no-img-element -- arbitrary user-supplied avatar URLs
            <img
              src={seller.image}
              alt=""
              width={56}
              height={56}
              className="h-14 w-14 rounded-full object-cover"
            />
          ) : (
            <span className="flex h-14 w-14 items-center justify-center rounded-full bg-brand-600 text-xl font-bold text-white">
              {seller.name.charAt(0)}
            </span>
          )}
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">{seller.name}</h1>
            <p className="text-sm text-ink-500 dark:text-ink-400">
              Joined {formatDate(seller.createdAt)} · {seller.agents.length} published agent
              {seller.agents.length === 1 ? "" : "s"}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-6">
          <div className="text-center">
            <p className="text-xl font-semibold text-ink-950 dark:text-white">
              {totalDownloads.toLocaleString()}
            </p>
            <p className="text-xs text-ink-500 dark:text-ink-400">installs</p>
          </div>
          {seller.twitter && (
            <a
              href={`https://twitter.com/${seller.twitter}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
            >
              @{seller.twitter} <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
          {seller.github && (
            <a
              href={`https://github.com/${seller.github}`}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
            >
              {seller.github} <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
          {seller.website && (
            <a
              href={seller.website}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-ink-300 dark:border-ink-600 px-3 py-2 text-sm font-medium text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
            >
              Website <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      </header>

      {seller.bio && <p className="mt-6 max-w-3xl text-sm leading-7 text-ink-600 dark:text-ink-300">{seller.bio}</p>}

      <h2 className="mt-10 flex items-center gap-2 text-lg font-semibold text-ink-950 dark:text-white">
        <Package className="h-4 w-4 text-brand-600" /> Agents by {seller.name}
      </h2>

      {seller.agents.length === 0 ? (
        <p className="mt-4 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-4 py-10 text-center text-sm text-ink-500 dark:text-ink-400">
          No published agents yet.
        </p>
      ) : (
        <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {seller.agents.map((agent) => (
            <AgentCard key={agent.id} agent={agent} />
          ))}
        </div>
      )}

      <p className="mt-10 text-sm text-ink-500 dark:text-ink-400">
        Want to sell here?{" "}
        <Link href="/register" className="font-medium text-brand-700 hover:underline dark:text-brand-300">
          Create a seller account
        </Link>
      </p>
    </div>
  );
}
