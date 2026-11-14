"""Seed and read the isolated SQLite database used by the local web demo."""

import os
import sqlite3
from pathlib import Path

from pi.operation_contract import CatalogProduct
from pi.storage import open_database, transaction

DEMO_DATABASE_ENV = "VOICESTOCK_DEMO_DATABASE"
COCA_COLA_ZERO_ID = "coca-cola-zero-2l"
DEMO_DATABASE_PATH = Path(__file__).resolve().parents[3] / "var/demo/voicestock.sqlite3"

_BEVERAGES = (
    (
        "coca-cola-original-2l",
        "Coca-Cola Original 2 L",
        "Coca-Cola",
        "Original",
        "2 L",
        "Gaseosas",
        12,
    ),
    (
        COCA_COLA_ZERO_ID,
        "Coca-Cola Zero 2 L",
        "Coca-Cola",
        "Zero",
        "2 L",
        "Gaseosas",
        8,
    ),
    (
        "sprite-lima-limon-2l",
        "Sprite Lima-limón 2 L",
        "Sprite",
        "Lima-limón",
        "2 L",
        "Gaseosas",
        10,
    ),
    (
        "fanta-naranja-2l",
        "Fanta Naranja 2 L",
        "Fanta",
        "Naranja",
        "2 L",
        "Gaseosas",
        6,
    ),
    (
        "pepsi-black-2l",
        "Pepsi Black 2 L",
        "Pepsi",
        "Black",
        "2 L",
        "Gaseosas",
        5,
    ),
    (
        "villavicencio-sin-gas-1-5l",
        "Villavicencio Sin gas 1.5 L",
        "Villavicencio",
        "Sin gas",
        "1.5 L",
        "Agua",
        14,
    ),
    (
        "villavicencio-con-gas-1-5l",
        "Villavicencio Con gas 1.5 L",
        "Villavicencio",
        "Con gas",
        "1.5 L",
        "Agua",
        7,
    ),
    (
        "baggio-naranja-1l",
        "Baggio Naranja 1 L",
        "Baggio",
        "Naranja",
        "1 L",
        "Jugos",
        9,
    ),
)


def default_demo_database_path() -> Path:
    """Return a persistent path kept separate from VoiceStock's real database."""
    if configured := os.getenv(DEMO_DATABASE_ENV, "").strip():
        return Path(configured).expanduser()
    return DEMO_DATABASE_PATH


def open_demo_database(path: Path | None = None) -> sqlite3.Connection:
    """Migrate the demo database and seed beverages and starting stock."""
    connection = open_database(path or default_demo_database_path())
    try:
        with transaction(connection):
            for beverage in _BEVERAGES:
                (
                    product_id,
                    name,
                    brand,
                    variant,
                    presentation,
                    category,
                    quantity,
                ) = beverage
                connection.execute(
                    """
                    INSERT INTO catalog_products (
                        product_id, stock_unit, name, brand, category, variant,
                        presentation, retired
                    ) VALUES (?, 'unit', ?, ?, ?, ?, ?, 0)
                    ON CONFLICT(product_id) DO UPDATE SET
                        name = excluded.name,
                        brand = excluded.brand,
                        category = excluded.category,
                        variant = excluded.variant,
                        presentation = excluded.presentation,
                        retired = 0
                    """,
                    (product_id, name, brand, category, variant, presentation),
                )
                connection.execute(
                    """
                    INSERT OR IGNORE INTO inventory_stock (product_id, quantity, unit)
                    VALUES (?, ?, 'unit')
                    """,
                    (product_id, quantity),
                )
    except BaseException:
        connection.close()
        raise
    return connection


def load_demo_products(connection: sqlite3.Connection) -> tuple[CatalogProduct, ...]:
    """Read active product identity fields from the demo database."""
    rows = connection.execute(
        """
        SELECT product_id, name, brand, variant, presentation, stock_unit
        FROM catalog_products
        WHERE retired = 0 AND name IS NOT NULL
        ORDER BY product_id
        """
    ).fetchall()
    return tuple(
        CatalogProduct(
            product_id=row[0],
            name=row[1],
            brand=row[2],
            variant=row[3],
            presentation=row[4],
            units=(row[5],),
        )
        for row in rows
    )
