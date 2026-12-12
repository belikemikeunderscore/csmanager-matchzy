// Server page: live scoreboard and players, tabs, async actions, console, activity.
import { fetchServerStatuses, HttpError, redirectIfSignedOut } from "./api.js";
import { bindForms } from "./actions.js";
import { createLiveActivity } from "./activity-live.js";
import { initBackups } from "./backups.js";
import { bindCopyButtons } from "./clipboard.js";
import { initConsole } from "./console.js";
import { createLiveIndicator } from "./live-indicator.js";
import { localizeTimes } from "./local-time.js";
import { createPoller } from "./poller.js";
import { currentMap, isActive } from "./series-format.js";
import { createSeriesTracker } from "./series-tracker.js";
import { applyPill, playerCounts, prettyMap, statusPill } from "./server-status.js";
import { initStats } from "./stats.js";
import { initTabs } from "./tabs.js";

bindCopyButtons();
localizeTimes();
const tabs = initTabs(document.querySelector("[data-tabs]"));
initStats(document.querySelector("[data-stats]"), tabs);

const consoleApi = initConsole(
  document.querySelector("[data-console-form]"),
  document.querySelector("[data-console-log]"),
);

// ------------------------------------------------------------- Series setup
// Show one map field per map in the series (BO1 → 1, BO3 → 3, BO5 → 5) and
// flag a map chosen twice before the form is sent.
const setupForm = document.querySelector("[data-setup-form]");
if (setupForm) {
  const format = setupForm.querySelector("[data-num-maps]");
  const slots = [...setupForm.querySelectorAll("[data-map-slot]")];
  const warning = setupForm.querySelector("[data-pool-warning]");

  const visibleSlots = () => slots.slice(0, Number(format.value));

  function syncSlots() {
    slots.forEach((slot, index) => {
      const shown = index < Number(format.value);
      slot.hidden = !shown;
      slot.querySelector("select").disabled = !shown; // hidden maps are not sent
    });
    return checkMaps();
  }

  function checkMaps() {
    const counts = {};
    visibleSlots().forEach((slot) => {
      const value = slot.querySelector("select").value;
      counts[value] = (counts[value] || 0) + 1;
    });
    let duplicates = false;
    slots.forEach((slot, index) => {
      const duplicate = index < Number(format.value) && counts[slot.querySelector("select").value] > 1;
      slot.classList.toggle("is-duplicate", duplicate);
      duplicates ||= duplicate;
    });
    warning.hidden = !duplicates;
    return !duplicates;
  }

  format.addEventListener("change", syncSlots);
  setupForm.addEventListener("change", (event) => {
    if (event.target.name === "maps") checkMaps();
  });
  setupForm.addEventListener("submit", (event) => {
    if (!checkMaps()) {
      event.preventDefault();
      return;
    }
    if (event.submitter?.hasAttribute("data-start-series")) {
      const maps = visibleSlots().map((slot) => {
        const select = slot.querySelector("select");
        return select.options[select.selectedIndex].text;
      });
      const team1 = setupForm.querySelector("#team1_name").value;
      const team2 = setupForm.querySelector("#team2_name").value;
      if (!window.confirm(`Start ${team1} vs ${team2}, best of ${maps.length}: ${maps.join(", ")}?\n\nThe server changes to ${maps[0]} now.`)) {
        event.preventDefault();
      }
    }
  });
  syncSlots();
}

const tracker = createSeriesTracker(document.querySelector("[data-series-tracker]"));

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
    const total = activityList.children.length;
    document.querySelector("[data-activity-empty]").hidden = visible > 0 || total === 0;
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

  // New events arrive every few seconds without a reload.
  createLiveActivity(activityList, {
    onChange: ({ count }) => {
      document.querySelector("[data-activity-tools]").hidden = count === 0;
      document.querySelector("[data-activity-none]").hidden = count > 0;
      const badge = document.querySelector("[data-activity-count]");
      badge.hidden = count === 0;
      badge.textContent = count;
      applyFilters();
    },
  });
}

// ---------------------------------------------------------- Live status
const root = document.querySelector("[data-live-status]");
let poller = null;

const backupsControl = initBackups(document.querySelector("[data-backups]"));
// Opening the Controls tab shows the newest backups.
document.querySelector("[data-tab=controls]")?.addEventListener("click", () => backupsControl.refresh());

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

// Show each team on the side it is on now (the teams swap sides at halftime).
function renderSides(match, sides) {
  if (!match) return;
  const norm = (value) => String(value || "").trim().toLowerCase();
  ["team1", "team2"].forEach((team, index) => {
    const block = document.querySelector(`[data-team-block="${team}"]`);
    if (!block) return;
    const name = match[team];
    let side = null;
    if (sides && norm(sides.ct) === norm(name)) side = "ct";
    else if (sides && norm(sides.t) === norm(name)) side = "t";
    if (!side) side = index === 0 ? "ct" : "t"; // unknown: team 1 starts CT
    block.classList.toggle("is-ct", side === "ct");
    block.classList.toggle("is-t", side === "t");
    block.querySelector(".scoreboard-side").textContent = side.toUpperCase();
    const form = block.querySelector("[data-round-win]");
    if (form) form.dataset.confirm = `Give this round to ${name} (${side.toUpperCase()})? Every living player on the other side is eliminated.`;
  });
}

if (root) {
  const field = (name) => root.querySelector(`[data-field="${name}"]`);
  const indicator = createLiveIndicator(root.querySelector("[data-live-indicator]"));
  const urlTemplate = root.dataset.playerActionUrl;
  let playersSignature = null;

  function render(server) {
    const { status, match, series, sides } = server;
    const online = status.state === "online";
    const running = isActive(series);

    applyPill(field("pill"), statusPill(server));
    field("scoreboard").classList.toggle("is-live", Boolean(match?.match_running));
    if (match) {
      field("team1").textContent = match.team1;
      field("team2").textContent = match.team2;
    }
    tracker.update(series);
    renderSides(match, sides);

    // During a series the centre shows which map of the series is on and its score.
    const map = running ? currentMap(series) : null;
    field("map").textContent = map ? `${map.label}, map ${series.current + 1} of ${series.bo}` : (online ? prettyMap(status.map) : "vs");
    field("score").hidden = !map || !["live", "completed"].includes(map.status);
    if (map) field("score").textContent = `${map.score_team1}–${map.score_team2}`;
    for (const team of ["team1", "team2"]) {
      const badge = field(team === "team1" ? "wins1" : "wins2");
      badge.hidden = !series || series.bo === 1;
      if (series) {
        badge.textContent = series.wins[team];
        badge.title = `Maps won by ${series[team]}`;
      }
    }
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
