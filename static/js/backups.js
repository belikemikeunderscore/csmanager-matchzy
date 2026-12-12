// "Restore a round" on the Controls tab: the round list comes from the
// server's MatchZy backup folder and is refreshed whenever the admin opens it.

import { fetchJSON } from "./api.js";

const timeFormat = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });

/** "Round 12: maike 6–6 sherposo e nani (00:36)": the score the game goes back to. */
function label(entry) {
  let text = `Round ${entry.round}`;
  if (entry.team1) text += `: ${entry.team1} ${entry.score1}–${entry.score2} ${entry.team2}`;
  const saved = new Date(entry.saved_at);
  if (!Number.isNaN(saved.getTime())) text += ` (${timeFormat.format(saved)})`;
  return text;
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
      || `Match ${data.match_id}${data.map ? `, ${data.map}` : ""}. Each line shows the score the game goes back to.`;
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
    const { savedAt, team1, team2, score1, score2 } = option.dataset;
    option.textContent = label({ round: option.value, saved_at: savedAt, team1, team2, score1, score2 });
  });
  select.addEventListener("pointerdown", refresh);
  select.addEventListener("focus", refresh);
  return { refresh };
}
