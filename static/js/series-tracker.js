// The series tracker on the Match tab: map list with status and scores,
// admin overrides and the series log. Re-rendered from each poll, but only
// when something changed, so buttons are not swapped under the cursor.

import { localizeTimes } from "./local-time.js";
import { MAP_STATUS_LABELS, isActive, seriesHeadline } from "./series-format.js";

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function actionForm(urlTemplate, action, label, { style = "", confirm = "", fields = {}, async = true } = {}) {
  const form = el("form");
  form.method = "post";
  form.action = urlTemplate.replace("__ACTION__", action);
  if (async) form.dataset.async = "";
  if (confirm) form.dataset.confirm = confirm;
  for (const [name, value] of Object.entries(fields)) {
    const input = el("input");
    input.type = "hidden";
    input.name = name;
    input.value = value;
    form.append(input);
  }
  form.append(el("button", `btn btn-sm ${style}`.trim(), label));
  return form;
}

function render(root, series) {
  const urlTemplate = root.dataset.actionUrl;
  const active = isActive(series);
  const nodes = [];

  // Header: format, headline, series score.
  const head = el("div", "tracker-head");
  const title = el("div");
  title.append(el("h2", "", `Best of ${series.bo}`), el("p", "tracker-headline", seriesHeadline(series)));
  title.lastChild.dataset.headline = "";
  const score = el("div", "tracker-wins");
  score.append(
    el("span", "tracker-team is-ct", series.team1),
    el("span", "tracker-score", `${series.wins.team1}–${series.wins.team2}`),
    el("span", "tracker-team is-t", series.team2),
  );
  head.append(title, score);
  nodes.push(head);

  // Maps in play order.
  const list = el("ol", "tracker-maps");
  list.setAttribute("role", "list");
  series.maps.forEach((map, index) => {
    const item = el("li", `tracker-map status-${map.status}`);
    if (index === series.current && active) item.classList.add("is-current");
    const played = ["live", "completed"].includes(map.status);
    item.append(
      el("span", "tracker-map-number", String(index + 1)),
      el("span", "tracker-map-name", map.label),
      el("span", "tracker-map-status", MAP_STATUS_LABELS[map.status] || map.status),
      el("span", "tracker-map-score", played ? `${map.score_team1}–${map.score_team2}` : ""),
      el("span", "tracker-map-winner", map.winner ? series[map.winner] : ""),
    );
    if (map.winner) item.querySelector(".tracker-map-winner").classList.add(map.winner === "team1" ? "is-ct" : "is-t");
    list.append(item);
  });
  nodes.push(list);

  // Admin overrides.
  const actions = el("div", "tracker-actions");
  if (active) {
    const map = series.maps[series.current];
    const canSetResult = ["loading", "warmup", "live"].includes(map.status) || (map.status === "completed" && !map.winner);
    if (canSetResult) {
      const n = series.current + 1;
      actions.append(
        actionForm(urlTemplate, "result", `${series.team1} won map ${n}`, { fields: { winner: "team1" }, confirm: `Give map ${n} to ${series.team1}? The next map loads after that.` }),
        actionForm(urlTemplate, "result", `${series.team2} won map ${n}`, { fields: { winner: "team2" }, confirm: `Give map ${n} to ${series.team2}? The next map loads after that.` }),
      );
    }
    actions.append(
      actionForm(urlTemplate, "reload", "Reload map", { style: "btn-quiet", confirm: `Load map ${series.current + 1} (${map.label}) again? The current game on it is lost.` }),
      actionForm(urlTemplate, "cancel", "End series", { style: "btn-danger-quiet", confirm: "End this series? The panel stops changing maps." }),
    );
  } else {
    actions.append(actionForm(urlTemplate, "dismiss", "Set up a new series", { style: "btn-primary", async: false }));
  }
  nodes.push(actions);

  // Log, newest first.
  if (series.log?.length) {
    const details = el("details", "tracker-log");
    details.open = true;
    details.append(el("summary", "", "Series log"));
    const entries = el("ol");
    entries.setAttribute("role", "list");
    for (const entry of series.log) {
      const row = el("li");
      const time = el("time", "activity-time");
      time.dateTime = entry.at;
      time.dataset.localTime = "";
      row.append(time, el("span", "", entry.text));
      entries.append(row);
    }
    details.append(entries);
    nodes.push(details);
  }

  // Keep the log open/closed as the admin left it.
  const wasOpen = root.querySelector(".tracker-log")?.open;
  root.querySelectorAll(":scope > :not(script)").forEach((node) => node.remove());
  root.append(...nodes);
  if (wasOpen === false) root.querySelector(".tracker-log").open = false;
  localizeTimes(root);
}

export function createSeriesTracker(root) {
  if (!root) return { update() {} };
  let signature = null;

  function update(series) {
    if (!series) {
      root.hidden = true;
      return;
    }
    root.hidden = false;
    // The countdown changes every poll: update it without rebuilding the buttons.
    const { next_map_in: _ignored, ...stable } = series;
    const next = JSON.stringify(stable);
    if (next !== signature) {
      signature = next;
      render(root, series);
    } else {
      const headline = root.querySelector("[data-headline]");
      if (headline) headline.textContent = seriesHeadline(series);
    }
  }

  const initial = root.querySelector("[data-series-initial]");
  if (initial) update(JSON.parse(initial.textContent || "null"));
  return { update };
}
