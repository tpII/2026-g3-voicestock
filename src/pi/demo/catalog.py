"""Read product identity fields for the local demo's catalog page."""

import sqlite3
from pathlib import Path

from pi.storage import connect

_SEARCH_ATTRIBUTES = ("name", "brand", "category", "variant", "presentation")


def _search_predicate(
    search: str | None,
    prefix: str = "",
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
            f"COALESCE({prefix}{attribute}, '') LIKE ? ESCAPE '\\'"
            for attribute in _SEARCH_ATTRIBUTES
        )
        clauses.append(f"({predicates})")
        parameters.extend([pattern(search)] * len(_SEARCH_ATTRIBUTES))
    for attribute in _SEARCH_ATTRIBUTES:
        value = (filters or {}).get(attribute)
        if value and value.strip():
            clauses.append(f"COALESCE({prefix}{attribute}, '') LIKE ? ESCAPE '\\'")
            parameters.append(pattern(value))
    return (" AND " + " AND ".join(clauses) if clauses else "", tuple(parameters))


def matching_product_ids(
    connection: sqlite3.Connection,
    search: str | None,
) -> set[str] | None:
    """Return product ids matching a literal search across display attributes."""
    predicate, parameters = _search_predicate(search)
    if not predicate:
        return None
    rows = connection.execute(
        f"SELECT product_id FROM catalog_products WHERE retired = 0{predicate}",
        parameters,
    ).fetchall()
    return {row[0] for row in rows}


class DemoCatalogReader:
    """Open a short-lived SQLite connection for each local demo catalog query."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path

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
        """Return active demo beverages matching an optional literal search."""
        connection = connect(self._database_path)
        try:
            predicate, parameters = _search_predicate(
                search,
                "product.",
                {
                    "name": name,
                    "brand": brand,
                    "category": category,
                    "variant": variant,
                    "presentation": presentation,
                },
            )
            query = """
                SELECT product.product_id, product.name, product.brand,
                       product.category, product.variant, product.presentation,
                       product.stock_unit
                FROM catalog_products AS product
                WHERE product.retired = 0
            """
            query += predicate
            query += (
                " ORDER BY product.category, product.brand, product.variant, "
                "product.presentation"
            )
            rows = connection.execute(query, parameters).fetchall()
        finally:
            connection.close()

        return [
            {
                "product_id": row[0],
                "name": row[1],
                "brand": row[2],
                "category": row[3],
                "variant": row[4],
                "presentation": row[5],
                "stock_unit": row[6],
            }
            for row in rows
        ]
