const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const SOURCE = fs.readFileSync(
  path.join(__dirname, "../../../src/pi/web/static/app.js"),
  "utf8",
);

const SAFE_CAPTURE_MESSAGE =
  "No se pudo grabar el audio. Presioná el botón para intentar de nuevo.";
const QUERY_MESSAGE = "Consultando el resultado guardado de esta operación.";
const RETRY_CONFIRM_MESSAGE =
  "El resultado todavía no está registrado. Podés reintentar la confirmación de esta misma operación.";
const RETRY_CANCEL_MESSAGE =
  "El resultado todavía no está registrado. Podés reintentar la cancelación de esta misma operación.";
const UNKNOWN_MESSAGE =
  "No se pudo determinar el resultado. No confirmes ni canceles de nuevo hasta consultar el estado.";

function element() {
  return {
    hidden: false,
    textContent: "",
    disabled: false,
    value: "",
    dataset: {},
    attributes: {},
    children: [],
    listeners: {},
    selectedOptions: [],
    addEventListener(type, handler) {
      this.listeners[type] = handler;
    },
    setAttribute(name, value) {
      this.attributes[name] = String(value);
    },
    removeAttribute(name) {
      delete this.attributes[name];
      if (name.startsWith("data-")) {
        const key = name
          .slice(5)
          .replace(/-([a-z])/g, (_, letter) => letter.toUpperCase());
        delete this.dataset[key];
      }
    },
    focus() {},
    replaceChildren() {},
    append() {},
  };
}

function pendingOperation(operationId = "op-1") {
  return {
    operation_id: operationId,
    recognized_text: "sumá dos",
    product: "Cola",
    operation: "agregar",
    quantity: 2,
    unit: "unidad",
    confirmation_message: "Agregar 2 unidades de Cola",
  };
}

function cycleStatus(overrides = {}) {
  return {
    phase: "idle",
    headline: "Listo para escuchar",
    detail: "Presioná el botón para hablar",
    operator_message: null,
    failure: null,
    pending_operation: null,
    ...overrides,
  };
}

function jsonResponse(status, body) {
  const text = body == null ? "" : JSON.stringify(body);
  return {
    status,
    ok: status >= 200 && status < 300,
    text: async () => text,
  };
}

function confirmedResult(operationId = "op-1") {
  return {
    operation_id: operationId,
    outcome: "confirmed",
    resolved_action: "confirm",
    origin: "voice",
    movement_id: "mov-1",
  };
}

function trackingValue(operationId, action) {
  return JSON.stringify({ operationId, action });
}

