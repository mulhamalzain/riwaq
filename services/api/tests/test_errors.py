from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from app.core.errors import AppError, install_error_handlers


class Item(BaseModel):
    name: str = Field(max_length=5)
    qty: int = Field(gt=0)


def make_client() -> TestClient:
    app = FastAPI()
    install_error_handlers(app)

    @app.post("/items")
    def create(item: Item) -> dict[str, str]:
        return {"name": item.name}

    @app.get("/boom")
    def boom() -> None:
        raise AppError("PERMISSION_DENIED", status_code=403)

    @app.get("/crash")
    def crash() -> None:
        raise RuntimeError("internal english detail must not leak")

    return TestClient(app, raise_server_exceptions=False)


def test_missing_field_is_arabic() -> None:
    res = make_client().post("/items", json={"qty": 1})
    assert res.status_code == 422
    body = res.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["fields"]["name"] == "هذا الحقل مطلوب."


def test_too_long_and_too_small_are_arabic() -> None:
    res = make_client().post("/items", json={"name": "abcdefgh", "qty": 0})
    fields = res.json()["fields"]
    assert fields["name"] == "النص أطول من المسموح (5 حرفًا)."
    assert fields["qty"] == "الرقم يجب أن يكون أكبر من 0."


def test_wrong_type_is_arabic() -> None:
    res = make_client().post("/items", json={"name": "a", "qty": "x"})
    assert res.json()["fields"]["qty"] == "القيمة غير صحيحة."


def test_app_error_uses_message_catalog() -> None:
    res = make_client().get("/boom")
    assert res.status_code == 403
    assert res.json() == {"code": "PERMISSION_DENIED", "message": "ليس لديك صلاحية لهذا الإجراء."}


def test_unexpected_error_is_generic_arabic() -> None:
    res = make_client().get("/crash")
    assert res.status_code == 500
    assert res.json()["message"] == "حدث خطأ غير متوقع. حاول مرة أخرى، وإن تكرر تواصل مع الدعم."
    assert "english" not in res.text
