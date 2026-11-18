"""EGS (cashier device) identity for ZATCA phase 2 (PRD 14.2): secp256k1 key, CSR with the
ZATCA subject fields, and the private key encrypted at rest with the master key.

The real onboarding (portal OTP -> compliance CSID -> production CSID) needs the owner's
ZATCA credentials; until then the local simulator issues a self-signed test certificate."""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import os

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import NameOID, ObjectIdentifier

# ZATCA certificate template name extension (Microsoft certificateTemplateName OID).
TEMPLATE_OID = ObjectIdentifier("1.3.6.1.4.1.311.20.2")
UID_OID = ObjectIdentifier("0.9.2342.19200300.100.1.1")  # VAT number in the SAN dirName
REGISTERED_ADDRESS_OID = ObjectIdentifier("2.5.4.26")
BUSINESS_CATEGORY_OID = ObjectIdentifier("2.5.4.15")
TITLE_OID = ObjectIdentifier("2.5.4.12")
SERIAL_OID = ObjectIdentifier("2.5.4.4")  # surname attribute carries the EGS serial (SN)


def new_private_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256K1())


def _aes(master_key: str) -> AESGCM:
    return AESGCM(hashlib.sha256(master_key.encode()).digest())


def encrypt_private_key(key: ec.EllipticCurvePrivateKey, master_key: str) -> bytes:
    pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    nonce = os.urandom(12)
    return nonce + _aes(master_key).encrypt(nonce, pem, b"riwaq-egs")


def decrypt_private_key(blob: bytes, master_key: str) -> ec.EllipticCurvePrivateKey:
    pem = _aes(master_key).decrypt(blob[:12], blob[12:], b"riwaq-egs")
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, ec.EllipticCurvePrivateKey):
        raise ValueError("not an EC key")
    return key


def build_csr(
    key: ec.EllipticCurvePrivateKey,
    *,
    common_name: str,
    org: str,
    org_unit: str,
    vat_number: str,
    egs_serial: str,
    address: str,
    category: str,
    production: bool,
) -> str:
    template = "ZATCA-Code-Signing" if production else "PREZATCA-Code-Signing"
    san = x509.DirectoryName(
        x509.Name(
            [
                x509.NameAttribute(SERIAL_OID, egs_serial),
                x509.NameAttribute(UID_OID, vat_number),
                x509.NameAttribute(TITLE_OID, "0100"),  # simplified (B2C) invoices only
                x509.NameAttribute(REGISTERED_ADDRESS_OID, address),
                x509.NameAttribute(BUSINESS_CATEGORY_OID, category),
            ]
        )
    )
    csr = (
        x509.CertificateSigningRequestBuilder()
        .subject_name(
            x509.Name(
                [
                    x509.NameAttribute(NameOID.COUNTRY_NAME, "SA"),
                    x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, org_unit),
                    x509.NameAttribute(NameOID.ORGANIZATION_NAME, org),
                    x509.NameAttribute(NameOID.COMMON_NAME, common_name),
                ]
            )
        )
        .add_extension(
            x509.UnrecognizedExtension(TEMPLATE_OID, _der_printable(template)), critical=False
        )
        .add_extension(x509.SubjectAlternativeName([san]), critical=False)
        .sign(key, hashes.SHA256())
    )
    return csr.public_bytes(serialization.Encoding.PEM).decode()


def _der_printable(value: str) -> bytes:
    raw = value.encode()
    return bytes([0x13, len(raw)]) + raw  # DER PrintableString


def simulator_certificate(key: ec.EllipticCurvePrivateKey, common_name: str) -> str:
    """Self-signed test certificate standing in for a CSID (simulator only, never production)."""
    now = dt.datetime.now(dt.UTC)
    name = x509.Name(
        [
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "riwaq-simulator"),
        ]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=5))
        .not_valid_after(now + dt.timedelta(days=365))
        .sign(key, hashes.SHA256())
    )
    return cert.public_bytes(serialization.Encoding.PEM).decode()


def cert_body_b64(cert_pem: str) -> str:
    """Base64 DER without PEM armor (as ZATCA embeds it in X509Certificate)."""
    der = x509.load_pem_x509_certificate(cert_pem.encode()).public_bytes(serialization.Encoding.DER)
    return base64.b64encode(der).decode()
