"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";

type Category = { slug: string; name: string; _count: { agents: number } };
type Skill = { slug: string; name: string };

const pricingOptions = [
  { value: "", label: "Any pricing" },
  { value: "FREE", label: "Free" },
  { value: "FIXED", label: "One-time" },
  { value: "SUBSCRIPTION", label: "Subscription" },
];

const riskOptions = [
  { value: "", label: "Any risk level" },
  { value: "LOW", label: "Low risk" },
  { value: "MEDIUM", label: "Medium risk" },
  { value: "HIGH", label: "High risk" },
];

const sortOptions = [
  { value: "trending", label: "Trending" },
  { value: "newest", label: "Newest" },
  { value: "rating", label: "Top rated" },
  { value: "price-asc", label: "Price: low → high" },
  { value: "price-desc", label: "Price: high → low" },
];

function FiltersInner({ categories, skills }: { categories: Category[]; skills: Skill[] }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  function update(key: string, value: string) {
    const params = new URLSearchParams(searchParams.toString());
    if (value) params.set(key, value);
    else params.delete(key);
    params.delete("page");
    router.push(`${pathname}?${params.toString()}`);
  }

  const activeFilters = ["q", "category", "pricing", "verified", "skill", "risk"].filter((key) =>
    searchParams.get(key)
  );

  return (
    <div className="space-y-6">
      <div>
        <label htmlFor="sort" className="block text-xs font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400">
          Sort by
        </label>
        <select
          id="sort"
          value={searchParams.get("sort") ?? "trending"}
          onChange={(event) => update("sort", event.target.value)}
          className="mt-2 w-full rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm text-ink-800 dark:text-ink-200 outline-none focus:border-brand-500"
        >
          {sortOptions.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label htmlFor="category" className="block text-xs font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400">
          Category
        </label>
        <select
          id="category"
          value={searchParams.get("category") ?? ""}
          onChange={(event) => update("category", event.target.value)}
          className="mt-2 w-full rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm text-ink-800 dark:text-ink-200 outline-none focus:border-brand-500"
        >
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category.slug} value={category.slug}>
              {category.name} ({category._count.agents})
            </option>
          ))}
        </select>
      </div>

      <div>
        <span className="block text-xs font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400">
          Pricing
        </span>
        <div className="mt-2 space-y-1.5">
          {pricingOptions.map((option) => (
            <label
              key={option.value}
              className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
            >
              <input
                type="radio"
                name="pricing"
                value={option.value}
                checked={(searchParams.get("pricing") ?? "") === option.value}
                onChange={(event) => update("pricing", event.target.value)}
                className="h-4 w-4 border-ink-300 dark:border-ink-600 text-brand-600 focus:ring-brand-500"
              />
              {option.label}
            </label>
          ))}
        </div>
      </div>

      <label className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800">
        <input
          type="checkbox"
          checked={searchParams.get("verified") === "true"}
          onChange={(event) => update("verified", event.target.checked ? "true" : "")}
          className="h-4 w-4 rounded border-ink-300 dark:border-ink-600 text-brand-600 focus:ring-brand-500"
        />
        Verified only
      </label>

      <div>
        <label htmlFor="skill" className="block text-xs font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400">
          Skill
        </label>
        <select
          id="skill"
          value={searchParams.get("skill") ?? ""}
          onChange={(event) => update("skill", event.target.value)}
          className="mt-2 w-full rounded-lg border border-ink-300 dark:border-ink-600 bg-white dark:bg-ink-900 px-3 py-2 text-sm text-ink-800 dark:text-ink-200 outline-none focus:border-brand-500"
        >
          <option value="">Any skill</option>
          {skills.map((skill) => (
            <option key={skill.slug} value={skill.slug}>
              {skill.name}
            </option>
          ))}
        </select>
      </div>

      <div>
        <span className="block text-xs font-semibold uppercase tracking-wide text-ink-500 dark:text-ink-400">
          Risk level
        </span>
        <div className="mt-2 space-y-1.5">
          {riskOptions.map((option) => (
            <label
              key={option.value}
              className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 text-sm text-ink-700 dark:text-ink-300 hover:bg-ink-50 dark:hover:bg-ink-800"
            >
              <input
                type="radio"
                name="risk"
                value={option.value}
                checked={(searchParams.get("risk") ?? "") === option.value}
                onChange={(event) => update("risk", event.target.value)}
                className="h-4 w-4 border-ink-300 dark:border-ink-600 text-brand-600 focus:ring-brand-500"
              />
              {option.label}
            </label>
          ))}
        </div>
      </div>

      {activeFilters.length > 0 && (
        <button
          type="button"
          onClick={() => router.push(pathname)}
          className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300"
        >
          Clear all filters
        </button>
      )}
    </div>
  );
}

export function BrowseFilters({ categories, skills }: { categories: Category[]; skills: Skill[] }) {
  return (
    <Suspense fallback={null}>
      <FiltersInner categories={categories} skills={skills} />
    </Suspense>
  );
}
