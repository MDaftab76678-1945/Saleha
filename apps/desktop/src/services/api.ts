// Saleha Desktop: API client for the Saleha engine (the bundled sidecar, or `saleha serve`).
// Every function either returns what the engine reported or says plainly that
// it could not ask -- never a made-up default that looks like a real answer.

import { BackendStatus, LocalModelTag, MemoryEntry, ScheduledTask } from "../types";

const DEFAULT_BASE_URL = "http://127.0.0.1:8000";

let cachedToken = (typeof window !== "undefined" && localStorage.getItem("saleha_api_token")) || "";
let cachedBaseUrl = (typeof window !== "undefined" && localStorage.getItem("saleha_api_base_url")) || DEFAULT_BASE_URL;

export async function ensureApiToken(): Promise<string> {
  if (cachedToken) return cachedToken;
  try {
    const res = await fetch(`${cachedBaseUrl}/api/studio/pair`);
    if (res.ok) {
      const data = await res.json();
      if (data.token) {
        setApiConnection(cachedBaseUrl, data.token);
        return data.token;
      }
    }
  } catch {}
  return "";
}

export function setApiConnection(baseUrl: string, token: string) {
  cachedBaseUrl = baseUrl || DEFAULT_BASE_URL;
  cachedToken = token || "";
  if (typeof window !== "undefined") {
    localStorage.setItem("saleha_api_base_url", cachedBaseUrl);
    if (token) localStorage.setItem("saleha_api_token", token);
  }
}

/** The token every call sends right now (launch token or a signed-in session). */
export function getApiToken(): string {
  return cachedToken;
}

/** The engine address the app is talking to right now. */
export function getApiBaseUrl(): string {
  return cachedBaseUrl;
}

export function getApiHeaders(): Record<string, string> {
  if (!cachedToken && typeof window !== "undefined") {
    cachedToken = localStorage.getItem("saleha_api_token") || "";
  }
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (cachedToken) headers["X-Saleha-Token"] = cachedToken;
  return headers;
}

// Views load their data when they open, which at startup is before the engine
// has booted and the app has its token. Calls wait (up to 60 s) until the app
// has seen the engine answer, instead of failing with 401 / connection refused.
let markReady: () => void = () => {};
const engineReady = new Promise<void>((resolve) => { markReady = resolve; });
export function markEngineReady() { markReady(); }

/** GET/POST to the engine. Throws an Error whose message says what went wrong.
 * Pass an AbortSignal (the chat Stop button) to cancel a long call: the
 * request is dropped and the error says "stopped by you". */
