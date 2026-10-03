import type { Metadata } from "next";
import Link from "next/link";
import { CategoryIcon, categoryChipClass } from "@/components/CategoryIcon";
import { listCategories } from "@/lib/queries";

export const metadata: Metadata = { title: "Categories" };

export default async function CategoriesPage() {
  const categories = await listCategories();

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8">
      <p className="eyebrow mb-2 text-brand-700 dark:text-brand-300">No. 08 — The departments</p>
      <h1 className="text-2xl font-semibold tracking-tight text-ink-950 dark:text-white">Categories</h1>
      <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
        {categories.length} categories of production-ready agents.
      </p>

      <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {categories.map((category) => (
          <Link
            key={category.id}
            href={`/categories/${category.slug}`}
            className="group rounded-xl border border-ink-200 dark:border-ink-700 bg-white dark:bg-ink-900 p-6 transition hover:-translate-y-0.5 hover:border-brand-300 hover:shadow-md"
          >
            <span className={`flex h-10 w-10 items-center justify-center rounded-lg ${categoryChipClass(category.slug)}`}>
              <CategoryIcon slug={category.slug} />
            </span>
            <h2 className="mt-4 text-base font-semibold text-ink-950 dark:text-white group-hover:text-brand-700">
              {category.name}
            </h2>
            <p className="mt-1 text-sm leading-6 text-ink-500 dark:text-ink-400">{category.description}</p>
            <p className="mt-3 text-xs font-medium text-ink-400">
              {category._count.agents} agent{category._count.agents === 1 ? "" : "s"}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
