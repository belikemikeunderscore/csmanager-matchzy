// Dashboard: poll every server and update each card in place.
import { fetchServerStatuses, redirectIfSignedOut } from "./api.js";
import { createLiveIndicator } from "./live-indicator.js";
import { createPoller } from "./poller.js";
import { applyPill, matchLabel, statusPill, statusSummary } from "./server-status.js";

const root = document.querySelector("[data-dashboard]");

function renderCard(card, server) {
  const field = (name) => card.querySelector(`[data-field="${name}"]`);
  const running = Boolean(server.match?.match_running);

  card.classList.toggle("server-card-running", running);
  card.classList.toggle("is-stale", Boolean(server.status.stale));
  applyPill(field("pill"), statusPill(server));

  const summary = field("summary");
  summary.textContent = statusSummary(server);
  summary.dataset.state = server.status.state;
  summary.title = server.status.error || "";

  const label = field("match");
  label.textContent = matchLabel(server);
  label.hidden = !running;
}

if (root) {
  const indicator = createLiveIndicator(root.querySelector("[data-live-indicator]"));
  const cards = new Map(
    [...root.querySelectorAll("[data-server-id]")].map((card) => [card.dataset.serverId, card]),
  );

  const poller = createPoller((signal) => fetchServerStatuses({ signal }), {
    interval: Number(root.dataset.pollInterval) || 2000,
    onStateChange: (state) => indicator.setState(state),
    onData: (data) => {
      for (const server of data.servers) {
        const card = cards.get(server.id);
        if (card) renderCard(card, server);
      }
      indicator.markUpdated();
    },
    onError: (error) => {
      if (redirectIfSignedOut(error)) return true;
      indicator.setState("error", error.message);
      return false;
    },
  });

  if (cards.size) poller.start();
  else indicator.setState("paused");
}
