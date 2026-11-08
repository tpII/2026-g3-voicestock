const POLL_INTERVAL_MS = 1000;
const RETRY_INTERVAL_MS = 2000;

const connectionStatus = document.querySelector("#connection-status");
const connectionLabel = document.querySelector("#connection-label");
const navigationButtons = document.querySelectorAll(".nav-button");
const viewPanels = document.querySelectorAll(".view-panel");
const demoTools = document.querySelector("#demo-tools");
const generateDemoOrderButton = document.querySelector("#generate-demo-order");
const catalogLoading = document.querySelector("#catalog-loading");
const catalogError = document.querySelector("#catalog-error");
const catalogContent = document.querySelector("#catalog-content");
const catalogRows = document.querySelector("#catalog-rows");
const movementsLoading = document.querySelector("#movements-loading");
const movementsError = document.querySelector("#movements-error");
const movementsEmpty = document.querySelector("#movements-empty");
const movementsContent = document.querySelector("#movements-content");
const movementsRows = document.querySelector("#movements-rows");
const refreshMovementsButton = document.querySelector("#refresh-movements");
const loadingMessage = document.querySelector("#loading-message");
const systemMessage = document.querySelector("#system-message");
const pendingOperationMessage = document.querySelector("#pending-operation-message");
const emptyState = document.querySelector("#empty-state");
const idleHeadline = document.querySelector("#operation-title");
const idleDetail = document.querySelector("#idle-detail");
const operatorMessage = document.querySelector("#operator-message");
const activityState = document.querySelector("#activity-state");
const activityHeadline = document.querySelector("#activity-headline");
const activityDetail = document.querySelector("#activity-detail");
const pendingCard = document.querySelector("#pending-card");
const operationNotice = document.querySelector("#operation-notice");
const confirmationMessage = document.querySelector("#confirmation-message");
const fieldProduct = document.querySelector("#field-product");
const fieldOperation = document.querySelector("#field-operation");
const fieldQuantity = document.querySelector("#field-quantity");
const fieldUnit = document.querySelector("#field-unit");
const recognizedSection = document.querySelector("#recognized-section");
const recognizedText = document.querySelector("#recognized-text");
const cancelButton = document.querySelector("#cancel-button");
const confirmButton = document.querySelector("#confirm-button");
const feedback = document.querySelector("#feedback");

const state = {
  operation: null,
  snapshot: null,
  resolving: false,
  failureOperationId: null,
  pollDelayMs: POLL_INTERVAL_MS,
  demoEnabled: false,
  generatingDemo: false,
};

let queue = Promise.resolve();
let pollTimer = 0;
let feedbackTimer = 0;
let renderedSignature = "";

function enqueue(task) {
  const run = queue.then(task, task);
  queue = run.then(
    () => undefined,
    () => undefined,
  );
  return run;
}

function setConnection(kind, label) {
  if (
    connectionStatus.dataset.state === kind &&
    connectionLabel.textContent === label
  ) {
    return;
  }
  connectionStatus.dataset.state = kind;
  connectionLabel.textContent = label;
}

function hidePanels() {
  loadingMessage.hidden = true;
  systemMessage.hidden = true;
  pendingOperationMessage.hidden = true;
  emptyState.hidden = true;
  activityState.hidden = true;
}

function selectView(viewId) {
  for (const panel of viewPanels) {
    panel.hidden = panel.id !== viewId;
  }
  for (const button of navigationButtons) {
    if (button.dataset.view === viewId) {
      button.setAttribute("aria-current", "page");
    } else {
      button.removeAttribute("aria-current");
    }
  }
}

function updateDemoButton() {
  if (!state.demoEnabled) {
    return;
  }
  generateDemoOrderButton.disabled = Boolean(
    state.operation || state.resolving || state.generatingDemo,
  );
  generateDemoOrderButton.textContent = state.generatingDemo
    ? "Generando..."
    : "Generar pedido de prueba";
}

async function loadDemoMode() {
  try {
    const response = await fetch("/api/v1/demo-mode", { cache: "no-store" });
    if (!response.ok) {
      return;
    }
    const body = await readJson(response);
    state.demoEnabled = Boolean(body && body.enabled);
    demoTools.hidden = !state.demoEnabled;
    updateDemoButton();
    if (body && body.catalog_enabled) {
      await loadDemoCatalog();
    } else {
      catalogLoading.textContent = "No hay un catálogo conectado en esta instancia.";
    }
    if (body && body.movements_enabled) {
      refreshMovementsButton.hidden = false;
      await loadDemoMovements();
    } else {
      refreshMovementsButton.hidden = true;
      movementsLoading.textContent = "No hay un historial conectado en esta instancia.";
    }
  } catch {
    state.demoEnabled = false;
    demoTools.hidden = true;
    catalogLoading.textContent = "No se pudo consultar el catálogo.";
  }
}

