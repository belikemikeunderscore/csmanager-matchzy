// Plain-language descriptions of a series summary (from /api/servers/status).
// Pure functions shared by the dashboard and the server page.

export const isActive = (series) => Boolean(series) && ["waiting_ready", "live"].includes(series.status);

export function currentMap(series) {
  return series?.maps?.[series.current] ?? null;
}

/** One line saying what is happening now. */
export function seriesHeadline(series) {
  if (!series) return "";
  const { wins } = series;
  if (series.status === "completed") {
    const winner = wins.team1 > wins.team2 ? series.team1 : series.team2;
    return `${winner} won the series ${wins.team1}–${wins.team2}`;
  }
  if (series.status === "cancelled") return "Series ended by an admin";

  const map = currentMap(series);
  const n = series.current + 1;
  const name = `Map ${n} (${map.label})`;
  switch (map.status) {
    case "pending":
      return series.next_map_in != null ? `${name} loads in ${series.next_map_in} s` : `${name} is next`;
    case "loading": return `Loading ${name.toLowerCase()}…`;
    case "warmup": return `${name}: waiting for players to type .ready`;
    case "live": return `${name} live: ${map.score_team1}–${map.score_team2}`;
    case "completed": return map.winner ? `${name} finished` : `${name} ended without a winner. Set the result to continue.`;
    default: return name;
  }
}

export const MAP_STATUS_LABELS = {
  pending: "Next",
  loading: "Loading",
  warmup: "Warmup",
  live: "Live",
  completed: "Played",
  skipped: "Not needed",
};
