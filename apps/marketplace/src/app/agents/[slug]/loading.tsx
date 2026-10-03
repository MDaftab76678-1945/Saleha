export default function AgentDetailLoading() {
  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 lg:px-8" aria-busy>
      <div className="h-4 w-56 skeleton rounded bg-ink-100 dark:bg-ink-800" />
      <div className="mt-6 flex items-start gap-5">
        <div className="h-16 w-16 skeleton rounded-xl bg-ink-200 dark:bg-ink-800" />
        <div className="flex-1 space-y-3">
          <div className="h-7 w-64 skeleton rounded-lg bg-ink-200 dark:bg-ink-800" />
          <div className="h-4 w-96 max-w-full skeleton rounded bg-ink-100 dark:bg-ink-800" />
          <div className="flex gap-2">
            <div className="h-5 w-20 skeleton rounded-full bg-ink-100 dark:bg-ink-800" />
            <div className="h-5 w-24 skeleton rounded-full bg-ink-100 dark:bg-ink-800" />
            <div className="h-5 w-16 skeleton rounded-full bg-ink-100 dark:bg-ink-800" />
          </div>
        </div>
        <div className="hidden h-11 w-40 skeleton rounded-lg bg-brand-200 dark:bg-brand-500/30 md:block" />
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_320px]">
        <div className="space-y-6">
          {Array.from({ length: 3 }).map((_, index) => (
            <div
              key={index}
              className="skeleton rounded-2xl border border-ink-200 bg-white p-6 dark:border-ink-700 dark:bg-ink-900"
            >
              <div className="h-4 w-36 rounded bg-ink-200 dark:bg-ink-800" />
              <div className="mt-4 space-y-2.5">
                <div className="h-3 w-full rounded bg-ink-100 dark:bg-ink-800" />
                <div className="h-3 w-11/12 rounded bg-ink-100 dark:bg-ink-800" />
                <div className="h-3 w-3/4 rounded bg-ink-100 dark:bg-ink-800" />
              </div>
            </div>
          ))}
        </div>
        <div className="space-y-4">
          <div className="h-40 skeleton rounded-2xl border border-ink-200 bg-white dark:border-ink-700 dark:bg-ink-900" />
          <div className="h-56 skeleton rounded-2xl border border-ink-200 bg-white dark:border-ink-700 dark:bg-ink-900" />
        </div>
      </div>
    </div>
  );
}
