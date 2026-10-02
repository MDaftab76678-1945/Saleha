import { useEffect, useState } from "react";
import { LogIn, UserPlus, X, Server, AlertCircle, RotateCw } from "lucide-react";
import { AccountUser, fetchSetupState, SetupState, signIn, signUp } from "../services/api";

interface AuthScreenProps {
  baseUrl: string;
  onSignedIn: (token: string, user: AccountUser) => void;
  /** Offered when this app also holds the engine's launch token (its own engine, or a paired local one). */
  onContinueAsOwner?: () => void;
  /** Offered when signing in is optional (the app already has owner access). */
  onClose?: () => void;
}

/** Sign in, or create an account: the first account on a server becomes its admin. */
export function AuthScreen({ baseUrl, onSignedIn, onContinueAsOwner, onClose }: AuthScreenProps) {
  const [setup, setSetup] = useState<SetupState | null>(null);
  const [setupError, setSetupError] = useState("");
  const [mode, setMode] = useState<"signin" | "signup">("signin");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [password2, setPassword2] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadSetup = () => {
    setSetupError("");
    fetchSetupState(baseUrl)
      .then((s) => { setSetup(s); if (!s.has_users) setMode("signup"); })
      .catch((e) => setSetupError(e.message));
  };
  useEffect(loadSetup, [baseUrl]); // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async () => {
    setError("");
    if (!username.trim() || !password) { setError("Enter a username and a password."); return; }
    if (mode === "signup" && password !== password2) { setError("The two passwords are not the same."); return; }
    setBusy(true);
    try {
      const res = mode === "signin"
        ? await signIn(baseUrl, username.trim(), password)
        : await signUp(baseUrl, username.trim(), password, displayName.trim(), email.trim());
      onSignedIn(res.token, res.user);
    } catch (err: any) {
      setError(err.message);
    }
    setBusy(false);
  };

  const firstRun = setup && !setup.has_users;
  const canSignUp = !!setup?.can_register;

  return (
    <div className="auth-screen-overlay">
      <div className="auth-card">
        {onClose && (
          <button className="icon-close-btn auth-close" onClick={onClose} title="Close"><X size={16} /></button>
        )}
        <div className="auth-brand">
          <div className="brand-logo-badge"><span>S</span></div>
          <div>
            <h2 className="auth-title">{firstRun ? "Set up Saleha" : mode === "signin" ? "Sign in to Saleha" : "Create your account"}</h2>
            <p className="auth-subtitle"><Server size={12} /> {baseUrl}</p>
          </div>
        </div>

        {setupError && (
          <div className="auth-error"><AlertCircle size={14} /> {setupError}
            <button className="action-btn-subtle" onClick={loadSetup}><RotateCw size={12} /> Retry</button>
          </div>
        )}

        {firstRun && (
          <p className="auth-note">This server has no accounts yet. The account you create now is its admin: it can add people, set API keys and change server settings.</p>
        )}

        {setup && !firstRun && (
          <div className="auth-tabs">
            <button className={mode === "signin" ? "active" : ""} onClick={() => { setMode("signin"); setError(""); }}>Sign in</button>
            <button className={mode === "signup" ? "active" : ""} disabled={!canSignUp}
              title={canSignUp ? "" : "Sign-up is closed on this server. Ask its admin for an account."}
              onClick={() => { setMode("signup"); setError(""); }}>Create account</button>
          </div>
        )}

        {setup && (
          <form className="auth-form" onSubmit={(e) => { e.preventDefault(); submit(); }}>
            <label>Username<input className="form-input" autoFocus value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" /></label>
            {mode === "signup" && (
              <>
                <label>Your name <span className="text-dim">(optional)</span><input className="form-input" value={displayName} onChange={(e) => setDisplayName(e.target.value)} /></label>
                <label>Email <span className="text-dim">(optional)</span><input className="form-input" type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></label>
              </>
            )}
            <label>Password<input className="form-input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete={mode === "signin" ? "current-password" : "new-password"} /></label>
            {mode === "signup" && (
              <label>Password again<input className="form-input" type="password" value={password2} onChange={(e) => setPassword2(e.target.value)} autoComplete="new-password" />
                <span className="text-dim auth-hint">At least 10 characters.</span></label>
            )}
            {error && <div className="auth-error"><AlertCircle size={14} /> {error}</div>}
            <button type="submit" className="action-btn-primary auth-submit" disabled={busy}>
              {busy ? <RotateCw size={14} className="spinning" /> : mode === "signin" ? <LogIn size={14} /> : <UserPlus size={14} />}
              {mode === "signin" ? "Sign in" : firstRun ? "Create admin account" : "Create account"}
            </button>
          </form>
        )}

        {onContinueAsOwner && (
          <button className="auth-owner-link" onClick={onContinueAsOwner}>
            Continue without an account (owner of this computer's engine)
          </button>
        )}
      </div>
    </div>
  );
}
