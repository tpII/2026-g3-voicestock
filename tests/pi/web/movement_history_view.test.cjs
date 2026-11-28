const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

async function checkHistoricalBalance() {
  const source = fs.readFileSync(
    path.join(__dirname, "../../../src/pi/web/static/app.js"),
    "utf8",
  );
  const start = source.indexOf("async function loadDemoMovements(");
  const end = source.indexOf("function formatMovementDate(", start);
  assert.ok(start >= 0 && end > start);

  function element() {
    return {
      children: [],
      append(child) { this.children.push(child); },
      replaceChildren(fragment) { this.children = fragment.children; },
      removeAttribute() {},
    };
  }
  const requests = [];
  const context = {
    document: { createDocumentFragment: element, createElement: element },
    formQuery: () => new URLSearchParams(),
    movementFilters: {},
    movementsContent: element(),
    movementsRows: element(),
    movementsEmpty: element(),
    movementsError: element(),
    movementsLoading: element(),
    refreshMovementsButton: element(),
    formatMovementDate: (value) => value,
    fetch: async (url) => {
      requests.push(url);
      return {
        ok: true,
        body: { movements: [{
          product: "Cola",
          delta: 2,
          quantity_after: 8,
          unit: "unit",
          origin: "manual_adjustment",
        }] },
      };
    },
    readJson: async (response) => response.body,
  };

  vm.runInNewContext(source.slice(start, end), context);
  await context.loadDemoMovements();

  assert.deepEqual(requests, ["/api/v1/demo/movements"]);
  assert.equal(context.movementsError.hidden, true);
  assert.equal(context.movementsRows.children[0].children[3].textContent, "8 unidades");
}

module.exports = checkHistoricalBalance;
if (require.main === module) {
  test("Movimientos renders the recorded balance without querying current stock", checkHistoricalBalance);
}
