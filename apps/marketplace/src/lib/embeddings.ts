import { logger } from "./logger";

const DIMS = 384;

function djb2(text: string): number {
  let hash = 5381;
  for (let i = 0; i < text.length; i++) {
    hash = ((hash << 5) + hash + text.charCodeAt(i)) | 0;
  }
  return hash >>> 0;
}

function stem(token: string): string {
  if (token.length > 5 && token.endsWith("ing")) return token.slice(0, -3);
  if (token.length > 4 && token.endsWith("es")) return token.slice(0, -2);
  if (token.length > 3 && token.endsWith("s") && !token.endsWith("ss")) return token.slice(0, -1);
  return token;
}

function tokenize(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((token) => token.length > 1)
    .map(stem);
}

export function embed(text: string): number[] {
  const vector = new Array<number>(DIMS).fill(0);

  const tokens = tokenize(text);
  const terms: string[] = [...tokens];
  for (let i = 0; i < tokens.length - 1; i++) {
    terms.push(`${tokens[i]}_${tokens[i + 1]}`);
  }
  for (const token of new Set(tokens)) {
    if (token.length < 4) continue;
    for (let i = 0; i + 3 <= token.length; i++) {
      terms.push(`#${token.slice(i, i + 3)}`);
    }
  }

  const counts = new Map<string, number>();
  for (const term of terms) counts.set(term, (counts.get(term) ?? 0) + 1);

  for (const [term, count] of counts) {
    const hash = djb2(term);
    const index = hash % DIMS;
    const sign = (hash & 1) === 0 ? 1 : -1;
    const weight = term.startsWith("#") ? 0.4 : 1;
    vector[index] += sign * weight * (1 + Math.log(count));
  }

  const norm = Math.sqrt(vector.reduce((sum, value) => sum + value * value, 0)) || 1;
  return vector.map((value) => {
    const normalized = value / norm;
    return Object.is(normalized, -0) ? 0 : normalized;
  });
}

export function vectorLiteral(vector: number[]): string {
  return `[${vector.map((value) => value.toFixed(7)).join(",")}]`;
}

export function embedToLiteral(text: string): string {
  return vectorLiteral(embed(text));
}

export async function embedText(text: string): Promise<string> {
  const apiKey = process.env.OPENAI_API_KEY;
  if (!apiKey) return vectorLiteral(embed(text));

  try {
    const response = await fetch("https://api.openai.com/v1/embeddings", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify({
        model: "text-embedding-3-small",
        input: text.slice(0, 8000),
        dimensions: DIMS,
      }),
      signal: AbortSignal.timeout(15_000),
    });
    if (!response.ok) throw new Error(`openai status ${response.status}`);

    const json = (await response.json()) as { data?: Array<{ embedding?: number[] }> };
    const vector = json.data?.[0]?.embedding;
    if (!Array.isArray(vector) || vector.length !== DIMS) throw new Error("unexpected dims");

    return vectorLiteral(vector);
  } catch (error) {
    logger.warn("embeddings.fallback", { reason: String(error) });
    return vectorLiteral(embed(text));
  }
}
