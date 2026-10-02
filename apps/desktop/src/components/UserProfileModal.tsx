import { useEffect, useState } from "react";
import { X, Server, CheckCircle2, AlertCircle, Globe, RefreshCw, Zap, LogIn, LogOut, Save, KeyRound, ShieldCheck } from "lucide-react";
import { AccountUser, changePassword, getApiBaseUrl, pingEngine, updateProfile } from "../services/api";
import { Account, accountInitials, accountName } from "../services/account";

interface UserProfileModalProps {
  isOpen: boolean;
  onClose: () => void;
  account: Account | null;
  /** The app holds the engine's launch token, so "owner" access is available. */
  ownerAvailable: boolean;
  onOpenSignIn: () => void;
  onSignOut: () => void;
  onUseOwner: () => void;
  onAccountUpdated: (user: AccountUser) => void;
  serverUrl: string;
  onUpdateServerUrl: (url: string, token: string) => void;
  managed: boolean;
}

function when(iso?: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleString();
}

/** Your account (profile, password, sign in/out) and which Saleha engine this window uses. */
export function UserProfileModal(p: UserProfileModalProps) {
  const [currentServer, setCurrentServer] = useState(p.serverUrl);
  const [ping, setPing] = useState<{ ok: boolean; message: string } | null>(null);
  const [isTesting, setIsTesting] = useState(false);
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [pw1, setPw1] = useState("");
  const [pw2, setPw2] = useState("");
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  const user = p.account?.mode === "user" ? p.account.user : null;

  useEffect(() => {
    if (!p.isOpen) return;
    const live = getApiBaseUrl();
    setCurrentServer(live || p.serverUrl);
    setPing(null);
    setNotice(null);
    setPw1(""); setPw2("");
    setDisplayName(user?.display_name || "");
    setEmail(user?.email || "");
    pingEngine(live || p.serverUrl).then(setPing);
  }, [p.isOpen]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!p.isOpen) return null;

  const saveProfile = async () => {
    try {
      const u = await updateProfile(displayName, email);
      p.onAccountUpdated(u);
      setNotice({ ok: true, text: "Profile saved." });
    } catch (err: any) {
      setNotice({ ok: false, text: err.message });
    }
  };

  const savePassword = async () => {
    if (pw1 !== pw2) { setNotice({ ok: false, text: "The two passwords are not the same." }); return; }
    try {
      await changePassword(pw1);
      setNotice({ ok: true, text: "Password changed. Sign in again with the new one." });
      setTimeout(p.onSignOut, 1200);
    } catch (err: any) {
      setNotice({ ok: false, text: err.message });
    }
  };

  return (
    <div className="modal-backdrop-overlay" onClick={p.onClose}>
      <div className="workspace-modal-card user-profile-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header-row">
          <div className="modal-title-with-icon">
            <div className="profile-header-avatar"><span>{accountInitials(p.account)}</span></div>
            <div>
              <h3 className="modal-title">{accountName(p.account)}</h3>
              <p className="modal-subtitle">
                {user ? `@${user.username} · ${user.role === "admin" ? "Admin" : "Member"}`
                  : p.account?.mode === "owner" ? "Owner access: this app started the engine, so it has full control. No account is signed in."
                    : "Not signed in"}
              </p>
            </div>
          </div>
          <button className="icon-close-btn" onClick={p.onClose}><X size={16} /></button>
        </div>

        {notice && (
          <div className={`ping-status-banner ${notice.ok ? "" : "is-bad"}`} style={{ marginTop: 8 }}>
            {notice.ok ? <CheckCircle2 size={13} color="#10b981" /> : <AlertCircle size={13} color="#ef4444" />}<span>{notice.text}</span>
          </div>
        )}

        {user && (
          <>
            <div className="modal-body-section profile-grid">
              <label className="input-field-label">Your name
                <input className="form-input" value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder={user.username} />
              </label>
              <label className="input-field-label">Email
                <input className="form-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
              </label>
              <div className="profile-meta">
                <span>Joined {when(user.created_at)}</span>
                <span>Last sign-in {when(user.last_login_at)}</span>
              </div>
              <button className="action-btn-primary" onClick={saveProfile}><Save size={13} /> Save profile</button>
            </div>

            <div className="modal-body-section profile-grid">
              <label className="input-field-label"><KeyRound size={12} /> New password
                <input className="form-input" type="password" value={pw1} onChange={(e) => setPw1(e.target.value)} autoComplete="new-password" />
              </label>
              <label className="input-field-label">New password again
                <input className="form-input" type="password" value={pw2} onChange={(e) => setPw2(e.target.value)} autoComplete="new-password" />
              </label>
              <button className="action-btn-secondary" onClick={savePassword} disabled={!pw1}>Change password</button>
            </div>
          </>
        )}

        <div className="modal-body-section profile-actions">
          {user ? (
            <button className="action-btn-secondary" onClick={p.onSignOut}><LogOut size={13} /> Sign out</button>
          ) : (
            <button className="action-btn-primary" onClick={p.onOpenSignIn}><LogIn size={13} /> Sign in or create an account</button>
          )}
          {user && p.ownerAvailable && (
            <button className="action-btn-subtle" onClick={p.onUseOwner}><ShieldCheck size={13} /> Use owner access instead</button>
          )}
        </div>

        <div className="modal-body-section" style={{ marginTop: 14 }}>
          <label className="input-field-label"><Server size={12} /> Saleha engine</label>
          <div className="directory-input-group">
            <Globe size={15} className="input-icon-dim text-cyan" />
            <input type="text" className="styled-directory-input" value={currentServer}
              onChange={(e) => setCurrentServer(e.target.value)} placeholder="http://127.0.0.1:8000 or https://your-server" />
            <button className="directory-open-btn" disabled={isTesting}
              onClick={async () => { setIsTesting(true); setPing(await pingEngine(currentServer)); setIsTesting(false); }}>
              {isTesting ? <RefreshCw size={13} className="spinning" /> : <Zap size={13} />}<span>Test</span>
            </button>
            <button className="directory-open-btn" onClick={() => { p.onUpdateServerUrl(currentServer.trim().replace(/\/+$/, ""), ""); p.onClose(); }}>
              Connect
            </button>
          </div>
          {ping && (
            <div className={`ping-status-banner ${ping.ok ? "" : "is-bad"}`}>
              {ping.ok ? <CheckCircle2 size={13} color="#10b981" /> : <AlertCircle size={13} color="#ef4444" />}<span>{ping.message}</span>
            </div>
          )}
          <div className="modal-hint-text">
            {p.managed ? "This app runs its own engine. Enter another address (for example your Saleha server) to use that one; you will be asked to sign in there." : "Connecting to another engine asks you to sign in there."}
          </div>
        </div>
      </div>
    </div>
  );
}
