import { DEFAULT_LANGUAGE, Problem, texts, translate } from "./i18n.js";
import { cleanUrl, hasOwnIcon, moveToPage, nameIsAutomatic, rankApps, sleepMinutes, targetName } from "./logic.js";

const $ = (id) => document.getElementById(id);
const GRIDS = { "2x2": [2, 2], "3x2": [3, 2], "4x3": [4, 3] };
const MAX_PAGES = 8;
const BAR_HEIGHT = 32;
const [WIDTH, HEIGHT] = /^(\d+)x(\d+)$/.exec(document.body.dataset.screen)?.slice(1).map(Number) ?? [320, 240];
const COLORS = [
  ["#202830", "color_graphite"], ["#f2f3f0", "color_light"], ["#1f5f8b", "color_blue"], ["#0b6b57", "color_teal"],
  ["#2d7d46", "color_green"], ["#c98a12", "color_amber"], ["#b5532f", "color_rust"], ["#9c2f3f", "color_red"], ["#5d4a7a", "color_plum"],
];

let config = null;
let saved = "";
let page = 0;
let slot = 0;
let shownKind = null;
let apps = [];
let online = true;
let saving = false;
let state = "looking";

function savedLanguage() {
  try { return localStorage.getItem("language"); } catch { return null; }
}
let language = texts[savedLanguage()] ? savedLanguage() : DEFAULT_LANGUAGE;
const t = (key, params) => translate(language, key, params);
const explain = (error) => (error instanceof Problem ? t(error.code, error.params) : t("failed"));

function drawTexts() {
  document.documentElement.lang = language;
  $("language").value = language;
  for (const node of document.querySelectorAll("[data-t]")) node.textContent = t(node.dataset.t);
  for (const node of document.querySelectorAll("[data-t-label]")) node.setAttribute("aria-label", t(node.dataset.tLabel));
  for (const node of document.querySelectorAll("[data-t-placeholder]")) node.placeholder = t(node.dataset.tPlaceholder);
  for (const input of document.getElementsByName("color")) {
    const name = t(COLORS.find(([value]) => value === input.value)[1]);
    input.setAttribute("aria-label", name);
    input.nextElementSibling.title = name;
  }
  $("status").textContent = t(state);
}

$("language").addEventListener("change", () => {
  language = $("language").value;
  try { localStorage.setItem("language", language); } catch {}
  drawTexts();
  if (notices.key) $("notice-text").textContent = t(notices.key, notices.params);
  if (!config) return;
  const typed = ["url", "path", "args"].map((id) => [$(id), $(id).value]);
  clearErrors();
  $("try-note").textContent = "";
  fillForm();
  draw();
  for (const [field, value] of typed) field.value = value;
  acceptTyped();
  drawSave();
});

let token = document.querySelector('meta[name="deck-token"]').content;

async function ask(path, { method = "GET", json, body, limit = 20000 } = {}, again = true) {
  const headers = { "X-Deck-Token": token };
  if (json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  let response;
  try {
    response = await fetch(path, { method, headers, body, signal: AbortSignal.timeout(limit) });
  } catch {
    throw new Problem("state_offline");
  }
  if (response.status === 403 && again) {
    const fresh = /name="deck-token" content="([^"]+)"/.exec(await fetch("/").then((r) => r.text(), () => ""))?.[1];
    if (fresh && fresh !== token) { token = fresh; return ask(path, { method, json, body, limit }, false); }
  }
  if (!response.ok) {
    const { error, params } = await response.json().catch(() => ({}));
    throw new Problem(error in texts.en ? error : "failed", params);
  }
  return response;
}
const askJson = async (...args) => (await ask(...args)).json();

const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
};
const svgEl = (tag, attributes = {}) => {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
};
const icon = (name) => {
  const svg = svgEl("svg");
  svg.append(svgEl("use", { href: `#i-${name}` }));
  return svg;
};
const current = () => config.pages[page][slot];
const describe = (button) => button.name.trim() || t("unnamed");
const find = (id) => config.pages.flat().find((button) => button?.id === id);
const asText = () => JSON.stringify(config);

