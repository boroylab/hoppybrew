"""Tests for the supplier product-import endpoints (import-csv / import-json).

These pin the shared upsert behavior so the two formats can't drift (#306) — in
particular that BOTH reconcile VAT-inclusive/exclusive price pairs (previously
only CSV did).
"""

import pytest
import io
import json

from Database.Models.Suppliers.supplier import ScrapingSupplier, SupplierProduct


def _make_supplier(db_session, name="Malt Co", currency="EUR"):
    supplier = ScrapingSupplier(
        name=name,
        website_url="https://example.test",
        country_code="SK",
        currency=currency,
    )
    db_session.add(supplier)
    db_session.commit()
    db_session.refresh(supplier)
    return supplier.id


def _csv_upload(client, supplier_id, csv_text):
    return client.post(
        f"/suppliers/{supplier_id}/import-csv",
        files={"file": ("products.csv", io.BytesIO(csv_text.encode()), "text/csv")},
    )


def _json_upload(client, supplier_id, payload):
    body = json.dumps(payload).encode()
    return client.post(
        f"/suppliers/{supplier_id}/import-json",
        files={"file": ("products.json", io.BytesIO(body), "application/json")},
    )


CSV_HEADER = "name,category,price,currency,url,sku\n"


def test_csv_import_creates_product(client, db_session):
    sid = _make_supplier(db_session)
    resp = _csv_upload(
        client, sid,
        CSV_HEADER + "Pale Malt,malts,1.50,EUR,https://x.test/pale,SKU1\n",
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["imported"] == 1 and body["updated"] == 0
    prod = db_session.query(SupplierProduct).filter_by(supplier_id=sid).one()
    assert prod.name == "Pale Malt"
    assert float(prod.price) == 1.50
    assert prod.external_product_id == "SKU1"


def test_json_import_creates_product(client, db_session):
    sid = _make_supplier(db_session)
    resp = _json_upload(client, sid, [
        {"name": "Cascade", "category": "hops", "price": 3.20,
         "currency": "EUR", "url": "https://x.test/cascade", "sku": "H1"},
    ])
    assert resp.status_code == 200, resp.text
    assert resp.json()["imported"] == 1
    prod = db_session.query(SupplierProduct).filter_by(supplier_id=sid).one()
    assert prod.name == "Cascade" and float(prod.price) == 3.20


def test_import_missing_name_and_url_report_errors(client, db_session):
    sid = _make_supplier(db_session)
    resp = _csv_upload(
        client, sid,
        CSV_HEADER
        + ",malts,1.0,EUR,https://x.test/a,S1\n"       # missing name
        + "NoUrl,malts,1.0,EUR,,S2\n",                  # missing url
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["imported"] == 0
    assert body["total_errors"] == 2


def test_csv_second_import_updates_not_duplicates(client, db_session):
    sid = _make_supplier(db_session)
    _csv_upload(client, sid, CSV_HEADER + "Pale,malts,1.0,EUR,https://x.test/p,S1\n")
    resp = _csv_upload(client, sid, CSV_HEADER + "Pale,malts,1.0,EUR,https://x.test/p,S1\n")
    assert resp.json()["updated"] == 1 and resp.json()["imported"] == 0
    assert db_session.query(SupplierProduct).filter_by(supplier_id=sid).count() == 1


def _assert_vat_reconciled(db_session, sid):
    prod = db_session.query(SupplierProduct).filter_by(supplier_id=sid).one()
    # 1.00 (excl) and 1.20 (incl) in one file are within the 5–25% VAT band:
    # keep 1.20 as canonical and record both under product_data.pricing.
    assert float(prod.price) == 1.20
    pricing = (prod.product_data or {}).get("pricing")
    assert pricing and pricing["vat_included"] == 1.20 and pricing["vat_excluded"] == 1.00


ROW = "Pale,malts,{},EUR,https://x.test/p,S1\n"


@pytest.mark.parametrize("prices", [("1.00", "1.20"), ("1.20", "1.00")])
def test_csv_vat_pair_reconciliation(client, db_session, prices):
    sid = _make_supplier(db_session)
    _csv_upload(client, sid, CSV_HEADER + "".join(ROW.format(price) for price in prices))
    _assert_vat_reconciled(db_session, sid)


def test_json_vat_pair_reconciliation_matches_csv(client, db_session):
    """The drift #306 fixes: JSON must reconcile VAT pairs exactly like CSV."""
    sid = _make_supplier(db_session)
    _json_upload(client, sid, [
        {"name": "Pale", "category": "malts", "price": price,
         "currency": "EUR", "url": "https://x.test/p", "sku": "S1"}
        for price in (1.00, 1.20)
    ])
    _assert_vat_reconciled(db_session, sid)


def test_the_price_of_the_newest_file_counts(client, db_session):
    """10.00, 9.00 and 8.10 were three guesses at VAT, and 10.00 stayed (#270)."""
    sid = _make_supplier(db_session)
    _csv_upload(client, sid, CSV_HEADER + ROW.format("8.40") + ROW.format("10.00"))
    for price in ("9.00", "8.10", "9.70"):
        _csv_upload(client, sid, CSV_HEADER + ROW.format(price))
        db_session.expire_all()
        prod = db_session.query(SupplierProduct).filter_by(supplier_id=sid).one()
        assert float(prod.price) == float(price)
        assert "pricing" not in (prod.product_data or {})


def test_a_file_from_a_slovak_excel(client, db_session):
    """Semicolons, and a price that is none is said with its row (#278)."""
    sid = _make_supplier(db_session)
    body = _csv_upload(
        client, sid,
        "\ufeffname;category;price;currency;url;sku\r\n"
        "Žatecký;hops;12,50 €;EUR;https://x.test/z;H1\r\n"
        "Kolík;malts;na dotaz;EUR;https://x.test/k;M1\r\n",
    ).json()
    assert body["imported"] == 2
    assert body["errors"] == ['Row 3: Could not read the price "na dotaz" of "Kolík"']
    prices = {
        p.name: p.price and float(p.price)
        for p in db_session.query(SupplierProduct).filter_by(supplier_id=sid)
    }
    assert prices == {"Žatecký": 12.5, "Kolík": None}