async function loadPage({
  storedOperationId = null,
  storedAction = "confirm",
  storedRaw,
  handlers,
  settleInitial = true,
} = {}) {
  const elements = new Map();
  const byId = (id) => {
    if (!elements.has(id)) {
      elements.set(id, element());
    }
    return elements.get(id);
  };
  const storage = new Map();
  if (storedRaw !== undefined) {
    storage.set("voicestock.uncertainOperation", storedRaw);
  } else if (storedOperationId) {
    storage.set(
      "voicestock.uncertainOperation",
      trackingValue(storedOperationId, storedAction),
    );
  }
  const calls = [];
  let inflight = 0;
  const idleResolvers = [];
  const routes = {
    status: () => cycleStatus(),
    result: async () => jsonResponse(404, {
      status: "not_found",
      operation_id: "op-1",
    }),
    confirm: async () => jsonResponse(200, {
      status: "success",
      operation_id: "op-1",
      resolved_action: "confirm",
    }),
    cancel: async () => jsonResponse(200, {
      status: "success",
      operation_id: "op-1",
      resolved_action: "cancel",
    }),
    ...handlers,
  };

  async function fetch(url, options = {}) {
    const method = options.method || "GET";
    const target = String(url);
    calls.push({ url: target, method });
    inflight += 1;
    try {
      if (target.includes("/operator/capabilities")) {
        return jsonResponse(404, null);
      }
      if (target.endsWith("/system-status")) {
        return jsonResponse(200, routes.status());
      }
      if (target.includes("/result")) {
        return await routes.result(target);
      }
      if (method === "POST" && target.endsWith("/confirm")) {
        return await routes.confirm(target);
      }
      if (method === "POST" && target.endsWith("/cancel")) {
        return await routes.cancel(target);
      }
      return jsonResponse(404, null);
    } finally {
      inflight -= 1;
      if (inflight === 0) {
        idleResolvers.splice(0).forEach((resolve) => resolve());
      }
    }
  }

  const context = {
    document: {
      querySelector(selector) {
        if (!selector.startsWith("#")) {
          throw new Error(`unexpected selector ${selector}`);
        }
        return byId(selector.slice(1));
      },
      querySelectorAll(selector) {
        if (selector === ".nav-button") {
          return [byId("nav-operation"), byId("nav-catalog")];
        }
        if (selector === ".view-panel") {
          return [byId("operation-view"), byId("catalog-view")];
        }
        return [];
      },
      createElement: element,
      createDocumentFragment: element,
    },
    window: {
      setTimeout() {
        return 1;
      },
      clearTimeout() {},
    },
    sessionStorage: {
      getItem: (key) => (storage.has(key) ? storage.get(key) : null),
      setItem: (key, value) => storage.set(key, String(value)),
      removeItem: (key) => storage.delete(key),
    },
    fetch,
    URLSearchParams,
    console,
  };
  vm.runInNewContext(SOURCE, context);

  async function settle() {
    for (let attempt = 0; attempt < 40; attempt += 1) {
      while (inflight > 0) {
        await new Promise((resolve) => idleResolvers.push(resolve));
      }
      await new Promise((resolve) => setImmediate(resolve));
      if (inflight === 0) {
        await new Promise((resolve) => setImmediate(resolve));
        if (inflight === 0) {
          return;
        }
      }
    }
    throw new Error("operator page did not settle");
  }

  async function waitFor(predicate) {
    for (let attempt = 0; attempt < 40; attempt += 1) {
      if (predicate()) {
        return;
      }
      await new Promise((resolve) => setImmediate(resolve));
    }
    throw new Error("operator page did not reach the expected state");
  }

  if (settleInitial) {
    await settle();
  }
  return {
    calls,
    elements: byId,
    routes,
    settle,
    waitFor,
    storage,
    refresh: () => context.fetchCycleStatus(),
    clickConfirm() {
      byId("confirm-button").listeners.click();
    },
    clickCancel() {
      byId("cancel-button").listeners.click();
    },
    clickDismiss() {
      byId("dismiss-reconciliation").listeners.click();
    },
    posts() {
      return calls.filter((call) => call.method === "POST");
    },
  };
}

function visibleText(page) {
  return [
    "pipeline-failure",
    "operator-message",
    "operation-notice",
    "reconciliation-notice",
    "feedback",
    "confirmation-message",
  ].map((id) => page.elements(id).textContent).join("\n");
}

test("an idle cycle without a failure does not offer confirmation", async () => {
  const page = await loadPage();
  const failure = page.elements("pipeline-failure");
  const card = page.elements("pending-card");

  assert.equal(failure.hidden, true);
  assert.equal(failure.textContent, "");
  assert.equal(page.elements("operator-message").hidden, true);
  assert.equal(page.elements("empty-state").hidden, false);
  assert.equal(page.elements("operation-title").textContent, "Listo para escuchar");
  assert.equal(card.hidden, true);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.posts().length, 0);
});

test("a pipeline failure is visible and cannot be confirmed", async () => {
  const page = await loadPage();
  const secret = "Bearer secret-key";
  page.routes.status = () => cycleStatus({
    operator_message: secret,
    failure: {
      category: "capture_failed",
      message: SAFE_CAPTURE_MESSAGE,
    },
  });

  await page.refresh();
  await page.settle();

  const failure = page.elements("pipeline-failure");
  const card = page.elements("pending-card");
  assert.equal(failure.hidden, false);
  assert.equal(failure.dataset.category, "capture_failed");
  assert.equal(failure.textContent, SAFE_CAPTURE_MESSAGE);
  assert.equal(page.elements("operator-message").hidden, true);
  assert.equal(page.elements("empty-state").hidden, false);
  assert.equal(card.hidden, true);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(page.elements("operation-notice").hidden, true);
  assert.equal(visibleText(page).includes(secret), false);
  assert.equal(page.posts().length, 0);
});

