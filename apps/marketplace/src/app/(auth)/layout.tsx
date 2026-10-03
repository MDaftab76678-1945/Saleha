export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-[70vh] items-center justify-center bg-ink-50 dark:bg-ink-800 px-4 py-16">
      <div className="w-full max-w-md">{children}</div>
    </div>
  );
}
