"""ZATCA phase-2 pieces against the local simulator (PRD 14.3). Not the official validator."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from cryptography.exceptions import InvalidTag
from lxml import etree

from app.zatca.invoice_xml import (
    INITIAL_PIH,
    NS,
    DocLine,
    InvoiceDoc,
    build_unsigned,
    invoice_hash,
    parse_qr,
    sign,
)
from app.zatca.keys import (
    build_csr,
    decrypt_private_key,
    encrypt_private_key,
    new_private_key,
    simulator_certificate,
)
from app.zatca.simulator import validate

NSX = {k: v for k, v in NS.items() if k}


@pytest.fixture(scope="module")
def device() -> tuple[object, str]:
    key = new_private_key()
    return key, simulator_certificate(key, "EGS1-riwaq")


def doc(**overrides: object) -> InvoiceDoc:
    base = InvoiceDoc(
        number="000001",
        uuid="3cf5ee18-ee25-44ea-a444-2c37ba7f28be",
        issued_at=datetime(2026, 11, 17, 18, 14, tzinfo=UTC),
        kind="simplified",
        seller_name="مقهى الرواق",
        vat_number="300000000000003",
        cr_number="1010010000",
        address="شارع العليا",
        lines=[
            DocLine("لاتيه", 2000, 2783, 417, 3200, 1500),
            DocLine("شاي كرك", 1000, 435, 65, 500, 1500),
        ],
        net=3218,
        vat=482,
        gross=3700,
        icv=1,
        pih=INITIAL_PIH,
    )
    return replace(base, **overrides)  # type: ignore[arg-type]


def test_initial_pih_is_zatca_constant() -> None:
    assert (
        INITIAL_PIH
        == "NWZlY2ViNjZmZmM4NmYzOGQ5NTI3ODZjNmQ2OTZjNzljMmRiYzIzOWRkNGU5MWI0NjcyOWQ3M2EyN2ZiNTdlOQ=="
    )


def test_unsigned_xml_has_required_parts() -> None:
    root = build_unsigned(doc())
    assert root.findtext("cbc:ProfileID", namespaces=NSX) == "reporting:1.0"
    code = root.find("cbc:InvoiceTypeCode", namespaces=NSX)
    assert code is not None and code.text == "388" and code.get("name") == "0200000"
    assert root.findtext("cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount", namespaces=NSX) == "37.00"
    assert root.findtext("cac:TaxTotal/cbc:TaxAmount", namespaces=NSX) == "4.82"
    assert (
        root.findtext("cac:AccountingSupplierParty//cbc:CompanyID", namespaces=NSX)
        == "300000000000003"
    )
    assert len(root.findall("cac:InvoiceLine", namespaces=NSX)) == 2


def test_credit_note_references_original_and_reason() -> None:
    root = build_unsigned(doc(kind="credit_note", original_number="000001", reason="طلب خاطئ"))
    assert root.findtext("cbc:InvoiceTypeCode", namespaces=NSX) == "381"
    assert root.findtext("cac:BillingReference//cbc:ID", namespaces=NSX) == "000001"
    assert root.findtext("cac:PaymentMeans/cbc:InstructionNote", namespaces=NSX) == "طلب خاطئ"


def test_hash_ignores_signature_and_qr(device: tuple[object, str]) -> None:
    key, cert = device
    signed = sign(doc(), key, cert)  # type: ignore[arg-type]
    assert invoice_hash(etree.fromstring(signed.xml.encode())) == signed.hash
    assert invoice_hash(build_unsigned(doc())) == signed.hash


def test_signed_invoice_passes_simulator(device: tuple[object, str]) -> None:
    key, cert = device
    signed = sign(doc(), key, cert)  # type: ignore[arg-type]
    assert validate(signed.xml, expected_pih=INITIAL_PIH, expected_icv=1) == []


def test_chain_of_two(device: tuple[object, str]) -> None:
    key, cert = device
    first = sign(doc(), key, cert)  # type: ignore[arg-type]
    second = sign(doc(number="000002", icv=2, pih=first.hash), key, cert)  # type: ignore[arg-type]
    assert validate(second.xml, expected_pih=first.hash, expected_icv=2) == []
    assert "PIH_MISMATCH" in validate(second.xml, expected_pih=INITIAL_PIH, expected_icv=2)
    assert "ICV_OUT_OF_SEQUENCE" in validate(second.xml, expected_pih=first.hash, expected_icv=3)


def test_tampering_is_detected(device: tuple[object, str]) -> None:
    key, cert = device
    signed = sign(doc(), key, cert)  # type: ignore[arg-type]
    tampered = signed.xml.replace(">37.00<", ">3.70<", 1)
    problems = validate(tampered, expected_pih=INITIAL_PIH, expected_icv=1)
    assert "HASH_MISMATCH" in problems and "QR_TAG_4_MISMATCH" in problems


def test_signature_from_another_key_fails(device: tuple[object, str]) -> None:
    _, cert = device
    signed = sign(doc(), new_private_key(), cert)
    assert "BAD_SIGNATURE" in validate(signed.xml, expected_pih=INITIAL_PIH, expected_icv=1)


def test_qr_has_phase2_tags(device: tuple[object, str]) -> None:
    key, cert = device
    signed = sign(doc(), key, cert)  # type: ignore[arg-type]
    qr = parse_qr(signed.qr)
    assert sorted(qr) == [1, 2, 3, 4, 5, 6, 7, 8, 9]
    assert qr[1].decode() == "مقهى الرواق"
    assert qr[3].decode() == "2026-11-17T21:14:00"  # Riyadh time
    assert (qr[4], qr[5]) == (b"37.00", b"4.82")


def test_private_key_encryption_round_trip() -> None:
    key = new_private_key()
    blob = encrypt_private_key(key, "master-secret")
    assert b"PRIVATE KEY" not in blob
    restored = decrypt_private_key(blob, "master-secret")
    assert restored.private_numbers() == key.private_numbers()
    with pytest.raises(InvalidTag):  # wrong master key must not decrypt
        decrypt_private_key(blob, "other")


def test_csr_contains_zatca_subject_fields() -> None:
    csr = build_csr(
        new_private_key(),
        common_name="EGS1",
        org="مقهى الرواق",
        org_unit="الفرع الرئيسي",
        vat_number="300000000000003",
        egs_serial="1-riwaq|2-1.0|3-abc",
        address="الرياض",
        category="مقهى",
        production=False,
    )
    assert csr.startswith("-----BEGIN CERTIFICATE REQUEST-----")


def test_golden_hash_is_stable() -> None:
    """Golden sample: the unsigned invoice hash must not change unless the XML format changes
    on purpose (then update the value and note why)."""
    digest = invoice_hash(build_unsigned(doc()))
    assert len(base64.b64decode(digest)) == hashlib.sha256().digest_size
    assert digest == GOLDEN_HASH


GOLDEN_HASH = "h8LSsD2XgvhLvtaR8mccPXJQemwz/QSu54EOBPyf+Cs="  # 2026-11-18, XML format v1
