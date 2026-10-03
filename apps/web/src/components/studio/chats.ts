/**
 * Conversations, kept in this browser (or this desktop app) under one key.
 * A chat is a list of turns: the user's message, then Saleha's answer --
 * from an agent, from the team, or a `saleha fix` run on a folder.
 */

import type { AgentCheck, FixJob } from "./api";

export type Mode = "chat" | "fix";

export interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  at: number;
  /** What produced an assistant message. */
  kind?: "agent" | "team" | "fix";
  status?: "pending" | "done" | "error";
  error?: string;
  agentName?: string;
  model?: string;
  seconds?: number;
  checks?: AgentCheck[];
  verified?: boolean | null;
  fixJobId?: string;
  fix?: FixJob;
}

export interface Chat {
  id: string;
  title: string;
  agentId: string;
  mode: Mode;
  created: number;
  updated: number;
  messages: Message[];
}

const KEY = "saleha.studio.chats";
const MAX_CHATS = 200;

export const newId = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);

export function loadChats(): Chat[] {
  try {
    const raw = window.localStorage.getItem(KEY);
    const chats: Chat[] = raw ? JSON.parse(raw) : [];
    if (!Array.isArray(chats)) return [];
    // An agent answer still "pending" was cut off when the page closed; it
    // will never arrive, so say so instead of spinning forever. A fix run
    // keeps going on the engine and is picked up again by its job id.
    return chats.map((c) => ({
      ...c,
      messages: c.messages.map((m) =>
        m.status === "pending" && !m.fixJobId
          ? { ...m, status: "error" as const, error: "Interrupted: the window was closed before the answer arrived." }
          : m),
    }));
  } catch {
    return [];
  }
}

export function saveChats(chats: Chat[]): void {
  try {
    window.localStorage.setItem(KEY, JSON.stringify(chats.slice(0, MAX_CHATS)));
  } catch {
    // A full or blocked storage loses only the saved history, not the session.
  }
}

export function titleFrom(text: string): string {
  const one = text.replace(/\s+/g, " ").trim();
  return one.length > 60 ? `${one.slice(0, 57)}…` : one || "New chat";
}

/** The earlier turns, so a follow-up question is answered in context. */
export function withHistory(messages: Message[], next: string): string {
  const earlier = messages.filter((m) => m.status !== "error" && m.kind !== "fix" && m.text.trim()).slice(-6);
  if (!earlier.length) return next;
  const lines = earlier.map((m) => `${m.role === "user" ? "User" : "You"}: ${m.text.slice(0, 1500)}`);
  return `Conversation so far:\n${lines.join("\n\n")}\n\nReply to the user's latest message:\n${next}`;
}
