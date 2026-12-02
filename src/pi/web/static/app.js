const POLL_INTERVAL_MS = 1000;
const RETRY_INTERVAL_MS = 2000;

const connectionStatus = document.querySelector("#connection-status");
const connectionLabel = document.querySelector("#connection-label");
const navigationButtons = document.querySelectorAll(".nav-button");
const viewPanels = document.querySelectorAll(".view-panel");
const demoTools = document.querySelector("#demo-tools");
const generateDemoOrderButton = document.querySelector("#generate-demo-order");
const manualOperationPanel = document.querySelector("#manual-operation-panel");
const manualOperationForm = document.querySelector("#manual-operation-form");
const manualProduct = document.querySelector("#manual-product");
const manualUnit = document.querySelector("#manual-unit");
const manualSubmit = document.querySelector("#manual-submit");
const manualOperationFeedback = document.querySelector("#manual-operation-feedback");
const catalogLoading = document.querySelector("#catalog-loading");
const catalogError = document.querySelector("#catalog-error");
const catalogContent = document.querySelector("#catalog-content");
const catalogRows = document.querySelector("#catalog-rows");
const catalogEmpty = document.querySelector("#catalog-empty");
const inventoryEmpty = document.querySelector("#inventory-empty");
const catalogFilters = document.querySelector("#catalog-filters");
const catalogSearch = document.querySelector("#catalog-search");
const stockMinimum = document.querySelector("#stock-minimum");
const stockMaximum = document.querySelector("#stock-maximum");
const refreshCatalogButton = document.querySelector("#refresh-catalog");
const movementsLoading = document.querySelector("#movements-loading");
const movementsError = document.querySelector("#movements-error");
const movementsEmpty = document.querySelector("#movements-empty");
const movementsContent = document.querySelector("#movements-content");
const movementsRows = document.querySelector("#movements-rows");
const refreshMovementsButton = document.querySelector("#refresh-movements");
const movementFilters = document.querySelector("#movement-filters");
const movementProduct = document.querySelector("#movement-product");
const loadingMessage = document.querySelector("#loading-message");
const systemMessage = document.querySelector("#system-message");
const pendingOperationMessage = document.querySelector("#pending-operation-message");
const pendingNavigation = document.querySelector("#pending-navigation");
const reviewPending = document.querySelector("#review-pending");
const operationView = document.querySelector("#operation-view");
const emptyState = document.querySelector("#empty-state");
const idleHeadline = document.querySelector("#operation-title");
const idleDetail = document.querySelector("#idle-detail");
const operatorMessage = document.querySelector("#operator-message");
const pipelineFailure = document.querySelector("#pipeline-failure");
const reconciliationNotice = document.querySelector("#reconciliation-notice");
const dismissReconciliationButton = document.querySelector("#dismiss-reconciliation");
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

const UNKNOWN_RESULT_MESSAGE =
  "No se pudo determinar el resultado. No confirmes ni canceles de nuevo hasta consultar el estado.";
const QUERY_IN_PROGRESS_MESSAGE =
  "Consultando el resultado guardado de esta operación.";
const RETRY_CONFIRM_MESSAGE =
  "El resultado todavía no está registrado. Podés reintentar la confirmación de esta misma operación.";
const RETRY_CANCEL_MESSAGE =
  "El resultado todavía no está registrado. Podés reintentar la cancelación de esta misma operación.";
const UNCERTAIN_OPERATION_KEY = "voicestock.uncertainOperation";

