// The "Auto-refresh · Updated 3s ago" badge shown above live data.

const LABELS = {
  loading: "Updating…",
  ok: "Auto-refresh",
  error: "Connection problem",
  paused: "Paused",
};

function ago(date) {
  const seconds = Math.max(0, Math.round((Date.now() - date.getTime()) / 1000));
  if (seconds < 60) return `${seconds}s ago`;
  const minutes = Math.floor(seconds / 60);
  return `${minutes} min ago`;
}

export function createLiveIndicator(element) {
  if (!element) return { setState() {}, markUpdated() {}, destroy() {} };
  const label = element.querySelector("[data-live-label]");
  const updated = element.querySelector("[data-live-updated]");
  let lastUpdate = null;
  let hasData = false;

  function renderAge() {
    if (lastUpdate) updated.textContent = `Updated ${ago(lastUpdate)}`;
  }
  const clock = setInterval(renderAge, 1000);

  return {
    setState(state, detail) {
      // Keep "Auto-refresh" visible during a routine refresh once data has arrived.
      if (state === "loading" && hasData && element.dataset.state === "ok") return;
      element.dataset.state = state;
      label.textContent = state === "loading" && !hasData ? "Connecting…" : LABELS[state];
      element.title = detail || "";
    },
    markUpdated(date = new Date()) {
      hasData = true;
      lastUpdate = date;
      updated.dateTime = date.toISOString();
      renderAge();
    },
    destroy() {
      clearInterval(clock);
    },
  };
}
