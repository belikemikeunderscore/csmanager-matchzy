// Forms marked [data-async] are sent with fetch, so the page keeps its tab and
// scroll position. The JSON answer is shown in the nearest [data-notice-slot].
// Forms marked [data-confirm] ask first (with or without data-async).

import { redirectIfSignedOut } from "./api.js";

/** Same markup as templates/partials/_notice.html. */
export function renderNotice(slot, result) {
  if (!slot) return;
  const box = document.createElement("div");
  box.className = `notice ${result.ok ? "is-ok" : "is-error"}`;
  box.setAttribute("role", "status");
  const title = document.createElement("p");
  title.className = "notice-title";
  // Without a command the output is a short message: show it as the title.
  title.textContent = !result.ok ? result.error : result.command ? `Sent ${result.command}` : (result.output || "Done");
  box.append(title);
  if (result.ok && result.command && result.output) {
    const output = document.createElement("pre");
    output.className = "notice-output";
    output.textContent = result.output;
    box.append(output);
  }
  slot.replaceChildren(box);
}

/** POST a form and return the panel's JSON answer ({ok, command, output, error}). */
export function postForm(form, submitter) {
  // getAttribute, not form.action: these forms have an input named "action",
  // which shadows the property.
  return postAction(form.getAttribute("action"), new FormData(form, submitter));
}

export async function postAction(url, body) {
  try {
    const response = await fetch(url, {
      method: "POST",
      body,
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    });
    if (response.status === 401) {
      redirectIfSignedOut({ status: 401, name: "HttpError" });
      return { ok: false, error: "Your session ended. Sign in again." };
    }
    const data = await response.json().catch(() => null);
    return data || { ok: false, error: `The panel answered with HTTP ${response.status}.` };
  } catch {
    return { ok: false, error: "Could not reach the panel. Check your connection and try again." };
  }
}

function confirmMessage(form) {
  if (form.dataset.confirm) return form.dataset.confirm;
  if (form.hasAttribute("data-confirm-restore")) {
    const select = form.querySelector("select");
    return `Restore ${select.options[select.selectedIndex].text.toLowerCase()}? The game goes back to the start of that round and everything after it is lost.`;
  }
  if (form.hasAttribute("data-confirm-map")) {
    const select = form.querySelector("select");
    return `Change the map to ${select.options[select.selectedIndex].text}? The current game ends.`;
  }
  return null;
}

/**
 * @param {(form: HTMLFormElement, result: object) => void} [onResult] called after each async answer
 */
export function bindForms(root = document, onResult) {
  root.addEventListener("submit", async (event) => {
    const form = event.target;
    const message = confirmMessage(form);
    if (message && !window.confirm(message)) {
      event.preventDefault();
      return;
    }
    if (!form.hasAttribute("data-async")) return;

    event.preventDefault();
    const buttons = [...form.querySelectorAll("button")];
    buttons.forEach((button) => { button.disabled = true; });
    event.submitter?.setAttribute("aria-busy", "true");

    const result = await postForm(form, event.submitter);

    buttons.forEach((button) => { button.disabled = false; });
    event.submitter?.removeAttribute("aria-busy");
    const slot = form.closest("[data-panel], [data-live-status]")?.querySelector("[data-notice-slot]");
    renderNotice(slot, result);
    onResult?.(form, result);
  });
}
