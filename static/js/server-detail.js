// Server page: live scoreboard and players, tabs, async actions, console, activity.
import { fetchServerStatuses, HttpError, redirectIfSignedOut } from "./api.js";
import { bindForms } from "./actions.js";
import { bindCopyButtons } from "./clipboard.js";
import { initConsole } from "./console.js";
import { createLiveIndicator } from "./live-indicator.js";
import { localizeTimes } from "./local-time.js";
import { createPoller } from "./poller.js";
import { applyPill, playerCounts, prettyMap, statusPill } from "./server-status.js";
import { initTabs } from "./tabs.js";

bindCopyButtons();
localizeTimes();
initTabs(document.querySelector("[data-tabs]"));

const consoleApi = initConsole(
  document.querySelector("[data-console-form]"),
  document.querySelector("[data-console-log]"),
);

// ------------------------------------------------------------ Veto pool check
// Flag a map chosen twice before the form is sent, instead of after.
const setupForm = document.querySelector(".setup");
function checkPool() {
  const slots = [...document.querySelectorAll(".pool-slot")];
  const counts = {};
  slots.forEach((slot) => {
    const value = slot.querySelector("select").value;
    counts[value] = (counts[value] || 0) + 1;
  });
  let duplicates = false;
  slots.forEach((slot) => {
    const duplicate = counts[slot.querySelector("select").value] > 1;
    slot.classList.toggle("is-duplicate", duplicate);
    duplicates ||= duplicate;
  });
  document.querySelector("[data-pool-warning]").hidden = !duplicates;
  return !duplicates;
}
setupForm?.addEventListener("change", (event) => {
  if (event.target.name === "map_order") checkPool();
});
setupForm?.addEventListener("submit", (event) => {
  if (!checkPool()) event.preventDefault();
});

// ------------------------------------------------------------- Activity tab
const activityList = document.querySelector("[data-activity-list]");
if (activityList) {
  const search = document.getElementById("event-search");
  const filters = [...document.querySelectorAll("[data-filter]")];
  let category = "all";

  function applyFilters() {
    const query = search.value.trim().toLowerCase();
    let visible = 0;
    activityList.querySelectorAll(".activity-item").forEach((item) => {
      const show = (category === "all" || item.dataset.category === category)
        && (!query || item.textContent.toLowerCase().includes(query));
      item.hidden = !show;
      if (show) visible += 1;
    });
    document.querySelector("[data-activity-empty]").hidden = visible > 0;
  }

  filters.forEach((button) => button.addEventListener("click", () => {
    category = button.dataset.filter;
    filters.forEach((other) => {
      other.classList.toggle("is-active", other === button);
      other.setAttribute("aria-pressed", String(other === button));
    });
    applyFilters();
  }));
  search.addEventListener("input", applyFilters);
}

// ---------------------------------------------------------- Live status
const root = document.querySelector("[data-live-status]");
let poller = null;

bindForms(document, (form, result) => {
  // Controls also land in the console log, so the console holds the full history.
  if (form.closest("[data-panel=controls]")) consoleApi.append(result.command, result);
  // Kicks, bans and map changes show up on the next poll; don't wait for it.
  poller?.refreshNow();
});

function playerForm(urlTemplate, player, action, label, confirmText, extra = {}) {
  const form = document.createElement("form");
  form.method = "post";
  form.action = urlTemplate.replace("__USERID__", encodeURIComponent(player.userid));
  form.dataset.async = "";
  form.dataset.confirm = confirmText;
  for (const [name, value] of Object.entries({ action, ...extra })) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.append(input);
  }
  const button = document.createElement("button");
  button.className = "btn btn-danger-quiet btn-sm";
  button.textContent = label;
  form.append(button);
  return form;
}

function renderPlayers(tbody, players, urlTemplate) {
  const rows = players.map((player) => {
    const row = document.createElement("tr");
    for (const value of [player.name, player.userid, player.steamid || "—"]) {
      const cell = document.createElement("td");
      cell.textContent = value ?? "";
      row.append(cell);
    }
    const actions = document.createElement("div");
    actions.className = "player-actions";
    actions.append(
      playerForm(urlTemplate, player, "kick", "Kick", `Kick ${player.name}?`),
      playerForm(urlTemplate, player, "ban", "Ban", `Ban ${player.name} permanently?`, { minutes: "0" }),
    );
    const cell = document.createElement("td");
    cell.append(actions);
    row.append(cell);
    return row;
  });
  tbody.replaceChildren(...rows);
}

if (root) {
  const field = (name) => root.querySelector(`[data-field="${name}"]`);
  const indicator = createLiveIndicator(root.querySelector("[data-live-indicator]"));
  const urlTemplate = root.dataset.playerActionUrl;
  let playersSignature = null;

  function render(server) {
    const { status, match } = server;
    const online = status.state === "online";

    applyPill(field("pill"), statusPill(server));
    field("scoreboard").classList.toggle("is-live", Boolean(match?.match_running));
    if (match) {
      field("team1").textContent = match.team1;
      field("team2").textContent = match.team2;
    }
    field("map").textContent = online ? prettyMap(status.map) : "vs";
    field("counts").textContent = online ? playerCounts(status) : "";
    field("hostname").textContent = online ? status.hostname : "";

    const message = field("message");
    message.hidden = online;
    message.classList.toggle("is-error", status.state === "offline");
    message.textContent =
      status.state === "offline" ? `Can’t reach the server: ${status.error}. Check that it is running and that the RCON port and password are right.` :
      status.state === "unconfigured" ? "Add the RCON password in Edit server to see who is playing." :
      "Checking status…";

    if (!online) {
      field("players-table").hidden = true;
      field("players-empty").hidden = true;
      playersSignature = null;
      return;
    }

    // Only rebuild the table when the players change, so a button under the
    // cursor is not replaced every 2 seconds.
    const signature = JSON.stringify(status.players);
    if (signature !== playersSignature) {
      playersSignature = signature;
      renderPlayers(field("players"), status.players, urlTemplate);
    }
    field("players-table").hidden = status.players.length === 0;
    field("players-empty").hidden = status.players.length !== 0;
  }

  poller = createPoller(
    (signal) => fetchServerStatuses({ serverId: root.dataset.serverId, signal }),
    {
      interval: Number(root.dataset.pollInterval) || 2000,
      // refreshNow() ignores clicks while a request is in flight, so the button
      // stays enabled instead of flickering every 2 seconds.
      onStateChange: (state) => indicator.setState(state),
      onData: (data) => {
        const server = data.servers[0];
        if (server) render(server);
        indicator.markUpdated();
      },
      onError: (error) => {
        if (redirectIfSignedOut(error)) return true;
        indicator.setState("error", error.message);
        // The server was deleted in another tab: stop polling it.
        return error instanceof HttpError && error.status === 404;
      },
    },
  );

  root.querySelector("[data-action='refresh-now']").addEventListener("click", () => poller.refreshNow());
  poller.start();
}
