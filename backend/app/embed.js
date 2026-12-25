(function () {
  const script = document.currentScript;
  const id = script.dataset.popup;
  const api = new URL(script.src).origin + "/api/popups/" + encodeURIComponent(id);
  const delay = Number(script.dataset.delay ?? 3) * 1000;
  const days = Number(script.dataset.days ?? 7);
  const key = "popup-studio-hide-" + id;

  const read = () => { try { return Number(localStorage.getItem(key)); } catch { return 0; } };
  const hide = (n) => { try { localStorage.setItem(key, Date.now() + n * 864e5); } catch {} };
  const testing = script.dataset.test === "true"; // demo page: always show
  if (!testing && Date.now() < read()) return;

  let variant; // "a" or "b" while an A/B test is running
  const track = (kind) =>
    fetch(api + "/events", { method: "POST", body: JSON.stringify({ kind, variant }), keepalive: true })
      .catch(() => {});

  async function show() {
    const response = await fetch(api);
    if (!response.ok) return;
    let config = await response.json();
    if (config.variant_b) {
      const slot = "popup-studio-ab-" + id; // the same visitor keeps the same version
      try { if (!testing) variant = localStorage.getItem(slot); } catch {}
      if (variant !== "a" && variant !== "b") variant = Math.random() < 0.5 ? "a" : "b";
      try { localStorage.setItem(slot, variant); } catch {}
      if (variant === "b") config = config.variant_b;
    }

    const host = document.createElement("div");
    const root = host.attachShadow({ mode: "open" }); // isolates styles from the site
    root.innerHTML = `<style>
      .back{position:fixed;inset:0;z-index:2147483647;display:flex;align-items:center;justify-content:center;background:rgba(0,0,0,.45);font-family:Arial,sans-serif}
      .card{position:relative;box-sizing:border-box;width:min(420px,calc(100% - 32px));max-height:90vh;overflow:auto;padding:32px;border-radius:12px;text-align:center;color:#17201c}
      input[type=email],.go{box-sizing:border-box;width:100%;padding:12px;margin-top:10px;border-radius:6px;border:1px solid #ddd}
      .go{border:0;color:#fff;cursor:pointer}
      label{display:block;margin-top:10px;font-size:12px}
      .corner,.bottom{background:none;pointer-events:none}
      .corner .card,.bottom .card{pointer-events:auto;box-shadow:0 8px 32px rgba(0,0,0,.25)}
      .corner{align-items:flex-end;justify-content:flex-end;padding:16px 0}
      .corner .card{width:min(360px,calc(100% - 32px));margin-right:16px;padding:24px}
      .bottom{align-items:flex-end}
      .bottom .card{width:min(640px,100%);border-radius:12px 12px 0 0;padding:24px}
      .x{position:absolute;top:10px;right:12px;border:0;background:none;font-size:22px;cursor:pointer}
    </style>
    <div class="back"><div class="card" role="dialog" aria-modal="true">
      <button class="x" aria-label="Close popup">&times;</button>
      <h2></h2><p class="body"></p><p class="offer"></p>
      <form>
        <input type="email" required placeholder="Enter your email address" aria-label="Email">
        <label><input type="checkbox" required> I agree to receive marketing emails.</label>
        <button class="go" type="submit"></button>
      </form>
      <p role="status"></p>
    </div></div>`;
    const $ = (s) => root.querySelector(s);
    if (config.layout === "corner" || config.layout === "bottom") {
      $(".back").classList.add(config.layout);
      $(".card").setAttribute("aria-modal", "false"); // the page stays usable
    }
    $(".card").style.background = config.popupBg;
    $(".go").style.background = config.buttonBg;
    $("h2").textContent = config.headline;
    $(".body").textContent = config.body;
    $(".offer").textContent = config.incentive;
    $(".go").textContent = config.cta;

    const onKey = (e) => e.key === "Escape" && close();
    let subscribed = false;
    function close() {
      if (!subscribed) track("dismiss");
      host.remove();
      document.removeEventListener("keydown", onKey);
    }
    $(".x").onclick = close;
    document.addEventListener("keydown", onKey);

    $("form").onsubmit = async (e) => {
      e.preventDefault();
      $(".go").disabled = true;
      try {
        const sent = await fetch(api + "/subscribers", {
          method: "POST",
          body: JSON.stringify({ email: $("input[type=email]").value, consent: true, variant }),
        });
        if (!sent.ok) throw new Error();
        subscribed = true;
        hide(3650);
        $("form").remove();
        $("[role=status]").textContent = "Thanks, you're subscribed.";
      } catch {
        $(".go").disabled = false;
        $("[role=status]").textContent = "Could not subscribe. Please try again.";
      }
    };

    hide(days); // frequency cap starts when the popup is shown
    document.body.appendChild(host);
    track("view");
  }

  const trigger = script.dataset.trigger || "delay";
  if (trigger === "scroll") {
    const target = Number(script.dataset.scroll ?? 50);
    const onScroll = () => {
      const page = document.documentElement;
      if ((100 * (window.scrollY + window.innerHeight)) / page.scrollHeight < target) return;
      window.removeEventListener("scroll", onScroll);
      show();
    };
    window.addEventListener("scroll", onScroll, { passive: true });
  } else if (trigger === "exit") {
    // Fires when the mouse leaves through the top. Touch screens have no equivalent.
    const onLeave = (e) => {
      if (e.relatedTarget || e.clientY > 0) return;
      document.removeEventListener("mouseout", onLeave);
      show();
    };
    document.addEventListener("mouseout", onLeave);
  } else {
    setTimeout(show, delay);
  }
})();