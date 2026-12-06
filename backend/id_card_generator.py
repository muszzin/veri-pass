"""Printable Campus ID Card generator with embedded signed QR code."""

from __future__ import annotations

import hashlib
import hmac
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from backend.config import get_session_secret

try:
    import qrcode
except ImportError:  # pragma: no cover
    qrcode = None


def sign_qr_payload(student_id: str) -> str:
    clean_id = student_id.strip()
    sig = hmac.new(
        get_session_secret().encode("utf-8"),
        clean_id.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:12]
    return f"TCGID|{clean_id}|{sig}"


def verify_qr_payload(raw_text: str) -> tuple[bool, str | None, str]:
    """Validate scanned QR payload.

    Returns (is_authentic, parsed_student_id, status_label).
    Supports signed TCGID|<id>|<sig> payloads and plain student IDs.
    """
    text = (raw_text or "").strip()
    if not text:
        return False, None, "NO_QR"
    if text.startswith("TCGID|"):
        parts = text.split("|")
        if len(parts) != 3:
            return False, None, "INVALID_QR_FORMAT"
        _, sid, sig = parts
        expected = hmac.new(
            get_session_secret().encode("utf-8"),
            sid.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()[:12]
        if hmac.compare_digest(sig, expected):
            return True, sid, "VERIFIED_SIGNED_QR"
        return False, sid, "FORGED_QR_SIGNATURE"
    return True, text, "PLAIN_QR_ID"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def generate_id_card_image(
    student_id: str,
    name: str,
    department: str,
    role_type: str,
    face_image_path: Path,
    output_path: Path,
) -> str:
    """Create a printable 900x560 Campus ID card PNG with portrait + signed QR code."""
    w, h = 900, 560
    card = Image.new("RGB", (w, h), "#F8FAFC")
    draw = ImageDraw.Draw(card)

    # Top header band
    draw.rectangle((0, 0, w, 115), fill="#0F172A")
    draw.rectangle((0, 115, w, 125), fill="#2563EB")

    title_font = _load_font(34, bold=True)
    sub_font = _load_font(18, bold=False)
    label_font = _load_font(17, bold=True)
    val_font = _load_font(26, bold=True)
    small_font = _load_font(15, bold=False)

    draw.text((34, 24), "CAMPUS VERIFIED IDENTITY CARD", fill="#FFFFFF", font=title_font)
    draw.text((36, 72), "SMART ACCESS & ANTI-FORGERY SYSTEM", fill="#93C5FD", font=sub_font)

    # Portrait box on left
    photo_box = (36, 155, 296, 475)
    draw.rounded_rectangle(photo_box, radius=12, fill="#E2E8F0", outline="#CBD5E1", width=3)
    if face_image_path.exists():
        portrait = Image.open(face_image_path).convert("RGB")
        portrait = ImageOps.fit(portrait, (252, 312), method=Image.Resampling.LANCZOS)
        card.paste(portrait, (40, 159))

    # Identity details in middle
    draw.text((328, 165), "FULL NAME", fill="#64748B", font=label_font)
    draw.text((328, 190), name[:28], fill="#0F172A", font=val_font)

    draw.text((328, 250), "ID NUMBER", fill="#64748B", font=label_font)
    draw.text((328, 275), student_id, fill="#1D4ED8", font=val_font)

    draw.text((328, 335), "DEPARTMENT / UNIT", fill="#64748B", font=label_font)
    draw.text((328, 360), department or "General Campus", fill="#0F172A", font=val_font)

    draw.text((328, 420), "CATEGORY", fill="#64748B", font=label_font)
    draw.rounded_rectangle((328, 448, 480, 486), radius=8, fill="#DBEAFE", outline="#3B82F6", width=2)
    draw.text((346, 456), (role_type or "Student").upper(), fill="#1E40AF", font=label_font)

    # Signed QR Code on right
    qr_payload = sign_qr_payload(student_id)
    if qrcode is not None:
        qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=7, border=2)
        qr.add_data(qr_payload)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").convert("RGB")
        qr_img = qr_img.resize((200, 200), Image.Resampling.NEAREST)
        draw.rounded_rectangle((658, 170, 868, 380), radius=10, fill="#FFFFFF", outline="#CBD5E1", width=2)
        card.paste(qr_img, (663, 175))
        draw.text((682, 392), "SIGNED SECURITY QR", fill="#475569", font=small_font)

    # Bottom footer strip
    draw.rectangle((0, 515, w, h), fill="#0F172A")
    draw.text(
        (36, 526),
        f"Holder must match biometric portrait  |  ID: {student_id}",
        fill="#CBD5E1",
        font=small_font,
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    card.save(output_path, format="PNG")
    return qr_payload
