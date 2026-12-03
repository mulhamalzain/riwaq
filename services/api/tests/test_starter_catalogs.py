"""M9.8b (PRD 11.1): every business type starts with 10-25 typical items at suggested prices,
in its own categories, so the cashier is usable on day one. The owner removes them in one tap."""

from __future__ import annotations

import pytest

from app.config_engine.templates import business_types, template_catalog

TYPES = sorted(business_types())


@pytest.mark.parametrize("business_type", TYPES)
def test_starter_catalog_size_and_shape(business_type: str) -> None:
    catalog = template_catalog(business_type)
    products = catalog.get("products", [])
    if business_type == "other":  # built from the owner's own choices (M9.6)
        assert products == []
        return
    assert 10 <= len(products) <= 25, (business_type, len(products))
    names = [p["name"] for p in products]
    assert len(set(names)) == len(names), business_type
    keys = {c["key"] for c in catalog.get("categories", [])}
    for p in products:
        assert p.get("category") in keys, (business_type, p["name"])
        assert 100 <= p["price"] <= 5_000_000 and p["price"] % 25 == 0, (business_type, p)