async function call<T>(path: string, init: RequestInit = {}, timeoutMs = 15000, waitForEngine = true, outerSignal?: AbortSignal | null): Promise<T> {
  if (waitForEngine) await Promise.race([engineReady, new Promise((r) => setTimeout(r, 60000))]);
  const combined = new AbortController();
  const timeoutId = setTimeout(() => {
    try { combined.abort(new DOMException("timed out", "TimeoutError")); } catch { combined.abort(); }
  }, timeoutMs);
  const onOuter = () => combined.abort();
  if (outerSignal) {
    if (outerSignal.aborted) combined.abort();
    else outerSignal.addEventListener("abort", onOuter, { once: true });
  }
  let res: Response;
  try {
    res = await fetch(`${cachedBaseUrl}${path}`, {
      ...init,
      headers: { ...getApiHeaders(), ...(init.headers || {}) },
      signal: combined.signal,
    });
  } catch (err: any) {
    const why = outerSignal?.aborted ? "stopped by you"
      : err?.name === "TimeoutError" ? `no answer within ${Math.round(timeoutMs / 1000)}s` : "the engine is not reachable";
    throw new Error(`${path}: ${why} (${cachedBaseUrl})`);
  } finally {
    clearTimeout(timeoutId);
    try { outerSignal?.removeEventListener("abort", onOuter); } catch { /* older webview */ }
  }
  const text = await res.text();
  let data: any = {};
  try { data = text ? JSON.parse(text) : {}; } catch { data = { error: text.slice(0, 300) }; }
  if (!res.ok) {
    const msg = res.status === 401 ? "the engine refused the access token" : data?.error || `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data as T;
}

export const getJSON = <T,>(path: string, timeoutMs?: number, signal?: AbortSignal | null) =>
  call<T>(path, {}, timeoutMs, true, signal);
export const postJSON = <T,>(path: string, body: unknown, timeoutMs?: number, signal?: AbortSignal | null) =>
  call<T>(path, { method: "POST", body: JSON.stringify(body) }, timeoutMs, true, signal);

/** Live agent runs: start one, follow its events, cancel it, approve its tools. */
export const startAgentJob = (body: {
  agent?: string; task: string; model?: string; tools?: string[];
  effort?: string; require_approval?: boolean; goal?: boolean; computer?: boolean; plan?: boolean; max_steps?: number;
}) => postJSON<{ job: string }>("/api/agents/start", body, 30000);

export const cancelAgentJob = (job: string) =>
  postJSON<{ cancelled: boolean }>("/api/agents/cancel", { job }, 15000);

export const approveAgentJob = (job: string, approved: boolean, forAll = false) =>
  postJSON<{ status: string }>("/api/agents/approve", { job, approved, for_all: forAll }, 15000);

export interface AgentJobEvent { i: number; t: number; type: string; [k: string]: any }
export interface AgentJobSnapshot {
  id: string; status: string; events: AgentJobEvent[]; result: any; error: string; seconds: number;
}

/** Saleha's daily self-review (market + health + proposals). Read-only. */
export interface SelfReview { date: string; market: { findings: any[] }; health: { findings: any[] }; proposals: any[] }
export const fetchSelfReview = () =>
  getJSON<{ review: SelfReview | null }>("/api/selfloop/latest").then((d) => d.review);

export const runSelfReviewNow = () =>
  postJSON<{ review: SelfReview }>("/api/selfloop/run", {}, 120000).then((d) => d.review);

/** One poll of a job's new events. The chat uses this (proven plain fetch);
 * the SSE stream stays for other clients. */
export const fetchAgentJob = (job: string, after = -1, signal?: AbortSignal | null) =>
  getJSON<AgentJobSnapshot>(`/api/agents/job/${encodeURIComponent(job)}?after=${after}`, 20000, signal);

export function getEngineBaseUrl(): string {
  return cachedBaseUrl;
}

export function getEngineHeaders(): Record<string, string> {
  return getApiHeaders();
}

/** Follow a job's server-sent events. Yields parsed event objects until the
 * run ends (done/error) or the signal aborts. Throws on HTTP errors. */
export async function* streamAgentJob(job: string, signal?: AbortSignal | null): AsyncGenerator<any, void, void> {
  await Promise.race([engineReady, new Promise((r) => setTimeout(r, 60000))]);
  const res = await fetch(`${cachedBaseUrl}/api/agents/stream?id=${encodeURIComponent(job)}`, {
    headers: { ...getApiHeaders(), Accept: "text/event-stream" },
    signal: signal || undefined,
  });
  if (!res.ok || !res.body) {
    const text = await res.text().catch(() => "");
    let msg = `HTTP ${res.status}`;
    try { msg = JSON.parse(text)?.error || msg; } catch { /* plain text */ }
    throw new Error(msg);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const parts = buf.split("\n\n");
      buf = parts.pop() || "";
      for (const part of parts) {
        for (const line of part.split("\n")) {
          const text = line.startsWith(":") ? "" : line.startsWith("data:") ? line.slice(5).trim() : "";
          if (!text) continue;
          try { yield JSON.parse(text); } catch { /* heartbeat */ }
        }
      }
    }
  } finally {
    try { reader.cancel(); } catch { /* already closed */ }
  }
}

// 1. Engine health and counts
export async function fetchBackendStatus(): Promise<BackendStatus> {
  const [status, desktop] = await Promise.all([
    call<any>("/api/status", {}, 3000, false).catch(() => null),
    call<any>("/api/desktop/status", {}, 4000, false).catch(() => null),
  ]);
  if (status?.status === "healthy") markEngineReady();
  const llm = desktop?.llm_status;
  const ollama = llm
    ? { running: !!llm.is_running, activeModel: llm.active_model || "", latencyMs: 0 }
    : await probeLocalOllama();
  return {
    isHealthy: status?.status === "healthy",
    version: status?.version || "",
    agentProfilesCount: status?.agent_profiles_count ?? 0,
    toolsCount: status?.tools_count ?? 0,
    memoryEntriesCount: status?.memory_entries_count ?? 0,
    ollamaRunning: ollama.running,
    ollamaModel: ollama.activeModel,
    ollamaLatencyMs: ollama.latencyMs,
    gpuAvailable: desktop?.llm_status?.gpu_available === true,
  };
}

// 2. Local Ollama. Asked through the engine first: the desktop window's origin
// is not one Ollama answers cross-origin requests from.
export async function probeLocalOllama(): Promise<{
  running: boolean;
  activeModel: string;
  latencyMs: number;
  models: LocalModelTag[];
}> {
  const start = performance.now();
  try {
    const d = await getJSON<any>("/api/desktop/status", 5000);
    const llm = d?.llm_status;
    if (llm) {
      return {
        running: !!llm.is_running,
        activeModel: llm.active_model || "",
        latencyMs: Math.round(performance.now() - start),
        models: (llm.models || []).map((m: any) => ({ name: m.name, sizeBytes: m.size_bytes || 0, family: m.family || "unknown" })),
      };
    }
  } catch {
    // engine not reachable: ask Ollama directly below
  }
  try {
    const res = await fetch("http://localhost:11434/api/tags", { signal: AbortSignal.timeout(1500) });
    const elapsed = Math.round(performance.now() - start);
    if (!res.ok) throw new Error("Ollama endpoint returned non-200");
    const data = await res.json();
    const models: LocalModelTag[] = (data.models || []).map((m: any) => ({
      name: m.name,
      sizeBytes: m.size || 0,
      family: m.details?.family || "unknown",
      modifiedAt: m.modified_at,
    }));
    return { running: true, activeModel: models[0]?.name || "", latencyMs: elapsed, models };
  } catch {
    return { running: false, activeModel: "", latencyMs: 0, models: [] };
  }
}

// 3. Agents registered with the engine
export async function fetchAgentProfiles(): Promise<any[]> {
  const data = await getJSON<{ profiles?: any[] }>("/api/agents");
  return data.profiles || [];
}

/** One agent as SKILL.md (Claude Code / Copilot / OpenCode format). Anyone signed in may read. */
export const fetchAgentSkill = (id: string) =>
  getJSON<{ skill: string }>(`/api/agents/skill?id=${encodeURIComponent(id)}`).then((d) => d.skill);

/** Install a pasted SKILL.md as an agent. Admin-only on the engine. */
export const importAgentSkill = (markdown: string) =>
  postJSON<{ agent: any }>("/api/agents/skill/import", { markdown }).then((d) => d.agent);

// 4. Tools in the engine's registry
export async function fetchToolsList(): Promise<any[]> {
  const data = await getJSON<{ tools?: any[] }>("/api/tools");
  return data.tools || [];
}

// 5. Long-term memory entries
export async function fetchMemoryEntries(): Promise<MemoryEntry[]> {
  await ensureApiToken();
  const data = await getJSON<{ entries?: MemoryEntry[] }>("/api/memory");
  return data.entries || [];
}

// 6. Scheduled tasks, as the engine stores them
function fmtTime(ts?: number | null): string | null {
  return ts ? new Date(ts * 1000).toLocaleString() : null;
}

export async function fetchScheduledTasks(): Promise<ScheduledTask[]> {
  await ensureApiToken();
  const data = await getJSON<{ tasks?: any[] }>("/api/scheduler/list");
  return (data.tasks || []).map((t: any) => {
    const last = String(t.last_status || "").toUpperCase();
    return {
      id: t.task_id,
      name: t.goal,
      cron_expr: t.cron_expression,
      command: t.agent_target ? `Agent: ${t.agent_target}` : "",
      last_run: fmtTime(t.last_run_timestamp),
      next_run: fmtTime(t.next_run_timestamp) || "—",
      status: last === "SUCCESS" ? "success" : last === "FAILED" ? "failed" : "idle",
      notify_gateway: undefined,
    } as ScheduledTask;
  });
}

export async function addScheduledTask(cron: string, goal: string, agent: string): Promise<void> {
  await postJSON("/api/scheduler/add", { cron_expression: cron, goal, agent });
}

export async function removeScheduledTask(taskId: string): Promise<void> {
  await postJSON("/api/scheduler/cancel", { task_id: taskId });
}

// 7. Python syntax check, done by Python's own parser on the engine.
// `ran: false` means the check could not run -- it is not a pass.
export async function checkPythonSyntax(code: string): Promise<{
  ran: boolean;
  isValid: boolean;
  errors: string[];
  elapsedMs: number;
  note?: string;
}> {
  const probe = [
    "import ast, json",
    `src = json.loads(${JSON.stringify(JSON.stringify(code))})`,
    "try:",
    "    ast.parse(src)",
    "    print('SYNTAX_OK')",
    "except SyntaxError as e:",
    "    print(f'SYNTAX_ERROR line {e.lineno}: {e.msg}')",
  ].join("\n");
  const start = performance.now();
  try {
    const res = await postJSON<{ success: boolean; output: string; error?: string }>(
      "/api/sandbox/execute", { code: probe, language: "python", prefer_docker: false }, 30000);
    const elapsedMs = Math.round(performance.now() - start);
    const out = `${res.output || ""}`;
    if (out.includes("SYNTAX_OK")) return { ran: true, isValid: true, errors: [], elapsedMs };
    const errs = out.split("\n").filter((l) => l.startsWith("SYNTAX_ERROR")).map((l) => l.replace("SYNTAX_ERROR ", ""));
    if (errs.length) return { ran: true, isValid: false, errors: errs, elapsedMs };
    return { ran: false, isValid: false, errors: [], elapsedMs, note: res.error || out || "The check produced no result." };
  } catch (err: any) {
    return { ran: false, isValid: false, errors: [], elapsedMs: Math.round(performance.now() - start), note: err.message };
  }
}

// 8. Run a command on the engine (fixed allowlist, no chaining)
export async function executeTerminalCommand(command: string, cwd?: string): Promise<{
  success: boolean;
  output: string;
  exit_code?: number | null;
}> {
  try {
    const data = await postJSON<{ success: boolean; output: string; exit_code?: number | null }>(
      "/api/terminal/exec", { command, cwd: cwd || undefined }, 20000);
    return { success: !!data.success, output: data.output || "", exit_code: data.exit_code };
  } catch (err: any) {
    return { success: false, output: err.message, exit_code: null };
  }
}

// 9. Run a scheduled task now
export async function triggerScheduledTaskNow(taskId: string): Promise<{ success: boolean; message: string }> {
  try {
    const data = await postJSON<any>("/api/scheduler/trigger", { task_id: taskId }, 600000);
    const ok = String(data.status || "").toUpperCase() === "SUCCESS";
    return { success: ok, message: `${data.goal}\nStatus: ${data.status}\nRan at: ${data.executed_at}\nTook: ${data.duration_ms} ms` };
  } catch (err: any) {
    return { success: false, message: err.message };
  }
}

// 10. Ask one Saleha agent. The engine runs the model, then checks the answer by program.
export interface AgentCheck { name: string; status: string; detail?: string }
export interface AgentAnswer {
  success: boolean;
  text: string;
  error: string;
  checks: AgentCheck[];
  verified: boolean | null;
  model: string;
  seconds: number | null;
}

export const DEFAULT_AGENT_ID = "agent_software_engineer";
/** Everyday chat answers with this one: brief, no tools unless asked. */
export const CHAT_AGENT_ID = "agent_simple_chat";

export async function sendAgentPrompt(
  prompt: string,
  options: { model?: string; history?: { role: string; content: string }[]; agent?: string; signal?: AbortSignal | null } = {}
): Promise<AgentAnswer> {
  const earlier = (options.history || []).filter((h) => h.content.trim()).slice(-6);
  const task = earlier.length
    ? `Conversation so far:\n${earlier.map((h) => `${h.role === "user" ? "User" : "You"}: ${h.content.slice(0, 1500)}`).join("\n\n")}\n\nReply to the user's latest message:\n${prompt}`
    : prompt;
  try {
    const r = await postJSON<any>("/api/agents/run", {
      agent: options.agent || DEFAULT_AGENT_ID,
      task,
      model: options.model || undefined,
    }, 600000, options.signal);
    return {
      success: !!r.success,
      text: r.content || "",
      error: r.success ? "" : r.error || "The agent gave no answer.",
      checks: r.checks || [],
      verified: r.verified ?? null,
      model: r.model_used || "",
      seconds: typeof r.seconds === "number" ? r.seconds : null,
    };
  } catch (err: any) {
    return { success: false, text: "", error: err.message, checks: [], verified: null, model: "", seconds: null };
  }
}

// 11. Souls (personas) installed with Saleha
export async function fetchSouls(): Promise<{ active: string; souls: any[] }> {
  const data = await getJSON<{ active_soul?: string; souls?: any[] }>("/api/souls");
  return { active: data.active_soul || "", souls: data.souls || [] };
}

export async function activateSoul(name: string): Promise<string> {
  const data = await postJSON<{ active_soul: string }>("/api/souls/use", { soul: name });
  return data.active_soul;
}

// 12. Z3 check of the divisions in a Python function
export interface SmtCheck { line: number; divisor: string; status: string; detail: string }
export interface SmtResult {
  smt_division_check: {
    z3_available: boolean;
    divisions_found: number;
    divisions_proven_safe: number;
    divisions_not_analyzed: number;
    checks: SmtCheck[];
    certificate: string;
  };
}

export async function verifyFunctionSmt(funcName: string, code: string): Promise<SmtResult> {
  return postJSON<SmtResult>("/api/formal/verify", { function_name: funcName, code }, 60000);
}

// 13. The agent team
export interface TeamStage { stage_id: string; agent_role: string; status: string; duration_ms: number; output_summary: string }
export interface TeamResult {
  execution_id: string; goal: string; success: boolean; tests_passed: boolean; security_clean: boolean;
  total_duration_ms: number; stages: TeamStage[]; final_code: string;
}

export async function runSwarm(goal: string): Promise<TeamResult> {
  return postJSON<TeamResult>("/api/v2/swarm/execute", { goal }, 900000);
}

export async function fetchSwarmPlan(goal: string): Promise<string[]> {
  const data = await getJSON<{ nodes?: { name: string }[] }>(`/api/workflow/dag?goal=${encodeURIComponent(goal)}`);
  return (data.nodes || []).map((n) => n.name);
}

// 14. What the engine has recorded about past runs
export async function fetchRunsOverview(): Promise<any> {
  return getJSON<any>("/api/admin/overview");
}

export async function fetchAuditLog(limit = 20): Promise<any[]> {
  const data = await getJSON<{ recent?: any[] }>(`/api/admin/audit?limit=${limit}`);
  return data.recent || [];
}

export async function fetchDesktopStatus(): Promise<any> {
  return getJSON<any>("/api/desktop/status");
}

// 15. The engine's secret vault (keys are listed by name only)
export async function fetchVaultKeys(): Promise<string[]> {
  const data = await getJSON<{ secrets?: string[] }>("/api/vault/list");
  return data.secrets || [];
}

export async function setVaultKey(key: string, value: string): Promise<void> {
  await postJSON("/api/vault/set", { key, value });
}

// 16. Accounts. A session token from a real account replaces the launch token
// for every call; the launch token (whoever started the engine) acts as owner.
export interface AccountUser {
  id: string;
  username: string;
  role: "admin" | "user";
  created_at: string;
  last_login_at: string | null;
  disabled: boolean;
  display_name: string;
  email: string;
}
export interface SetupState { has_users: boolean; can_register: boolean; signup_open: boolean }

/** Public calls (no token): sign-in screen data, login and sign-up. */
async function publicCall<T>(baseUrl: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${baseUrl.replace(/\/+$/, "")}${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: AbortSignal.timeout(20000),
    });
  } catch {
    throw new Error(`Saleha is not reachable at ${baseUrl}.`);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data?.error || `HTTP ${res.status}`);
  return data as T;
}

