from fastapi import APIRouter, FastAPI

from app.core.errors import install_error_handlers
from app.core.messages import message

app = FastAPI(title="riwaq-api", docs_url="/api/docs", openapi_url="/api/openapi.json")
install_error_handlers(app)

v1 = APIRouter(prefix="/api/v1")


@v1.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "message": message("OK")}


app.include_router(v1)
