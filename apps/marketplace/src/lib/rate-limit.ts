const buckets = new Map<string, number[]>();

const WINDOW_MS = 60_000;

export function rateLimit(
  key: string,
  limit: number,
  windowMs = WINDOW_MS
): { ok: boolean; remaining: number } {
  const now = Date.now();
  const timestamps = (buckets.get(key) ?? []).filter((t) => now - t < windowMs);
  if (timestamps.length >= limit) {
    buckets.set(key, timestamps);
    return { ok: false, remaining: 0 };
  }
  timestamps.push(now);
  buckets.set(key, timestamps);
  if (buckets.size > 5000) {
    for (const [k, v] of buckets) {
      if (v.every((t) => now - t >= windowMs)) buckets.delete(k);
    }
  }
  return { ok: true, remaining: limit - timestamps.length };
}

export function clientIp(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) return forwarded.split(",")[0].trim();
  return "local";
}

export function enforceRateLimit(
  request: Request,
  bucket: string,
  limit: number,
  windowMs = WINDOW_MS
): Response | null {
  const result = rateLimit(`${bucket}:${clientIp(request)}`, limit, windowMs);
  if (result.ok) return null;
  const retryAfter = Math.ceil(windowMs / 1000);
  return Response.json(
    { ok: false, error: "rate_limited", message: `Too many requests - retry in ${retryAfter}s.` },
    { status: 429, headers: { "retry-after": String(retryAfter) } }
  );
}

export function enforceKeyRateLimit(
  request: Request,
  bucket: string,
  limit: number,
  windowMs = WINDOW_MS
): Response | null {
  const result = rateLimit(bucket, limit, windowMs);
  const retryAfter = Math.ceil(windowMs / 1000);
  const headers: Record<string, string> = {
    "x-ratelimit-limit": String(limit),
    "x-ratelimit-remaining": String(result.remaining),
  };
  if (result.ok) return null;
  headers["retry-after"] = String(retryAfter);
  return Response.json(
    { ok: false, error: "rate_limited", message: `Too many requests - retry in ${retryAfter}s.` },
    { status: 429, headers }
  );
}
