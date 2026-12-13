import assert from "node:assert/strict";
import { test } from "node:test";
import { cleanUrl, hasOwnIcon, moveToPage, nameIsAutomatic, rankApps, sleepMinutes, targetName } from "../deck/static/logic.js";

const apps = [{ id: "S", name: "Steam" }, { id: "C", name: "Claude" }];

test("an address may be typed without https", () => {
  assert.equal(cleanUrl(" github.com "), "https://github.com");
  assert.equal(cleanUrl("https://x.pl/a b?c=1"), "https://x.pl/a b?c=1");
  assert.equal(cleanUrl("HTTP://x.pl"), "HTTP://x.pl");
});

test("addresses on this computer and in the home network use http", () => {
  assert.equal(cleanUrl("localhost:3000"), "http://localhost:3000");
  assert.equal(cleanUrl("192.168.1.1/admin"), "http://192.168.1.1/admin");
});

test("things that are not web addresses are refused", () => {
  for (const text of ["", "foo", "foo bar", "foo bar.com", "javascript:alert(1)", "file:///c:/x", "http://", "mailto:a@b.pl"])
    assert.equal(cleanUrl(text), null, text);
});

test("a name follows the target only when the user has not changed it", () => {
  const steam = { kind: "app", app_id: "S" };
  assert.ok(nameIsAutomatic("Steam", steam, apps));
  assert.ok(nameIsAutomatic("", steam, apps));
  assert.ok(!nameIsAutomatic("Gry", steam, apps));
  assert.ok(nameIsAutomatic("github.com", { kind: "url", url: "https://www.github.com/x" }, apps));
  assert.ok(nameIsAutomatic("raport", { kind: "path", path: "C:\\a\\raport.exe" }, apps));
});

test("names of targets", () => {
  assert.equal(targetName({ kind: "path", path: "C:\\Users\\Ja\\Desktop\\" }, apps), "Desktop");
  assert.equal(targetName({ kind: "path", path: "C:\\plan.pdf" }, apps), "plan.pdf");
  assert.equal(targetName({ kind: "app", app_id: "unknown" }, apps), "");
});

test("an uploaded picture is the user's own", () => {
  assert.ok(hasOwnIcon({ icon: "own-12.png" }));
  assert.ok(!hasOwnIcon({ icon: "auto-12.png" }));
  assert.ok(!hasOwnIcon({ icon: null }));
});

test("search puts names that start with the text first and keeps the order otherwise", () => {
  const list = ["About Code", "Barcode", "Code", "Visual Studio Code", "Codecs"].map((name) => ({ id: name, name }));
  assert.deepEqual(rankApps(list, "code").map((a) => a.name), ["Code", "Codecs", "About Code", "Visual Studio Code", "Barcode"]);
  assert.deepEqual(rankApps(list, "studio vis").map((a) => a.name), ["Visual Studio Code"]);
  assert.equal(rankApps(list, "  ").length, 5);
});

test("a button moves to the first free place on another page", () => {
  const pages = [["a", "b"], ["c", null], ["d", "e"]];
  assert.equal(moveToPage(pages, 0, 1, 1), 1);
  assert.deepEqual(pages, [["a", null], ["c", "b"], ["d", "e"]]);
  assert.equal(moveToPage(pages, 0, 0, 2), -1);
  assert.deepEqual(pages[0], ["a", null]);
});

test("the sleep time is a whole number of minutes within the limits", () => {
  assert.equal(sleepMinutes("5", 10), 5);
  assert.equal(sleepMinutes("2.6", 10), 3);
  assert.equal(sleepMinutes("0", 10), 1);
  assert.equal(sleepMinutes("999", 10), 240);
  assert.equal(sleepMinutes("", 10), 10);
  assert.equal(sleepMinutes("abc", 10), 10);
});
