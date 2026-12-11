// Copy-to-clipboard buttons with visual feedback.
//
// Markup:  <button class="copy" data-copy-text="literal text">Copy</button>
//          <button class="copy" data-copy-target="element-id">Copy</button>

const FEEDBACK_MS = 1800;

/**
 * navigator.clipboard only exists on HTTPS or localhost. The panel is often
 * opened over plain HTTP on a LAN address, so fall back to a hidden textarea.
 */
export async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      /* permission denied: try the fallback */
    }
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.top = "-1000px";
  document.body.appendChild(area);
  area.select();
  const copied = document.execCommand("copy");
  area.remove();
  if (!copied) throw new Error("Copy failed");
}

function textFor(button) {
  if (button.dataset.copyText !== undefined) return button.dataset.copyText;
  const target = document.getElementById(button.dataset.copyTarget);
  if (!target) return "";
  return "value" in target ? target.value : target.textContent;
}

function showFeedback(button, ok) {
  clearTimeout(button._copyTimer);
  button.dataset.label ??= button.textContent;
  button.textContent = ok ? "Copied ✓" : "Copy failed";
  button.classList.toggle("is-copied", ok);
  button.classList.toggle("is-copy-failed", !ok);
  button._copyTimer = setTimeout(() => {
    button.textContent = button.dataset.label;
    button.classList.remove("is-copied", "is-copy-failed");
  }, FEEDBACK_MS);
}

/** One delegated listener handles every copy button on the page. */
export function bindCopyButtons(root = document) {
  root.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-copy-text], [data-copy-target]");
    if (!button) return;
    event.preventDefault();
    try {
      await copyText(textFor(button));
      showFeedback(button, true);
    } catch {
      showFeedback(button, false);
    }
  });
}
