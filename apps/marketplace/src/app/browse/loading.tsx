export default function BrowseLoading() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8" aria-busy>
      <div className="h-7 w-48 skeleton rounded-lg bg-ink-200 dark:bg-ink-800" />
      <div className="mt-2 h-4 w-72 skeleton rounded bg-ink-100 dark:bg-ink-800" />
      <div className="mt-6 h-10 w-full max-w-md skeleton rounded-lg bg-ink-100 dark:bg-ink-800" />

      <div className="mt-8 grid gap-8 lg:grid-cols-[220px_1fr]">
        <aside className="space-y-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <div key={index} className="space-y-2">
              <div className="h-3 w-20 skeleton rounded bg-ink-100 dark:bg-ink-800" />
              <div className="h-9 w-full skeleton rounded-lg bg-ink-100 dark:bg-ink-800" />
            </div>
          ))}
        </aside>

        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 9 }).map((_, index) => (
            <div
              key={index}
              className="skeleton rounded-2xl border border-ink-200 bg-white p-5 dark:border-ink-700 dark:bg-ink-900"
            >
              <div className="flex items-center gap-3">
                <div className="h-10 w-10 rounded-lg bg-ink-200 dark:bg-ink-800" />
                <div className="flex-1 space-y-2">
                  <div className="h-4 w-2/3 rounded bg-ink-200 dark:bg-ink-800" />
                  <div className="h-3 w-1/3 rounded bg-ink-100 dark:bg-ink-800" />
                </div>
              </div>
              <div className="mt-4 space-y-2">
                <div className="h-3 w-full rounded bg-ink-100 dark:bg-ink-800" />
                <div className="h-3 w-4/5 rounded bg-ink-100 dark:bg-ink-800" />
              </div>
              <div className="mt-4 h-5 w-24 rounded-full bg-ink-100 dark:bg-ink-800" />
            </div>
          ))}
        </section>
      </div>
    </div>
  );
}
