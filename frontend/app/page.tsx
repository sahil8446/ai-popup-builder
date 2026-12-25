"use client";

import { FormEvent, useEffect, useState } from "react";

type Variant = {
  name: string;
  headline: string;
  body: string;
  cta: string;
  incentive?: string | null;
  rationale: string;
  tone: string;
  warnings?: string[];
};

type Result = {
  brand: {
    website_url: string;
    title: string;
    description: string;
    brand_summary: string;
  };
  variants: Variant[];
};

type PopupConfig = {
  headline: string;
  body: string;
  cta: string;
  popupBg: string;
  buttonBg: string;
  layout?: string;
};

type Draft = PopupConfig;

const STORAGE_KEY = "popup-studio-project";
const LIVE_KEY = "popup-studio-live";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function Home() {
  const [url, setUrl] = useState("");
  const [goal, setGoal] = useState("newsletter");
  const [audience, setAudience] = useState("");

  const [result, setResult] = useState<Result | null>(null);
  const [selected, setSelected] = useState(0);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Edits are kept per concept, so switching tabs never loses them.
  const [drafts, setDrafts] = useState<Record<number, Draft>>({});
  const [restored, setRestored] = useState(false);
  const [trigger, setTrigger] = useState("delay");
  const [device, setDevice] = useState("desktop");
  const [stats, setStats] = useState("");
  const [abIndex, setAbIndex] = useState(-1);
  const [saveStatus, setSaveStatus] = useState("");

  const [embedCode, setEmbedCode] = useState("");
  const [copied, setCopied] = useState(false);

  const popup = result?.variants[selected];

  const editedContent: Draft = drafts[selected] ?? {
    headline: popup?.headline ?? "",
    body: popup?.body ?? "",
    cta: popup?.cta ?? "",
    popupBg: "#ffffff",
    buttonBg: "#204c3b",
  };
  const { popupBg, buttonBg, layout = "center" } = editedContent;

  // Restore the last project after a refresh.
  useEffect(() => {
    try {
      const data = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null");
      if (data?.result?.brand && data.result.variants?.length) {
        setResult(data.result);
        setDrafts(data.drafts || {});
        setSelected(data.result.variants[data.selected] ? data.selected : 0);
        setUrl(data.url || "");
        setGoal(data.goal || "newsletter");
        setAudience(data.audience || "");
      }
    } catch {
      // Unreadable or blocked storage: start fresh.
    }
    setRestored(true);
  }, []);

  // Autosave, but only after restoring so saved data is not overwritten.
  useEffect(() => {
    if (!restored || !result) return;
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ result, drafts, selected, url, goal, audience })
      );
      setSaveStatus("✓ Saved in this browser");
    } catch {
      setSaveStatus("Could not save in this browser.");
    }
  }, [restored, result, drafts, selected, url, goal, audience]);

  function startOver() {
    if (!confirm("Clear the current popups and your edits?")) return;
    localStorage.removeItem(STORAGE_KEY);
    localStorage.removeItem(LIVE_KEY); // the next publish gets its own snippet
    window.location.reload();
  }

  function selectConcept(index: number) {
    setSelected(index);
    setEmbedCode("");
    setCopied(false);
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();

    setLoading(true);
    setError("");

    try {
      const response = await fetch(`${API_URL}/api/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          website_url: url,
          goal,
          audience: audience || null,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(typeof data.detail === "string"
            ? data.detail
            : "Please check your inputs and try again.");
      }

      // A different website must not overwrite the popup published for the last one.
      if (result && result.brand.website_url !== data.brand.website_url) {
        localStorage.removeItem(LIVE_KEY);
        setStats("");
      }
      setResult(data);
      setDrafts({});
      setAbIndex(-1);
      selectConcept(0);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not generate popups."
      );
    } finally {
      setLoading(false);
    }
  }

  function updateContent(field: keyof Draft, value: string) {
    setDrafts((previous) => ({
      ...previous,
      [selected]: { ...editedContent, [field]: value },
    }));
    setEmbedCode("");
  }

  function resetChanges() {
    setDrafts((previous) => {
      const next = { ...previous };
      delete next[selected];
      return next;
    });
    setEmbedCode("");
    setCopied(false);
  }

  function duplicateConcept() {
    if (!popup || !result) return;
    const index = result.variants.length;
    const copy = { ...popup, name: `${popup.name} (copy ${index})` };
    setDrafts((previous) => ({ ...previous, [index]: { ...editedContent } }));
    setResult({ ...result, variants: [...result.variants, copy] });
    selectConcept(index);
  }

  // One live popup per project: publishing again updates the same snippet.
  async function generateEmbedCode() {
    if (!popup) return;
    const other = abIndex !== selected ? result?.variants[abIndex] : undefined;
    const variantB = other && {
      ...(drafts[abIndex] ?? {
        headline: other.headline,
        body: other.body,
        cta: other.cta,
        popupBg: "#ffffff",
        buttonBg: "#204c3b",
      }),
      incentive: other.incentive || "",
    };
    setError("");
    try {
      const live = JSON.parse(localStorage.getItem(LIVE_KEY) || "null");
      const response = await fetch(
        `${API_URL}/api/popups${live ? `/${live.id}` : ""}`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${localStorage.getItem("popup-studio-token")}`,
            ...(live ? { "X-Owner-Key": live.key } : {}),
          },
          body: JSON.stringify({ ...editedContent, incentive: popup.incentive || "", variant_b: variantB || null }),
        }
      );
      if (response.status === 401) {
        setError("Log in on the dashboard first, then publish.");
        return;
      }
      if (!response.ok) throw new Error();
      const data = await response.json();
      localStorage.setItem(LIVE_KEY, JSON.stringify(data));
      setEmbedCode(
        `<script src="${API_URL}/embed.js" data-popup="${data.id}" data-trigger="${trigger}" data-delay="3" data-days="7" async></script>`
      );
      setCopied(false);
    } catch {
      setError("Could not publish the popup. Check the backend.");
    }
  }

  async function loadStats() {
    try {
      const live = JSON.parse(localStorage.getItem(LIVE_KEY) || "null");
      const response = await fetch(`${API_URL}/api/popups/${live.id}/stats`, {
        headers: { "X-Owner-Key": live.key },
      });
      if (!response.ok) throw new Error();
      const data = await response.json();
      setStats(
        `Views: ${data.views} · Signups: ${data.signups} · ` +
          `Closed: ${data.dismissals} · Conversion: ${data.conversion}%`
      );
    } catch {
      setStats("Could not load stats.");
    }
  }

  async function downloadSubscribers() {
    setError("");
    try {
      const live = JSON.parse(localStorage.getItem(LIVE_KEY) || "null");
      const response = await fetch(
        `${API_URL}/api/popups/${live.id}/subscribers.csv`,
        { headers: { "X-Owner-Key": live.key } }
      );
      if (!response.ok) throw new Error();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(await response.blob());
      link.download = "subscribers.csv";
      link.click();
      URL.revokeObjectURL(link.href);
    } catch {
      setError("Could not download subscribers. Publish a popup first.");
    }
  }

  async function copyEmbedCode() {
    if (!embedCode) return;

    try {
      await navigator.clipboard.writeText(embedCode);
      setCopied(true);
    } catch {
      setError("Clipboard access failed. Please copy the code manually.");
    }
  }

  return (
    <main className="shell">
      <nav className="nav">
        <div className="logo">
          <span className="logo-mark">✳</span> popup
          <span>studio</span>
        </div>
        <div className="nav-note">AI-powered email growth</div>
      </nav>

      <section className="hero">
        <div className="eyebrow">
          YOUR WEBSITE. YOUR BRAND. YOUR NEXT 1,000 SUBSCRIBERS.
        </div>

        <h1>
          Turn visitors into
          <br />
          <em>your audience.</em>
        </h1>

        <p className="subhead">
          Tell us where you do business. We’ll study your website and
          create email popups that feel like they belong there.
        </p>
      </section>

      <section className="workspace">
        <div className="panel form-panel">
          <div className="step-label">01 / BUSINESS DETAILS</div>

          <h2>Let’s get to know your website.</h2>

          <p className="muted">
            We’ll use your website content to understand your brand and
            write relevant popup ideas.
          </p>

          <form onSubmit={handleSubmit}>
            <label htmlFor="url">Website URL</label>

            <input
              id="url"
              type="url"
              required
              placeholder="https://yourbusiness.com"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />

            <label htmlFor="goal">
              What would you like to achieve?
            </label>

            <select
              id="goal"
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
            >
              <option value="newsletter">Grow my newsletter</option>
              <option value="discount">
                Promote an offer (only if shown on my site)
              </option>
              <option value="lead_magnet">Get more leads</option>
            </select>

            <label htmlFor="audience">
              Who are your ideal customers? <small>Optional</small>
            </label>

            <input
              id="audience"
              placeholder="e.g. skincare lovers, local homeowners"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
            />

            <button disabled={loading}>
              {loading ? "Reading your website…" : "Generate my popups ↗"}
            </button>

            {error && <p className="error">{error}</p>}
          </form>

          <p className="privacy">
            ✦ Your website is analyzed to create copy. Don’t submit
            private or login-only URLs.
          </p>
          {result && (
            <button type="button" className="secondary-button" onClick={startOver}>
              Start over
            </button>
          )}
        </div>

        <div className="panel preview-panel">
          <div className="preview-top">
            <div>
              <div className="step-label">02 / YOUR CREATION</div>
              <h2>Made for your brand.</h2>
            </div>

            <span className="live-pill">● LIVE PREVIEW</span>
          </div>

          {!popup ? (
            <div className="empty-preview">
              <div className="empty-icon">✳</div>
              <h3>Your popup will appear here.</h3>
              <p>
                Enter your website details to generate three tailored
                concepts.
              </p>
            </div>
          ) : (
            <>
              <div className="tabs">
                {result?.variants.map((variant, index) => (
                  <button
                    key={index}
                    type="button"
                    className={
                      selected === index ? "tab active" : "tab"
                    }
                    onClick={() => selectConcept(index)}
                  >
                    Concept {index + 1}
                  </button>
                ))}
              </div>

              <div className="popup-editor">
                <div className="step-label">
                  03 / CUSTOMIZE YOUR POPUP
                </div>

                <label htmlFor="edit-headline">Headline</label>
                <input
                  id="edit-headline"
                  value={editedContent.headline}
                  maxLength={80}
                  onChange={(e) =>
                    updateContent("headline", e.target.value)
                  }
                />

                <label htmlFor="edit-body">Description</label>
                <textarea
                  id="edit-body"
                  value={editedContent.body}
                  maxLength={220}
                  rows={3}
                  onChange={(e) =>
                    updateContent("body", e.target.value)
                  }
                />

                <label htmlFor="edit-cta">CTA button text</label>
                <input
                  id="edit-cta"
                  value={editedContent.cta}
                  maxLength={32}
                  onChange={(e) =>
                    updateContent("cta", e.target.value)
                  }
                />

                <div className="color-controls">
                  <div>
                    <label htmlFor="popup-bg">Popup background</label>
                    <input
                      id="popup-bg"
                      type="color"
                      value={popupBg}
                      onChange={(e) =>
                        updateContent("popupBg", e.target.value)
                      }
                    />
                  </div>

                  <div>
                    <label htmlFor="button-bg">Button color</label>
                    <input
                      id="button-bg"
                      type="color"
                      value={buttonBg}
                      onChange={(e) =>
                        updateContent("buttonBg", e.target.value)
                      }
                    />
                  </div>
                </div>

                <label htmlFor="layout">Position</label>
                <select
                  id="layout"
                  value={layout}
                  onChange={(e) => updateContent("layout", e.target.value)}
                >
                  <option value="center">Center</option>
                  <option value="corner">Bottom right corner</option>
                  <option value="bottom">Bottom bar</option>
                </select>

                <div className="editor-actions">
                  <button
                    type="button"
                    className="secondary-button"
                    onClick={resetChanges}
                  >
                    Reset changes
                  </button>

                  <button
                    type="button"
                    className="save-button"
                    onClick={duplicateConcept}
                  >
                    Duplicate concept
                  </button>
                </div>

                {saveStatus && (
                  <p className="success-message">{saveStatus}</p>
                )}
              </div>

              <div className="tabs">
                {["desktop", "mobile"].map((name) => (
                  <button
                    key={name}
                    type="button"
                    className={device === name ? "tab active" : "tab"}
                    aria-pressed={device === name}
                    onClick={() => setDevice(name)}
                  >
                    {name === "desktop" ? "Desktop" : "Mobile"}
                  </button>
                ))}
              </div>

              <div className="popup-stage">
                <div className={`mock-browser ${device}`}>
                  <div className="browser-bar">
                    <i />
                    <i />
                    <i />
                    <span>{result?.brand.title || "Your website"}</span>
                  </div>

                  <div className={`mock-content ${layout}`}>
                    <div className="mock-lines">
                      <b />
                      <i />
                      <i />
                      <i />
                    </div>

                    <div
                      className="popup-card"
                      style={{ backgroundColor: popupBg }}
                    >
                      <div className="spark">✳</div>

                      <div className="popup-kicker">{popup.name}</div>

                      <h3>{editedContent.headline}</h3>

                      <p>{editedContent.body}</p>

                      {popup.incentive && (
                        <div className="incentive">
                          {popup.incentive}
                        </div>
                      )}

                      <div className="fake-input">
                        Enter your email address
                      </div>

                      <div
                        className="fake-cta"
                        style={{ backgroundColor: buttonBg }}
                      >
                        {editedContent.cta}
                      </div>

                      <small>Unsubscribe anytime. No spam.</small>
                    </div>
                  </div>
                </div>
              </div>

              {!!popup.warnings?.length && (
                <div className="why" role="alert">
                  <b>⚠ Check these claims in the AI’s original text</b>
                  {popup.warnings.map((warning, index) => (
                    <p key={index}>{warning}</p>
                  ))}
                </div>
              )}

              <div className="why">
                <b>Why this concept</b>
                <p>{popup.rationale}</p>
                <span>TONE: {popup.tone}</span>
              </div>

              <div className="embed-section">
                <div className="step-label">04 / WEBSITE INTEGRATION</div>
                <h3>Ready to take it to your website?</h3>
                <p>
                  Generate a JavaScript snippet containing your current
                  popup design.
                </p>

                <label>
                  A/B test against
                  <select
                    value={abIndex === selected ? -1 : abIndex}
                    onChange={(e) => {
                      setAbIndex(Number(e.target.value));
                      setEmbedCode("");
                    }}
                  >
                    <option value={-1}>No test</option>
                    {result?.variants.map((_, index) =>
                      index === selected ? null : (
                        <option key={index} value={index}>
                          Concept {index + 1}
                        </option>
                      )
                    )}
                  </select>
                </label>
                <label>
                  Show the popup
                  <select
                    value={trigger}
                    onChange={(e) => {
                      setTrigger(e.target.value);
                      setEmbedCode("");
                    }}
                  >
                    <option value="delay">After 3 seconds</option>
                    <option value="scroll">At 50% scroll</option>
                    <option value="exit">On exit intent (desktop)</option>
                  </select>
                </label>
                <p>
                  <a href="/dashboard" target="_blank" rel="noreferrer">
                    Log in / open dashboard
                  </a>
                </p>
                {error && <p className="error">{error}</p>}
                <button
                  type="button"
                  className="save-button"
                  onClick={generateEmbedCode}
                >
                  Publish and get embed code ↗
                </button>

                {embedCode && (
                  <div className="embed-output">
                    <div className="embed-output-top">
                      <b>JavaScript snippet</b>
                      <button
                        type="button"
                        className="secondary-button"
                        onClick={copyEmbedCode}
                      >
                        {copied ? "Copied ✓" : "Copy code"}
                      </button>
                    </div>

                    <pre>
                      <code>{embedCode}</code>
                    </pre>

                    <p>
                      <a
                        className="secondary-button"
                        href={`${API_URL}/demo/${embedCode.match(/data-popup="([^"]+)"/)?.[1]}?trigger=${trigger}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Test popup ↗
                      </a>
                    </p>
                    <p className="embed-note">
                      Paste this before the closing body tag of your page.
                      Publishing again updates the same popup.
                    </p>
                    <button type="button" className="secondary-button" onClick={loadStats}>
                      Show stats
                    </button>
                    {stats && <p>{stats}</p>}
                    <button
                      type="button"
                      className="secondary-button"
                      onClick={downloadSubscribers}
                    >
                      Download subscribers (CSV)
                    </button>
                    {error && <p className="error">{error}</p>}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </section>

      {result && (
        <section className="brand-summary">
          <div className="step-label">WEBSITE UNDERSTANDING</div>

          <h2>{result.brand.title || result.brand.website_url}</h2>

          <p>{result.brand.brand_summary}</p>

          <small>
            Generated from publicly visible website content. Review
            all copy before publishing.
          </small>
        </section>
      )}

      <footer>
        POPUP STUDIO <span>Built to help small businesses grow.</span>
      </footer>
    </main>
  );
}