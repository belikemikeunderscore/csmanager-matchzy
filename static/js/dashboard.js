// Dashboard: poll every server and update each card in place.
import { createLiveActivity } from "./activity-live.js";
import { fetchServerStatuses, redirectIfSignedOut } from "./api.js";
import { createLiveIndicator } from "./live-indicator.js";
import { localizeTimes } from "./local-time.js";
import { createPoller } from "./poller.js";
import { isActive, seriesHeadline } from "./series-format.js";
import { applyPill, prettyMap, statusPill, statusSummary } from "./server-status.js";

const root = document.querySelector("[data-dashboard]");
localizeTimes();

function renderCard(card, server) {
  const field = (name) => card.querySelector(`[data-field="${name}"]`);
  const { status, match, series } = server;
  const running = isActive(series);

  card.classList.toggle("is-live", Boolean(match?.match_running));
  card.classList.toggle("is-stale", Boolean(status.stale));
  applyPill(field("pill"), statusPill(server));

  if (match) {
    field("team1").textContent = match.team1;
    field("team2").textContent = match.team2;
  }
  // During a series the middle shows maps won; otherwise the current map.
  field("map").textContent = running ? `${series.wins.team1}–${series.wins.team2}` : (status.state === "online" ? prettyMap(status.map) : "vs");
  field("map").title = running ? `Maps won, best of ${series.bo}` : "";

  const summary = field("summary");
  summary.textContent = running ? seriesHeadline(series) : statusSummary(server);
  summary.dataset.state = status.state;
  summary.title = status.error || "";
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
}

createLiveActivity(document.querySelector("[data-activity-list]"), {
  onChange: ({ count, total }) => {
    document.querySelector("[data-activity-none]").hidden = count > 0;
    const counter = document.querySelector("[data-activity-total]");
    if (counter && total != null) counter.textContent = total;
  },
});
