// Accessible tabs. The active tab is kept in the URL (?tab=…) so a reload or a
// shared link opens the same section.

export function initTabs(root) {
  if (!root) return { show() {}, current: () => null, onChange() {} };
  const tabs = [...root.querySelectorAll("[data-tab]")];
  const panels = new Map([...root.querySelectorAll("[data-panel]")].map((panel) => [panel.dataset.panel, panel]));
  const names = tabs.map((tab) => tab.dataset.tab);
  const listeners = [];
  let current = null;

  function show(name, { focus = false, updateUrl = true } = {}) {
    if (!panels.has(name)) name = names[0];
    for (const tab of tabs) {
      const active = tab.dataset.tab === name;
      tab.classList.toggle("is-active", active);
      tab.setAttribute("aria-selected", String(active));
      tab.tabIndex = active ? 0 : -1;
      if (active && focus) tab.focus();
    }
    for (const [panelName, panel] of panels) panel.classList.toggle("is-active", panelName === name);
    if (name !== current) {
      current = name;
      listeners.forEach((listener) => listener(name));
    }
    if (updateUrl) {
      const url = new URL(window.location.href);
      url.searchParams.set("tab", name);
      history.replaceState(null, "", url);
    }
  }

  root.addEventListener("click", (event) => {
    const tab = event.target.closest("[data-tab]");
    if (!tab) return;
    event.preventDefault();
    show(tab.dataset.tab);
  });

  // Arrow keys move between tabs, as screen-reader users expect.
  root.querySelector("[role=tablist]")?.addEventListener("keydown", (event) => {
    const index = names.indexOf(document.activeElement?.dataset.tab);
    if (index < 0) return;
    const moves = { ArrowRight: 1, ArrowLeft: -1, Home: -index, End: names.length - 1 - index };
    if (!(event.key in moves)) return;
    event.preventDefault();
    show(names[(index + moves[event.key] + names.length) % names.length], { focus: true });
  });

  // After an action without JavaScript the server picked the tab; otherwise the URL does.
  const fromUrl = new URL(window.location.href).searchParams.get("tab");
  const initial = root.dataset.serverChose === "1" ? root.dataset.initialTab : (fromUrl || root.dataset.initialTab);
  root.classList.add("tabs-ready");
  show(initial, { updateUrl: false });
  return { show, current: () => current, onChange: (listener) => listeners.push(listener) };
}