const setEnabled = (button, enabled) => button.setAttribute("aria-disabled", !enabled);
const isEnabled = (button) => button.getAttribute("aria-disabled") !== "true";
const onClick = (id, action) => $(id).addEventListener("click", (event) => { if (isEnabled($(id))) action(event); });

async function busy(button, work) {
  if (button.getAttribute("aria-busy") === "true") return;
  button.setAttribute("aria-busy", "true");
  try { await work(); } finally { button.removeAttribute("aria-busy"); }
}

function setError(area, key, params) {
  const text = key && t(key, params);
  $(`${area}-error`).textContent = text;
  const field = $(area);
  if (field.matches("input")) {
    if (text) field.setAttribute("aria-invalid", "true"); else field.removeAttribute("aria-invalid");
  }
}
const clearErrors = () => { for (const area of ["url", "path", "try"]) setError(area, ""); $("icon-error").textContent = ""; };

let undo = null;
let noticeTimer;
let noticeNumber = 0;
let notices = {};

function notice(key, params = {}, { undo: run = null, still = null, error = false } = {}) {
  const text = key && t(key, params);
  notices = { key, params };
  clearTimeout(noticeTimer);
  undo = run && { run, still };
  $("notice-text").textContent = text;
  $("notice-undo").hidden = !run;
  $("notice-close").hidden = !error;
  $("notice").dataset.error = error;
  $("notice").dataset.empty = !text;
  if (text && !error) noticeTimer = setTimeout(fadeNotice, run ? 15000 : 6000);
  return ++noticeNumber;
}
function fadeNotice() {
  if ($("notice").matches(":hover, :focus-within")) noticeTimer = setTimeout(fadeNotice, 2000);
  else notice("");
}
function runUndo() {
  if (!undo) return;
  const { run } = undo;
  notice("");
  run();
}

const pictures = new Map();
function picture(button) {
  const look = button && { id: "preview", name: button.name, color: button.color, icon: button.icon,
                           action: { kind: "path", path: "-", args: "" } };
  const key = JSON.stringify([config.grid, look]);
  let loading = pictures.get(key);
  pictures.delete(key);
  loading ??= ask("/api/preview", { method: "POST", json: { grid: config.grid, button: look } }).then(async (response) => ({
    url: URL.createObjectURL(await response.blob()),
    short: decodeURIComponent(response.headers.get("X-Short-Name") ?? ""),
  }));
  loading.catch(() => pictures.delete(key));
  pictures.set(key, loading);
  if (pictures.size > 300) {
    const [[oldKey, old]] = pictures;
    pictures.delete(oldKey);
    old.then(({ url }) => URL.revokeObjectURL(url), () => {});
  }
  return loading;
}

const wanted = new WeakMap();
function paint(image, button) {
  const loading = picture(button);
  wanted.set(image, loading);
  loading.then(({ url }) => { if (wanted.get(image) === loading) image.src = url; }, () => {});
}

function drawTiles() {
  if (dragged !== null) return;
  const [cols, rows] = GRIDS[config.grid];
  const box = $("tiles");
  const hadFocus = box.contains(document.activeElement);
  const old = [...box.children];
  box.style.gridTemplate = `repeat(${rows}, 1fr) / repeat(${cols}, 1fr)`;
  box.replaceChildren(...config.pages[page].map((button, index) => {
    const tile = el("button", { type: "button", className: "tile", tabIndex: index === slot ? 0 : -1, draggable: Boolean(button) });
    tile.dataset.slot = index;
    tile.setAttribute("aria-pressed", index === slot);
    tile.setAttribute("aria-label", button ? `${index + 1}: ${describe(button)}` : t("tile_empty", { place: index + 1 }));
    const image = el("img", { alt: "" });
    const before = old[index]?.querySelector("img").src;
    if (before && old.length === config.pages[page].length) image.src = before;
    paint(image, button);
    tile.append(image);
    if (!button) tile.append(icon("plus"));
    return tile;
  }));
  if (hadFocus) box.children[slot].focus();
}