export const fetchSetupState = (baseUrl: string) => publicCall<SetupState>(baseUrl, "/api/auth/setup");
export const signIn = (baseUrl: string, username: string, password: string) =>
  publicCall<{ token: string; expires_at: number; user: AccountUser }>(baseUrl, "/api/auth/login", { username, password });
export const signUp = (baseUrl: string, username: string, password: string, display_name: string, email: string) =>
  publicCall<{ token: string; expires_at: number; user: AccountUser }>(baseUrl, "/api/auth/register", { username, password, display_name, email });

/** Who the current token belongs to. Throws when the token is not accepted. */
export async function fetchMe(baseUrl?: string, token?: string): Promise<AccountUser> {
  if (baseUrl && token !== undefined) {
    const res = await fetch(`${baseUrl}/api/auth/me`, { headers: { "X-Saleha-Token": token }, signal: AbortSignal.timeout(8000) });
    if (!res.ok) throw new Error(res.status === 401 ? "Signed out" : `HTTP ${res.status}`);
    return (await res.json()).user;
  }
  return (await getJSON<{ user: AccountUser }>("/api/auth/me")).user;
}

export async function signOut(): Promise<void> {
  await postJSON("/api/auth/logout", {});
}
export const updateProfile = (display_name: string, email: string) =>
  postJSON<{ user: AccountUser }>("/api/auth/profile", { display_name, email }).then((d) => d.user);
