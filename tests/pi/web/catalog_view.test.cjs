const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

async function checkCatalogRows() {
  const source = fs.readFileSync(
    path.join(__dirname, "../../../src/pi/web/static/app.js"),
    "utf8",
  );
  const start = source.indexOf("async function loadDemoCatalog(");
  const end = source.indexOf("function updateMovementProductOptions(", start);
  assert.ok(start >= 0 && end > start);

  function element() {
    return {
      children: [],
      append(child) {
        this.children.push(child);
      },
      replaceChildren(fragment) {
        this.children = fragment.children;
      },
      removeAttribute() {},
    };
  }

  const products = [
    { name: "Cola", brand: "Marca A", category: "Gaseosas", variant: "Zero", presentation: "2 L" },
    { name: "Cola", brand: "Marca B", category: "Gaseosas", variant: "Original", presentation: "1 L" },
  ];
  const context = {
    URLSearchParams,
    state: { movementProductOptionsLoaded: true, demoInventoryEnabled: false },
    document: { createDocumentFragment: element, createElement: element },
    formQuery: () => new URLSearchParams(),
    catalogFilters: {},
    catalogContent: element(),
    catalogRows: element(),
    catalogEmpty: element(),
    inventoryEmpty: element(),
    catalogError: element(),
    catalogLoading: element(),
    refreshCatalogButton: element(),
    fetch: async () => ({ ok: true, body: { products } }),
    readJson: async (response) => response.body,
  };

  vm.runInNewContext(source.slice(start, end), context);
  await context.loadDemoCatalog();

  assert.equal(context.catalogError.hidden, true);
  assert.equal(context.catalogContent.hidden, false);
  const displayed = context.catalogRows.children.map((row) =>
    row.children.slice(0, 5).map((cell) => cell.textContent)
  );
  assert.deepEqual(displayed, [
    ["Cola", "Marca A", "Gaseosas", "Zero", "2 L"],
    ["Cola", "Marca B", "Gaseosas", "Original", "1 L"],
  ]);
}

module.exports = checkCatalogRows;
if (require.main === module) {
  test("Catálogo distinguishes products with the same name", checkCatalogRows);
}
