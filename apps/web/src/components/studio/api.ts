/**
 * The studio's calls to the Saleha backend (`saleha serve`, or the desktop
 * app's bundled engine). Every /api/* route but /api/health needs the
 * X-Saleha-Token header.
 */

export interface StudioConnection {
  baseUrl: string;
  token: string;
}

export class BackendError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function call<T>(conn: StudioConnection, path: string, init: RequestInit = {}): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${conn.baseUrl}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(conn.token ? { "X-Saleha-Token": conn.token } : {}),
        ...(init.headers || {}),
      },
    });
  } catch {
    throw new BackendError(`Can't reach Saleha at ${conn.baseUrl}. Start it with: saleha serve`, 0);
  }
  const text = await resp.text();
  let data: any = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { error: text.slice(0, 300) };
  }
  if (!resp.ok) {
    const msg = resp.status === 401 ? "The access token was refused. Check it in Settings." : data?.error || `HTTP ${resp.status}`;
    throw new BackendError(msg, resp.status);
  }
  return data as T;
}

export const getJSON = <T,>(conn: StudioConnection, path: string) => call<T>(conn, path);
export const postJSON = <T,>(conn: StudioConnection, path: string, body: unknown) =>
  call<T>(conn, path, { method: "POST", body: JSON.stringify(body) });

// ---- payload types -------------------------------------------------------------

/** `authorized` is whether the token sent with the request is accepted. */
export interface Health { status: string; version: string; authorized?: boolean }

/**
 * Ask a Saleha running on this computer for its access token, so nobody has
 * to copy it from the terminal. The backend answers only a page on a local
 * origin over loopback; anywhere else this returns "".
 */
export async function pairWithLocalEngine(baseUrl: string): Promise<string> {
  try {
    const resp = await fetch(`${baseUrl}/api/studio/pair`);
    if (!resp.ok) return "";
    const data = await resp.json();
    return typeof data?.token === "string" ? data.token : "";
  } catch {
    return "";
  }
}

export interface AgentInfo {
  id: string;
  name: string;
  summary: string;
  goals: string[];
  tools: string[];
}

export interface AgentCheck { name: string; status: string; detail?: string }

export interface AgentResult {
  agent: { id: string; name: string };
  content: string;
  success: boolean;
  model_used: string;
  checks: AgentCheck[];
  verified: boolean | null;
  repair_rounds: number;
  error: string;
  seconds: number;
}

export interface TeamStage { stage_id: string; agent_role: string; status: string; duration_ms: number; output_summary: string }

export interface TeamResult {
  execution_id: string;
  goal: string;
  success: boolean;
  tests_passed: boolean;
  security_clean: boolean;
  total_duration_ms: number;
  stages: TeamStage[];
  final_code: string;
}

export interface FixEvent { t: number; stage: string; message: string }

export interface FixResult {
  verdict: string;
  reason: string;
  changed_files: string[];
  diff: string;
  receipt_markdown: string;
  failing_before: string[];
  suspects: string[];
  model: string;
  seconds: number;
}

export interface FixJob {
  id: string;
  repo: string;
  status: "running" | "done" | "error";
  events: FixEvent[];
  result: FixResult | null;
  error: string;
  seconds: number;
}

export interface HistoryItem {
  timestamp?: string;
  goal?: string;
  model?: string;
  success?: boolean;
  attempts?: number;
  error?: string;
  code?: string;
}

export interface EngineStatus {
  version: string;
  llm_status: {
    is_running: boolean;
    server_url: string;
    active_model: string;
    message: string;
    models: Array<{ name: string; size_bytes: number; family: string }>;
  };
  agents_count: number;
}
