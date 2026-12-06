"""FastAPI application for Fake ID Card Detector (Admin Portal + Scanner API + Web UI)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.adafruit_client import (
    push_scan_event_async,
    sync_enrolled_count_async,
    test_adafruit_connection,
)
from backend.auth import create_access_token, require_admin, require_user
from backend.config import (
    CARDS_DIR,
    DATA_DIR,
    FACES_DIR,
    FRONTEND_DIR,
    GENERATED_CARDS_DIR,
    ORG_RESET_KEY,
    SCANS_DIR,
    ensure_directories,
)
from backend.database import (
    change_user_password,
    clear_all_students,
    count_students,
    create_operator,
    delete_operator,
    delete_student,
    get_settings,
    get_student,
    get_user_by_username,
    init_db,
    insert_scan_log,
    list_operators,
    list_scan_logs,
    list_students,
    reset_admin_password,
    update_operator,
    update_settings,
    upsert_student,
    utc_now_iso,
    verify_password,
)
from backend.id_card_generator import generate_id_card_image, sign_qr_payload
from backend.verifier import verifier

app = FastAPI(
    title="Fake ID Card Detector",
    description="Real-time biometric face + ID card verification with Admin Portal, Raspberry Pi Scanner & Adafruit IO telemetry",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    ensure_directories()
    init_db()
    # Warm up OpenCV YuNet/SFace models on boot
    verifier.is_ready()


# ---------------------------------------------------------------------------
# Pydantic Request Models
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str
    password: str


class ResetAdminRequest(BaseModel):
    org_key: str
    new_password: str
    username: str = "admin"


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class CreateOperatorRequest(BaseModel):
    username: str
    password: str
    full_name: str = ""


class UpdateOperatorRequest(BaseModel):
    new_password: str | None = None
    is_active: bool | None = None
    full_name: str | None = None


class SettingsUpdateRequest(BaseModel):
    face_match_threshold: float | None = None
    card_to_live_threshold: float | None = None
    card_to_ref_threshold: float | None = None
    aio_enabled: bool | None = None
    aio_username: str | None = None
    aio_key: str | None = None
    aio_feed_prefix: str | None = None


class AdafruitTestRequest(BaseModel):
    aio_username: str
    aio_key: str
    aio_feed_prefix: str = "id-detector"


# ---------------------------------------------------------------------------
# Helper utilities
# ---------------------------------------------------------------------------
def _safe_stem(text: str) -> str:
    cleaned = "".join(c if c.isalnum() or c in "-_" else "_" for c in text.strip())
    return cleaned or "item"


def _to_media_url(path_str: str) -> str:
    if not path_str:
        return ""
    p = Path(path_str)
    try:
        rel = p.resolve().relative_to(DATA_DIR.resolve())
        return "/media/" + rel.as_posix()
    except Exception:
        return ""


def _serialize_student(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "student_id": row["student_id"],
        "name": row["name"],
        "department": row["department"],
        "role_type": row["role_type"],
        "face_image_url": _to_media_url(row.get("face_image_path", "")),
        "id_card_image_url": _to_media_url(row.get("id_card_image_path", "")),
        "generated_card_url": _to_media_url(row.get("generated_card_path", "")),
        "created_at": row["created_at"],
    }


def _save_bytes(directory: Path, filename: str, content: bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    target.write_bytes(content)
    return target


# ---------------------------------------------------------------------------
# Health & Status
# ---------------------------------------------------------------------------
@app.get("/api/health")
def health() -> dict[str, Any]:
    enrolled = count_students()
    return {
        "ok": True,
        "model_ready": verifier.is_ready(),
        "enrolled_count": enrolled,
        "has_data": enrolled > 0,
        "status_message": (
            f"{enrolled} student/staff record(s) enrolled and ready."
            if enrolled > 0
            else "No data enrolled yet. Admin must add students/staff first."
        ),
    }


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------
@app.post("/api/auth/login")
def login(body: LoginRequest) -> dict[str, Any]:
    user = get_user_by_username(body.username)
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username / Security ID or password.",
        )
    if not user["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated by the Administrator.",
        )
    token = create_access_token(user["username"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "username": user["username"],
            "role": user["role"],
            "full_name": user["full_name"],
        },
    }


@app.post("/api/auth/reset-admin")
def reset_admin(body: ResetAdminRequest) -> dict[str, Any]:
    if body.org_key.strip() != ORG_RESET_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Organization Administration Reset Key.",
        )
    if len(body.new_password) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be at least 4 characters.",
        )
    ok = reset_admin_password(body.new_password, body.username.strip() or "admin")
    if not ok:
        raise HTTPException(status_code=404, detail="Admin account not found.")
    return {"ok": True, "message": "Admin password has been reset successfully."}


@app.post("/api/auth/change-password")
def change_password(
    body: ChangePasswordRequest,
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    db_user = get_user_by_username(user["username"])
    if not db_user or not verify_password(body.current_password, db_user["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    if len(body.new_password) < 4:
        raise HTTPException(status_code=400, detail="New password must be at least 4 characters.")
    change_user_password(user["username"], body.new_password)
    return {"ok": True, "message": "Password updated successfully."}


@app.get("/api/auth/me")
def me(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    return {"user": user}


# ---------------------------------------------------------------------------
# Admin: Students / Staff Management
# ---------------------------------------------------------------------------
@app.get("/api/admin/students")
def admin_list_students(_: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    rows = list_students(include_embeddings=False)
    return {
        "count": len(rows),
        "has_data": len(rows) > 0,
        "students": [_serialize_student(r) for r in rows],
    }


@app.post("/api/admin/students")
async def admin_add_student(
    student_id: str = Form(...),
    name: str = Form(...),
    department: str = Form(""),
    role_type: str = Form("Student"),
    face_image: UploadFile = File(...),
    id_card_image: UploadFile | None = File(None),
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    clean_id = student_id.strip()
    clean_name = name.strip()
    if not clean_id or not clean_name:
        raise HTTPException(status_code=400, detail="Student ID and Name are required.")

    face_bytes = await face_image.read()
    face_img = verifier.decode_image(face_bytes)
    if face_img is None:
        raise HTTPException(status_code=400, detail="Invalid face photo uploaded.")

    face_emb, det_conf = verifier.extract_embedding_live(face_img)
    if face_emb is None:
        raise HTTPException(
            status_code=400,
            detail="No clear human face detected in the reference photo. Please upload a clear front-facing photo.",
        )

    stem = _safe_stem(clean_id)
    face_ext = Path(face_image.filename or "face.jpg").suffix or ".jpg"
    face_path = _save_bytes(FACES_DIR, f"{stem}_{int(time.time())}{face_ext}", face_bytes)

    card_path_str = ""
    card_emb: list[float] | None = None
    if id_card_image is not None and (id_card_image.filename or ""):
        card_bytes = await id_card_image.read()
        if card_bytes:
            card_img = verifier.decode_image(card_bytes)
            if card_img is None:
                raise HTTPException(status_code=400, detail="Invalid ID card image uploaded.")
            card_emb, _ = verifier.extract_embedding_from_card(card_img)
            card_ext = Path(id_card_image.filename or "card.jpg").suffix or ".jpg"
            card_path = _save_bytes(CARDS_DIR, f"{stem}_{int(time.time())}{card_ext}", card_bytes)
            card_path_str = str(card_path)

    # Always generate an official printable QR ID card PNG for testing/printing
    gen_card_path = GENERATED_CARDS_DIR / f"{stem}_card.png"
    qr_token = generate_id_card_image(
        student_id=clean_id,
        name=clean_name,
        department=department,
        role_type=role_type,
        face_image_path=face_path,
        output_path=gen_card_path,
    )
    if not qr_token:
        qr_token = sign_qr_payload(clean_id)

    saved = upsert_student(
        student_id=clean_id,
        name=clean_name,
        department=department,
        role_type=role_type,
        face_image_path=str(face_path),
        id_card_image_path=card_path_str,
        generated_card_path=str(gen_card_path),
        face_embedding=face_emb,
        card_face_embedding=card_emb,
        qr_token=qr_token,
    )
    total = count_students()
    sync_enrolled_count_async(total)
    return {
        "ok": True,
        "message": f"Enrolled {clean_name} ({clean_id}) with face confidence {det_conf:.2f}.",
        "student": _serialize_student(saved),
        "enrolled_count": total,
    }


@app.delete("/api/admin/students/{student_id}")
def admin_delete_student(
    student_id: str,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    removed = delete_student(student_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found.")
    for key in ("face_image_path", "id_card_image_path", "generated_card_path"):
        p = Path(removed.get(key) or "")
        if p.exists() and p.is_file():
            try:
                p.unlink()
            except OSError:
                pass
    total = count_students()
    sync_enrolled_count_async(total)
    return {
        "ok": True,
        "message": f"Removed student '{student_id}'.",
        "enrolled_count": total,
    }


@app.delete("/api/admin/students")
def admin_clear_students(_: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    removed_rows = clear_all_students()
    for row in removed_rows:
        for key in ("face_image_path", "id_card_image_path", "generated_card_path"):
            p = Path(row.get(key) or "")
            if p.exists() and p.is_file():
                try:
                    p.unlink()
                except OSError:
                    pass
    sync_enrolled_count_async(0)
    return {"ok": True, "message": f"Cleared {len(removed_rows)} record(s).", "enrolled_count": 0}


@app.get("/api/admin/students/{student_id}/id-card")
def download_generated_id_card(
    student_id: str,
    _: dict[str, Any] = Depends(require_admin),
) -> FileResponse:
    student = get_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found.")
    card_path = Path(student.get("generated_card_path") or "")
    if not card_path.exists():
        raise HTTPException(status_code=404, detail="Generated ID card file not found.")
    return FileResponse(
        path=str(card_path),
        media_type="image/png",
        filename=f"{_safe_stem(student_id)}_official_id_card.png",
    )


# ---------------------------------------------------------------------------
# Admin: Security / Operator Management
# ---------------------------------------------------------------------------
@app.get("/api/admin/operators")
def admin_list_operators(_: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    return {"operators": list_operators()}


@app.post("/api/admin/operators")
def admin_create_operator(
    body: CreateOperatorRequest,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    uname = body.username.strip()
    if not uname or len(body.password) < 4:
        raise HTTPException(
            status_code=400,
            detail="Security ID/username is required and password must be at least 4 characters.",
        )
    if get_user_by_username(uname):
        raise HTTPException(status_code=409, detail=f"User '{uname}' already exists.")
    op = create_operator(uname, body.password, body.full_name)
    return {"ok": True, "operator": op}


@app.patch("/api/admin/operators/{username}")
def admin_update_operator(
    username: str,
    body: UpdateOperatorRequest,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    if body.new_password is not None and len(body.new_password) < 4:
        raise HTTPException(status_code=400, detail="New password must be at least 4 characters.")
    op = update_operator(
        username,
        new_password=body.new_password,
        is_active=body.is_active,
        full_name=body.full_name,
    )
    if not op:
        raise HTTPException(status_code=404, detail="Security operator not found.")
    return {"ok": True, "operator": op}


@app.delete("/api/admin/operators/{username}")
def admin_delete_operator(
    username: str,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    if not delete_operator(username):
        raise HTTPException(status_code=404, detail="Security operator not found.")
    return {"ok": True, "message": f"Deleted operator '{username}'."}


# ---------------------------------------------------------------------------
# Admin: Logs, Threshold Settings & Adafruit IO
# ---------------------------------------------------------------------------
@app.get("/api/admin/logs")
def admin_logs(limit: int = 50, _: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    logs = list_scan_logs(limit=max(1, min(limit, 200)))
    for row in logs:
        row["live_snapshot_url"] = _to_media_url(row.get("live_snapshot_path", ""))
        row["card_snapshot_url"] = _to_media_url(row.get("card_snapshot_path", ""))
    return {"logs": logs}


@app.get("/api/admin/settings")
def admin_get_settings(_: dict[str, Any] = Depends(require_admin)) -> dict[str, Any]:
    settings = get_settings()
    return {
        "face_match_threshold": float(settings["face_match_threshold"]),
        "card_to_live_threshold": float(settings["card_to_live_threshold"]),
        "card_to_ref_threshold": float(settings["card_to_ref_threshold"]),
        "aio_enabled": settings["aio_enabled"].lower() == "true",
        "aio_username": settings["aio_username"],
        "aio_key_masked": (
            ("*" * max(0, len(settings["aio_key"]) - 4)) + settings["aio_key"][-4:]
            if settings["aio_key"]
            else ""
        ),
        "aio_has_key": bool(settings["aio_key"]),
        "aio_feed_prefix": settings["aio_feed_prefix"],
    }


@app.post("/api/admin/settings")
def admin_update_settings(
    body: SettingsUpdateRequest,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if body.face_match_threshold is not None:
        updates["face_match_threshold"] = str(max(0.2, min(0.85, body.face_match_threshold)))
    if body.card_to_live_threshold is not None:
        updates["card_to_live_threshold"] = str(max(0.2, min(0.85, body.card_to_live_threshold)))
    if body.card_to_ref_threshold is not None:
        updates["card_to_ref_threshold"] = str(max(0.2, min(0.85, body.card_to_ref_threshold)))
    if body.aio_enabled is not None:
        updates["aio_enabled"] = "true" if body.aio_enabled else "false"
    if body.aio_username is not None:
        updates["aio_username"] = body.aio_username.strip()
    if body.aio_key is not None and body.aio_key.strip():
        updates["aio_key"] = body.aio_key.strip()
    if body.aio_feed_prefix is not None:
        updates["aio_feed_prefix"] = body.aio_feed_prefix.strip() or "id-detector"

    update_settings(updates)
    return {"ok": True, "message": "Settings saved."}


@app.post("/api/admin/adafruit/test")
def admin_test_adafruit(
    body: AdafruitTestRequest,
    _: dict[str, Any] = Depends(require_admin),
) -> dict[str, Any]:
    key_to_use = body.aio_key.strip() or get_settings().get("aio_key", "")
    return test_adafruit_connection(body.aio_username, key_to_use, body.aio_feed_prefix)


# ---------------------------------------------------------------------------
# Security Scanner Endpoints (Operator or Admin)
# ---------------------------------------------------------------------------
@app.get("/api/scanner/status")
def scanner_status(user: dict[str, Any] = Depends(require_user)) -> dict[str, Any]:
    enrolled = count_students()
    return {
        "ok": True,
        "operator": user["username"],
        "role": user["role"],
        "enrolled_count": enrolled,
        "has_data": enrolled > 0,
        "model_ready": verifier.is_ready(),
        "message": (
            f"Scanner ready ({enrolled} student/staff enrolled)."
            if enrolled > 0
            else "NO DATA ENROLLED: Please ask Admin to add students/staff first."
        ),
    }


@app.post("/api/scanner/verify")
async def scanner_verify(
    live_image: UploadFile = File(...),
    id_card_image: UploadFile = File(...),
    claimed_student_id: str = Form(""),
    user: dict[str, Any] = Depends(require_user),
) -> dict[str, Any]:
    live_bytes = await live_image.read()
    card_bytes = await id_card_image.read()

    result = verifier.verify(
        live_image_bytes=live_bytes,
        id_card_bytes=card_bytes,
        claimed_student_id=claimed_student_id,
    )

    ts = int(time.time() * 1000)
    live_snap = _save_bytes(SCANS_DIR, f"live_{ts}.jpg", live_bytes) if live_bytes else ""
    card_snap = _save_bytes(SCANS_DIR, f"card_{ts}.jpg", card_bytes) if card_bytes else ""

    log_entry = {
        "operator_username": user["username"],
        "matched_student_id": result.get("student_id", ""),
        "matched_name": result.get("name", ""),
        "status": result["status"],
        "reason": result["reason"],
        "live_vs_ref_score": result["live_vs_ref_score"],
        "card_vs_ref_score": result["card_vs_ref_score"],
        "live_vs_card_score": result["live_vs_card_score"],
        "qr_verified": result["qr_verified"],
        "card_visual_score": result["card_visual_score"],
        "live_snapshot_path": str(live_snap),
        "card_snapshot_path": str(card_snap),
        "adafruit_synced": "pending",
        "created_at": utc_now_iso(),
    }
    log_id = insert_scan_log(log_entry)
    result["log_id"] = log_id
    result["operator"] = user["username"]

    push_scan_event_async(
        log_id,
        {**result, "operator_username": user["username"]},
        result.get("enrolled_count", 0),
    )
    return result


# ---------------------------------------------------------------------------
# Static Media & Frontend Serving
# ---------------------------------------------------------------------------
ensure_directories()
app.mount("/media", StaticFiles(directory=str(DATA_DIR)), name="media")

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/", response_class=HTMLResponse)
def serve_index() -> HTMLResponse:
    index_path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        return HTMLResponse("<h1>Frontend not found. Place files in frontend/</h1>", status_code=404)
    return HTMLResponse(index_path.read_text(encoding="utf-8"))