test("a confirmation error stays on the pending card", async () => {
  const page = await loadPage({
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      confirm: async () => jsonResponse(503, {
        status: "execution_failed",
        operation_id: "op-1",
      }),
    },
  });

  assert.equal(page.elements("pending-card").hidden, false);
  page.clickConfirm();
  await page.settle();

  assert.equal(page.elements("pipeline-failure").hidden, true);
  assert.equal(page.elements("pending-card").hidden, false);
  assert.equal(page.elements("pending-operation-message").hidden, false);
  assert.match(
    page.elements("operation-notice").textContent,
    /No se pudo confirmar la operación/,
  );
  assert.equal(page.elements("reconciliation-notice").hidden, true);
  assert.equal(page.posts().length, 1);
  assert.match(page.posts()[0].url, /\/op-1\/confirm$/);
});

test("an unknown result is queried again with the same id", async () => {
  let resultReads = 0;
  const page = await loadPage({
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      confirm: async () => jsonResponse(503, {
        status: "outcome_unknown",
        operation_id: "op-1",
      }),
      result: async () => {
        resultReads += 1;
        if (resultReads === 1) {
          return jsonResponse(503, {
            status: "outcome_unknown",
            operation_id: "op-1",
          });
        }
        return jsonResponse(200, confirmedResult());
      },
    },
  });

  page.clickConfirm();
  await page.settle();

  assert.equal(page.elements("pending-operation-message").hidden, true);
  assert.equal(page.elements("reconciliation-notice").hidden, false);
  assert.equal(page.elements("reconciliation-notice").dataset.state, "unknown");
  assert.equal(page.elements("reconciliation-notice").textContent, UNKNOWN_MESSAGE);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(
    page.storage.get("voicestock.uncertainOperation"),
    trackingValue("op-1", "confirm"),
  );
  assert.equal(page.posts().length, 1);

  page.routes.status = () => cycleStatus();
  await page.refresh();
  await page.settle();

  assert.equal(page.elements("pending-card").hidden, true);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.match(visibleText(page), /Operación confirmada/);
  assert.equal(page.storage.has("voicestock.uncertainOperation"), false);
  assert.equal(page.posts().length, 1);
  assert.equal(
    page.calls.filter((call) => call.url.includes("/op-1/result")).length >= 2,
    true,
  );
});

test("a reload keeps querying the stored operation id", async () => {
  let releaseResult = () => {};
  const resultGate = new Promise((resolve) => {
    releaseResult = resolve;
  });
  const page = await loadPage({
    storedOperationId: "op-1",
    settleInitial: false,
    handlers: {
      result: () => resultGate.then(() => jsonResponse(200, confirmedResult())),
    },
  });

  await page.waitFor(
    () => page.elements("reconciliation-notice").textContent === QUERY_MESSAGE,
  );
  assert.equal(page.elements("reconciliation-notice").dataset.state, "querying");
  assert.equal(page.elements("pending-card").hidden, true);
  assert.equal(page.posts().length, 0);
  assert.equal(
    page.storage.get("voicestock.uncertainOperation"),
    trackingValue("op-1", "confirm"),
  );
  assert.equal(
    page.calls.some((call) => call.url.endsWith("/pending-operation/op-1/result")),
    true,
  );

  releaseResult();
  await page.settle();

  assert.match(visibleText(page), /Operación confirmada/);
  assert.equal(page.elements("pending-card").hidden, true);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.storage.has("voicestock.uncertainOperation"), false);
  assert.equal(page.posts().length, 0);
});

test("a lost confirmation response keeps the durable result", async () => {
  const page = await loadPage({
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      confirm: async () => {
        throw new Error("response lost");
      },
      result: async () => jsonResponse(200, confirmedResult()),
    },
  });

  page.clickConfirm();
  await page.settle();

  assert.equal(page.posts().length, 1);
  assert.match(page.posts()[0].url, /\/op-1\/confirm$/);
  assert.equal(page.elements("pending-card").hidden, true);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.match(visibleText(page), /Operación confirmada/);
  assert.equal(visibleText(page).includes("Cola"), false);
  assert.equal(page.storage.has("voicestock.uncertainOperation"), false);
});