export const changePassword = (password: string, username?: string) =>
  postJSON("/api/auth/password", username ? { username, password } : { password });

export const listUsers = () => getJSON<{ users: AccountUser[]; active_sessions: number }>("/api/auth/users");
export const createUser = (username: string, password: string, role: string) =>
  postJSON<{ user: AccountUser }>("/api/auth/users/create", { username, password, role });
export const setUserRole = (username: string, role: string) => postJSON("/api/auth/users/role", { username, role });
export const deleteUser = (username: string) => postJSON("/api/auth/users/delete", { username });

// 17. Cloud provider keys (admin). The engine stores them encrypted and uses them at once.
export interface ProviderStatus { id: string; label: string; env: string; configured: boolean; source: string; preview: string }
export const fetchProviders = () => getJSON<{ providers: ProviderStatus[] }>("/api/settings/providers").then((d) => d.providers);
export const saveProviderKey = (provider: string, key: string) =>
  postJSON<{ provider: ProviderStatus }>("/api/settings/providers", { provider, key }).then((d) => d.provider);

/** Cloud fallback: local model fails -> the user's own cloud keys. Admin-only to change. */
export interface CloudSettings { enabled: boolean; models: Record<string, string> }
export const fetchCloudSettings = () =>
  getJSON<{ cloud: CloudSettings }>("/api/settings/cloud").then((d) => d.cloud);