async function loadDemoMovements() {
  movementsError.hidden = true;
  movementsEmpty.hidden = true;
  movementsContent.hidden = true;
  movementsLoading.hidden = false;
  movementsLoading.textContent = "Cargando movimientos…";
  try {
    const response = await fetch("/api/v1/demo/movements", { cache: "no-store" });
    if (!response.ok) {
      throw new Error("movement request failed");
    }
    const body = await readJson(response);
    const movements = body && Array.isArray(body.movements) ? body.movements : [];
    movementsRows.replaceChildren();
    for (const movement of movements) {
      const row = document.createElement("tr");
      const product = [
        movement.product,
        movement.brand,
        movement.variant,
        movement.presentation,
      ].filter(Boolean).join(" · ");
      const values = [
        product || movement.product_id,
        movement.delta > 0 ? "Ingreso" : "Egreso",
        `${movement.delta > 0 ? "+" : ""}${movement.delta} ${movement.unit === "unit" ? "unidades" : movement.unit}`,
        `${movement.quantity_after} ${movement.unit === "unit" ? "unidades" : movement.unit}`,
        movement.origin === "voice_operation" ? "Voz" : movement.origin,
        formatMovementDate(movement.recorded_at),
        movement.recognized_text || "—",
      ];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        row.append(cell);
      }
      movementsRows.append(row);
    }
    movementsLoading.hidden = true;
    movementsEmpty.hidden = movements.length !== 0;
    movementsContent.hidden = movements.length === 0;
  } catch {
    movementsLoading.hidden = true;
    movementsError.hidden = false;
    movementsError.textContent = "No se pudo cargar el historial. Usá Actualizar para reintentar.";
  }
}

function formatMovementDate(value) {
  const moment = new Date(value);
  if (Number.isNaN(moment.getTime())) {
    return value || "—";
  }
  return new Intl.DateTimeFormat("es-AR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(moment);
}

async function loadDemoCatalog() {
  catalogError.hidden = true;
  catalogLoading.hidden = false;
  catalogContent.hidden = true;
  try {
    const response = await fetch("/api/v1/demo/catalog", { cache: "no-store" });
    if (!response.ok) {
      throw new Error("catalog request failed");
    }
    const body = await readJson(response);
    const products = body && Array.isArray(body.products) ? body.products : [];
    catalogRows.replaceChildren();
    for (const product of products) {
      const row = document.createElement("tr");
      const values = [
        product.name,
        product.brand,
        product.category,
        product.variant,
        product.presentation,
        `${product.quantity} ${product.stock_unit === "unit" ? "unidades" : product.stock_unit}`,
      ];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value == null ? "—" : String(value);
        row.append(cell);
      }
      catalogRows.append(row);
    }
    catalogLoading.hidden = true;
    catalogContent.hidden = products.length === 0;
    if (products.length === 0) {
      catalogLoading.hidden = false;
      catalogLoading.textContent = "El catálogo no tiene productos.";
    }
  } catch {
    catalogLoading.hidden = true;
    catalogError.hidden = false;
    catalogError.textContent = "No se pudo cargar el catálogo. Recargá la página para reintentar.";
  }
}

function showFeedback(message) {
  feedback.hidden = false;
  feedback.textContent = message;
  window.clearTimeout(feedbackTimer);
  feedbackTimer = window.setTimeout(() => {
    feedback.hidden = true;
    feedback.textContent = "";
  }, 2800);
}

function showFailure(operationId) {
  state.failureOperationId = operationId;
  operationNotice.hidden = false;
  operationNotice.textContent =
    "No se pudo confirmar la operación.\n\nLa operación sigue pendiente.\nPodés intentar nuevamente.";
}

function clearFailure() {
  state.failureOperationId = null;
  operationNotice.hidden = true;
  operationNotice.textContent = "";
}

function setBusy(action) {
  cancelButton.disabled = true;
  confirmButton.disabled = true;
  if (action === "confirm") {
    confirmButton.textContent = "Confirmando...";
    return;
  }
  cancelButton.textContent = "Cancelando...";
}

function setIdleButtons() {
  cancelButton.disabled = false;
  confirmButton.disabled = false;
  cancelButton.textContent = "Cancelar";
  confirmButton.textContent = "Confirmar";
}

function renderLoading() {
  renderedSignature = "";
  hidePanels();
  pendingCard.hidden = true;
  loadingMessage.hidden = false;
  setConnection("connecting", "Conectando");
}