function drawBar() {
  const many = config.pages.length > 1;
  $("turn-back").hidden = $("turn-next").hidden = !many;
  const dots = config.pages.map((_, index) => svgEl("circle", {
    cx: WIDTH / 2 - (config.pages.length - 1) * 8 + index * 16, cy: 16, r: 4, class: index === page ? "dot on" : "dot" }));
  $("bar").replaceChildren(...(many ? [svgEl("path", { d: `M31 8 23 16l8 8M${WIDTH - 32} 8l8 8-8 8` }), ...dots] : []));
}

function drawPages() {
  const box = $("pages");
  const hadFocus = box.contains(document.activeElement);
  const [cols, rows] = GRIDS[config.grid];
  box.replaceChildren(...config.pages.map((buttons, index) => {
    const screen = el("span", {}, ...buttons.map((button) => {
      const image = el("img", { alt: "" });
      paint(image, button);
      return image;
    }));
    screen.style.gridTemplate = `repeat(${rows}, 1fr) / repeat(${cols}, 1fr)`;
    const thumb = el("button", { type: "button", className: "thumb" }, screen, String(index + 1));
    thumb.dataset.page = index;
    thumb.setAttribute("aria-label", t("page_label", { page: index + 1, count: buttons.filter(Boolean).length }));
    if (index === page) thumb.setAttribute("aria-current", "true");
    return thumb;
  }));
  if (config.pages.length < MAX_PAGES) box.append(el("button", { type: "button", id: "page-add" }, icon("plus"), t("add_page")));
  if (hadFocus) box.children[page].focus();

  $("page-tools").hidden = config.pages.length < 2;
  setEnabled($("page-earlier"), page > 0);
  setEnabled($("page-later"), page < config.pages.length - 1);
}

let repaintTimer;
function repaintSoon() {
  clearTimeout(repaintTimer);
  repaintTimer = setTimeout(() => {
    const button = current();
    if (!button) return;
    const tile = $("tiles").children[slot];
    tile.setAttribute("aria-label", `${slot + 1}: ${describe(button)}`);
    for (const image of [tile.querySelector("img"), $("pages").children[page].querySelectorAll("img")[slot]]) paint(image, button);
    drawSubject();
  }, 120);
}

function drawSave() {
  const changed = asText() !== saved || typing();
  if (undo?.still && undo.still !== asText()) notice("");
  setEnabled($("save"), changed && online && !saving);
  $("save").textContent = saving ? t("saving") : changed ? t("save") : t("saved");
}

let lastSleep = 10;
function drawSleep() {
  if (config.sleep) lastSleep = config.sleep;
  $("sleep-on").checked = config.sleep > 0;
  $("sleep-minutes").disabled = !config.sleep;
  if (document.activeElement !== $("sleep-minutes")) $("sleep-minutes").value = lastSleep;
}

function draw() {
  for (const input of document.getElementsByName("grid")) input.checked = input.value === config.grid;
  drawTiles();
  drawBar();
  drawPages();
  drawSleep();
  drawSave();
}

function select(nextPage, nextSlot, { focus = false } = {}) {
  page = nextPage;
  slot = nextSlot;
  shownKind = current()?.action.kind ?? null;
  $("app-search").value = "";
  $("try-note").textContent = "";
  clearErrors();
  fillForm();
  draw();
  if (focus) $("tiles").children[slot].focus();
}

document.querySelector(".subject").prepend(el("img", { id: "subject-tile", alt: "" }));

function drawSubject() {
  const button = current();
  paint($("subject-tile"), button);
  $("subject-name").textContent = button ? describe(button) : t("empty_place");
  $("subject-place").textContent = t("place", { page: page + 1, place: slot + 1 });
  const note = (text) => { if (current() === button) $("name-note").textContent = text; };
  if (button) picture(button).then(({ short }) => note(short ? t("name_cut", { shown: short }) : ""), () => {});
}