export const saveCloudSettings = (enabled: boolean, models: Record<string, string>) =>
  postJSON<{ cloud: CloudSettings }>("/api/settings/cloud", { enabled, models }).then((d) => d.cloud);

// 18. MCP servers: add, install, start, stop, remove, call a tool.
export interface McpTool { name: string; description: string; inputSchema: any }
export interface McpServerStatus {
  name: string; transport: "stdio" | "http"; command: string; args: string[]; env: Record<string, string>;
  url: string; headers: Record<string, string>; description: string; source: string;
  running: boolean; server_info: { name?: string; version?: string; title?: string } | null;
  tools: McpTool[]; error: string; log: string[];
}
export interface RegistryInput { name: string; kind: "env" | "header" | "arg"; description: string; required: boolean; secret: boolean; default: string }
export interface RegistryOption { kind: string; label: string; transport: string; command: string; args: string[]; url: string; inputs: RegistryInput[]; available: boolean; reason: string }
export interface RegistryServer { name: string; title: string; description: string; version: string; repository: string; website: string; options: RegistryOption[] }

const START_TIMEOUT = 300000; // first start of an npx server downloads it

export const fetchMcpInstalled = () => getJSON<{ servers: McpServerStatus[] }>("/api/mcp/installed").then((d) => d.servers);
export const searchMcpRegistry = (q: string, cursor = "") =>
  getJSON<{ servers: RegistryServer[]; next_cursor: string }>(`/api/mcp/registry?q=${encodeURIComponent(q)}&cursor=${encodeURIComponent(cursor)}`, 90000);
