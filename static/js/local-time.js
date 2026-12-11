// Show server timestamps (UTC ISO strings) in the viewer's local time.

const timeOnly = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
const withDate = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const full = new Intl.DateTimeFormat(undefined, { dateStyle: "full", timeStyle: "medium" });

export function localizeTimes(root = document) {
  const today = new Date().toDateString();
  root.querySelectorAll("time[data-local-time]").forEach((element) => {
    const date = new Date(element.dateTime);
    if (Number.isNaN(date.getTime())) return;
    element.textContent = date.toDateString() === today ? timeOnly.format(date) : withDate.format(date);
    element.title = full.format(date);
  });
}
