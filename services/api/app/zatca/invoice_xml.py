"""UBL 2.1 XML for simplified tax invoices and credit notes, the ZATCA hash, ECDSA/XAdES
signature and the phase-2 QR code (PRD 14.2).

Flow: build unsigned XML -> hash (canonicalized, without UBLExtensions, cac:Signature and the
QR reference) -> sign -> embed signature, cac:Signature and QR -> final XML.
Validation against the official ZATCA SDK is pending (owner downloads it from the portal)."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import cast
from zoneinfo import ZoneInfo

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from lxml import etree

NS = {
    None: "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "ext": "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2",
}
SIG_NS = {
    "sig": "urn:oasis:names:specification:ubl:schema:xsd:CommonSignatureComponents-2",
    "sac": "urn:oasis:names:specification:ubl:schema:xsd:SignatureAggregateComponents-2",
    "sbc": "urn:oasis:names:specification:ubl:schema:xsd:SignatureBasicComponents-2",
    "ds": "http://www.w3.org/2000/09/xmldsig#",
    "xades": "http://uri.etsi.org/01903/v1.3.2#",
}
# ZATCA's first previous-invoice-hash: base64 of the hex SHA-256 of "0".
INITIAL_PIH = base64.b64encode(hashlib.sha256(b"0").hexdigest().encode()).decode()
RIYADH = ZoneInfo("Asia/Riyadh")
# ZATCA payment means: 10 cash, 30 credit (sale «آجل»), 42 bank account, 48 bank card.
# «نقاط» (M12.1): UNTDID 4461 code 1, "instrument not defined".
PAYMENT_CODES = {
    "cash": "10",
    "card": "48",
    "transfer": "42",
    "credit": "30",
    "points": "1",
    "gift_card": "1",
}


def _q(prefix: str, name: str) -> str:
    uri = NS.get(prefix) if prefix in NS else SIG_NS[prefix]
    return f"{{{uri}}}{name}"


def _amount(halalas: int) -> str:
    return str((Decimal(halalas) / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


@dataclass
class DocLine:
    name: str
    qty_milli: int
    net: int
    vat: int
    gross: int
    tax_bp: int


@dataclass
class InvoiceDoc:
    number: str
    uuid: str
    issued_at: datetime
    kind: str  # simplified | credit_note
    seller_name: str
    vat_number: str
    cr_number: str | None
    address: str | None
    lines: list[DocLine]
    net: int
    vat: int
    gross: int
    icv: int
    pih: str
    payment_method: str = "cash"
    original_number: str | None = None
    reason: str | None = None
    extra: dict[str, str] = field(default_factory=dict)


def _sub(
    _parent: etree._Element, _prefix: str, _tag: str, _text: str | None = None, **attrs: str
) -> etree._Element:
    # Underscored parameters so XML attributes such as name="0200000" cannot collide.
    el = etree.SubElement(_parent, _q(_prefix, _tag), attrib=attrs)
    text = _text
    if text is not None:
        el.text = text
    return el


def build_unsigned(doc: InvoiceDoc) -> etree._Element:
    root = etree.Element(_q(None, "Invoice"), nsmap=NS)  # type: ignore[arg-type]
    local = doc.issued_at.astimezone(RIYADH)
    _sub(root, "cbc", "ProfileID", "reporting:1.0")
    _sub(root, "cbc", "ID", doc.number)
    _sub(root, "cbc", "UUID", doc.uuid)
    _sub(root, "cbc", "IssueDate", local.strftime("%Y-%m-%d"))
    _sub(root, "cbc", "IssueTime", local.strftime("%H:%M:%S"))
    code = "381" if doc.kind == "credit_note" else "388"
    _sub(root, "cbc", "InvoiceTypeCode", code, name="0200000")  # simplified
    _sub(root, "cbc", "DocumentCurrencyCode", "SAR")
    _sub(root, "cbc", "TaxCurrencyCode", "SAR")
    if doc.kind == "credit_note":
        ref = _sub(_sub(root, "cac", "BillingReference"), "cac", "InvoiceDocumentReference")
        _sub(ref, "cbc", "ID", doc.original_number or "")
    icv = _sub(root, "cac", "AdditionalDocumentReference")
    _sub(icv, "cbc", "ID", "ICV")
    _sub(icv, "cbc", "UUID", str(doc.icv))
    pih = _sub(root, "cac", "AdditionalDocumentReference")
    _sub(pih, "cbc", "ID", "PIH")
    _sub(
        _sub(pih, "cac", "Attachment"),
        "cbc",
        "EmbeddedDocumentBinaryObject",
        doc.pih,
        mimeCode="text/plain",
    )

    supplier = _sub(_sub(root, "cac", "AccountingSupplierParty"), "cac", "Party")
    if doc.cr_number:
        pid = _sub(supplier, "cac", "PartyIdentification")
        _sub(pid, "cbc", "ID", doc.cr_number, schemeID="CRN")
    addr = _sub(supplier, "cac", "PostalAddress")
    _sub(addr, "cbc", "StreetName", doc.address or doc.seller_name)
    _sub(addr, "cbc", "CityName", doc.extra.get("city", "الرياض"))
    _sub(_sub(addr, "cac", "Country"), "cbc", "IdentificationCode", "SA")
    tax_scheme = _sub(supplier, "cac", "PartyTaxScheme")
    _sub(tax_scheme, "cbc", "CompanyID", doc.vat_number)
    _sub(_sub(tax_scheme, "cac", "TaxScheme"), "cbc", "ID", "VAT")
    _sub(_sub(supplier, "cac", "PartyLegalEntity"), "cbc", "RegistrationName", doc.seller_name)
    _sub(root, "cac", "AccountingCustomerParty")

    means = _sub(root, "cac", "PaymentMeans")
    _sub(means, "cbc", "PaymentMeansCode", PAYMENT_CODES.get(doc.payment_method, "10"))
    if doc.kind == "credit_note":
        _sub(means, "cbc", "InstructionNote", doc.reason or "")

    total = _sub(root, "cac", "TaxTotal")
    _sub(total, "cbc", "TaxAmount", _amount(doc.vat), currencyID="SAR")
    detailed = _sub(root, "cac", "TaxTotal")
    _sub(detailed, "cbc", "TaxAmount", _amount(doc.vat), currencyID="SAR")
    for bp in sorted({line.tax_bp for line in doc.lines}, reverse=True):
        group = [line for line in doc.lines if line.tax_bp == bp]
        sub = _sub(detailed, "cac", "TaxSubtotal")
        _sub(sub, "cbc", "TaxableAmount", _amount(sum(g.net for g in group)), currencyID="SAR")
        _sub(sub, "cbc", "TaxAmount", _amount(sum(g.vat for g in group)), currencyID="SAR")
        _tax_category(sub, bp)

    money = _sub(root, "cac", "LegalMonetaryTotal")
    _sub(money, "cbc", "LineExtensionAmount", _amount(doc.net), currencyID="SAR")
    _sub(money, "cbc", "TaxExclusiveAmount", _amount(doc.net), currencyID="SAR")
    _sub(money, "cbc", "TaxInclusiveAmount", _amount(doc.gross), currencyID="SAR")
    _sub(money, "cbc", "PayableAmount", _amount(doc.gross), currencyID="SAR")

    for i, line in enumerate(doc.lines, start=1):
        el = _sub(root, "cac", "InvoiceLine")
        _sub(el, "cbc", "ID", str(i))
        _sub(el, "cbc", "InvoicedQuantity", str(Decimal(line.qty_milli) / 1000), unitCode="PCE")
        _sub(el, "cbc", "LineExtensionAmount", _amount(line.net), currencyID="SAR")
        lt = _sub(el, "cac", "TaxTotal")
        _sub(lt, "cbc", "TaxAmount", _amount(line.vat), currencyID="SAR")
        _sub(lt, "cbc", "RoundingAmount", _amount(line.gross), currencyID="SAR")
        item = _sub(el, "cac", "Item")
        _sub(item, "cbc", "Name", line.name)
        cat = _sub(item, "cac", "ClassifiedTaxCategory")
        _sub(cat, "cbc", "ID", "S" if line.tax_bp else "Z")
        _sub(cat, "cbc", "Percent", str(Decimal(line.tax_bp) / 100))
        _sub(_sub(cat, "cac", "TaxScheme"), "cbc", "ID", "VAT")
        unit_net = Decimal(line.net) / 100 / (Decimal(line.qty_milli) / 1000)
        price = _sub(el, "cac", "Price")
        _sub(
            price,
            "cbc",
            "PriceAmount",
            str(unit_net.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            currencyID="SAR",
        )
    return root


def _tax_category(parent: etree._Element, bp: int) -> None:
    cat = _sub(parent, "cac", "TaxCategory")
    _sub(cat, "cbc", "ID", "S" if bp else "Z")
    _sub(cat, "cbc", "Percent", str(Decimal(bp) / 100))
    # Zero-rated lines need the owner's real exemption reason per product (open item M5.9);
    # never invent one here.
    _sub(_sub(cat, "cac", "TaxScheme"), "cbc", "ID", "VAT")


# ----------------------------------------------------------------------------- hashing


def _strip_for_hash(root: etree._Element) -> etree._Element:
    copy = etree.fromstring(etree.tostring(root))
    for path in (
        "ext:UBLExtensions",
        "cac:Signature",
        "cac:AdditionalDocumentReference[cbc:ID='QR']",
    ):
        found = copy.xpath(path, namespaces={k: v for k, v in NS.items() if k})
        for el in found if isinstance(found, list) else []:
            if isinstance(el, etree._Element):
                copy.remove(el)
    return copy


def invoice_hash(root: etree._Element) -> str:
    canonical = etree.tostring(_strip_for_hash(root), method="c14n")
    return base64.b64encode(hashlib.sha256(canonical).digest()).decode()


def _hex_b64(data: bytes) -> str:
    return base64.b64encode(hashlib.sha256(data).hexdigest().encode()).decode()


# ----------------------------------------------------------------------------- signing


@dataclass(frozen=True)
class Signed:
    xml: str
    hash: str
    signature: str
    qr: str


def tlv(tag: int, value: bytes) -> bytes:
    if len(value) > 255:
        raise ValueError("TLV value too long")
    return bytes([tag, len(value)]) + value


def build_qr(doc: InvoiceDoc, invoice_hash_b64: str, signature_b64: str, cert_pem: str) -> str:
    cert = x509.load_pem_x509_certificate(cert_pem.encode())
    pub = cert.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    stamp = doc.issued_at.astimezone(RIYADH).strftime("%Y-%m-%dT%H:%M:%S")
    data = (
        tlv(1, doc.seller_name.encode())
        + tlv(2, doc.vat_number.encode())
        + tlv(3, stamp.encode())
        + tlv(4, _amount(doc.gross).encode())
        + tlv(5, _amount(doc.vat).encode())
        + tlv(6, invoice_hash_b64.encode())
        + tlv(7, signature_b64.encode())
        + tlv(8, pub)
        + tlv(9, cert.signature)
    )
    return base64.b64encode(data).decode()


def parse_qr(qr_b64: str) -> dict[int, bytes]:
    raw = base64.b64decode(qr_b64)
    out: dict[int, bytes] = {}
    i = 0
    while i < len(raw):
        tag, length = raw[i], raw[i + 1]
        out[tag] = raw[i + 2 : i + 2 + length]
        i += 2 + length
    return out


def sign(doc: InvoiceDoc, key: ec.EllipticCurvePrivateKey, cert_pem: str) -> Signed:
    root = build_unsigned(doc)
    digest_b64 = invoice_hash(root)
    signature = key.sign(base64.b64decode(digest_b64), ec.ECDSA(hashes.SHA256()))
    signature_b64 = base64.b64encode(signature).decode()
    cert = x509.load_pem_x509_certificate(cert_pem.encode())
    cert_b64 = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()
    signing_time = doc.issued_at.astimezone(RIYADH).strftime("%Y-%m-%dT%H:%M:%S")

    props = etree.Element(
        _q("xades", "SignedProperties"),
        Id="xadesSignedProperties",
        nsmap={"xades": SIG_NS["xades"], "ds": SIG_NS["ds"]},
    )
    sp = etree.SubElement(props, _q("xades", "SignedSignatureProperties"))
    etree.SubElement(sp, _q("xades", "SigningTime")).text = signing_time
    cert_ref = etree.SubElement(
        etree.SubElement(sp, _q("xades", "SigningCertificate")), _q("xades", "Cert")
    )
    cd = etree.SubElement(cert_ref, _q("xades", "CertDigest"))
    etree.SubElement(
        cd, _q("ds", "DigestMethod"), Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"
    )
    etree.SubElement(cd, _q("ds", "DigestValue")).text = _hex_b64(cert_b64.encode())
    serial = etree.SubElement(cert_ref, _q("xades", "IssuerSerial"))
    etree.SubElement(serial, _q("ds", "X509IssuerName")).text = cert.issuer.rfc4514_string()
    etree.SubElement(serial, _q("ds", "X509SerialNumber")).text = str(cert.serial_number)
    props_digest = _hex_b64(etree.tostring(props, method="c14n"))

    # UBLExtensions with the signature, inserted first
    exts = etree.Element(_q("ext", "UBLExtensions"))
    ext = etree.SubElement(
        etree.SubElement(exts, _q("ext", "UBLExtension")), _q("ext", "ExtensionURI")
    )
    ext.text = "urn:oasis:names:specification:ubl:dsig:enveloped:xades"
    content = etree.SubElement(ext.getparent(), _q("ext", "ExtensionContent"))  # type: ignore[arg-type]
    doc_sigs = etree.SubElement(
        content,
        _q("sig", "UBLDocumentSignatures"),
        nsmap={"sig": SIG_NS["sig"], "sac": SIG_NS["sac"], "sbc": SIG_NS["sbc"]},
    )
    sig_info = etree.SubElement(doc_sigs, _q("sac", "SignatureInformation"))
    etree.SubElement(
        sig_info, _q("cbc", "ID")
    ).text = "urn:oasis:names:specification:ubl:signature:1"
    etree.SubElement(
        sig_info, _q("sbc", "ReferencedSignatureID")
    ).text = "urn:oasis:names:specification:ubl:signature:Invoice"
    ds_sig = etree.SubElement(
        sig_info, _q("ds", "Signature"), Id="signature", nsmap={"ds": SIG_NS["ds"]}
    )
    signed_info = etree.SubElement(ds_sig, _q("ds", "SignedInfo"))
    etree.SubElement(
        signed_info,
        _q("ds", "CanonicalizationMethod"),
        Algorithm="http://www.w3.org/2006/12/xml-c14n11",
    )
    etree.SubElement(
        signed_info,
        _q("ds", "SignatureMethod"),
        Algorithm="http://www.w3.org/2001/04/xmldsig-more#ecdsa-sha256",
    )
    ref = etree.SubElement(signed_info, _q("ds", "Reference"), Id="invoiceSignedData", URI="")
    etree.SubElement(
        ref, _q("ds", "DigestMethod"), Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"
    )
    etree.SubElement(ref, _q("ds", "DigestValue")).text = digest_b64
    ref2 = etree.SubElement(
        signed_info,
        _q("ds", "Reference"),
        URI="#xadesSignedProperties",
        Type="http://www.w3.org/2000/09/xmldsig#SignatureProperties",
    )
    etree.SubElement(
        ref2, _q("ds", "DigestMethod"), Algorithm="http://www.w3.org/2001/04/xmlenc#sha256"
    )
    etree.SubElement(ref2, _q("ds", "DigestValue")).text = props_digest
    etree.SubElement(ds_sig, _q("ds", "SignatureValue")).text = signature_b64
    key_info = etree.SubElement(etree.SubElement(ds_sig, _q("ds", "KeyInfo")), _q("ds", "X509Data"))
    etree.SubElement(key_info, _q("ds", "X509Certificate")).text = cert_b64
    obj = etree.SubElement(ds_sig, _q("ds", "Object"))
    qp = etree.SubElement(
        obj,
        _q("xades", "QualifyingProperties"),
        Target="signature",
        nsmap={"xades": SIG_NS["xades"]},
    )
    qp.append(props)
    root.insert(0, exts)

    qr_b64 = build_qr(doc, digest_b64, signature_b64, cert_pem)
    qr_ref = etree.Element(_q("cac", "AdditionalDocumentReference"))
    _sub(qr_ref, "cbc", "ID", "QR")
    _sub(
        _sub(qr_ref, "cac", "Attachment"),
        "cbc",
        "EmbeddedDocumentBinaryObject",
        qr_b64,
        mimeCode="text/plain",
    )
    sig_el = etree.Element(_q("cac", "Signature"))
    _sub(sig_el, "cbc", "ID", "urn:oasis:names:specification:ubl:signature:Invoice")
    _sub(sig_el, "cbc", "SignatureMethod", "urn:oasis:names:specification:ubl:dsig:enveloped:xades")
    pih_ref = cast(
        etree._Element,
        root.xpath(
            "cac:AdditionalDocumentReference[cbc:ID='PIH']",
            namespaces={k: v for k, v in NS.items() if k},
        )[0],  # type: ignore[index]
    )
    pih_ref.addnext(qr_ref)
    qr_ref.addnext(sig_el)
    xml = etree.tostring(root, xml_declaration=True, encoding="UTF-8").decode()
    return Signed(xml=xml, hash=digest_b64, signature=signature_b64, qr=qr_b64)
