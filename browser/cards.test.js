// node --test browser/cards.test.js: the routes' credit line
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const C = require("./cards.js");
const I = require("./i18n.js");

// just enough of a document to build the line
const node = (tag) => ({ tag, kids: [], append(...xs) { this.kids.push(...xs); } });
const doc = { createElement: node };
const text = (n) => (typeof n === "string" ? n : n.textContent != null ? n.textContent : n.kids.map(text).join(""));

test("one routes credit, linked to OpenStreetMap's licence and Fix the map, only when a trip shows", () => {
  assert.equal(C.routeCredit(doc, I, []), null);
  assert.equal(C.routeCredit(doc, I, [{ id: "a" }, { id: "b", trips: [] }]), null);
  assert.equal(C.routeCredit(doc, I, null), null);
  for (const l of ["en", "he"]) {
    I.setLang(l);
    const line = C.routeCredit(doc, I, [{ id: "a" }, { id: "b", trips: [{ mode: "car", minutes: 12 }] }]);
    assert.equal(line.className, "rm-credit");
    const links = line.kids.filter((k) => typeof k !== "string");
    assert.deepEqual(links.map((a) => a.href), ["https://www.openstreetmap.org/copyright", "https://www.openstreetmap.org/fixthemap"]);
    for (const a of links) assert.equal(a.rel, "noopener noreferrer");
    assert.equal(text(line), `${I.t("credit_routes")} OSRM · © OpenStreetMap contributors · ${I.t("credit_fix_map")}`);
  }
  I.setLang("en");
  assert.match(text(C.routeCredit(doc, I, [{ trips: [{}] }])), /^Routes: OSRM · © OpenStreetMap contributors · Fix the map$/);
});