function renderIdle(status) {
  hidePanels();
  pendingCard.hidden = true;
  clearFailure();
  emptyState.hidden = false;
  idleHeadline.textContent = status.headline || "";
  idleDetail.textContent = status.detail || "";
  idleDetail.hidden = !status.detail;
  if (status.operator_message) {
    operatorMessage.hidden = false;
    operatorMessage.textContent = status.operator_message;
  } else {
    operatorMessage.hidden = true;
    operatorMessage.textContent = "";
  }
  state.operation = null;
  state.snapshot = null;
  updateDemoButton();
  setConnection("ready", "Listo");
  state.pollDelayMs = POLL_INTERVAL_MS;
}

function renderActivity(status) {
  hidePanels();
  pendingCard.hidden = true;
  clearFailure();
  activityState.hidden = false;
  activityHeadline.textContent = status.headline || "";
  activityDetail.textContent = status.detail || "";
  activityDetail.hidden = !status.detail;
  state.operation = null;
  state.snapshot = null;
  updateDemoButton();
  setConnection("ready", "Listo");
  state.pollDelayMs = POLL_INTERVAL_MS;
}

function renderNotReady() {
  renderedSignature = "";
  hidePanels();
  pendingCard.hidden = true;
  clearFailure();
  systemMessage.hidden = false;
  systemMessage.textContent =
    "VoiceStock todavía no está disponible.\nReintentando conexión...";
  state.operation = null;
  state.snapshot = null;
  updateDemoButton();
  setConnection("unavailable", "No disponible");
  state.pollDelayMs = RETRY_INTERVAL_MS;
}

function renderDisconnected() {
  renderedSignature = "";
  hidePanels();
  pendingCard.hidden = true;
  clearFailure();
  systemMessage.hidden = false;
  systemMessage.textContent = "No se pudo conectar. Reintentando...";
  state.operation = null;
  state.snapshot = null;
  updateDemoButton();
  setConnection("unavailable", "No disponible");
  state.pollDelayMs = RETRY_INTERVAL_MS;
}

function renderRecognizedText(text) {
  const value = typeof text === "string" ? text.trim() : "";
  recognizedText.textContent = value;
  recognizedSection.hidden = value === "";
}

function sameSnapshot(operation) {
  const current = state.snapshot;
  if (!current) {
    return false;
  }
  return (
    current.operation_id === operation.operation_id &&
    current.confirmation_message === operation.confirmation_message &&
    current.product === operation.product &&
    current.operation === operation.operation &&
    current.quantity === operation.quantity &&
    current.unit === operation.unit &&
    current.recognized_text === operation.recognized_text
  );
}

function renderPending(operation) {
  const failureStillApplies = state.failureOperationId === operation.operation_id;
  if (
    sameSnapshot(operation) &&
    !pendingCard.hidden &&
    !confirmButton.disabled &&
    (state.failureOperationId === null || failureStillApplies)
  ) {
    state.operation = { operation_id: operation.operation_id };
    return;
  }
  if (!failureStillApplies) {
    clearFailure();
  }
  hidePanels();
  pendingCard.hidden = false;
  pendingOperationMessage.hidden = false;
  if (failureStillApplies) {
    operationNotice.hidden = false;
  }
  confirmationMessage.textContent = operation.confirmation_message ?? "";
  fieldProduct.textContent = operation.product ?? "";
  fieldOperation.textContent = operation.operation ?? "";
  fieldQuantity.textContent =
    operation.quantity === undefined || operation.quantity === null
      ? ""
      : String(operation.quantity);
  fieldUnit.textContent = operation.unit ?? "";
  renderRecognizedText(operation.recognized_text);
  state.operation = { operation_id: operation.operation_id };
  state.snapshot = operation;
  updateDemoButton();
  if (!state.resolving) {
    setIdleButtons();
  }
  setConnection("ready", "Listo");
  state.pollDelayMs = POLL_INTERVAL_MS;
}

async function readJson(response) {
  if (response.status === 204) {
    return null;
  }
  const text = await response.text();
  if (!text) {
    return null;
  }
  return JSON.parse(text);
}

function cycleSignature(status) {
  return JSON.stringify({
    phase: status.phase,
    headline: status.headline,
    detail: status.detail,
    operator_message: status.operator_message || "",
    pending: status.pending_operation || null,
    failure: state.failureOperationId,
  });
}