function fillForm() {
  const button = current();
  const action = button?.action;
  drawSubject();
  for (const input of document.getElementsByName("kind")) input.checked = input.value === shownKind;
  for (const part of $("form").querySelectorAll("[data-kind]")) part.hidden = part.dataset.kind !== shownKind;
  $("try").hidden = $("look").hidden = !button;
  $("kind-note").textContent = button && action.kind !== shownKind
    ? t("kind_note", { name: targetName(action, apps) || describe(button) }) : "";

  $("url").value = action?.kind === "url" ? action.url : "";
  $("browser").value = action?.kind === "url" ? action.browser : "";
  $("path").value = action?.kind === "path" ? action.path : "";
  $("args").value = action?.kind === "path" ? action.args : "";
  if (shownKind === "app") drawApps();
  if (!button) return;

  $("name").value = button.name;
  $("icon-auto").textContent = { app: t("icon_app"), url: t("icon_url"), path: t("icon_path") }[action.kind];
  setEnabled($("icon-remove"), Boolean(button.icon));
  drawColor();
  drawMove();
}

function drawColor() {
  const { color } = current();
  for (const input of document.getElementsByName("color")) input.checked = input.value === color;
  $("color").value = color;
  $("color").parentElement.dataset.chosen = !COLORS.some(([value]) => value === color);
}

function drawMove() {
  $("move").hidden = config.pages.length < 2;
  const others = config.pages.map((buttons, index) => ({ index, free: buttons.filter((b) => !b).length })).filter(({ index }) => index !== page);
  $("move-page").replaceChildren(...others.map(({ index, free }) => el("option", {
    value: index, disabled: !free, textContent: free ? t("move_option", { page: index + 1, free }) : t("move_full", { page: index + 1 }) })));
  const first = others.find(({ free }) => free);
  if (first) $("move-page").value = first.index;
  setEnabled($("move-go"), Boolean(first));
}

const source = (action) => [action.kind, action.kind === "url" ? targetName(action, apps) : action.app_id ?? action.path].join();

function setTarget(action) {
  let button = current();
  const before = button?.action;
  if (!button) {
    button = { id: crypto.randomUUID(), name: "", color: COLORS[0][0], icon: null, action };
    config.pages[page][slot] = button;
  }
  if (!before || nameIsAutomatic(button.name, before, apps)) button.name = targetName(action, apps).slice(0, 60);
  button.action = action;
  shownKind = action.kind;
  const newIcon = (!before || source(before) !== source(action)) && !hasOwnIcon(button);
  if (newIcon) button.icon = null;
  $("try-note").textContent = "";
  clearErrors();
  fillForm();
  draw();
  if (newIcon) fetchIcon(button.id);
}

const iconRequests = new Map();
async function setIcon(id, request) {
  const number = (iconRequests.get(id) ?? 0) + 1;
  iconRequests.set(id, number);
  const answer = await request;
  const button = find(id);
  if (!button || iconRequests.get(id) !== number) return null;
  if (answer.icon) {
    button.icon = answer.icon;
    if (answer.dark && button.color === COLORS[0][0]) button.color = COLORS[1][0];
    draw();
    if (current() === button) { drawSubject(); drawColor(); setEnabled($("icon-remove"), true); }
  }
  return answer;
}
async function fetchIcon(id, { asked = false } = {}) {
  const here = () => current()?.id === id;
  try {
    const answer = await setIcon(id, askJson("/api/icon/auto", { method: "POST", json: { action: find(id).action } }));
    if (answer && !answer.icon && asked && here()) $("icon-error").textContent = t("icon_none");
  } catch (error) {
    if (here()) $("icon-error").textContent = explain(error);
  }
}

const typedPath = () => $("path").value.trim().replace(/^"|"$/g, "").trim();

function typing() {
  const action = current()?.action;
  const kept = (kind, name) => (action?.kind === kind ? action[name] : "");
  if (shownKind === "url") return $("url").value !== kept("url", "url");
  if (shownKind === "path") return $("path").value !== kept("path", "path") || (Boolean(typedPath()) && $("args").value !== kept("path", "args"));
  return false;
}

