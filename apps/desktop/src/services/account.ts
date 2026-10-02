// Who is using the app. "owner" = the engine's launch token (whoever started the
// engine on this computer; acts as admin). "user" = a signed-in account.
import { AccountUser } from "./api";

export type Account =
  | { mode: "owner" }
  | { mode: "user"; user: AccountUser; token: string };

const SESSION_KEY = "saleha_session";

export function loadSavedSession(): { token: string; username: string } | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    const s = raw ? JSON.parse(raw) : null;
    return s && typeof s.token === "string" ? s : null;
  } catch {
    return null;
  }
}

export function saveSession(token: string, username: string) {
  try { localStorage.setItem(SESSION_KEY, JSON.stringify({ token, username })); } catch { /* storage blocked */ }
}

export function clearSession() {
  try { localStorage.removeItem(SESSION_KEY); } catch { /* storage blocked */ }
}

export function isAdmin(account: Account | null): boolean {
  return !!account && (account.mode === "owner" || account.user.role === "admin");
}

export function accountName(account: Account | null): string {
  if (!account) return "Not signed in";
  if (account.mode === "owner") return "Owner";
  return account.user.display_name || account.user.username;
}

export function accountInitials(account: Account | null): string {
  const name = account?.mode === "user" ? account.user.display_name || account.user.username : "";
  if (!name) return "S";
  const parts = name.trim().split(/\s+/);
  return (parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : name.slice(0, 2)).toUpperCase();
}
