import { useState } from "react";
import { logIn, signUp } from "../api.js";

export default function AuthScreen({ onAuthed }) {
  const [mode, setMode] = useState("login"); // login | signup
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const signingUp = mode === "signup";

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const me = signingUp ? await signUp({ email, password, name }) : await logIn({ email, password });
      onAuthed(me);
    } catch (err) {
      setError(
        err.status ? err.message : "Can't reach the Almirah server. Check that Django is running."
      );
    } finally {
      setBusy(false);
    }
  }

  function switchMode() {
    setMode(signingUp ? "login" : "signup");
    setError("");
  }

  return (
    <div className="page auth-page">
      <header className="cabinet-top">
        <div className="nameplate">
          <h1>Almirah</h1>
        </div>
      </header>

      <main className="cabinet auth-cabinet">
        <div className="doors static" aria-hidden="true">
          <div className="door door-left">
            <span className="door-panel" />
            <span className="handle" />
          </div>
          <div className="door door-right">
            <span className="door-panel" />
            <span className="handle" />
            <span className="keyhole" />
          </div>
        </div>

        <form className="auth-card" onSubmit={submit}>
          <h2>{signingUp ? "Make your almirah" : "Open your almirah"}</h2>
          <p className="muted">
            {signingUp
              ? "Your clothes and outfits stay private to your account."
              : "Log in to see your clothes and today's outfits."}
          </p>

          {signingUp && (
            <label className="field">
              <span>Your name</span>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="given-name"
                placeholder="Priyanshu"
              />
            </label>
          )}

          <label className="field">
            <span>Email</span>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              autoComplete="username"
              required
            />
          </label>

          <label className="field">
            <span>Password</span>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete={signingUp ? "new-password" : "current-password"}
              minLength={signingUp ? 8 : undefined}
              required
            />
            {signingUp && <small className="hint">At least 8 characters, not just numbers.</small>}
          </label>

          {error && (
            <p className="error" role="alert">
              {error}
            </p>
          )}

          <button type="submit" className="primary block" disabled={busy}>
            {busy ? (signingUp ? "Creating account…" : "Logging in…") : signingUp ? "Create account" : "Log in"}
          </button>

          <p className="auth-switch">
            {signingUp ? "Already have an account?" : "New to Almirah?"}{" "}
            <button type="button" className="link" onClick={switchMode}>
              {signingUp ? "Log in" : "Create an account"}
            </button>
          </p>
        </form>
      </main>
    </div>
  );
}