function acceptTyped({ focus = false } = {}) {
  if (!typing()) return true;
  const area = shownKind;
  const wrong = (key) => {
    setError(area, key);
    if (focus) $(area).focus();
    return false;
  };
  if (!$(area).value.trim() && current()?.action.kind !== area) { $(area).value = ""; setError(area, ""); drawSave(); return true; }
  if (area === "url") {
    const url = cleanUrl($("url").value);
    if (!url) return wrong("url_wrong");
    setTarget({ kind: "url", url, browser: $("browser").value });
  } else {
    if (!typedPath()) return wrong("path_wrong");
    setTarget({ kind: "path", path: typedPath(), args: $("args").value });
  }
  return true;
}

let appsLoading = null;
function loadApps() {
  appsLoading ??= askJson("/api/apps").then((list) => { apps = list; }, (error) => { appsLoading = null; throw error; });
  return appsLoading;
}

async function drawApps() {
  if (!apps.length) {
    $("apps-note").textContent = t("apps_loading");
    try { await loadApps(); } catch (error) { $("apps-note").textContent = explain(error); return; }
    if (shownKind !== "app") return;
  }
  const query = $("app-search").value;
  const found = rankApps(apps, query);
  $("apps-note").textContent = found.length ? "" : t("apps_none");
  $("apps").replaceChildren(...found.map((app) => {
    const image = el("img", { alt: "", loading: "lazy", src: `/api/apps/icon?id=${encodeURIComponent(app.id)}` });
    const button = el("button", { type: "button", tabIndex: -1 }, image, el("span", { textContent: app.name }));
    button.dataset.app = app.id;
    return el("li", {}, button);
  }));
  $("apps").scrollTop = 0;
  markApp();
}

function markApp() {
  const action = current()?.action;
  const buttons = [...$("apps").querySelectorAll("button")];
  for (const button of buttons) { button.setAttribute("aria-pressed", button.dataset.app === action?.app_id); button.tabIndex = -1; }
  const chosen = buttons.find((button) => button.getAttribute("aria-pressed") === "true");
  if (chosen) {
    const list = $("apps").getBoundingClientRect(), item = chosen.getBoundingClientRect();
    if (item.top < list.top) $("apps").scrollTop += item.top - list.top;
    if (item.bottom > list.bottom) $("apps").scrollTop += item.bottom - list.bottom;
  }
  const stop = chosen ?? buttons[0];
  if (stop) stop.tabIndex = 0;
}

$("form").addEventListener("submit", (event) => event.preventDefault());

$("kinds").addEventListener("change", (event) => {
  shownKind = event.target.value;
  clearErrors();
  fillForm();
  drawSave();
});

$("app-search").addEventListener("input", drawApps);
$("app-search").addEventListener("keydown", (event) => {
  const first = $("apps").querySelector("button");
  if (event.key === "ArrowDown" && first) { event.preventDefault(); first.focus(); }
  if (event.key === "Enter" && first && $("app-search").value.trim()) first.click();
});
$("apps").addEventListener("keydown", (event) => {
  if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
  event.preventDefault();
  const item = event.target.closest("li");
  const next = event.key === "ArrowDown" ? item.nextElementSibling : item.previousElementSibling;
  if (next) next.firstElementChild.focus();
  else if (event.key === "ArrowUp") $("app-search").focus();
});
$("apps").addEventListener("click", (event) => {
  const choice = event.target.closest("[data-app]");
  if (!choice || current()?.action.app_id === choice.dataset.app) return;
  const inList = document.activeElement === choice;
  const query = $("app-search").value;
  const { scrollTop } = $("apps");
  setTarget({ kind: "app", app_id: choice.dataset.app });
  $("app-search").value = query;
  $("apps").scrollTop = scrollTop;
  markApp();
  if (inList) $("apps").querySelector('[aria-pressed="true"]')?.focus();
});

for (const id of ["url", "path", "args"]) {
  $(id).addEventListener("input", () => { if (id !== "args") setError(id, ""); drawSave(); });
  $(id).addEventListener("change", () => acceptTyped());
  $(id).addEventListener("keydown", (event) => { if (event.key === "Enter") acceptTyped({ focus: true }); });
}
$("browser").addEventListener("change", () => {
  if (current()?.action.kind === "url" && !typing()) { current().action.browser = $("browser").value; drawSave(); }
});

