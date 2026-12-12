// Stats tab: a Valorant-style scoreboard per team, refreshed every 2 s while
// the tab is open. By default it follows the newest map; picking an older map
// pins it until "Newest map" is chosen again.

import { fetchJSON, redirectIfSignedOut } from "./api.js";
import { createPoller } from "./poller.js";

const COLUMNS = [
  { key: "score", label: "Score", title: "In-game score" },
  { key: "kills", label: "K", title: "Kills" },
  { key: "deaths", label: "D", title: "Deaths", lowerIsBetter: true },
  { key: "assists", label: "A", title: "Assists" },
  { key: "diff", label: "+/–", title: "Kills minus deaths" },
  { key: "kd", label: "K/D", title: "Kills per death" },
  { key: "adr", label: "ADR", title: "Average damage per round" },
  { key: "hs", label: "HS%", title: "Share of kills that were headshots" },
  { key: "kast", label: "KAST", title: "Rounds with a kill, assist, survival or trade" },
  { key: "fk", label: "FK", title: "First kills of a round" },
  { key: "fd", label: "FD", title: "First deaths of a round", lowerIsBetter: true },
  { key: "mk", label: "MK", title: "Rounds with 3 or more kills" },
  { key: "clutches", label: "Clutch", title: "Clutches won (1vX)" },
  { key: "ud", label: "UD", title: "Utility damage" },
  { key: "fa", label: "FA", title: "Flash assists" },
];

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

function format(key, value) {
  if (value === null || value === undefined) return "—";
  if (key === "hs" || key === "kast") return `${value}%`;
  if (key === "kd") return value.toFixed(2);
  if (key === "adr") return value.toFixed(0);
  if (key === "diff") return value > 0 ? `+${value}` : String(value);
  return String(value);
}

export function initStats(root, tabs) {
  if (!root) return;
  const select = root.querySelector("[data-stats-map]");
  const body = root.querySelector("[data-stats-body]");
  const head = root.querySelector("[data-stats-head]");
  let pinned = null;            // map key chosen by the admin, or null to follow the newest
  let sort = { key: "score", desc: true };
  let lastData = null;
  let signature = "";

  function renderPicker(maps) {
    const options = [new Option("Newest map", "")];
    maps.forEach((map) => {
      const state = map.final ? "final" : "live";
      options.push(new Option(`${map.label}, match ${map.match_id}: ${map.teams} (${state})`, map.key));
    });
    select.replaceChildren(...options);
    select.value = pinned && maps.some((m) => m.key === pinned) ? pinned : "";
    select.hidden = maps.length === 0;
  }

  function sortedRows(rows) {
    return [...rows].sort((a, b) => {
      const x = a[sort.key] ?? -Infinity;
      const y = b[sort.key] ?? -Infinity;
      return (sort.desc ? y - x : x - y) || (b.score - a.score) || (b.kills - a.kills);
    });
  }

  function teamTable(view, side) {
    const team = view[side];
    const section = el("section", `stats-team is-${side === "team1" ? "ct" : "t"}`);
    const caption = el("div", "stats-team-head");
    caption.append(el("h3", "", team.name), el("span", "stats-team-score", String(team.score)));
    section.append(caption);

    if (!team.players.length) {
      section.append(el("p", "empty-inline", "No player stats for this team yet."));
      return section;
    }

    const wrap = el("div", "table-wrap");
    const table = el("table", "stats-table");
    const thead = el("thead");
    const header = el("tr");
    const playerTh = el("th", "stats-player-col", "Player");
    playerTh.scope = "col";
    header.append(playerTh);
    COLUMNS.forEach((column) => {
      const th = el("th");
      th.scope = "col";
      if (sort.key === column.key) th.setAttribute("aria-sort", sort.desc ? "descending" : "ascending");
      const button = el("button", "stats-sort", column.label);
      button.type = "button";
      button.title = column.title;
      button.dataset.sort = column.key;
      th.append(button);
      header.append(th);
    });
    thead.append(header);

    const tbody = el("tbody");
    sortedRows(team.players).forEach((row) => {
      const tr = el("tr");
      const name = el("th", "stats-player-col");
      name.scope = "row";
      name.append(el("span", "stats-name", row.name));
      if (row.steamid && row.steamid === view.match_mvp) name.append(el("span", "stats-badge is-match", "Match MVP"));
      else if (row.steamid && row.steamid === team.mvp) name.append(el("span", "stats-badge", "Team MVP"));
      tr.append(name);
      COLUMNS.forEach((column) => {
        const td = el("td", "", format(column.key, row[column.key]));
        if (column.key === "diff") td.className = row.diff > 0 ? "is-up" : row.diff < 0 ? "is-down" : "";
        if (sort.key === column.key) td.classList.add("is-sorted");
        tr.append(td);
      });
      tbody.append(tr);
    });
    table.append(thead, tbody);
    wrap.append(table);
    section.append(wrap);
    return section;
  }

  function render(data) {
    lastData = data;
    renderPicker(data.maps);
    const view = data.selected;
    if (!view) {
      head.replaceChildren();
      body.replaceChildren(el("p", "empty-inline", "No stats yet. They appear here after the first round of a live match ends."));
      return;
    }

    const state = el("span", view.final ? "pill" : "pill pill-live", view.final ? "Final" : `Live, round ${view.rounds_played + 1}`);
    const map = el("span", "stats-map", data.maps.find((m) => m.key === view.key)?.label || "");
    const scoreline = el("div", "stats-scoreline");
    scoreline.append(
      el("span", "stats-score-team is-ct", view.team1.name),
      el("span", "stats-score", `${view.team1.score}–${view.team2.score}`),
      el("span", "stats-score-team is-t", view.team2.name),
    );
    const meta = el("div", "stats-meta");
    meta.append(state, map, el("span", "stats-rounds", `${view.rounds_played} rounds played`));
    head.replaceChildren(scoreline, meta);
    body.replaceChildren(teamTable(view, "team1"), teamTable(view, "team2"));
  }

  root.addEventListener("click", (event) => {
    const button = event.target.closest("[data-sort]");
    if (!button || !lastData) return;
    const key = button.dataset.sort;
    const column = COLUMNS.find((c) => c.key === key);
    sort = sort.key === key ? { key, desc: !sort.desc } : { key, desc: !column?.lowerIsBetter };
    render(lastData);
  });

  const poller = createPoller(
    (signal) => {
      const url = new URL(root.dataset.url, window.location.href);
      if (pinned) url.searchParams.set("map", pinned);
      return fetchJSON(url.pathname + url.search, { signal });
    },
    {
      interval: 2000,
      onData: (data) => {
        const next = JSON.stringify(data);
        if (next === signature) return; // nothing changed: keep the DOM (and hover/focus) as is
        signature = next;
        render(data);
      },
      onError: (error) => redirectIfSignedOut(error),
      pauseWhenHidden: false, // handled below, together with the tab
    },
  );

  select.addEventListener("change", () => {
    pinned = select.value || null;
    signature = "";
    poller.refreshNow();
  });

  // Only poll while the Stats tab is open and the page is visible.
  const sync = () => (tabs.current() === "stats" && !document.hidden ? poller.start() : poller.stop());
  tabs.onChange(sync);
  document.addEventListener("visibilitychange", sync);
  sync();
}
