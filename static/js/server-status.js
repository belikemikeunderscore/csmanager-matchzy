// Turns one entry of /api/servers/status into what the UI shows.
// Pure functions: the same input always gives the same output.

/** "de_mirage" → "Mirage", "cs_office" → "Office". */
export function prettyMap(name) {
  if (!name || name === "Unknown") return "Unknown map";
  const base = name.split("/").pop().replace(/^(de|cs|ar|gd)_/, "").replace(/_/g, " ");
  return base.charAt(0).toUpperCase() + base.slice(1);
}

export function statusPill({ status, match }) {
  if (match?.match_running) return { text: "Live match", modifier: "pill-live" };
  switch (status.state) {
    case "online": return { text: "Online", modifier: "pill-online" };
    case "offline": return { text: "Offline", modifier: "pill-offline" };
    case "unconfigured": return { text: "No RCON password", modifier: "" };
    default: return { text: "Checking", modifier: "" };
  }
}

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** Player count line, e.g. "8 players, 2 bots". */
export function playerCounts(status) {
  return status.bots ? `${plural(status.humans, "player")}, ${plural(status.bots, "bot")}` : plural(status.humans, "player");
}

export function statusSummary({ status }) {
  switch (status.state) {
    case "online": return playerCounts(status);
    case "offline": return "Can’t reach the server over RCON";
    case "unconfigured": return "Add an RCON password to see who is playing";
    default: return "Checking status…";
  }
}

/** Swap a pill's text and colour modifier, keeping its base class. */
export function applyPill(element, pill) {
  element.textContent = pill.text;
  element.className = ["pill", pill.modifier].filter(Boolean).join(" ");
}