export const addMcpServer = (cfg: { name: string; transport: string; command?: string; args?: string; url?: string; env?: Record<string, string>; headers?: Record<string, string>; start?: boolean }) =>
  postJSON<{ server: McpServerStatus }>("/api/mcp/add", cfg, START_TIMEOUT).then((d) => d.server);
export const installMcpFromCatalog = (catalog: string, env: Record<string, string> = {}) =>
  postJSON<{ server: McpServerStatus }>("/api/mcp/install", { catalog, env, start: true }, START_TIMEOUT).then((d) => d.server);
export const installMcpFromRegistry = (entry: RegistryServer, option: number, name: string, values: Record<string, string>) =>
  postJSON<{ server: McpServerStatus }>("/api/mcp/install_registry", { entry, option, name, values, start: true }, START_TIMEOUT).then((d) => d.server);
export const startMcpServer = (name: string) => postJSON<{ server: McpServerStatus }>("/api/mcp/start", { name }, START_TIMEOUT).then((d) => d.server);
export const stopMcpServer = (name: string) => postJSON("/api/mcp/stop", { name });
export const removeMcpServer = (name: string) => postJSON("/api/mcp/remove", { name });

export interface McpUpdate { name: string; title: string; current: string; latest: string; update_available: boolean }
export const fetchMcpUpdates = () =>
  getJSON<{ updates: McpUpdate[] }>("/api/mcp/updates", 90000).then((d) => d.updates);

export const updateMcpServer = (name: string) =>
  postJSON<{ server: McpServerStatus }>("/api/mcp/update", { name }, START_TIMEOUT).then((d) => d.server);
export const callMcpTool = (name: string, tool: string, args: Record<string, any>) =>
  postJSON<{ text: string; is_error: boolean; result: any }>("/api/mcp/call", { name, tool, arguments: args }, 150000);

/** Real round trip to /api/health at a given address. */
export async function pingEngine(baseUrl: string): Promise<{ ok: boolean; message: string }> {
  const start = performance.now();
  try {
    const res = await fetch(`${baseUrl.replace(/\/+$/, "")}/api/health`, { signal: AbortSignal.timeout(4000) });
    const ms = Math.round(performance.now() - start);
    if (!res.ok) return { ok: false, message: `Answered HTTP ${res.status} in ${ms} ms` };
    const data = await res.json().catch(() => ({}));
    return { ok: true, message: `Saleha ${data.version ? `v${data.version} ` : ""}answered in ${ms} ms` };
  } catch (err: any) {
    return { ok: false, message: err?.name === "TimeoutError" ? "No answer within 4 s" : "Not reachable" };
  }
}