$("name").addEventListener("input", () => {
  current().name = $("name").value;
  $("subject-name").textContent = describe(current());
  repaintSoon();
  drawSave();
});

$("colors").prepend($("colors").querySelector("legend"), ...COLORS.map(([value]) => {
  const swatch = el("span");
  swatch.style.backgroundColor = value;
  const input = el("input", { type: "radio", name: "color", value });
  return el("label", { className: "swatch" }, input, swatch);
}));
$("colors").addEventListener("input", (event) => {
  current().color = event.target.value;
  drawColor();
  repaintSoon();
  drawSave();
});

onClick("icon-auto", () => busy($("icon-auto"), () => { $("icon-error").textContent = ""; return fetchIcon(current().id, { asked: true }); }));
onClick("icon-upload", () => $("icon-file").click());
$("icon-file").addEventListener("change", () => busy($("icon-upload"), async () => {
  const { id } = current();
  const [file] = $("icon-file").files;
  if (!file) return;
  $("icon-error").textContent = "";
  const body = new FormData();
  body.append("file", file);
  $("icon-file").value = "";
  try { await setIcon(id, askJson("/api/icon", { method: "POST", body })); } catch (error) {
    if (current()?.id === id) $("icon-error").textContent = explain(error);
  }
}));
onClick("icon-remove", () => {
  const button = current();
  iconRequests.set(button.id, (iconRequests.get(button.id) ?? 0) + 1);
  button.icon = null;
  setEnabled($("icon-remove"), false);
  draw();
  drawSubject();
});

onClick("try", () => busy($("try"), async () => {
  if (!acceptTyped({ focus: true })) return;
  const { id, action } = current();
  $("try-note").textContent = "";
  setError("try", "");
  try {
    await ask("/api/try", { method: "POST", json: { action } });
    if (current()?.id === id) $("try-note").textContent = t("try_done");
  } catch (error) {
    if (current()?.id === id) setError("try", error.code ?? "failed", error.params);
  }
}));

function putBack(button, home, place) {
  const order = [config.pages.indexOf(home), page, ...config.pages.keys()].filter((index) => index >= 0);
  const target = order.find((index) => config.pages[index].includes(null));
  if (target === undefined) { notice("no_room", {}, { error: true }); return; }
  const buttons = config.pages[target];
  const free = buttons === home && buttons[place] === null ? place : buttons.indexOf(null);
  buttons[free] = button;
  select(target, free, { focus: true });
}

function removeButton() {
  const button = current(), home = config.pages[page], place = slot;
  home[place] = null;
  select(page, place, { focus: true });
  notice("deleted", { name: describe(button) }, { undo: () => putBack(button, home, place) });
}
onClick("remove", removeButton);

function moveButton(toPage) {
  const button = current(), home = config.pages[page], place = slot;
  const free = moveToPage(config.pages, page, slot, toPage);
  if (free < 0) { notice("page_full", { page: toPage + 1 }, { error: true }); return; }
  select(toPage, free, { focus: true });
  notice("moved", { page: toPage + 1, name: describe(button) }, { undo: () => {
    for (const buttons of config.pages) if (buttons.includes(button)) buttons[buttons.indexOf(button)] = null;
    putBack(button, home, place);
  } });
}
onClick("move-go", () => moveButton(Number($("move-page").value)));

$("tiles").addEventListener("click", (event) => {
  const tile = event.target.closest(".tile");
  if (tile) select(page, Number(tile.dataset.slot), { focus: true });
});

const swap = (from, to) => { const buttons = config.pages[page]; [buttons[from], buttons[to]] = [buttons[to], buttons[from]]; };

$("tiles").addEventListener("keydown", (event) => {
  if (event.key === "Delete" && current()) { removeButton(); return; }
  const [cols, rows] = GRIDS[config.grid];
  const [dx, dy] = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key] ?? [0, 0];
  if (!dx && !dy) return;
  event.preventDefault();
  const x = (slot % cols) + dx, y = Math.floor(slot / cols) + dy;
  if (x < 0 || x >= cols || y < 0 || y >= rows) return;
  if (event.ctrlKey && current()) swap(slot, y * cols + x);
  select(page, y * cols + x, { focus: true });
});

