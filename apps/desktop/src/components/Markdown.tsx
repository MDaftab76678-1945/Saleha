import React from "react";

/** **bold**, *italic* and `code` inside one line. */
function inline(text: string, key: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let i = 0;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) out.push(<strong key={`${key}b${i++}`}>{tok.slice(2, -2)}</strong>);
    else if (tok.startsWith("`")) out.push(<code key={`${key}c${i++}`} className="md-inline-code">{tok.slice(1, -1)}</code>);
    else out.push(<em key={`${key}i${i++}`}>{tok.slice(1, -1)}</em>);
    last = m.index + tok.length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

function Prose({ text, k }: { text: string; k: string }) {
  const blocks: React.ReactNode[] = [];
  let list: { ordered: boolean; items: string[] } | null = null;
  let para: string[] = [];
  const flushPara = () => {
    if (para.length) blocks.push(<p key={`${k}p${blocks.length}`}>{inline(para.join(" "), `${k}${blocks.length}`)}</p>);
    para = [];
  };
  const flushList = () => {
    if (!list) return;
    const items = list.items.map((it, i) => <li key={i}>{inline(it, `${k}li${blocks.length}-${i}`)}</li>);
    blocks.push(list.ordered ? <ol key={`${k}o${blocks.length}`}>{items}</ol> : <ul key={`${k}u${blocks.length}`}>{items}</ul>);
    list = null;
  };
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const h = /^(#{1,4})\s+(.*)$/.exec(line);
    const ul = /^\s*[-*•]\s+(.*)$/.exec(line);
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line);
    if (!line.trim()) { flushPara(); flushList(); continue; }
    if (h) {
      flushPara(); flushList();
      blocks.push(<div key={`${k}h${blocks.length}`} className={`md-heading md-h${h[1].length}`}>{inline(h[2], `${k}h${blocks.length}`)}</div>);
    } else if (ul || ol) {
      flushPara();
      const ordered = !!ol;
      if (list && list.ordered !== ordered) flushList();
      if (!list) list = { ordered, items: [] };
      list.items.push((ul || ol)![1]);
    } else {
      flushList();
      para.push(line.trim());
    }
  }
  flushPara(); flushList();
  return <>{blocks}</>;
}

/** Renders an answer: prose with headings, lists, bold and code, and fenced code blocks. */
export function Markdown({ text }: { text: string }) {
  const parts = text.split(/```([\w+#.-]*)\n?([\s\S]*?)```/g);
  const out: React.ReactNode[] = [];
  for (let i = 0; i < parts.length; i += 3) {
    if (parts[i] && parts[i].trim()) out.push(<Prose key={`p${i}`} text={parts[i]} k={`p${i}`} />);
    if (i + 2 < parts.length) {
      out.push(
        <div key={`c${i}`} className="md-code-block">
          <div className="md-code-lang">{parts[i + 1] || "code"}</div>
          <pre><code>{parts[i + 2].replace(/\n$/, "")}</code></pre>
        </div>
      );
    }
  }
  return <div className="md-body">{out}</div>;
}
