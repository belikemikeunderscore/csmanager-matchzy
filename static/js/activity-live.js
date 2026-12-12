// Live activity feed: polls /api/events for events newer than the newest one
// shown and adds them at the top of the list, in the same markup as
// templates/partials/_activity_item.html.
//
// The list carries its settings as data attributes:
//   data-latest-id   id of the newest event rendered by the server
//   data-server-id   only this server's events (omit for all servers)
//   data-limit       how many items to keep
//   data-show-server / data-show-payload  "1" to show the server name / raw JSON

import { fetchJSON, redirectIfSignedOut } from "./api.js";
import { localizeTimes } from "./local-time.js";
import { createPoller } from "./poller.js";

const NEW_HIGHLIGHT_MS = 2500;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function renderItem(event, { showServer, showPayload }) {
  const { info } = event;
  const item = el("li", `activity-item tone-${info.tone}`);
  item.dataset.category = info.category;

  const time = el("time", "activity-time", (event.received_at || "").slice(11, 19));
  time.dateTime = event.received_at || "";
  time.dataset.localTime = "";

  const body = el("div", "activity-body");
  const title = el("p", "activity-title");
  if (showServer) title.append(el("span", "activity-server", event.server_name || ""));
  title.append(document.createTextNode(info.title));
  body.append(title);
  if (info.detail) body.append(el("p", "activity-detail", info.detail));

  item.append(time, body);
  if (showPayload) {
    const raw = el("details", "activity-raw");
    raw.append(el("summary", "", "Raw event"), el("pre", "", JSON.stringify(event.payload, null, 2)));
    item.append(raw);
  }
  return item;
}

/**
 * @param {HTMLOListElement} list
 * @param {{ onChange?: (info: {count: number, total: number|null, added: number}) => void }} options
 */
export function createLiveActivity(list, { onChange } = {}) {
  if (!list) return null;
  const options = { showServer: list.dataset.showServer === "1", showPayload: list.dataset.showPayload === "1" };
  const limit = Number(list.dataset.limit) || 50;
  let latest = list.dataset.latestId || "";

  function url() {
    const query = new URLSearchParams({ limit: String(limit) });
    if (list.dataset.serverId) query.set("server", list.dataset.serverId);
    if (latest) query.set("after", latest);
    return `/api/events?${query}`;
  }

  function apply(data) {
    // The newest shown event was trimmed from the log: start over from what the server has.
    if (data.reset) list.replaceChildren();
    if (data.events.length) {
      const items = data.events.map((event) => renderItem(event, options));
      list.prepend(...items);
      latest = data.events[0].id;
      localizeTimes(list);
      while (list.children.length > limit) list.lastElementChild.remove();
      if (!data.reset) {
        items.forEach((item) => item.classList.add("is-new"));
        setTimeout(() => items.forEach((item) => item.classList.remove("is-new")), NEW_HIGHLIGHT_MS);
      }
    }
    if (data.events.length || data.reset) {
      onChange?.({ count: list.children.length, total: data.total ?? null, added: data.events.length });
    }
  }

  const poller = createPoller((signal) => fetchJSON(url(), { signal }), {
    interval: 2000,
    onData: apply,
    onError: (error) => redirectIfSignedOut(error),
  });
  poller.start();
  return poller;
}
