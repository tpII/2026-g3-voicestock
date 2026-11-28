"""Read and resolve products from the Pi SQLite catalog."""

from contextlib import closing
from pathlib import Path

from pi.operation_contract import (
    CatalogProduct,
    ProductQuery,
    ProductResolution,
    match_products,
)
from pi.storage import connect

_SEARCH_ATTRIBUTES = ("name", "brand", "category", "variant", "presentation")
_PRODUCT_FIELDS = ("product_id", *_SEARCH_ATTRIBUTES, "stock_unit")
_SEARCH_COLUMNS = {
    attribute: "category.name" if attribute == "category" else f"product.{attribute}"
    for attribute in _SEARCH_ATTRIBUTES
}
_SELECT_PRODUCTS = """
    SELECT product.product_id, product.name, product.brand, category.name,
           product.variant, product.presentation, product.stock_unit
    FROM catalog_products AS product
    LEFT JOIN catalog_categories AS category USING (category_id)
"""


def _search_predicate(
    search: str | None,
    filters: dict[str, str | None] | None = None,
) -> tuple[str, tuple[str, ...]]:
    """Build a bound SQL predicate for literal product-attribute matching."""

    def pattern(value: str) -> str:
        escaped = (
            value.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        )
        return f"%{escaped}%"

    clauses: list[str] = []
    parameters: list[str] = []
    if search and search.strip():
        predicates = " OR ".join(
            f"COALESCE({_SEARCH_COLUMNS[attribute]}, '') LIKE ? ESCAPE '\\'"
            for attribute in _SEARCH_ATTRIBUTES
        )
        clauses.append(f"({predicates})")
        parameters.extend([pattern(search)] * len(_SEARCH_ATTRIBUTES))
    for attribute in _SEARCH_ATTRIBUTES:
        value = (filters or {}).get(attribute)
        if value and value.strip():
            clauses.append(
                f"COALESCE({_SEARCH_COLUMNS[attribute]}, '') LIKE ? ESCAPE '\\'"
            )
            parameters.append(pattern(value))
    return (" AND " + " AND ".join(clauses) if clauses else "", tuple(parameters))


class ProductCatalog:
    """Share the SQLite catalog between web queries and operation validation."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

    def resolve(self, query: ProductQuery) -> ProductResolution:
        """Identify a product using the shared operation contract rules."""
        return match_products(query, self._active_products())

    def get_product(self, product_id: str) -> CatalogProduct | None:
        """Return the active product selected by its catalog identifier."""
        return next(
            (
                product
                for product in self._active_products()
                if product.product_id == product_id
            ),
            None,
        )

    def get_products_by_ids(
        self, product_ids: tuple[str, ...]
    ) -> dict[str, dict[str, str | None]]:
        """Read catalog details for history, including retired products."""
        if not product_ids:
            return {}
        placeholders = ", ".join("?" for _ in product_ids)
        with closing(connect(self._database_path)) as connection:
            rows = connection.execute(
                f"{_SELECT_PRODUCTS} WHERE product.product_id IN ({placeholders})",
                product_ids,
            ).fetchall()
        return {row[0]: dict(zip(_PRODUCT_FIELDS, row, strict=True)) for row in rows}

    def _active_products(self) -> tuple[CatalogProduct, ...]:
        return tuple(
            CatalogProduct(
                product_id=row["product_id"],
                name=row["name"],
                brand=row["brand"],
                variant=row["variant"],
                presentation=row["presentation"],
                units=(row["stock_unit"],),
            )
            for row in self.list_products()
            if row["name"] is not None
        )

    def list_products(
        self,
        search: str | None = None,
        *,
        name: str | None = None,
        brand: str | None = None,
        category: str | None = None,
        variant: str | None = None,
        presentation: str | None = None,
    ) -> list[dict[str, str | None]]:
        """Return active products matching an optional literal search."""
        with closing(connect(self._database_path)) as connection:
            predicate, parameters = _search_predicate(
                search,
                {
                    "name": name,
                    "brand": brand,
                    "category": category,
                    "variant": variant,
                    "presentation": presentation,
                },
            )
            query = f"{_SELECT_PRODUCTS} WHERE product.retired = 0"
            query += predicate
            query += (
                " ORDER BY category.name, product.brand, product.variant, "
                "product.presentation, product.product_id"
            )
            rows = connection.execute(query, parameters).fetchall()

        return [dict(zip(_PRODUCT_FIELDS, row, strict=True)) for row in rows]
