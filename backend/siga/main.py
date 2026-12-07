from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from . import assets, audit, auth, conquests, dashboard, duplicates, history, imports, inbox, intelligence, intelligence_actions, intelligence_chat, profile, profile_activity, profile_security, reports, search, spreadsheets, stock, users
from .auth import DB
from .config import origin

app = FastAPI(title="SIGA", version="0.1.0", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"])
for module in (auth, conquests, assets, dashboard, history, duplicates, audit, imports, inbox, intelligence, intelligence_actions, intelligence_chat, profile, profile_activity, profile_security, reports, search, spreadsheets, stock, users):
    app.include_router(module.router, prefix="/api")


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, error: RequestValidationError):
    return JSONResponse(status_code=422, content={"detail": "Verifique os campos informados.",
        "campos": [".".join(map(str, entry["loc"][1:])) for entry in error.errors()]})


@app.get("/api/saude")
def health(db: DB):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "banco indisponível"})
    return {"status": "ok", "versao": "0.1.0"}