test("a 404 does not declare failure and retries the same id manually", async () => {
  const page = await loadPage({
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      confirm: async () => {
        throw new Error("response lost");
      },
      result: async () => jsonResponse(404, {
        status: "not_found",
        operation_id: "op-1",
      }),
    },
  });

  page.clickConfirm();
  await page.settle();

  assert.equal(page.posts().length, 1);
  assert.equal(page.elements("pending-card").hidden, false);
  assert.equal(page.elements("operation-notice").hidden, true);
  assert.equal(visibleText(page).includes("No se pudo confirmar"), false);
  assert.equal(page.elements("reconciliation-notice").textContent, RETRY_CONFIRM_MESSAGE);
  assert.equal(page.elements("reconciliation-notice").dataset.state, "retry");
  assert.equal(page.elements("confirm-button").disabled, false);
  assert.equal(page.elements("confirm-button").textContent, "Reintentar confirmación");
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(
    page.storage.get("voicestock.uncertainOperation"),
    trackingValue("op-1", "confirm"),
  );

  page.clickConfirm();
  await page.settle();

  assert.equal(page.posts().length, 2);
  assert.match(page.posts()[1].url, /\/op-1\/confirm$/);
  assert.equal(
    page.posts().every((call) => call.url.endsWith("/op-1/confirm")),
    true,
  );
});

test("a 404 without a pending operation keeps a queryable notice", async () => {
  const page = await loadPage({
    storedOperationId: "op-1",
    storedAction: "cancel",
    handlers: {
      result: async () => jsonResponse(404, {
        status: "not_found",
        operation_id: "op-1",
      }),
    },
  });

  const notice = page.elements("reconciliation-notice");
  assert.equal(page.elements("pending-card").hidden, true);
  assert.equal(page.elements("empty-state").hidden, false);
  assert.equal(notice.hidden, false);
  assert.equal(notice.dataset.state, "absent");
  assert.match(notice.textContent, /No se encontró un resultado registrado para op-1/);
  assert.match(notice.textContent, /sigue siendo incierto/);
  assert.match(notice.textContent, /se continuará consultando/);
  assert.match(notice.textContent, /ese mismo identificador/);
  assert.match(
    notice.textContent,
    /Dejar de seguir solo descarta el seguimiento local/,
  );
  assert.match(notice.textContent, /no modifica el stock ni resuelve la operación/);
  assert.equal(notice.textContent.includes("No se confirmó ni se canceló"), false);
  assert.equal(notice.textContent.includes("Operación confirmada"), false);
  assert.equal(notice.textContent.includes("Operación cancelada"), false);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(page.elements("dismiss-reconciliation").hidden, false);
  assert.equal(
    page.storage.get("voicestock.uncertainOperation"),
    trackingValue("op-1", "cancel"),
  );
  assert.equal(page.posts().length, 0);

  const queriesBefore = page.calls.filter((call) => call.url.includes("/result")).length;
  await page.refresh();
  await page.settle();
  const queriesAfter = page.calls.filter((call) => call.url.includes("/result")).length;
  assert.equal(queriesAfter > queriesBefore, true);
  assert.equal(notice.hidden, false);

  page.clickDismiss();
  await page.settle();
  assert.equal(page.storage.has("voicestock.uncertainOperation"), false);
  assert.equal(notice.hidden, true);
  assert.equal(page.elements("empty-state").hidden, false);
  assert.equal(page.posts().length, 0);
});

