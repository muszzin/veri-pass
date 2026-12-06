"""Generate a clean, high-resolution System Block Diagram PNG for the Fake ID Card Detector."""

from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont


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


def _box(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    fill: str,
    outline: str,
    radius: int = 14,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def _centered_text(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], y: int, text: str, font, fill: str) -> None:
    x1, _, x2, _ = box
    bb = draw.textbbox((0, 0), text, font=font)
    tw = bb[2] - bb[0]
    draw.text(((x1 + x2 - tw) // 2, y), text, font=font, fill=fill)


def _arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: str,
    label: str = "",
    font=None,
    label_offset: tuple[int, int] = (0, 0),
    bidir: bool = False,
) -> None:
    draw.line([start, end], fill=color, width=3)

    def _head(p_from: tuple[int, int], p_to: tuple[int, int]) -> None:
        ang = math.atan2(p_to[1] - p_from[1], p_to[0] - p_from[0])
        hl = 11
        a1 = (p_to[0] - hl * math.cos(ang - math.pi / 6), p_to[1] - hl * math.sin(ang - math.pi / 6))
        a2 = (p_to[0] - hl * math.cos(ang + math.pi / 6), p_to[1] - hl * math.sin(ang + math.pi / 6))
        draw.polygon([p_to, a1, a2], fill=color)

    _head(start, end)
    if bidir:
        _head(end, start)

    if label and font:
        mx = (start[0] + end[0]) // 2 + label_offset[0]
        my = (start[1] + end[1]) // 2 + label_offset[1]
        bb = draw.textbbox((0, 0), label, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.rounded_rectangle(
            (mx - tw // 2 - 7, my - th // 2 - 4, mx + tw // 2 + 7, my + th // 2 + 4),
            radius=6,
            fill="#090F1E",
            outline=color,
            width=1,
        )
        draw.text((mx - tw // 2, my - th // 2 - 1), label, font=font, fill="#E2E8F0")


def generate_block_diagram(output_path: Path) -> None:
    w, h = 1600, 1020
    img = Image.new("RGB", (w, h), "#070C18")
    draw = ImageDraw.Draw(img)

    h1_font = _load_font(32, bold=True)
    sub_font = _load_font(17, bold=False)
    sec_font = _load_font(19, bold=True)
    blk_title = _load_font(16, bold=True)
    blk_body = _load_font(14, bold=False)
    lbl_font = _load_font(13, bold=True)

    # Title
    _centered_text(draw, (0, 0, w, 60), 22, "Fake ID Card Detector — System Architecture Block Diagram", h1_font, "#F8FAFC")
    _centered_text(draw, (0, 60, w, 95), 65, "Hardware Edge Layer  |  Client Presentation  |  AI Verification Core  |  Storage & Cloud Telemetry", sub_font, "#38BDF8")

    # ZONE 1 (Left): Edge & Client Layer
    z1 = (40, 120, 440, 930)
    _box(draw, z1, fill="#0D1629", outline="#38BDF8", radius=18, width=2)
    _centered_text(draw, z1, 136, "EDGE & CLIENT LAYER", sec_font, "#38BDF8")

    # Block 1A: Camera Hardware
    b_cam = (68, 185, 412, 310)
    _box(draw, b_cam, fill="#16223B", outline="#60A5FA")
    _centered_text(draw, b_cam, 198, "Camera Capture Hardware", blk_title, "#93C5FD")
    _centered_text(draw, b_cam, 228, "Raspberry Pi CSI (Picamera2)", blk_body, "#E2E8F0")
    _centered_text(draw, b_cam, 250, "or USB Webcam / V4L2", blk_body, "#E2E8F0")
    _centered_text(draw, b_cam, 272, "Captures Live Face + ID Card", blk_body, "#94A3B8")

    # Block 1B: Pi Scanner App
    b_pi = (68, 375, 412, 595)
    _box(draw, b_pi, fill="#1E1B4B", outline="#A855F7")
    _centered_text(draw, b_pi, 390, "Raspberry Pi Linux App", blk_title, "#D8B4FE")
    _centered_text(draw, b_pi, 416, "(raspberry_pi/pi_scanner_app.py)", blk_body, "#C4B5FD")
    _centered_text(draw, b_pi, 450, "• Role Prompt: Security / Admin", blk_body, "#E2E8F0")
    _centered_text(draw, b_pi, 474, "• Take Live Pic + Take ID Card Pic", blk_body, "#E2E8F0")
    _centered_text(draw, b_pi, 498, "• Green / Red / Amber Result UI", blk_body, "#E2E8F0")
    _centered_text(draw, b_pi, 522, "• Admin Password Reset (123456)", blk_body, "#E2E8F0")
    _centered_text(draw, b_pi, 550, "Runs on Raspberry Pi OS Desktop", blk_body, "#94A3B8")

    # Block 1C: Web Portal Browser
    b_web = (68, 665, 412, 895)
    _box(draw, b_web, fill="#132A2E", outline="#14B8A6")
    _centered_text(draw, b_web, 680, "Modern Admin & Web Scanner UI", blk_title, "#5EEAD4")
    _centered_text(draw, b_web, 706, "(frontend/index.html + app.js)", blk_body, "#99F6E4")
    _centered_text(draw, b_web, 740, "• Admin Enrollment (5+ Demo Data)", blk_body, "#E2E8F0")
    _centered_text(draw, b_web, 764, "• Delete / Shuffle / QR ID Card PNG", blk_body, "#E2E8F0")
    _centered_text(draw, b_web, 788, "• Create Security Operator Users", blk_body, "#E2E8F0")
    _centered_text(draw, b_web, 812, "• WebRTC Camera Scanner + Logs", blk_body, "#E2E8F0")
    _centered_text(draw, b_web, 836, "• Adafruit IO & Threshold Config", blk_body, "#E2E8F0")
    _centered_text(draw, b_web, 864, "Accessible from Pi, PC, or Mobile", blk_body, "#94A3B8")

    # Arrow Cam -> Pi App
    _arrow(draw, (240, 310), (240, 375), "#60A5FA", "Frames", lbl_font, (45, 0))

    # ZONE 2 (Center): Central FastAPI + Biometric AI Core
    z2 = (540, 120, 1100, 930)
    _box(draw, z2, fill="#0D1830", outline="#3B82F6", radius=18, width=3)
    _centered_text(draw, z2, 136, "CENTRAL BACKEND & AI ENGINE (FastAPI)", sec_font, "#60A5FA")

    # Block 2A: API & RBAC Auth
    b_api = (575, 185, 1065, 325)
    _box(draw, b_api, fill="#172554", outline="#60A5FA")
    _centered_text(draw, b_api, 198, "REST API Gateway & Auth Layer", blk_title, "#93C5FD")
    _centered_text(draw, b_api, 224, "(backend/main.py + backend/auth.py)", blk_body, "#BFDBFE")
    _centered_text(draw, b_api, 254, "PBKDF2 Password Hash  •  HMAC Bearer Tokens  •  RBAC", blk_body, "#E2E8F0")
    _centered_text(draw, b_api, 278, "Org Key (123456) Admin Reset  •  Static Media & Web UI", blk_body, "#E2E8F0")

    # Block 2B: Biometric & Anti-Forgery Engine
    b_ai = (575, 365, 1065, 690)
    _box(draw, b_ai, fill="#111C38", outline="#22D3EE", width=2)
    _centered_text(draw, b_ai, 380, "Biometric & Anti-Forgery Verifier", blk_title, "#67E8F9")
    _centered_text(draw, b_ai, 405, "(backend/verifier.py)", blk_body, "#A5F3FC")

    # Sub-blocks inside AI
    sb1 = (600, 438, 820, 540)
    _box(draw, sb1, fill="#1E293B", outline="#38BDF8", radius=10, width=1)
    _centered_text(draw, sb1, 450, "1. YuNet Face Detector", lbl_font, "#38BDF8")
    _centered_text(draw, sb1, 474, "Multi-scale & rotated", blk_body, "#E2E8F0")
    _centered_text(draw, sb1, 495, "Live + ID Card portrait", blk_body, "#E2E8F0")

    sb2 = (835, 438, 1040, 540)
    _box(draw, sb2, fill="#1E293B", outline="#38BDF8", radius=10, width=1)
    _centered_text(draw, sb2, 450, "2. SFace 128-D Embedder", lbl_font, "#38BDF8")
    _centered_text(draw, sb2, 474, "Aligns & extracts deep", blk_body, "#E2E8F0")
    _centered_text(draw, sb2, 495, "normalized face vectors", blk_body, "#E2E8F0")

    sb3 = (600, 560, 820, 668)
    _box(draw, sb3, fill="#1E293B", outline="#10B981", radius=10, width=1)
    _centered_text(draw, sb3, 572, "3. 3-Way Cosine Match", lbl_font, "#34D399")
    _centered_text(draw, sb3, 596, "Live <-> Card Face", blk_body, "#E2E8F0")
    _centered_text(draw, sb3, 617, "Live <-> DB & Card <-> DB", blk_body, "#E2E8F0")

    sb4 = (835, 560, 1040, 668)
    _box(draw, sb4, fill="#1E293B", outline="#F59E0B", radius=10, width=1)
    _centered_text(draw, sb4, 572, "4. QR & Card Check", lbl_font, "#FBBF24")
    _centered_text(draw, sb4, 596, "HMAC-Signed QR Decode", blk_body, "#E2E8F0")
    _centered_text(draw, sb4, 617, "ORB Visual Card Score", blk_body, "#E2E8F0")

    # Block 2C: ID Card Generator & Telemetry Dispatcher
    b_gen = (575, 730, 1065, 895)
    _box(draw, b_gen, fill="#172554", outline="#818CF8")
    _centered_text(draw, b_gen, 745, "ID Card Generator & Telemetry Dispatcher", blk_title, "#A5B4FC")
    _centered_text(draw, b_gen, 772, "(id_card_generator.py + adafruit_client.py)", blk_body, "#C7D2FE")
    _centered_text(draw, b_gen, 805, "• Generates Printable PNG ID Cards with Signed QR", blk_body, "#E2E8F0")
    _centered_text(draw, b_gen, 829, "• Background Thread Push to Adafruit IO Cloud", blk_body, "#E2E8F0")
    _centered_text(draw, b_gen, 853, "• Logs Snapshots & Decision Reason to SQLite", blk_body, "#E2E8F0")

    # Internal vertical arrows in Zone 2
    _arrow(draw, (820, 325), (820, 365), "#60A5FA", "", lbl_font)
    _arrow(draw, (820, 690), (820, 730), "#818CF8", "", lbl_font)

    # ZONE 3 (Right): Storage & Free Cloud Layer
    z3 = (1190, 120, 1560, 930)
    _box(draw, z3, fill="#0D1629", outline="#F59E0B", radius=18, width=2)
    _centered_text(draw, z3, 136, "DATA & CLOUD LAYER", sec_font, "#FBBF24")

    # Block 3A: SQLite DB
    b_db = (1218, 185, 1532, 410)
    _box(draw, b_db, fill="#1E293B", outline="#34D399")
    _centered_text(draw, b_db, 200, "SQLite Reference Database", blk_title, "#6EE7B7")
    _centered_text(draw, b_db, 226, "(data/fake_id_detector.db)", blk_body, "#A7F3D0")
    _centered_text(draw, b_db, 258, "• users (Admin & Operators)", blk_body, "#E2E8F0")
    _centered_text(draw, b_db, 282, "• students (ID, Name, 128-D Vec)", blk_body, "#E2E8F0")
    _centered_text(draw, b_db, 306, "• scan_logs (Scores & Snapshots)", blk_body, "#E2E8F0")
    _centered_text(draw, b_db, 330, "• app_settings (AIO + Thresholds)", blk_body, "#E2E8F0")
    _centered_text(draw, b_db, 366, "Starts Empty -> Real-Time Updates", blk_body, "#94A3B8")

    # Block 3B: Media & Models Vault
    b_vault = (1218, 445, 1532, 610)
    _box(draw, b_vault, fill="#1E293B", outline="#38BDF8")
    _centered_text(draw, b_vault, 460, "Local Models & Media Vault", blk_title, "#7DD3FC")
    _centered_text(draw, b_vault, 492, "• models/*.onnx (YuNet + SFace)", blk_body, "#E2E8F0")
    _centered_text(draw, b_vault, 516, "• data/uploads/faces & id_cards", blk_body, "#E2E8F0")
    _centered_text(draw, b_vault, 540, "• data/uploads/generated_cards", blk_body, "#E2E8F0")
    _centered_text(draw, b_vault, 564, "• data/scans (Live Audit Photos)", blk_body, "#E2E8F0")

    # Block 3C: Adafruit IO Free Cloud
    b_aio = (1218, 645, 1532, 895)
    _box(draw, b_aio, fill="#2A1D0B", outline="#F59E0B", width=2)
    _centered_text(draw, b_aio, 662, "Adafruit IO Free Cloud", blk_title, "#FCD34D")
    _centered_text(draw, b_aio, 688, "(io.adafruit.com REST Feeds)", blk_body, "#FDE68A")
    _centered_text(draw, b_aio, 722, "• id-detector-status", blk_body, "#E2E8F0")
    _centered_text(draw, b_aio, 746, "• id-detector-student", blk_body, "#E2E8F0")
    _centered_text(draw, b_aio, 770, "• id-detector-confidence", blk_body, "#E2E8F0")
    _centered_text(draw, b_aio, 794, "• id-detector-enrolled", blk_body, "#E2E8F0")
    _centered_text(draw, b_aio, 818, "• id-detector-log", blk_body, "#E2E8F0")
    _centered_text(draw, b_aio, 854, "Remote Monitoring & Dashboard", blk_body, "#FBBF24")

    # Cross-zone connecting arrows
    _arrow(draw, (412, 485), (575, 255), "#A855F7", "HTTP/REST", lbl_font, (0, -14), bidir=True)
    _arrow(draw, (412, 780), (575, 285), "#14B8A6", "Web UI API", lbl_font, (12, 22), bidir=True)
    _arrow(draw, (1065, 265), (1218, 295), "#34D399", "SQLite CRUD", lbl_font, (0, -20), bidir=True)
    _arrow(draw, (1065, 525), (1218, 525), "#38BDF8", "Read/Write", lbl_font, (0, -20), bidir=True)
    _arrow(draw, (1065, 815), (1218, 775), "#F59E0B", "AIO Telemetry", lbl_font, (0, -20), bidir=False)

    # Bottom Legend Strip
    foot = (40, 950, 1560, 1000)
    _box(draw, foot, fill="#0D1629", outline="#334155", radius=10, width=1)
    _centered_text(
        draw,
        foot,
        965,
        "Data Flow Summary:  Camera -> Pi App / Web Browser -> FastAPI Backend (YuNet + SFace + QR) -> SQLite DB + Adafruit IO Cloud -> GREEN (Valid) / RED (Fake/Mismatch)",
        blk_body,
        "#CBD5E1",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")
    print(f"Saved block diagram to {output_path}")


if __name__ == "__main__":
    generate_block_diagram(Path("docs/block_diagram.png"))
