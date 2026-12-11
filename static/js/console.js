// RCON console: output sits directly above the input, like a terminal.
import { postAction } from "./actions.js";

const HISTORY_LIMIT = 50;

export function initConsole(form, log) {
  if (!form || !log) return { append() {} };
  const input = form.querySelector("input[name=command]");
  const history = [];
  let cursor = 0;

  function entry(command) {
    log.querySelector("[data-console-empty]")?.remove();
    const item = document.createElement("div");
    item.className = "terminal-entry is-pending";
    const line = document.createElement("p");
    line.className = "terminal-command";
    line.textContent = command;
    const output = document.createElement("pre");
    output.className = "terminal-output";
    output.textContent = "Waiting for the server…";
    item.append(line, output);
    log.append(item);
    log.scrollTop = log.scrollHeight;
    return {
      finish(result) {
        item.classList.remove("is-pending");
        item.classList.toggle("is-error", !result.ok);
        output.textContent = result.ok ? (result.output || "(no output)") : result.error;
        log.scrollTop = log.scrollHeight;
      },
    };
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const command = input.value.trim();
    if (!command) return;
    history.push(command);
    if (history.length > HISTORY_LIMIT) history.shift();
    cursor = history.length;
    input.value = "";

    const pending = entry(command);
    const body = new FormData();
    body.set("command", command);
    pending.finish(await postAction(form.action, body));
  });

  input.addEventListener("keydown", (event) => {
    if (event.key === "ArrowUp" && cursor > 0) {
      cursor -= 1;
    } else if (event.key === "ArrowDown" && cursor < history.length) {
      cursor += 1;
    } else {
      return;
    }
    event.preventDefault();
    input.value = history[cursor] ?? "";
  });

  /** Log the result of an action sent from another tab (e.g. Controls). */
  return {
    append(command, result) {
      entry(command || "action").finish(result);
    },
  };
}
