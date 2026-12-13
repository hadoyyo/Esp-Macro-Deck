import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { DEFAULT_LANGUAGE, Problem, texts, translate } from "../deck/static/i18n.js";

const read = (name) => readFileSync(new URL(`../deck/${name}`, import.meta.url), "utf8");
const html = read("static/index.html"), script = read("static/app.js");
const server = ["model.py", "launcher.py", "web.py"].map(read).join("\n");
const all = (text, pattern) => [...text.matchAll(pattern)].map((match) => match[1]);

test("English is the default", () => assert.equal(DEFAULT_LANGUAGE, "en"));

test("both languages have the same texts", () => {
  assert.deepEqual(Object.keys(texts.pl).sort(), Object.keys(texts.en).sort());
  for (const key of Object.keys(texts.en)) assert.equal(typeof texts.pl[key], typeof texts.en[key], key);
});

test("every text used by the page and the program exists", () => {
  const used = [
    ...all(html, /data-t(?:-[a-z]+)?="([a-z_]+)"/g),
    ...all(script, /\b(?:t|notice|tell|wrong|setError|new Problem)\((?:"(?:url|path|try|icon)", )?"([a-z_]+)"/g),
    ...all(script, /\?\? "(icon_[a-z]+)"/g),
    ...all(server, /(?:ConfigError|LaunchError)\("([a-z_]+)"/g),
    ...all(server, /problem\(\d+, "([a-z_]+)"/g),
    ...all(server, /\d{3}: "([a-z_]+)"/g),
    ...all(server, /_text\([^)]*\), "([a-z]+)", \d+/g).map((field) => `field_${field}`),
  ];
  assert.ok(used.length > 60, String(used.length));
  assert.deepEqual([...new Set(used)].filter((key) => !(key in texts.en)), []);
});

test("the page holds English until the script runs", () => {
  assert.match(html, /<html lang="en">/);
  for (const [, key, text] of html.matchAll(/data-t="([a-z_]+)"[^>]*>([^<]*)</g)) assert.equal(text, texts.en[key], key);
  assert.doesNotMatch(html.replace("Polski", ""), /[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]/);
  assert.doesNotMatch(script, /[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]/);
});

test("numbers and names are put into the text", () => {
  assert.equal(translate("en", "page_label", { page: 2, count: 1 }), "Page 2, 1 button");
  assert.equal(translate("en", "page_label", { page: 2, count: 5 }), "Page 2, 5 buttons");
  assert.equal(translate("pl", "page_label", { page: 2, count: 5 }), "Strona 2, przycisków: 5");
  for (const lang of ["en", "pl"]) for (const [key, text] of Object.entries(texts[lang]))
    if (typeof text === "function") assert.doesNotMatch(translate(lang, key, new Proxy({}, { get: () => 3 })), /undefined|\[object/, key);
});

test("a problem inside a message is translated too", () => {
  const reason = new Problem("text_length", { field: "name", limit: 60 });
  assert.equal(translate("en", "not_saved", { reason }), "Not saved. Name: use up to 60 characters.");
  assert.equal(translate("pl", "not_saved", { reason }), "Nie zapisano. Nazwa: wpisz tekst do 60 znaków.");
});

test("the page shows the logo and the name of the app", () => {
  assert.match(html, /<h1><img src="\/static\/icon\.svg" alt="" width="28" height="28">Esp-Macro-Deck<\/h1>/);
  assert.equal(translate("en", "title"), "Esp-Macro-Deck settings");
  for (const lang of ["en", "pl"]) assert.doesNotMatch(JSON.stringify(texts[lang]), /stream/i);
  assert.doesNotMatch(html + script, /stream/i);
});