function renderStatus(status) {
  const pending = status.pending_operation;
  const pendingId = pending && pending.operation_id;
  if (state.failureOperationId !== null && state.failureOperationId !== pendingId) {
    clearFailure();
  }
  const signature = cycleSignature(status);
  if (signature === renderedSignature) {
    return;
  }
  renderedSignature = signature;
  if (
    status.phase === "wait_confirmation" &&
    status.pending_operation &&
    status.pending_operation.operation_id
  ) {
    renderPending(status.pending_operation);
    return;
  }
  if (status.phase === "recording" || status.phase === "processing") {
    renderActivity(status);
    return;
  }
  if (status.phase === "idle") {
    renderIdle(status);
    return;
  }
  renderDisconnected();
}

async function fetchCycleStatus() {
  if (state.resolving) {
    return;
  }
  try {
    const response = await fetch("/api/v1/system-status", {
      headers: { Accept: "application/json" },
      cache: "no-store",
    });
    if (state.resolving) {
      return;
    }
    if (response.status === 200) {
      const body = await readJson(response);
      if (body && body.phase) {
        renderStatus(body);
        return;
      }
    }
    if (response.status === 503) {
      const body = await readJson(response);
      if (body && body.code === "application_not_ready") {
        renderNotReady();
        return;
      }
    }
    renderDisconnected();
  } catch {
    renderDisconnected();
  }
}

function applyResolution(status, body, action, operationId) {
  if (
    status === 200 &&
    body &&
    (body.status === "success" || body.status === "already_resolved")
  ) {
    clearFailure();
    showFeedback(action === "confirm" ? "Operación confirmada" : "Operación cancelada");
    return;
  }
  if (status === 409 && body && body.status === "stale_operation") {
    clearFailure();
    showFeedback("La operación cambió. Actualizando información...");
    return;
  }
  if (status === 409 && body && body.status === "conflict") {
    clearFailure();
    showFeedback("La operación ya fue resuelta.");
    return;
  }
  if (status === 503 && body && body.status === "execution_failed") {
    showFailure(operationId);
    return;
  }
  if (status === 503 && body && body.code === "application_not_ready") {
    renderNotReady();
  }
}

async function resolveOperation(action) {
  if (!state.operation || state.resolving) {
    return;
  }
  const operationId = state.operation.operation_id;
  state.resolving = true;
  setBusy(action);
  updateDemoButton();
  await enqueue(async () => {
    try {
      const response = await fetch(
        `/api/v1/pending-operation/${encodeURIComponent(operationId)}/${action}`,
        { method: "POST", cache: "no-store" },
      );
      const body = await readJson(response);
      applyResolution(response.status, body, action, operationId);
    } catch {
      renderDisconnected();
    } finally {
      state.resolving = false;
      updateDemoButton();
      await fetchCycleStatus();
      if (state.demoEnabled) {
        await loadDemoCatalog();
        if (action === "confirm") {
          await loadDemoMovements();
        }
      }
    }
  });
}

function scheduleNextPoll() {
  window.clearTimeout(pollTimer);
  pollTimer = window.setTimeout(() => {
    enqueue(async () => {
      try {
        await fetchCycleStatus();
      } finally {
        scheduleNextPoll();
      }
    });
  }, state.pollDelayMs);
}

confirmButton.addEventListener("click", () => {
  resolveOperation("confirm");
});

cancelButton.addEventListener("click", () => {
  resolveOperation("cancel");
});

generateDemoOrderButton.addEventListener("click", () => {
  if (!state.demoEnabled || state.resolving) {
    return;
  }
  state.generatingDemo = true;
  updateDemoButton();
  enqueue(async () => {
    try {
      const response = await fetch("/api/v1/demo-order", {
        method: "POST",
        cache: "no-store",
      });
      const body = await readJson(response);
      if (response.status === 201 && body && body.status === "created") {
        showFeedback("Pedido de prueba generado");
        await fetchCycleStatus();
      } else if (response.status === 409) {
        showFeedback("Ya hay una operación en curso o pendiente");
        await fetchCycleStatus();
      } else {
        showFeedback("No se pudo generar el pedido de prueba");
      }
    } catch {
      showFeedback("No se pudo conectar para generar el pedido");
    } finally {
      state.generatingDemo = false;
      updateDemoButton();
    }
  });
});

for (const button of navigationButtons) {
  button.addEventListener("click", () => {
    selectView(button.dataset.view);
    if (button.dataset.view === "movements-view" && state.demoEnabled) {
      enqueue(loadDemoMovements);
    }
  });
}

refreshMovementsButton.addEventListener("click", () => {
  enqueue(loadDemoMovements);
});

renderLoading();
enqueue(async () => {
  await loadDemoMode();
  await fetchCycleStatus();
  scheduleNextPoll();
});
