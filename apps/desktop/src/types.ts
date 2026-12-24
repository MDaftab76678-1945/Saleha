// Saleha Desktop: Comprehensive Types (Saleha Swarm & Sovereign OS)

export type NavTab = 
  | "chat"
  | "library"
  | "labs"
  | "swarm"
  | "office"
  | "kanban" 
  | "personas"
  | "capabilities" 
  | "mcp"
  | "toolbox"
  | "gateways"
  | "verification" 
  | "memory_graph" 
  | "scheduler" 
  | "models" 
  | "settings";

export interface ToolCallExecution {
  id: string;
  toolName: string;
  parameters: Record<string, any>;
  status: "pending" | "running" | "success" | "error";
  startTime: number;
  durationMs?: number;
  stdout?: string;
  stderr?: string;
  exitCode?: number;
}

export interface Artifact {
  id: string;
  title: string;
  type: "code" | "html" | "markdown" | "diagram" | "diff";
  language?: string;
  content: string;
  previewUrl?: string;
  timestamp: string;
  /** True only when the engine's program checks ran on this code and all passed. */
  formalVerified?: boolean;
  /** The earlier version of the same file, for the diff view. */
  previousContent?: string;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: string;
  toolCalls?: ToolCallExecution[];
  artifactIds?: string[];
  /** Program checks the engine ran on the answer (empty for prose). */
  checks?: { name: string; status: string; detail?: string }[];
  /** true: all checks passed, false: one failed, null: nothing to check. */
  verified?: boolean | null;
  model?: string;
  seconds?: number | null;
  isError?: boolean;
  /** The model's thinking, kept apart from its answer (reasoning models). */
  thinking?: string;
}

export interface ChatSession {
  id: string;
  title: string;
  createdAt: string;
  lastMessage: string;
  messageCount: number;
  model: string;
  pinned?: boolean;
  messages?: ChatMessage[];
}

export interface AgentPersona {
  id: string;
  name: string;
  role: string;
  icon: string;
  description: string;
  systemPrompt: string;
  soulPersonality: string; // Saleha SOUL.md personality contract
  temperature: number;
  contextBudget: number;
  allowedTools: string[];
  isCustom?: boolean;
}

export interface McpServerConfig {
  id: string;
  name: string;
  transport: "stdio" | "sse" | "http";
  commandOrUrl: string;
  args?: string[];
  status: "connected" | "disconnected" | "error";
  toolsCount: number;
  tools: { name: string; description: string }[];
}

export interface LearnedSkill {
  id: string;
  name: string;
  triggerDescription: string;
  filePath: string;
  createdAt: string;
  codeSnippet: string;
  enabled: boolean;
}

export interface KnowledgeGraphNode {
  id: string;
  label: string;
  category: "concept" | "rule" | "bugfix" | "contract" | "invariant";
  x: number;
  y: number;
  connections: string[];
}

export interface MemoryEntry {
  id: string;
  goal: string;
  solution_preview: string;
  tags: string[];
  timestamp: string;
}

export interface BotInstance {
  id: string;
  name: string;
  platform: "telegram" | "discord" | "slack" | "webhook" | "local";
  model: string;
  soulName: string;
  channelOrHandle: string;
  status: "online" | "idle" | "stopped";
  tokenMasked: string;
  tasksCompleted: number;
}

export interface ProjectFileNode {
  name: string;
  path: string;
  type: "file" | "directory";
  children?: ProjectFileNode[];
  sizeBytes?: number;
}

export interface LocalModelTag {
  name: string;
  sizeBytes: number;
  family: string;
  modifiedAt?: string;
}

export interface ProviderConfig {
  id: string;
  name: string;
  type: "local" | "cloud";
  endpoint?: string;
  apiKey?: string;
  isActive: boolean;
  selectedModel: string;
  models: string[];
}

export interface ScheduledTask {
  id: string;
  name: string;
  cron_expr: string;
  command: string;
  last_run: string | null;
  next_run: string;
  status: "idle" | "running" | "success" | "failed";
  notify_gateway?: string;
}

export interface KanbanTask {
  id: string;
  title: string;
  description: string;
  column: "backlog" | "queued" | "executing" | "verifying" | "done";
  assignedPersona: string;
  priority: "low" | "medium" | "high" | "critical";
  createdAt: string;
}

export interface BackendStatus {
  isHealthy: boolean;
  version: string;
  agentProfilesCount: number;
  toolsCount: number;
  memoryEntriesCount: number;
  ollamaRunning: boolean;
  ollamaModel: string;
  ollamaLatencyMs: number;
  gpuAvailable: boolean;
}
