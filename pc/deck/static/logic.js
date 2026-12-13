export function cleanUrl(text) {
  let url = text.trim();
  if (!/^https?:\/\//i.test(url)) {
    if (/^[a-z][a-z0-9+.-]*:(?!\d)/i.test(url)) return null;
    const local = /^(localhost|127\.|10\.|192\.168\.)/i.test(url);
    url = (local ? "http://" : "https://") + url;
  }
  const [, host] = /^https?:\/\/([^/?#]*)/i.exec(url);
  if (/\s/.test(host) || !URL.canParse(url)) return null;
  const { hostname } = new URL(url);
  return hostname === "localhost" || hostname.startsWith("[") || /[^.]\.[^.]/.test(hostname) ? url : null;
}

export function targetName(action, apps) {
  if (action.kind === "app") return apps.find(({ id }) => id === action.app_id)?.name ?? "";
  if (action.kind === "url") return URL.canParse(action.url) ? new URL(action.url).hostname.replace(/^www\./, "") : "";
  return action.path.split(/[\\/]/).filter(Boolean).pop()?.replace(/\.(exe|lnk)$/i, "") ?? "";
}

export const nameIsAutomatic = (name, action, apps) => !name.trim() || name === targetName(action, apps).slice(0, 60);

export const hasOwnIcon = (button) => Boolean(button.icon?.startsWith("own-"));

export function rankApps(apps, query) {
  const text = query.trim().toLocaleLowerCase("pl");
  const words = text.split(/\s+/).filter(Boolean);
  const rank = (name) => (name.startsWith(text) ? 0 : name.split(/[\s\-_.(]+/).some((part) => part.startsWith(words[0])) ? 1 : 2);
  const found = apps.map((app) => [app, app.name.toLocaleLowerCase("pl")])
    .filter(([, name]) => words.every((word) => name.includes(word)));
  if (words.length) found.sort(([, a], [, b]) => rank(a) - rank(b));
  return found.map(([app]) => app);
}

export function moveToPage(pages, fromPage, fromSlot, toPage) {
  const free = pages[toPage].indexOf(null);
  if (free >= 0) {
    pages[toPage][free] = pages[fromPage][fromSlot];
    pages[fromPage][fromSlot] = null;
  }
  return free;
}

export function sleepMinutes(text, previous) {
  const minutes = Math.round(Number(text));
  return text.trim() && Number.isFinite(minutes) ? Math.min(240, Math.max(1, minutes)) : previous;
}
