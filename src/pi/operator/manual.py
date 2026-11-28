"""Create manual inventory operations through the regular validator and flow."""

from pi.operation_contract import OperationValidator, ValidatedOperation
from pi.pending_operation import ManualOperationResult, PendingOperationFlow
from pi.product_catalog import ProductCatalog
from shared.operation_contract import CONTRACT_VERSION


class ManualOperationCreator:
    """Turn a selected catalog product into the shared pending confirmation."""

    def __init__(
        self,
        flow: PendingOperationFlow,
        validator: OperationValidator,
        catalog: ProductCatalog,
    ) -> None:
        self._flow = flow
        self._validator = validator
        self._catalog = catalog

    def create_manual_operation(
        self, product_id: str, operation: str, quantity: int, unit: str
    ) -> ManualOperationResult:
        """Validate catalog identity and offer one operation for confirmation."""
        product = self._catalog.get_product(product_id)
        if product is None:
            return ManualOperationResult("invalid_operation", "Producto desconocido.")

        payload = {
            "contract_version": CONTRACT_VERSION,
            "operations": [
                {
                    "operation": operation,
                    "product": {
                        "name": product.name,
                        "brand": product.brand,
                        "variant": product.variant,
                        "presentation": product.presentation,
                    },
                    "quantity": quantity,
                    "unit": unit,
                }
            ],
        }
        validated = self._validator.validate(payload)
        if not isinstance(validated, ValidatedOperation):
            return ManualOperationResult("invalid_operation", validated.detail)
        if validated.product_id != product_id:
            return ManualOperationResult(
                "invalid_operation", "El producto seleccionado cambió."
            )
        if not self._flow.try_create_manual_pending(validated):
            return ManualOperationResult("operation_in_progress")
        return ManualOperationResult("created")
