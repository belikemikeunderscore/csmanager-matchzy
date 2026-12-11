// Turns one entry of /api/servers/status into what the UI shows.
// Pure functions: the same input always gives the same output.

export function statusPill({ status, match }) {
  if (match?.match_running) return { text: "RUNNING", modifier: "pill-running" };
  switch (status.state) {
    case "online": return { text: "ONLINE", modifier: "green" };
    case "offline": return { text: "OFFLINE", modifier: "pill-offline" };
    case "unconfigured": return { text: "CONFIGURED", modifier: "" };
    default: return { text: "CHECKING", modifier: "" };
  }
}

export function statusSummary({ status }) {
  switch (status.state) {
    case "online": {
      const humans = `${status.humans} ${status.humans === 1 ? "player" : "players"}`;
      const bots = status.bots ? ` · ${status.bots} ${status.bots === 1 ? "bot" : "bots"}` : "";
      return `${status.map} · ${humans}${bots}`;
    }
    case "offline": return "Unreachable over RCON";
    case "unconfigured": return "Add an RCON password to see live status";
    default: return "Checking status…";
  }
}

export function matchLabel({ match }) {
  return match?.match_running ? `RUNNING — ${match.team1} vs ${match.team2}` : "";
}

/** Swap a pill's text and colour modifier, keeping its base class. */
export function applyPill(element, pill) {
  element.textContent = pill.text;
  element.className = ["pill", pill.modifier].filter(Boolean).join(" ");
}
