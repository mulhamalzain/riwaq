"""Validated input types whose errors map to fixed Arabic messages (PRD 7.6)."""

import re
from typing import Annotated

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError

_PHONE = re.compile(r"^05\d{8}$")
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _phone(value: str) -> str:
    # Accept Arabic-Indic digits, spaces and +966 / 966 prefixes; store as 05xxxxxxxx.
    v = value.translate(_ARABIC_DIGITS).replace(" ", "").replace("-", "")
    if v.startswith("+966"):
        v = "0" + v[4:]
    elif v.startswith("966"):
        v = "0" + v[3:]
    if not _PHONE.match(v):
        raise PydanticCustomError("phone", "invalid phone")
    return v


def _email(value: str) -> str:
    v = value.strip().lower()
    if len(v) > 254 or not _EMAIL.match(v):
        raise PydanticCustomError("email", "invalid email")
    return v


Phone = Annotated[str, AfterValidator(_phone)]
Email = Annotated[str, AfterValidator(_email)]
