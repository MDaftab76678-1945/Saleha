/**
 * Next-Gen Agentic AI Ecosystem (2026 Blueprint)
 * Shared A2UI / AG-UI / A2A Protocol Contracts for TypeScript Workspace.
 */

export type AGUIEventType =
  | 'RUN_STARTED'
  | 'TEXT_MESSAGE_CONTENT'
  | 'TOOL_CALL_START'
  | 'TOOL_CALL_DELTA'
  | 'TOOL_CALL_RESULT'
  | 'STATE_DELTA'
  | 'INTERRUPT_APPROVAL_REQUIRED'
  | 'RUN_FINISHED';

export interface AGUIEvent<T = Record<string, unknown>> {
  type: AGUIEventType;
  sessionId: string;
  taskId: string;
  timestamp: number;
  payload: T;
}

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';

export interface PendingHumanApproval {
  actionId: string;
  requestedByAgent: string;
  toolName: string;
  riskLevel: RiskLevel;
  payloadPreview: Record<string, unknown>;
  createdAt?: number;
}

export type A2ATaskState =
  | 'submitted'
  | 'working'
  | 'input_required'
  | 'auth_required'
  | 'completed'
  | 'failed'
  | 'canceled';

export interface TaskGraphNode {
  taskId: string;
  assignedAgentCardUrl: string;
  status: A2ATaskState;
  artifacts?: Array<{
    id: string;
    mimeType: string;
    uri: string;
    description?: string;
  }>;
}

export interface CollaborativeWorkspaceState {
  sessionId: string;
  activeGoal: string;
  taskGraph: Record<string, TaskGraphNode>;
  pendingHumanApprovals: Record<string, PendingHumanApproval>;
  synthesizedCapabilities: Array<Record<string, unknown>>;
  sharedData?: Record<string, unknown>;
  version: number;
}

export interface A2AAgentSkill {
  id: string;
  name: string;
  description: string;
  tags: string[];
  examples: string[];
}

export interface A2AAgentCard {
  name: string;
  description: string;
  url: string;
  version: string;
  capabilities: {
    streaming: boolean;
    pushNotifications: boolean;
    stateSync?: boolean;
  };
  skills: A2AAgentSkill[];
  securitySchemes?: Record<string, unknown>;
  defaultInputModes?: string[];
  defaultOutputModes?: string[];
}

export interface CapabilityBundle {
  capabilityId: string;
  name: string;
  version: string;
  systemInstructions: string;
  allowedMcpTools: string[];
  requiredFields: string[];
  riskLevel: RiskLevel;
  successRateMetric: number;
  autoSynthesizedFromTraceId?: string;
}
