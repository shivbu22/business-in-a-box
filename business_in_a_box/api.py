"""FastAPI wrapper over the same core as the CLI.

Run: uvicorn business_in_a_box.api:app --port 8790
"""
from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from .generate import generate_kit

app = FastAPI(title="Business-in-a-Box")

_DASHBOARD = os.path.join(
    os.path.dirname(__file__), "..", "web", "dashboard.html"
)


@app.get("/")
def dashboard():
    return FileResponse(os.path.normpath(_DASHBOARD), media_type="text/html")


class GenerateRequest(BaseModel):
    transcript: str = ""
    out: str = ""
    name: str = ""
    business_type: str = ""
    phone: str = ""
    city: str = ""
    hours: str = ""
    services: list[str] | str = ""


@app.get("/api/health")
def health():
    return {"ok": True, "service": "business-in-a-box"}


@app.post("/api/generate")
def generate(req: GenerateRequest):
    if not req.transcript or not req.transcript.strip():
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": "empty_transcript",
                     "detail": "empty_transcript"},
        )
    overrides = {
        k: v for k, v in {
            "name": req.name,
            "business_type": req.business_type,
            "phone": req.phone,
            "city": req.city,
            "hours": req.hours,
            "services": req.services,
        }.items() if v
    }
    out_dir = req.out or os.path.join("outputs", "business")
    try:
        result = generate_kit(req.transcript, out_dir,
                              overrides=overrides or None)
    except ValueError as exc:
        code = str(exc)
        return JSONResponse(
            status_code=400,
            content={"ok": False, "error": code, "detail": code},
        )
    return result