test("a lost cancellation stays on cancel through 503 and 404", async () => {
  let resultReads = 0;
  const page = await loadPage({
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      cancel: async () => {
        throw new Error("response lost");
      },
      result: async () => {
        resultReads += 1;
        if (resultReads < 3) {
          return jsonResponse(503, {
            status: "outcome_unknown",
            operation_id: "op-1",
          });
        }
        return jsonResponse(404, {
          status: "not_found",
          operation_id: "op-1",
        });
      },
    },
  });

  page.clickCancel();
  await page.settle();

  assert.equal(page.posts().length, 1);
  assert.match(page.posts()[0].url, /\/op-1\/cancel$/);
  assert.equal(page.elements("reconciliation-notice").dataset.state, "unknown");
  assert.equal(page.elements("reconciliation-notice").dataset.action, "cancel");
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(page.elements("confirm-button").textContent, "Confirmar");
  assert.equal(
    page.storage.get("voicestock.uncertainOperation"),
    trackingValue("op-1", "cancel"),
  );

  await page.refresh();
  await page.settle();

  assert.equal(page.elements("pending-card").hidden, false);
  assert.equal(page.elements("reconciliation-notice").dataset.state, "retry");
  assert.equal(page.elements("reconciliation-notice").textContent, RETRY_CANCEL_MESSAGE);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, false);
  assert.equal(page.elements("cancel-button").textContent, "Reintentar cancelación");
  assert.equal(page.posts().length, 1);

  page.clickConfirm();
  await page.settle();
  assert.equal(page.posts().length, 1);

  page.clickCancel();
  await page.settle();
  assert.equal(page.posts().length, 2);
  assert.match(page.posts()[1].url, /\/op-1\/cancel$/);
  assert.equal(
    page.posts().every((call) => call.url.endsWith("/op-1/cancel")),
    true,
  );
});

test("a reload during an uncertain cancellation keeps the original action", async () => {
  let releaseResult = () => {};
  const resultGate = new Promise((resolve) => {
    releaseResult = resolve;
  });
  const page = await loadPage({
    storedOperationId: "op-1",
    storedAction: "cancel",
    settleInitial: false,
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      result: () => resultGate.then(() => jsonResponse(503, {
        status: "outcome_unknown",
        operation_id: "op-1",
      })),
    },
  });

  await page.waitFor(
    () => page.elements("reconciliation-notice").textContent === QUERY_MESSAGE,
  );
  assert.equal(page.elements("reconciliation-notice").dataset.action, "cancel");
  assert.equal(page.posts().length, 0);
  assert.equal(
    page.storage.get("voicestock.uncertainOperation"),
    trackingValue("op-1", "cancel"),
  );
  assert.equal(page.storage.get("voicestock.uncertainOperation").includes("Cola"), false);

  releaseResult();
  await page.settle();

  assert.equal(page.elements("pending-card").hidden, false);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(page.elements("reconciliation-notice").dataset.state, "unknown");
  assert.equal(page.elements("confirm-button").textContent, "Confirmar");
  assert.equal(page.posts().length, 0);
});

test("a stored result clears tracking even when the action differs", async () => {
  let resultReads = 0;
  const page = await loadPage({
    handlers: {
      status: () => cycleStatus({
        phase: "wait_confirmation",
        headline: "Operación pendiente de confirmación",
        detail: "",
        pending_operation: pendingOperation(),
      }),
      cancel: async () => {
        throw new Error("response lost");
      },
      result: async () => {
        resultReads += 1;
        if (resultReads < 3) {
          return jsonResponse(503, {
            status: "outcome_unknown",
            operation_id: "op-1",
          });
        }
        return jsonResponse(200, confirmedResult());
      },
    },
  });

  page.clickCancel();
  await page.settle();
  assert.equal(page.elements("reconciliation-notice").dataset.action, "cancel");
  assert.equal(page.posts().length, 1);

  page.routes.status = () => cycleStatus();
  await page.refresh();
  await page.settle();

  assert.match(visibleText(page), /Operación confirmada/);
  assert.equal(visibleText(page).includes("Operación cancelada"), false);
  assert.equal(page.elements("pending-card").hidden, true);
  assert.equal(page.elements("confirm-button").disabled, true);
  assert.equal(page.elements("cancel-button").disabled, true);
  assert.equal(page.storage.has("voicestock.uncertainOperation"), false);
  assert.equal(page.posts().length, 1);
});

test("invalid stored tracking is ignored", async () => {
  const page = await loadPage({
    storedRaw: JSON.stringify({
      operationId: "op-1",
      action: "confirm",
      product: "Cola",
      recognized_text: "sumá dos",
    }),
  });

  assert.equal(page.elements("reconciliation-notice").hidden, true);
  assert.equal(
    page.calls.some((call) => call.url.includes("/result")),
    false,
  );

  const rejected = await loadPage({
    storedRaw: JSON.stringify({ operationId: "op-1", action: "delete" }),
  });
  assert.equal(rejected.elements("reconciliation-notice").hidden, true);
  assert.equal(
    rejected.calls.some((call) => call.url.includes("/result")),
    false,
  );
});
