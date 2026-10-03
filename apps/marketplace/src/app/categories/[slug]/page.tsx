import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { AgentCard } from "@/components/AgentCard";
import { CategoryIcon, categoryChipClass } from "@/components/CategoryIcon";
import { MiniBot } from "@/components/MiniBot";
import { browseAgents, listCategories } from "@/lib/queries";

export async function generateMetadata(props: PageProps<"/categories/[slug]">): Promise<Metadata> {
  const params = await props.params;
  const categories = await listCategories();
  const category = categories.find((c) => c.slug === params.slug);
  if (!category) return { title: "Category not found" };
  return { title: `${category.name} agents`, description: category.description };
}

export default async function CategoryPage(props: PageProps<"/categories/[slug]">) {
  const params = await props.params;
  const categories = await listCategories();
  const category = categories.find((c) => c.slug === params.slug);
  if (!category) notFound();

  const { agents, total } = await browseAgents({ category: category.slug, sort: "trending" });

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <nav className="flex items-center gap-2 text-sm text-ink-500 dark:text-ink-400">
        <Link href="/categories" className="hover:text-ink-900 dark:hover:text-ink-50">
          Categories
        </Link>
        <span aria-hidden>/</span>
        <span className="text-ink-800 dark:text-ink-200">{category.name}</span>
      </nav>

      <div className="mt-6 border-b border-ink-200 dark:border-ink-700 pb-6">
        <div className="flex items-center gap-3">
          <span className={`flex h-11 w-11 items-center justify-center rounded-xl ${categoryChipClass(category.slug)}`}>
            <CategoryIcon slug={category.slug} className="h-5.5 w-5.5" />
          </span>
          <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">{category.name}</h1>
        </div>
        <p className="mt-1 max-w-2xl text-sm leading-6 text-ink-600 dark:text-ink-300">{category.description}</p>
        <p className="mt-2 text-xs text-ink-400">{total} agents</p>
      </div>

      {agents.length === 0 ? (
        <div className="mt-10 rounded-xl border border-dashed border-ink-300 dark:border-ink-600 bg-ink-50 dark:bg-ink-800 px-6 py-16 text-center">
          <MiniBot pose="wave" size={88} className="mx-auto" />
          <h2 className="mt-4 text-base font-semibold text-ink-900 dark:text-ink-100">Nothing here yet</h2>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Be the first — publish an agent into this category.
          </p>
          <Link
            href="/dashboard/agents/new"
            className="mt-5 inline-block rounded-lg bg-brand-600 px-4 py-2 text-sm font-semibold text-white hover:bg-brand-700"
          >
            Publish an agent
          </Link>
        </div>
      ) : (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {agents.map((agent) => (
            <AgentCard key={agent.id} agent={agent} />
          ))}
        </div>
      )}
    </div>
  );
}
