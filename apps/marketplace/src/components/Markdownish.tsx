import type { ReactNode } from "react";

function renderInline(text: string): ReactNode[] {
  const parts = text.split(/\*\*(.+?)\*\*/g);
  return parts.map((part, index) =>
    index % 2 === 1 ? (
      <strong key={index} className="font-semibold text-ink-900 dark:text-ink-100">
        {part}
      </strong>
    ) : (
      part
    )
  );
}

export function Markdownish({ content }: { content: string }) {
  const blocks = content.split(/\n\n+/);
  const out: ReactNode[] = [];

  blocks.forEach((block, index) => {
    const lines = block.split("\n");

    if (block.startsWith("## ")) {
      out.push(
        <h2 key={index} className="mt-8 text-lg font-semibold text-ink-950 dark:text-white">
          {block.slice(3)}
        </h2>
      );
      return;
    }

    if (lines.every((line) => /^[-*] /.test(line))) {
      out.push(
        <ul key={index} className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-6 text-ink-600 dark:text-ink-300">
          {lines.map((line, i) => (
            <li key={i}>{renderInline(line.slice(2))}</li>
          ))}
        </ul>
      );
      return;
    }

    out.push(
      <p key={index} className="mt-3 text-sm leading-7 text-ink-600 dark:text-ink-300">
        {renderInline(block)}
      </p>
    );
  });

  return <div>{out}</div>;
}