let dragged = null;
const clearTargets = () => document.querySelectorAll(".target, .dragged").forEach((node) => node.classList.remove("target", "dragged"));
const endDrag = () => { if (dragged === null) return; dragged = null; clearTargets(); draw(); };
const overTarget = (event, target) => {
  if (dragged === null || !target) return;
  event.preventDefault();
  if (target.classList.contains("target")) return;
  document.querySelectorAll(".target").forEach((node) => node.classList.remove("target"));
  target.classList.add("target");
};

$("tiles").addEventListener("dragstart", (event) => {
  const tile = event.target.closest(".tile");
  dragged = Number(tile.dataset.slot);
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", "");
  tile.classList.add("dragged");
});
$("tiles").addEventListener("dragover", (event) => overTarget(event, event.target.closest(".tile")));
$("tiles").addEventListener("drop", (event) => {
  const tile = event.target.closest(".tile");
  if (dragged === null || !tile) return;
  event.preventDefault();
  const from = dragged, to = Number(tile.dataset.slot);
  dragged = null;
  swap(from, to);
  select(page, to, { focus: true });
});
$("pages").addEventListener("dragover", (event) => overTarget(event, event.target.closest("[data-page]")));
$("pages").addEventListener("drop", (event) => {
  const thumb = event.target.closest("[data-page]");
  if (dragged === null || !thumb) return;
  event.preventDefault();
  const from = dragged, to = Number(thumb.dataset.page);
  dragged = null;
  select(page, from);
  if (to !== page) moveButton(to);
});
document.addEventListener("dragend", endDrag);
document.addEventListener("pointerdown", endDrag);

const turnTo = (index) => select(index, 0);
$("pages").addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.id === "page-add") {
    config.pages.push(config.pages[0].map(() => null));
    turnTo(config.pages.length - 1);
  } else turnTo(Number(button.dataset.page));
});
onClick("turn-back", () => turnTo((page + config.pages.length - 1) % config.pages.length));
onClick("turn-next", () => turnTo((page + 1) % config.pages.length));

function placePage(buttons, index) {
  config.pages.splice(config.pages.indexOf(buttons), 1);
  config.pages.splice(index, 0, buttons);
  select(index, slot);
}
function movePage(step) {
  const buttons = config.pages[page], from = page;
  placePage(buttons, page + step);
  notice("page_moved", { from: from + 1, to: page + 1 }, { undo: () => { if (config.pages.includes(buttons)) placePage(buttons, from); } });
}
onClick("page-earlier", () => movePage(-1));
onClick("page-later", () => movePage(1));
onClick("page-delete", (event) => {
  if (event.detail > 1) return;
  const buttons = config.pages[page], from = page, count = buttons.filter(Boolean).length;
  config.pages.splice(page, 1);
  turnTo(Math.min(page, config.pages.length - 1));
  $("pages").children[page].focus();
  const undoDelete = () => {
    if (config.pages.length >= MAX_PAGES || buttons.length !== config.pages[0].length) { notice("page_lost", {}, { error: true }); return; }
    config.pages.splice(Math.min(from, config.pages.length), 0, buttons);
    turnTo(config.pages.indexOf(buttons));
  };
  if (count) notice("page_deleted", { page: from + 1, count }, { undo: undoDelete });
  else notice("page_deleted_empty", { page: from + 1 }, { undo: undoDelete });
});

$("sleep-on").addEventListener("change", () => {
  config.sleep = $("sleep-on").checked ? lastSleep : 0;
  drawSleep();
  drawSave();
});
$("sleep-minutes").addEventListener("input", () => {
  config.sleep = sleepMinutes($("sleep-minutes").value, config.sleep);
  lastSleep = config.sleep;
  drawSave();
});
$("sleep-minutes").addEventListener("change", () => { $("sleep-minutes").value = config.sleep; });

