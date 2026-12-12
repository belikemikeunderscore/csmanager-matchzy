// "Restore a round" on the Controls tab: the round list comes from the
// server's MatchZy backup folder and is refreshed whenever the admin opens it.

import { fetchJSON } from "./api.js";

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });

function label(entry) {
  const saved = new Date(entry.saved_at);
  return Number.isNaN(saved.getTime()) ? `Round ${entry.round}` : `Round ${entry.round}, saved ${timeFormat.format(saved)}`;
}

export function initBackups(root) {
  if (!root) return { refresh() {} };
  const form = root.querySelector("form");
  const select = root.querySelector("select");
  const info = root.querySelector("[data-backups-info]");
  let busy = false;

  function render(data) {
    const chosen = select.value;
    select.replaceChildren(...data.rounds.map((entry) => {
      const option = new Option(label(entry), String(entry.round));
      option.dataset.savedAt = entry.saved_at;
      return option;
    }));
    if ([...select.options].some((option) => option.value === chosen)) select.value = chosen;
    form.hidden = data.rounds.length === 0;
    info.textContent = data.error
      || `Match ${data.match_id}, map ${data.map_number + 1}: the game goes back to the start of the chosen round.`;
  }

  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      render(await fetchJSON(root.dataset.url));
    } catch {
      /* keep the current list; the next open tries again */
    } finally {
      busy = false;
    }
  }

  // Server-rendered labels have no time yet: add it in the viewer's time zone.
  [...select.options].forEach((option) => {
    option.textContent = label({ round: option.value, saved_at: option.dataset.savedAt });
  });
  select.addEventListener("pointerdown", refresh);
  select.addEventListener("focus", refresh);
  return { refresh };
}
