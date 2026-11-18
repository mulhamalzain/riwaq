"""Local ZATCA simulator (PRD 14.3 `zatca_fake`): checks what we can check offline —
hash integrity, ECDSA signature against the certificate, PIH chain, ICV sequence, QR fields
consistent with the XML. It is NOT the official validator (schematron business rules)."""

from __future__ import annotations

import base64

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from lxml import etree

from app.zatca.invoice_xml import NS, SIG_NS, invoice_hash, parse_qr

_NS = {**{k: v for k, v in NS.items() if k}, **SIG_NS}


def _text(root: etree._Element, path: str) -> str:
    found = root.xpath(path, namespaces=_NS)
    if isinstance(found, list) and found and isinstance(found[0], etree._Element):
        return str(found[0].text or "")
    return ""


def validate(xml: str, *, expected_pih: str, expected_icv: int) -> list[str]:
    problems: list[str] = []
    root = etree.fromstring(xml.encode())
    digest = invoice_hash(root)
    signed_digest = _text(root, "//ds:Reference[@Id='invoiceSignedData']/ds:DigestValue")
    if digest != signed_digest:
        problems.append("HASH_MISMATCH")
    cert_b64 = _text(root, "//ds:X509Certificate")
    signature_b64 = _text(root, "//ds:SignatureValue")
    try:
        cert = x509.load_der_x509_certificate(base64.b64decode(cert_b64))
        pub = cert.public_key()
        if not isinstance(pub, ec.EllipticCurvePublicKey):
            raise TypeError
        pub.verify(
            base64.b64decode(signature_b64), base64.b64decode(digest), ec.ECDSA(hashes.SHA256())
        )
    except (InvalidSignature, ValueError, TypeError):
        problems.append("BAD_SIGNATURE")
    if (
        _text(
            root, "cac:AdditionalDocumentReference[cbc:ID='PIH']//cbc:EmbeddedDocumentBinaryObject"
        )
        != expected_pih
    ):
        problems.append("PIH_MISMATCH")
    if _text(root, "cac:AdditionalDocumentReference[cbc:ID='ICV']/cbc:UUID") != str(expected_icv):
        problems.append("ICV_OUT_OF_SEQUENCE")
    qr = parse_qr(
        _text(
            root, "cac:AdditionalDocumentReference[cbc:ID='QR']//cbc:EmbeddedDocumentBinaryObject"
        )
    )
    vat_total = _text(root, "cac:TaxTotal/cbc:TaxAmount")
    checks = {
        2: _text(root, "//cac:AccountingSupplierParty//cbc:CompanyID"),
        4: _text(root, "cac:LegalMonetaryTotal/cbc:TaxInclusiveAmount"),
        5: vat_total,
        6: digest,
        7: signature_b64,
    }
    for tag, value in checks.items():
        if qr.get(tag, b"").decode(errors="replace") != value:
            problems.append(f"QR_TAG_{tag}_MISMATCH")
    return problems
