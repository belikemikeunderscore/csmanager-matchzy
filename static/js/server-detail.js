// Server page: live overview polling, player table and copy buttons.
import { fetchServerStatuses, HttpError, redirectIfSignedOut } from "./api.js";
import { bindCopyButtons } from "./clipboard.js";
import { createLiveIndicator } from "./live-indicator.js";
import { createPoller } from "./poller.js";
import { applyPill, statusPill } from "./server-status.js";

bindCopyButtons();

// Event search (unchanged behaviour).
document.getElementById("event-search")?.addEventListener("input", (event) => {
  const query = event.target.value.toLowerCase();
  document.querySelectorAll("#event-list .event-detail").forEach((item) => {
    item.style.display = item.innerText.toLowerCase().includes(query) ? "" : "none";
  });
});

const root = document.querySelector("[data-live-status]");

function playerActionForm(urlTemplate, player, action, label, extra = {}) {
  const form = document.createElement("form");
  form.method = "post";
  form.action = urlTemplate.replace("__USERID__", encodeURIComponent(player.userid));
  form.addEventListener("submit", (event) => {
    if (!window.confirm(`${label === "Kick" ? "Kick" : "Ban"} ${player.name}?`)) event.preventDefault();
  });
  for (const [name, value] of Object.entries({ action, ...extra })) {
    const input = document.createElement("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.append(input);
  }
  const button = document.createElement("button");
  button.className = "btn danger small";
  button.textContent = label;
  form.append(button);
  return form;
}

function renderPlayers(tbody, players, urlTemplate) {
  const rows = players.map((player) => {
    const row = document.createElement("tr");
    for (const [value, className] of [[player.name], [player.userid], [player.steamid, "mono"]]) {
      const cell = document.createElement("td");
      cell.textContent = value ?? "";
      if (className) cell.className = className;
      row.append(cell);
    }
    const actions = document.createElement("div");
    actions.className = "player-actions";
    actions.append(
      playerActionForm(urlTemplate, player, "kick", "Kick"),
      playerActionForm(urlTemplate, player, "ban", "Permanent ban", { minutes: "0" }),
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
  const refreshButton = root.querySelector("[data-action='refresh-now']");
  const urlTemplate = root.dataset.playerActionUrl;
  let playersSignature = null;

  function render(server) {
    const { status } = server;
    applyPill(field("pill"), statusPill(server));

    const online = status.state === "online";
    field("details").hidden = !online;
    field("message").hidden = online;
    field("message").textContent =
      status.state === "offline" ? `Could not reach the server: ${status.error}` :
      status.state === "unconfigured" ? "Add an RCON password in server settings to see live status." :
      "Checking status…";
    field("message").classList.toggle("rcon-error", status.state === "offline");
    if (!online) return;

    field("hostname").textContent = status.hostname;
    field("map").textContent = status.map;
    field("humans").textContent = status.humans;
    field("bots").textContent = status.bots;

    // Only rebuild the table when the players change, so a button under the
    // cursor is not replaced every 2 seconds.
    const signature = JSON.stringify(status.players);
    if (signature !== playersSignature) {
      playersSignature = signature;
      renderPlayers(field("players"), status.players, urlTemplate);
      field("players-table").hidden = status.players.length === 0;
      field("players-empty").hidden = status.players.length !== 0;
    }
  }

  const poller = createPoller(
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

  refreshButton.addEventListener("click", () => poller.refreshNow());
  poller.start();
}
