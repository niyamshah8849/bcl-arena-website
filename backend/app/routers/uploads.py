import os
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from ..auth import get_current_admin
from ..models import Admin
from vercel import blob

router = APIRouter(prefix="/api/admin/uploads", tags=["uploads"])

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "frontend" / "uploads"
ALLOWED = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


@router.post("/image")
async def upload_image(file: UploadFile = File(...), _: Admin = Depends(get_current_admin)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(status_code=400, detail="Only image files are allowed (.jpg, .png, .webp, .gif)")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image too large (max 5MB)")
    name = f"{uuid4().hex}{suffix}"

    if os.getenv("VERCEL") == "1":
        if not any(os.getenv(key) for key in ("BLOB_STORE_ID", "BLOB_READ_WRITE_TOKEN", "VERCEL_BLOB_READ_WRITE_TOKEN")):
            raise HTTPException(status_code=503, detail="Connect a Vercel Blob store to enable image uploads")
        uploaded = await blob.put_blob(
            f"uploads/{name}",
            data,
            access="public",
            content_type=file.content_type or "application/octet-stream",
        )
        return {"ok": True, "url": uploaded.url, "filename": file.filename}

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    dest = UPLOAD_DIR / name
    dest.write_bytes(data)
    return {"ok": True, "url": f"/uploads/{name}", "filename": file.filename}