const state = {
  operation: null,
  phase: "idle",
  snapshot: null,
  resolving: false,
  failureOperationId: null,
  outcomeUnknownId: null,
  uncertainAction: null,
  reconciliation: null,
  resultMissing: false,
  conflictOperationId: null,
  terminalNotice: "",
  settledOperationId: null,
  pollDelayMs: POLL_INTERVAL_MS,
  demoEnabled: false,
  catalogEnabled: false,
  inventoryEnabled: false,
  movementsEnabled: false,
  manualOperationEnabled: false,
  movementProductOptionsLoaded: false,
  generatingDemo: false,
  creatingManual: false,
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

function formQuery(form) {
  const params = new URLSearchParams();
  for (const [key, value] of new FormData(form)) {
    const normalized = String(value).trim();
    if (normalized) {
      params.set(key, normalized);
    }
  }
  return params;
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
  pendingNavigation.hidden = true;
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
  updatePendingNavigation();
}

function updatePendingNavigation() {
  pendingNavigation.hidden = pendingCard.hidden || !operationView.hidden;
}

reviewPending.addEventListener("click", () => {
  selectView("operation-view");
  confirmationMessage.setAttribute("tabindex", "-1");
  confirmationMessage.focus();
});

function updateOperationControls() {
  const busy = Boolean(
    state.operation || state.resolving || state.generatingDemo ||
    state.creatingManual || state.phase !== "idle",
  );
  generateDemoOrderButton.disabled = busy;
  generateDemoOrderButton.textContent = state.generatingDemo
    ? "Generando..."
    : "Generar pedido de prueba";
  manualOperationPanel.hidden = !state.manualOperationEnabled || busy;
  manualSubmit.disabled = busy;
}

async function loadOperatorCapabilities() {
  try {
    const response = await fetch("/api/v1/operator/capabilities", { cache: "no-store" });
    if (!response.ok) {
      return;
    }
    const body = await readJson(response);
    state.demoEnabled = Boolean(body && body.enabled);
    state.catalogEnabled = Boolean(body && body.catalog_enabled);
    state.inventoryEnabled = Boolean(body && body.inventory_enabled);
    state.movementsEnabled = Boolean(body && body.movements_enabled);
    state.manualOperationEnabled = Boolean(body && body.manual_operation_enabled);
    demoTools.hidden = !state.demoEnabled;
    updateOperationControls();
    if (state.catalogEnabled) {
      refreshCatalogButton.hidden = false;
      await loadCatalog();
    } else {
      refreshCatalogButton.hidden = true;
      catalogLoading.textContent = "No hay un catálogo conectado en esta instancia.";
    }
    if (state.movementsEnabled) {
      refreshMovementsButton.hidden = false;
      await loadMovements();
    } else {
      refreshMovementsButton.hidden = true;
      movementsLoading.textContent = "No hay un historial conectado en esta instancia.";
    }
  } catch {
    state.demoEnabled = false;
    state.manualOperationEnabled = false;
    manualOperationPanel.hidden = true;
    demoTools.hidden = true;
    catalogLoading.textContent = "No se pudo consultar el catálogo.";
  }
}

async function loadMovements({ preserveCurrent = false } = {}) {
  const keepCurrentTable =
    preserveCurrent && !movementsContent.hidden && movementsRows.childElementCount > 0;
  movementsEmpty.hidden = true;
  movementsError.hidden = true;
  if (!keepCurrentTable) {
    movementsEmpty.hidden = true;
    movementsContent.hidden = true;
    movementsLoading.hidden = false;
    movementsLoading.textContent = "Cargando movimientos…";
  }
  const params = formQuery(movementFilters);
  const query = params.toString();
  const originalButtonText = refreshMovementsButton.textContent;
  refreshMovementsButton.disabled = true;
  if (keepCurrentTable) {
    refreshMovementsButton.textContent = "Actualizando…";
    movementsContent.setAttribute("aria-busy", "true");
  }
  try {
    const endpoint = query
      ? `/api/v1/operator/movements?${query}`
      : "/api/v1/operator/movements";
    const response = await fetch(endpoint, { cache: "no-store" });
    if (!response.ok) {
      throw new Error("movement request failed");
    }
    const body = await readJson(response);
    const movements = body && Array.isArray(body.movements) ? body.movements : [];
    const rows = document.createDocumentFragment();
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
        movement.origin === "voice_operation" ? "Voz" : movement.origin === "manual_adjustment" ? "Manual" : movement.origin,
        movement.operation_id || "—",
        formatMovementDate(movement.recorded_at),
        movement.recognized_text || "—",
      ];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = String(value);
        row.append(cell);
      }
      rows.append(row);
    }
    movementsRows.replaceChildren(rows);
    movementsLoading.hidden = true;
    movementsEmpty.hidden = movements.length !== 0;
    movementsContent.hidden = movements.length === 0;
    movementsEmpty.textContent = query
      ? "No hay movimientos que coincidan con esos filtros."
      : "No hay movimientos para mostrar.";
  } catch {
    if (!keepCurrentTable) {
      movementsLoading.hidden = true;
    }
    movementsError.hidden = false;
    movementsError.textContent = keepCurrentTable
      ? "No se pudo aplicar el filtro. Se conservan los resultados anteriores."
      : "No se pudo cargar el historial. Usá Actualizar para reintentar.";
  } finally {
    refreshMovementsButton.disabled = false;
    refreshMovementsButton.textContent = originalButtonText;
    movementsContent.removeAttribute("aria-busy");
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

async function loadCatalog({ preserveCurrent = false } = {}) {
  const keepCurrentTable =
    preserveCurrent && !catalogContent.hidden && catalogRows.childElementCount > 0;
  catalogError.hidden = true;
  catalogEmpty.hidden = true;
  inventoryEmpty.hidden = true;
  if (!keepCurrentTable) {
    catalogLoading.hidden = false;
    catalogContent.hidden = true;
  }
  const originalButtonText = refreshCatalogButton.textContent;
  refreshCatalogButton.disabled = true;
  if (keepCurrentTable) {
    refreshCatalogButton.textContent = "Actualizando…";
    catalogContent.setAttribute("aria-busy", "true");
  }
  try {
    const params = formQuery(catalogFilters);
    const catalogParams = new URLSearchParams();
    for (const key of ["name", "brand", "category", "variant", "presentation"]) {
      if (params.has(key)) catalogParams.set(key, params.get(key));
    }
    const catalogQuery = catalogParams.toString();
    const catalogEndpoint = catalogQuery
      ? `/api/v1/operator/catalog?${catalogQuery}`
      : "/api/v1/operator/catalog";
    const response = await fetch(catalogEndpoint, { cache: "no-store" });
    if (!response.ok) {
      throw new Error("catalog request failed");
    }
    const body = await readJson(response);
    let products = body && Array.isArray(body.products) ? body.products : [];
    if (!state.movementProductOptionsLoaded && !catalogParams.size) {
      updateMovementProductOptions(products);
    }
    const inventoryParams = new URLSearchParams();
    for (const key of ["minimum", "maximum"]) {
      if (params.has(key)) inventoryParams.set(key, params.get(key));
    }
    const inventoryResponse = state.inventoryEnabled
      ? await fetch(
          `/api/v1/operator/inventory${inventoryParams.size ? `?${inventoryParams}` : ""}`,
          { cache: "no-store" },
        )
      : null;
    if (inventoryResponse && !inventoryResponse.ok) {
      throw new Error("inventory request failed");
    }
    const inventoryBody = inventoryResponse ? await readJson(inventoryResponse) : null;
    const inventory = inventoryBody && Array.isArray(inventoryBody.inventory)
      ? inventoryBody.inventory
      : [];
    const stockByProduct = new Map(
      inventory.map((level) => [level.product_id, level]),
    );
    if (inventoryParams.size) {
      products = products.filter((product) => stockByProduct.has(product.product_id));
    }
    const rows = document.createDocumentFragment();
    for (const product of products) {
      const stock = stockByProduct.get(product.product_id);
      const row = document.createElement("tr");
      const values = [
        product.name,
        product.brand,
        product.category,
        product.variant,
        product.presentation,
        stock
          ? `${stock.quantity} ${stock.unit === "unit" ? "unidades" : stock.unit}`
          : "Sin stock inicializado",
      ];
      for (const value of values) {
        const cell = document.createElement("td");
        cell.textContent = value == null ? "—" : String(value);
        row.append(cell);
      }
      rows.append(row);
    }
    catalogRows.replaceChildren(rows);
    catalogLoading.hidden = true;
    catalogContent.hidden = products.length === 0;
    catalogEmpty.hidden = products.length !== 0;
    inventoryEmpty.hidden = !(
      products.length > 0 &&
      inventoryParams.size === 0 &&
      Array.isArray(inventoryBody?.inventory) &&
      inventory.length === 0
    );
    catalogEmpty.textContent = params.size
      ? "No hay productos que coincidan con esos filtros."
      : "El catálogo no tiene productos.";
  } catch {
    if (!keepCurrentTable) {
      catalogLoading.hidden = true;
    }
    catalogError.hidden = false;
    catalogError.textContent = keepCurrentTable
      ? "No se pudo actualizar. Se conservan los datos anteriores; podés reintentar."
      : "No se pudo cargar el catálogo. Usá Actualizar para reintentar.";
  } finally {
    refreshCatalogButton.disabled = false;
    refreshCatalogButton.textContent = originalButtonText;
    catalogContent.removeAttribute("aria-busy");
  }
}

function updateMovementProductOptions(products) {
  const options = document.createDocumentFragment();
  const allProducts = document.createElement("option");
  allProducts.value = "";
  allProducts.textContent = "Todos los productos";
  options.append(allProducts);
  for (const product of products) {
    const option = document.createElement("option");
    option.value = product.product_id;
    option.textContent = [
      product.name,
      product.brand,
      product.variant,
      product.presentation,
    ].filter(Boolean).join(" · ");
    options.append(option);
  }
  movementProduct.replaceChildren(options);
  const selectedProduct = manualProduct.value;
  const manualOptions = document.createDocumentFragment();
  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.textContent = "Seleccioná un producto";
  manualOptions.append(placeholder);
  for (const product of products) {
    const option = document.createElement("option");
    option.value = product.product_id;
    option.textContent = [
      product.name,
      product.brand,
      product.variant,
      product.presentation,
    ].filter(Boolean).join(" · ");
    option.dataset.unit = product.stock_unit || "unit";
    manualOptions.append(option);
  }
  manualProduct.replaceChildren(manualOptions);
  if (products.some((product) => product.product_id === selectedProduct)) {
    manualProduct.value = selectedProduct;
  }
  updateManualUnit();
  state.movementProductOptionsLoaded = true;
}

function updateManualUnit() {
  const productOption = manualProduct.selectedOptions[0];
  const unit = productOption?.dataset.unit || "unit";
  const option = document.createElement("option");
  option.value = unit;
  option.textContent = unit === "unit" ? "Unidades" : unit;
  manualUnit.replaceChildren(option);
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

function rejectionText(reason) {
  if (reason === "insufficient_stock") {
    return "No hay stock suficiente. La operación fue rechazada y el stock no cambió.";
  }
  return "La operación fue rechazada y el stock no cambió.";
}

function showFailure(operationId) {
  forgetUncertainOperation();
  state.failureOperationId = operationId;
  operationNotice.hidden = false;
  operationNotice.textContent =
    "No se pudo confirmar la operación.\n\nLa operación sigue pendiente.\nPodés intentar nuevamente.";
}

function chosenAction(action) {
  if (action === "confirm" || action === "cancel") {
    return action;
  }
  if (state.uncertainAction === "confirm" || state.uncertainAction === "cancel") {
    return state.uncertainAction;
  }
  return null;
}

function rememberUncertainOperation(operationId, action) {
  const chosen = chosenAction(action);
  if (!operationId || !chosen) {
    return;
  }
  state.outcomeUnknownId = operationId;
  state.uncertainAction = chosen;
  try {
    sessionStorage.setItem(
      UNCERTAIN_OPERATION_KEY,
      JSON.stringify({ operationId, action: chosen }),
    );
  } catch {
    // The id and action stay in memory when the browser refuses session storage.
  }
}

function hideReconciliationNotice() {
  reconciliationNotice.hidden = true;
  reconciliationNotice.textContent = "";
  reconciliationNotice.removeAttribute("data-state");
  reconciliationNotice.removeAttribute("data-action");
  dismissReconciliationButton.hidden = true;
}

function forgetUncertainOperation() {
  state.outcomeUnknownId = null;
  state.uncertainAction = null;
  state.reconciliation = null;
  state.resultMissing = false;
  hideReconciliationNotice();
  try {
    sessionStorage.removeItem(UNCERTAIN_OPERATION_KEY);
  } catch {
    // Nothing else was stored for this operation.
  }
}

function restoreUncertainOperation() {
  let raw = null;
  try {
    raw = sessionStorage.getItem(UNCERTAIN_OPERATION_KEY);
  } catch {
    return;
  }
  const recovered = readStoredUncertainOperation(raw);
  if (!recovered) {
    return;
  }
  state.outcomeUnknownId = recovered.operationId;
  state.uncertainAction = recovered.action;
  state.reconciliation = "unknown";
}

function readStoredUncertainOperation(raw) {
  if (typeof raw !== "string" || !raw.trim()) {
    return null;
  }
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return null;
  }
  const keys = Object.keys(parsed);
  const onlyTrackingFields = keys.length === 2
    && keys.includes("operationId")
    && keys.includes("action");
  if (!onlyTrackingFields) {
    return null;
  }
  const operationId = typeof parsed.operationId === "string"
    ? parsed.operationId.trim()
    : "";
  if (!operationId || (parsed.action !== "confirm" && parsed.action !== "cancel")) {
    return null;
  }
  return { operationId, action: parsed.action };
}

function reconciliationMessage() {
  if (!state.outcomeUnknownId || !state.reconciliation) {
    return "";
  }
  if (state.reconciliation === "querying") {
    return QUERY_IN_PROGRESS_MESSAGE;
  }
  if (state.reconciliation === "retry" && state.uncertainAction === "cancel") {
    return RETRY_CANCEL_MESSAGE;
  }
  if (state.reconciliation === "retry" && state.uncertainAction === "confirm") {
    return RETRY_CONFIRM_MESSAGE;
  }
  if (state.reconciliation === "absent") {
    return (
      `No se encontró un resultado registrado para ${state.outcomeUnknownId}. ` +
      "El resultado sigue siendo incierto y se continuará consultando " +
      "con ese mismo identificador. Dejar de seguir solo descarta el " +
      "seguimiento local: no modifica el stock ni resuelve la operación."
    );
  }
  return UNKNOWN_RESULT_MESSAGE;
}

function syncReconciliationNotice() {
  const message = reconciliationMessage();
  reconciliationNotice.hidden = message === "";
  reconciliationNotice.textContent = message;
  if (message) {
    reconciliationNotice.dataset.state = state.reconciliation;
    reconciliationNotice.dataset.action = state.uncertainAction || "";
  } else {
    reconciliationNotice.removeAttribute("data-state");
    reconciliationNotice.removeAttribute("data-action");
  }
  dismissReconciliationButton.hidden = state.reconciliation !== "absent";
  const samePending = Boolean(
    state.operation &&
    state.outcomeUnknownId &&
    state.operation.operation_id === state.outcomeUnknownId &&
    !pendingCard.hidden,
  );
  if (!samePending) {
    return;
  }
  cancelButton.disabled = true;
  confirmButton.disabled = true;
  cancelButton.textContent = "Cancelar";
  confirmButton.textContent = "Confirmar";
  if (state.reconciliation !== "retry") {
    return;
  }
  if (state.uncertainAction === "cancel") {
    cancelButton.disabled = false;
    cancelButton.textContent = "Reintentar cancelación";
    return;
  }
  if (state.uncertainAction === "confirm") {
    confirmButton.disabled = false;
    confirmButton.textContent = "Reintentar confirmación";
  }
}

function blockForUnknown(operationId, action) {
  clearFailure();
  rememberUncertainOperation(operationId, action);
  if (!state.outcomeUnknownId) {
    return;
  }
  state.resultMissing = false;
  state.reconciliation = "unknown";
  syncReconciliationNotice();
}

function alignReconciliation(pendingId) {
  if (!state.outcomeUnknownId || !state.resultMissing) {
    return;
  }
  if (state.reconciliation === "querying") {
    return;
  }
  state.reconciliation = pendingId === state.outcomeUnknownId ? "retry" : "absent";
}

function settleOperation(operationId, message) {
  state.settledOperationId = operationId;
  forgetUncertainOperation();
  clearFailure();
  if (message) {
    state.terminalNotice = message;
    showFeedback(message);
  }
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
  showPipelineFailure(null);
  hideReconciliationNotice();
  loadingMessage.hidden = false;
  setConnection("connecting", "Conectando");
}

function pipelineFailureOf(status) {
  const failure = status && status.failure;
  if (!failure || typeof failure.message !== "string" || failure.message === "") {
    return null;
  }
  return {
    category: typeof failure.category === "string" ? failure.category : "",
    message: failure.message,
  };
}

function showPipelineFailure(failure) {
  if (!failure) {
    pipelineFailure.hidden = true;
    pipelineFailure.textContent = "";
    pipelineFailure.removeAttribute("data-category");
    return;
  }
  pipelineFailure.hidden = false;
  pipelineFailure.dataset.category = failure.category;
  pipelineFailure.textContent = failure.message;
}

function hidePendingDetails() {
  confirmationMessage.textContent = "";
  fieldProduct.textContent = "";
  fieldOperation.textContent = "";
  fieldQuantity.textContent = "";
  fieldUnit.textContent = "";
  recognizedText.textContent = "";
  recognizedSection.hidden = true;
}

function renderIdle(status) {
  hidePanels();
  pendingCard.hidden = true;
  hidePendingDetails();
  clearFailure();
  emptyState.hidden = false;
  idleHeadline.textContent = status.headline || "";
  idleDetail.textContent = status.detail || "";
  idleDetail.hidden = !status.detail;
  const failure = pipelineFailureOf(status);
  showPipelineFailure(failure);
  const legacyNotice = failure ? "" : status.operator_message || state.terminalNotice;
  if (legacyNotice) {
    operatorMessage.hidden = false;
    operatorMessage.textContent = legacyNotice;
  } else {
    operatorMessage.hidden = true;
    operatorMessage.textContent = "";
  }
  confirmButton.disabled = true;
  cancelButton.disabled = true;
  confirmButton.textContent = "Confirmar";
  cancelButton.textContent = "Cancelar";
  state.operation = null;
  state.snapshot = null;
  syncReconciliationNotice();
  updateOperationControls();
  setConnection("ready", "Listo");
  state.pollDelayMs = POLL_INTERVAL_MS;
}

function renderActivity(status) {
  hidePanels();
  pendingCard.hidden = true;
  hidePendingDetails();
  clearFailure();
  showPipelineFailure(null);
  state.terminalNotice = "";
  state.settledOperationId = null;
  confirmButton.disabled = true;
  cancelButton.disabled = true;
  activityState.hidden = false;
  activityHeadline.textContent = status.headline || "";
  activityDetail.textContent = status.detail || "";
  activityDetail.hidden = !status.detail;
  state.operation = null;
  state.snapshot = null;
  syncReconciliationNotice();
  updateOperationControls();
  setConnection("ready", "Listo");
  state.pollDelayMs = POLL_INTERVAL_MS;
}

function renderNotReady() {
  renderedSignature = "";
  hidePanels();
  pendingCard.hidden = true;
  clearFailure();
  showPipelineFailure(null);
  hideReconciliationNotice();
  systemMessage.hidden = false;
  systemMessage.textContent =
    "VoiceStock todavía no está disponible.\nReintentando conexión...";
  state.operation = null;
  state.snapshot = null;
  updateOperationControls();
  setConnection("unavailable", "No disponible");
  state.pollDelayMs = RETRY_INTERVAL_MS;
}

function renderDisconnected() {
  renderedSignature = "";
  hidePanels();
  pendingCard.hidden = true;
  clearFailure();
  showPipelineFailure(null);
  hideReconciliationNotice();
  systemMessage.hidden = false;
  systemMessage.textContent = "No se pudo conectar. Reintentando...";
  state.operation = null;
  state.snapshot = null;
  updateOperationControls();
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
  const unknownStillApplies = state.outcomeUnknownId === operation.operation_id;
  const conflictStillApplies = state.conflictOperationId === operation.operation_id;
  if (
    sameSnapshot(operation) &&
    !pendingCard.hidden &&
    !confirmButton.disabled &&
    !unknownStillApplies &&
    !conflictStillApplies &&
    (state.failureOperationId === null || failureStillApplies)
  ) {
    state.operation = { operation_id: operation.operation_id };
    updateOperationControls();
    return;
  }
  if (!failureStillApplies && !unknownStillApplies) {
    clearFailure();
  }
  hidePanels();
  pendingCard.hidden = false;
  updatePendingNavigation();
  pendingOperationMessage.hidden = unknownStillApplies;
  showPipelineFailure(null);
  if (unknownStillApplies) {
    operationNotice.hidden = true;
    operationNotice.textContent = "";
  } else if (conflictStillApplies) {
    operationNotice.hidden = false;
    operationNotice.textContent =
      "No se aplicó porque ese identificador ya corresponde a otra operación. La operación sigue pendiente.";
  } else if (failureStillApplies) {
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
  updateOperationControls();
  if (unknownStillApplies) {
    syncReconciliationNotice();
  } else if (!state.resolving) {
    setIdleButtons();
    syncReconciliationNotice();
  }
  setConnection("ready", "Listo");
  state.pollDelayMs = POLL_INTERVAL_MS;
}

manualProduct.addEventListener("change", updateManualUnit);

manualOperationForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (
    !state.manualOperationEnabled || state.resolving || state.operation ||
    state.creatingManual
  ) {
    return;
  }
  const values = Object.fromEntries(new FormData(manualOperationForm));
  const quantity = Number(values.quantity);
  if (!Number.isSafeInteger(quantity) || quantity <= 0) {
    manualOperationFeedback.hidden = false;
    manualOperationFeedback.textContent = "Ingresá una cantidad entera mayor que cero.";
    return;
  }
  manualSubmit.disabled = true;
  state.creatingManual = true;
  updateOperationControls();
  manualOperationFeedback.hidden = true;
  enqueue(async () => {
    try {
      const response = await fetch("/api/v1/operator/manual-operation", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        cache: "no-store",
        body: JSON.stringify({
          product_id: values.product_id,
          operation: values.operation,
          quantity,
          unit: values.unit,
        }),
      });
      const body = await readJson(response);
      if (response.status === 201 && body?.status === "created") {
        showFeedback("Operación preparada para confirmar");
        await fetchCycleStatus();
      } else {
        manualOperationFeedback.hidden = false;
        manualOperationFeedback.textContent = body?.detail ||
          (response.status === 409
            ? "Ya hay una operación en curso o pendiente."
            : "No se pudo preparar la operación manual.");
        await fetchCycleStatus();
      }
    } catch {
      manualOperationFeedback.hidden = false;
      manualOperationFeedback.textContent = "No se pudo conectar para preparar la operación.";
    } finally {
      state.creatingManual = false;
      updateOperationControls();
    }
  });
});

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
    pipelineFailure: status.failure || null,
    failure: state.failureOperationId,
    unknown: state.outcomeUnknownId,
    action: state.uncertainAction,
    reconciliation: state.reconciliation,
    conflict: state.conflictOperationId,
    settled: state.settledOperationId,
    notice: state.terminalNotice,
  });
}

