"use client";

export function PlaygroundTools({ lastOutput }: { lastOutput: string }) {
  function continueRun() {
    const area = document.querySelector<HTMLTextAreaElement>("#run textarea[name='input']");
    if (!area) return;
    const context = lastOutput.slice(-800);
    area.value = `Context from previous run:\n${context}\n\nInstruction: `.slice(0, 1200);
    area.focus();
    area.setSelectionRange(area.value.length, area.value.length);
  }

  return (
    <div className="mt-3 flex justify-end">
      <button
        type="button"
        onClick={continueRun}
        disabled={!lastOutput}
        className="rounded-lg border border-ink-200 dark:border-ink-700 px-3 py-1.5 text-xs font-medium text-ink-600 dark:text-ink-300 hover:border-brand-400 hover:text-brand-700 dark:hover:text-brand-300 disabled:cursor-not-allowed disabled:opacity-50"
      >
        ↩ Continue with last output
      </button>
    </div>
  );
}