$("grids").addEventListener("change", async (event) => {
  const before = structuredClone(config), place = [page, slot];
  $("main").inert = true;
  try {
    config = await askJson("/api/regrid", { method: "POST", json: { config, grid: event.target.value } });
    select(Math.min(page, config.pages.length - 1), 0);
    notice("grid_changed", {}, { still: asText(), undo: () => { config = before; select(...place); } });
  } catch (error) {
    draw();
    notice(error.code ?? "failed", error.params, { error: true });
  }
  $("main").inert = false;
  document.querySelector('[name="grid"]:checked').focus();
});

async function save() {
  if (!config || saving || !acceptTyped({ focus: true }) || asText() === saved || !online) return;
  const sending = asText();
  saving = true;
  drawSave();
  let failure = null;
  try { await ask("/api/config", { method: "PUT", json: JSON.parse(sending) }); saved = sending; } catch (error) { failure = error; }
  saving = false;
  drawSave();
  if (failure) notice("not_saved", { reason: failure instanceof Problem ? failure : new Problem("failed") }, { error: true });
  else await followDelivery();
}

async function followDelivery() {
  let number = notice("saved_sending");
  const tell = (key) => { if (number === noticeNumber) number = notice(key); };
  for (const end = Date.now() + 20000; Date.now() < end; await new Promise((done) => setTimeout(done, 250))) {
    const status = await askJson("/api/status", { limit: 4000 }).catch(() => ({}));
    if (status.state !== "connected") { tell("saved_later"); return; }
    if (status.synced) { tell("saved_shown"); return; }
    if (number !== noticeNumber) return;
  }
  tell("saved_unconfirmed");
}

onClick("save", save);
onClick("calibrate", () => busy($("calibrate"), async () => {
  try {
    await ask("/api/calibrate", { method: "POST" });
    notice("calibrating");
  } catch (error) { notice(error.code ?? "failed", error.params, { error: true }); }
}));
$("notice-undo").addEventListener("click", runUndo);
$("notice-close").addEventListener("click", () => { notice(""); $("save").focus(); });

document.addEventListener("keydown", (event) => {
  if (!event.ctrlKey || event.altKey || event.shiftKey) return;
  const key = event.key.toLowerCase();
  if (key === "s") { event.preventDefault(); save(); }
  if (key === "z" && undo && !event.target.matches('input:not([type="radio"], [type="checkbox"], [type="color"])')) { event.preventDefault(); runUndo(); }
});

window.addEventListener("beforeunload", (event) => {
  if (config && (asText() !== saved || typing())) event.preventDefault();
});

async function watch() {
  let link = "offline", synced = true;
  try { ({ state: link, synced = true } = await askJson("/api/status", { limit: 4000 })); } catch {}
  state = `state_${link === "connected" && !synced ? "sending" : link}`;
  $("status").dataset.state = link;
  if ($("status").textContent !== t(state)) $("status").textContent = t(state);
  setEnabled($("calibrate"), link === "connected");

  const back = !online && link !== "offline";
  online = link !== "offline";
  if (!config && online) await start();
  else if (config) { if (back) draw(); drawSave(); }
  setTimeout(watch, 2500);
}

async function start() {
  try { config = await askJson("/api/config"); } catch { return; }
  saved = asText();
  $("main").inert = false;
  select(0, 0);
  askJson("/api/browsers").then((browsers) => {
    $("browser").append(...browsers.map(({ id, name }) => el("option", { value: id, textContent: name })));
    if (current()?.action.kind === "url") $("browser").value = current().action.browser;
  }, () => {});
  loadApps().then(() => { if (config) fillForm(); }, () => {});
}
document.documentElement.style.setProperty("--screen-w", WIDTH);
document.documentElement.style.setProperty("--screen-h", HEIGHT);
document.querySelector(".screen").style.gridTemplateRows = `${HEIGHT - BAR_HEIGHT}fr ${BAR_HEIGHT}fr`;
$("bar").setAttribute("viewBox", `0 0 ${WIDTH} ${BAR_HEIGHT}`);
drawTexts();
watch();