function renderStatus(status) {
  state.phase = status.phase;
  const pending = status.pending_operation;
  const pendingId = pending && pending.operation_id;
  if (
    pending &&
    state.settledOperationId &&
    pending.operation_id === state.settledOperationId
  ) {
    renderIdle({
      headline: "Listo para escuchar",
      detail: "Presioná el botón para hablar",
      operator_message: null,
    });
    return;
  }
  if (pending && state.settledOperationId && pending.operation_id !== state.settledOperationId) {
    state.settledOperationId = null;
  }
  if (state.failureOperationId !== null && state.failureOperationId !== pendingId) {
    clearFailure();
  }
  alignReconciliation(pendingId);
  if (state.conflictOperationId && state.conflictOperationId !== pendingId) {
    if (!pendingId) {
      state.terminalNotice = "La operación ya fue resuelta.";
      state.settledOperationId = state.conflictOperationId;
    }
    state.conflictOperationId = null;
  }
  const signature = cycleSignature(status);
  if (signature === renderedSignature) {
    syncReconciliationNotice();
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

async function readOperationResult(operationId) {
  const response = await fetch(
    `/api/v1/pending-operation/${encodeURIComponent(operationId)}/result`,
    { cache: "no-store" },
  );
  if (response.status === 404) {
    return null;
  }
  const body = await readJson(response);
  if (response.status === 503 && body && body.status === "outcome_unknown") {
    throw new Error("outcome unknown");
  }
  if (!response.ok || !body || !body.outcome) {
    throw new Error("result unavailable");
  }
  return body;
}

function applyStoredResult(body) {
  if (body.outcome === "rejected") {
    settleOperation(body.operation_id, rejectionText(body.reason));
    return;
  }
  if (body.outcome === "cancelled") {
    settleOperation(body.operation_id, "Operación cancelada");
    return;
  }
  if (body.outcome === "confirmed") {
    settleOperation(body.operation_id, "Operación confirmada");
    return;
  }
  blockForUnknown(body.operation_id);
}

async function recoverLostResponse(operationId, action) {
  rememberUncertainOperation(operationId, action);
  state.resultMissing = false;
  state.reconciliation = "querying";
  syncReconciliationNotice();
  try {
    const found = await readOperationResult(operationId);
    if (state.outcomeUnknownId !== operationId) {
      return;
    }
    if (found) {
      applyStoredResult(found);
      return;
    }
    state.resultMissing = true;
    state.reconciliation = "unresolved";
  } catch {
    if (state.outcomeUnknownId === operationId) {
      state.resultMissing = false;
      state.reconciliation = "unknown";
    }
  }
}

async function reconcileUnknownResult() {
  if (!state.outcomeUnknownId || state.resolving) {
    return;
  }
  const operationId = state.outcomeUnknownId;
  state.resultMissing = false;
  state.reconciliation = "querying";
  syncReconciliationNotice();
  try {
    const found = await readOperationResult(operationId);
    if (state.outcomeUnknownId !== operationId) {
      return;
    }
    if (found) {
      applyStoredResult(found);
      return;
    }
    state.resultMissing = true;
    state.reconciliation = "unresolved";
  } catch {
    if (state.outcomeUnknownId === operationId) {
      state.resultMissing = false;
      state.reconciliation = "unknown";
    }
  }
}

async function fetchCycleStatus() {
  if (state.resolving) {
    return;
  }
  await reconcileUnknownResult();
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
    const decided = body.resolved_action === "cancel" || body.resolved_action === "confirm"
      ? body.resolved_action
      : action;
    const message = decided === "cancel"
      ? "Operación cancelada"
      : "Operación confirmada";
    settleOperation(operationId, message);
    return;
  }
  if (status === 409 && body && body.status === "rejected") {
    settleOperation(operationId, rejectionText(body.reason));
    return;
  }
  if (status === 409 && body && body.status === "stale_operation") {
    clearFailure();
    showFeedback("La operación cambió. Actualizando información...");
    return;
  }
  if (status === 409 && body && body.status === "conflict") {
    state.conflictOperationId = operationId;
    return;
  }
  if (status === 503 && body && body.status === "outcome_unknown") {
    blockForUnknown(operationId, action);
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

function confirmationIsBlocked(action, operationId) {
  if (state.outcomeUnknownId !== operationId || !state.reconciliation) {
    return false;
  }
  if (state.reconciliation === "retry") {
    return action !== state.uncertainAction;
  }
  return true;
}

async function resolveOperation(action) {
  if (!state.operation || state.resolving) {
    return;
  }
  const operationId = state.operation.operation_id;
  if (confirmationIsBlocked(action, operationId)) {
    return;
  }
  state.resolving = true;
  setBusy(action);
  updateOperationControls();
  await enqueue(async () => {
    try {
      const response = await fetch(
        `/api/v1/pending-operation/${encodeURIComponent(operationId)}/${action}`,
        { method: "POST", cache: "no-store" },
      );
      const body = await readJson(response);
      applyResolution(response.status, body, action, operationId);
    } catch {
      await recoverLostResponse(operationId, action);
    } finally {
      state.resolving = false;
      updateOperationControls();
      await fetchCycleStatus();
      if (state.catalogEnabled) {
        await loadCatalog({ preserveCurrent: true });
      }
      if (action === "confirm" && state.movementsEnabled) {
        await loadMovements({ preserveCurrent: true });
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
  if (confirmButton.disabled) {
    return;
  }
  resolveOperation("confirm");
});

cancelButton.addEventListener("click", () => {
  if (cancelButton.disabled) {
    return;
  }
  resolveOperation("cancel");
});

dismissReconciliationButton.addEventListener("click", () => {
  if (dismissReconciliationButton.hidden) {
    return;
  }
  forgetUncertainOperation();
  renderedSignature = "";
  enqueue(() => fetchCycleStatus());
});

generateDemoOrderButton.addEventListener("click", () => {
  if (!state.demoEnabled || state.resolving) {
    return;
  }
  state.generatingDemo = true;
  updateOperationControls();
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
      updateOperationControls();
    }
  });
});

for (const button of navigationButtons) {
  button.addEventListener("click", () => {
    selectView(button.dataset.view);
    if (button.dataset.view === "catalog-view" && state.catalogEnabled) {
      enqueue(() => loadCatalog({ preserveCurrent: true }));
    }
    if (button.dataset.view === "movements-view" && state.movementsEnabled) {
      enqueue(() => loadMovements({ preserveCurrent: true }));
    }
  });
}

refreshCatalogButton.addEventListener("click", () => {
  enqueue(() => loadCatalog({ preserveCurrent: true }));
});

refreshMovementsButton.addEventListener("click", () => {
  enqueue(() => loadMovements({ preserveCurrent: true }));
});

catalogFilters.addEventListener("submit", (event) => {
  event.preventDefault();
  enqueue(() => loadCatalog({ preserveCurrent: true }));
});

catalogFilters.addEventListener("reset", () => {
  window.setTimeout(() => {
    enqueue(() => loadCatalog({ preserveCurrent: true }));
  }, 0);
});

movementFilters.addEventListener("submit", (event) => {
  event.preventDefault();
  enqueue(() => loadMovements({ preserveCurrent: true }));
});

movementFilters.addEventListener("reset", () => {
  window.setTimeout(() => {
    enqueue(() => loadMovements({ preserveCurrent: true }));
  }, 0);
});

renderLoading();
restoreUncertainOperation();
enqueue(async () => {
  await loadOperatorCapabilities();
  await fetchCycleStatus();
  scheduleNextPoll();
});
