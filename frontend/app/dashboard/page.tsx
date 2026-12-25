"use client";

import { FormEvent, useEffect, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TOKEN = "popup-studio-token";
const LIVE = "popup-studio-live";

type Version = { views: number; signups: number; conversion: number };

type Popup = {
  ab?: { a: Version; b: Version; verdict: string };
  id: string;
  key: string;
  headline: string;
  views: number;
  signups: number;
  dismissals: number;
  conversion: number;
};

export default function Dashboard() {
  const [popups, setPopups] = useState<Popup[] | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [message, setMessage] = useState("");
  const [resetToken, setResetToken] = useState("");

  const auth = () => ({ Authorization: `Bearer ${localStorage.getItem(TOKEN)}` });

  async function load() {
    try {
      const response = await fetch(`${API_URL}/api/my/popups`, { headers: auth() });
      if (response.ok) setPopups(await response.json());
      else setPopups(null);
    } catch {
      setMessage("Could not reach the server.");
    }
  }

  useEffect(() => {
    const found = window.location.hash.match(/^#reset=(.+)$/);
    if (found) setResetToken(decodeURIComponent(found[1]));
    load();
  }, []);

  async function submit(path: "login" | "register") {
    setMessage("Please wait…");
    try {
      const response = await fetch(`${API_URL}/api/auth/${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      const data = await response.json();
      if (!response.ok) {
        setMessage(
          typeof data.detail === "string"
            ? data.detail
            : "Use a valid email and at least 8 characters."
        );
        return;
      }
      localStorage.setItem(TOKEN, data.token);
      setPassword("");
      setMessage("");
      load();
    } catch {
      setMessage("Could not reach the server.");
    }
  }

  async function post(path: string, body: object) {
    setMessage("Please wait…");
    try {
      const response = await fetch(`${API_URL}/api/auth/${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const data = await response.json();
      if (response.ok) return data;
      setMessage(typeof data.detail === "string" ? data.detail : "Please check your input.");
    } catch {
      setMessage("Could not reach the server.");
    }
    return null;
  }

  async function forgot() {
    if (!email) {
      setMessage("Enter your email first.");
      return;
    }
    const data = await post("forgot", { email });
    if (data) setMessage(data.message);
  }

  async function saveNewPassword(event: FormEvent) {
    event.preventDefault();
    const data = await post("reset", { token: resetToken, password });
    if (!data) return;
    localStorage.setItem(TOKEN, data.token);
    window.history.replaceState(null, "", "/dashboard");
    setResetToken("");
    setPassword("");
    setMessage("");
    load();
  }

  async function remove(id: string) {
    if (!confirm("Delete this popup and its subscribers?")) return;
    await fetch(`${API_URL}/api/popups/${id}/delete`, { method: "POST", headers: auth() });
    const live = JSON.parse(localStorage.getItem(LIVE) || "null");
    if (live?.id === id) localStorage.removeItem(LIVE);
    load();
  }

  // The editor publishes into whichever popup is stored here.
  function choose(popup: Popup | null) {
    if (popup) localStorage.setItem(LIVE, JSON.stringify({ id: popup.id, key: popup.key }));
    else localStorage.removeItem(LIVE);
    window.location.href = "/";
  }

  const page = { maxWidth: 720, margin: "40px auto", padding: "0 20px" };

  if (resetToken) {
    return (
      <main style={page}>
        <h1>Choose a new password</h1>
        <form onSubmit={saveNewPassword}>
          <input type="password" required minLength={8} placeholder="New password (8+ characters)"
            value={password} onChange={(e) => setPassword(e.target.value)} />
          <button type="submit" className="secondary-button">Save password</button>
        </form>
        <p role="status">{message}</p>
      </main>
    );
  }

  if (!popups) {
    return (
      <main style={page}>
        <h1>Log in</h1>
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            submit("login");
          }}
        >
          <input type="email" required placeholder="Email" value={email}
            onChange={(e) => setEmail(e.target.value)} />
          <input type="password" required minLength={8} placeholder="Password (8+ characters)"
            value={password} onChange={(e) => setPassword(e.target.value)} />
          <button type="submit" className="secondary-button">Log in</button>
          <button type="button" className="secondary-button" onClick={() => submit("register")}>
            Create account
          </button>
          <button type="button" className="secondary-button" onClick={forgot}>
            Forgot password?
          </button>
        </form>
        <p role="status">{message}</p>
      </main>
    );
  }

  return (
    <main style={page}>
      <h1>Your popups</h1>
      <button className="secondary-button" onClick={() => choose(null)}>New popup</button>
      <button
        className="secondary-button"
        onClick={() => {
          localStorage.removeItem(TOKEN);
          localStorage.removeItem(LIVE);
          setPopups(null);
        }}
      >
        Log out
      </button>
      {popups.length === 0 && <p>No popups yet. Publish one from the editor.</p>}
      {popups.map((popup) => (
        <section key={popup.id} style={{ borderTop: "1px solid #ddd", padding: "16px 0" }}>
          <h2>{popup.headline}</h2>
          <p>
            Views: {popup.views} · Signups: {popup.signups} · Closed: {popup.dismissals} ·
            Conversion: {popup.conversion}%
          </p>
          {popup.ab && (
            <div>
              <b>A/B test</b>
              {(["a", "b"] as const).map((name) => (
                <p key={name}>
                  {name.toUpperCase()}: {popup.ab![name].signups} signups from{" "}
                  {popup.ab![name].views} views ({popup.ab![name].conversion}%)
                </p>
              ))}
              <p>{popup.ab.verdict}</p>
            </div>
          )}
          <a
            className="secondary-button"
            href={`${API_URL}/demo/${popup.id}`}
            target="_blank"
            rel="noreferrer"
          >
            Test popup ↗
          </a>
          <button className="secondary-button" onClick={() => choose(popup)}>
            Replace from editor
          </button>
          <button className="secondary-button" onClick={() => remove(popup.id)}>Delete</button>
        </section>
      ))}
    </main>
  );
}