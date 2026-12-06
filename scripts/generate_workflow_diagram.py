"""Generate a high-resolution workflow architecture diagram PNG for the Fake ID Card Detector."""

from pathlib import Path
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


def _draw_rounded_box(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    fill: str,
    outline: str,
    radius: int = 18,
    width: int = 3,
) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: str = "#94A3B8",
    width: int = 4,
    label: str = "",
    label_offset: tuple[int, int] = (0, -18),
    font=None,
) -> None:
    draw.line([start, end], fill=color, width=width)
    x1, y1 = start
    x2, y2 = end
    import math
    angle = math.atan2(y2 - y1, x2 - x1)
    head_len = 14
    p1 = (x2 - head_len * math.cos(angle - math.pi / 6), y2 - head_len * math.sin(angle - math.pi / 6))
    p2 = (x2 - head_len * math.cos(angle + math.pi / 6), y2 - head_len * math.sin(angle + math.pi / 6))
    draw.polygon([(x2, y2), p1, p2], fill=color)
    if label and font:
        mx = (x1 + x2) // 2 + label_offset[0]
        my = (y1 + y2) // 2 + label_offset[1]
        bbox = draw.textbbox((0, 0), label, font=font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.rounded_rectangle(
            (mx - tw // 2 - 8, my - th // 2 - 4, mx + tw // 2 + 8, my + th // 2 + 4),
            radius=8,
            fill="#0F172A",
            outline=color,
            width=1,
        )
        draw.text((mx - tw // 2, my - th // 2 - 1), label, fill="#E2E8F0", font=font)


def _draw_card_text(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
    subtitle: str,
    bullets: list[str],
    title_color: str,
    title_font,
    sub_font,
    body_font,
) -> None:
    x1, y1, x2, _ = box
    cx = (x1 + x2) // 2
    tb = draw.textbbox((0, 0), title, font=title_font)
    draw.text((cx - (tb[2] - tb[0]) // 2, y1 + 16), title, fill=title_color, font=title_font)

    sb = draw.textbbox((0, 0), subtitle, font=sub_font)
    draw.text((cx - (sb[2] - sb[0]) // 2, y1 + 48), subtitle, fill="#94A3B8", font=sub_font)

    y = y1 + 82
    for b in bullets:
        draw.text((x1 + 20, y), b, fill="#E2E8F0", font=body_font)
        y += 28


def generate_diagram(output_path: Path) -> None:
    width, height = 1600, 1020
    img = Image.new("RGB", (width, height), "#0B1120")
    draw = ImageDraw.Draw(img)

    title_font = _load_font(34, bold=True)
    sub_title_font = _load_font(18, bold=False)
    card_title_font = _load_font(22, bold=True)
    card_sub_font = _load_font(14, bold=True)
    body_font = _load_font(16, bold=False)
    badge_font = _load_font(14, bold=True)

    # Header
    header_text = "Fake ID Card Detector — End-to-End System Workflow"
    hb = draw.textbbox((0, 0), header_text, font=title_font)
    draw.text(((width - (hb[2] - hb[0])) // 2, 26), header_text, fill="#F8FAFC", font=title_font)
    sub_text = "Admin Enrollment  •  Raspberry Pi Camera Capture  •  AI Face & ID Verification  •  Adafruit IO Cloud Telemetry"
    sb = draw.textbbox((0, 0), sub_text, font=sub_title_font)
    draw.text(((width - (sb[2] - sb[0])) // 2, 72), sub_text, fill="#38BDF8", font=sub_title_font)

    # 1. Admin Portal Box (Top Left)
    admin_box = (40, 130, 475, 415)
    _draw_rounded_box(draw, admin_box, fill="#1E293B", outline="#38BDF8")
    _draw_card_text(
        draw,
        admin_box,
        "1. Admin Web / Pi Portal",
        "LOGIN: admin / admin  |  RESET KEY: 123456",
        [
            "• Empty DB warning: 'No data enrolled yet'",
            "• Add Student/Staff (ID, Name, Photo, ID Card)",
            "• Auto-generate printable QR ID Card (optional)",
            "• Delete / Shuffle 5 demo records anytime",
            "• Create & manage Security Operator logins",
            "• View live audit logs & Adafruit IO status",
        ],
        "#38BDF8",
        card_title_font,
        card_sub_font,
        body_font,
    )

    # 2. Raspberry Pi Scanner App (Bottom Left)
    pi_box = (40, 515, 475, 815)
    _draw_rounded_box(draw, pi_box, fill="#1E293B", outline="#A855F7")
    _draw_card_text(
        draw,
        pi_box,
        "2. Raspberry Pi Scanner App",
        "LINUX APP (pi_scanner_app.py) OR WEB /scanner",
        [
            "• Prompts Role: Security Operator or Admin",
            "• Operator signs in with Security ID & Password",
            "• Checks Backend: blocks scan if DB has 0 records",
            "• Step A: Take Live Person Face Photo (Pi Cam)",
            "• Step B: Take ID Card Photo (Pi Cam)",
            "• Sends both images to Verification Backend",
        ],
        "#C084FC",
        card_title_font,
        card_sub_font,
        body_font,
    )

    # 3. Backend AI Verification Engine (Center)
    backend_box = (595, 220, 1065, 725)
    _draw_rounded_box(draw, backend_box, fill="#172554", outline="#60A5FA", width=4)
    _draw_card_text(
        draw,
        backend_box,
        "3. Central FastAPI Backend",
        "YUNET FACE DETECTOR + SFACE 128-D + QR/ID CHECK",
        [
            "1) Check SQLite DB -> 0 rows? Return NO_DATA",
            "2) Detect Live Face -> Extract 128-D Embedding",
            "3) Detect Face on ID Card -> Extract Embedding",
            "4) Cross-Check: Does Live Face == Card Face?",
            "   (Catches swapped photos & borrowed ID cards)",
            "5) Match against Enrolled Student Embeddings",
            "6) Verify QR Code / ID Number / Card Integrity",
            "7) Save Audit Log + Snapshot to SQLite",
            "8) Async Push Result to Adafruit IO Cloud",
        ],
        "#93C5FD",
        card_title_font,
        card_sub_font,
        body_font,
    )

    # 4. Adafruit IO Cloud (Top Right)
    aio_box = (1185, 130, 1560, 390)
    _draw_rounded_box(draw, aio_box, fill="#1E293B", outline="#F59E0B")
    _draw_card_text(
        draw,
        aio_box,
        "4. Adafruit IO Cloud",
        "FREE IOT FEEDS & LIVE DASHBOARD",
        [
            "• id-detector-status (VALID/INVALID)",
            "• id-detector-student (ID | Name)",
            "• id-detector-confidence (0-100%)",
            "• id-detector-enrolled (Total count)",
            "• id-detector-log (JSON event)",
        ],
        "#FBBF24",
        card_title_font,
        card_sub_font,
        body_font,
    )

    # 5A. GREEN VALID Output (Middle Right)
    valid_box = (1185, 435, 1560, 610)
    _draw_rounded_box(draw, valid_box, fill="#064E3B", outline="#10B981", width=4)
    _draw_card_text(
        draw,
        valid_box,
        "GREEN: VALID ID",
        "LIVE FACE + CARD + DB MATCHED",
        [
            "• Displays Student Name & ID Number",
            "• Shows Live/Card/Ref Confidence %",
            "• Gate / Check-in Approved",
        ],
        "#34D399",
        card_title_font,
        card_sub_font,
        body_font,
    )

    # 5B. RED INVALID Output (Bottom Right)
    invalid_box = (1185, 650, 1560, 835)
    _draw_rounded_box(draw, invalid_box, fill="#7F1D1D", outline="#EF4444", width=4)
    _draw_card_text(
        draw,
        invalid_box,
        "RED: INVALID / FAKE ID",
        "TAMPERED, DELETED, OR MISMATCH",
        [
            "• Live face != ID card photo",
            "• Student deleted or not in DB",
            "• QR / ID mismatch -> Access Denied",
        ],
        "#FCA5A5",
        card_title_font,
        card_sub_font,
        body_font,
    )

    # Footer demo guide strip
    footer_box = (40, 875, 1560, 985)
    _draw_rounded_box(draw, footer_box, fill="#0F172A", outline="#334155", width=2)
    draw.text((65, 892), "5-Student Verification Test Flow:", fill="#38BDF8", font=card_title_font)
    draw.text(
        (65, 926),
        "Step 1: Start empty ('No Data')  ->  Step 2: Admin enrolls 5 students  ->  Step 3: Scan valid student (GREEN) & fake/swapped card (RED)",
        fill="#E2E8F0",
        font=body_font,
    )
    draw.text(
        (65, 952),
        "Step 4: Delete 1 student in Admin & re-scan (turns RED)  ->  Step 5: Shuffle / replace 5 students & re-verify accuracy + Adafruit IO logs",
        fill="#CBD5E1",
        font=body_font,
    )

    # Arrows
    _draw_arrow(draw, (475, 275), (595, 340), color="#38BDF8", label="Enroll", label_offset=(0, -24), font=badge_font)
    _draw_arrow(draw, (257, 415), (257, 515), color="#94A3B8", label="Operator Creds", label_offset=(78, 0), font=badge_font)
    _draw_arrow(draw, (475, 665), (595, 550), color="#C084FC", label="Scan Pics", label_offset=(0, 26), font=badge_font)
    _draw_arrow(draw, (1065, 320), (1185, 260), color="#F59E0B", label="REST/MQTT", label_offset=(0, -24), font=badge_font)
    _draw_arrow(draw, (1065, 480), (1185, 520), color="#10B981", label="Match OK", label_offset=(0, -24), font=badge_font)
    _draw_arrow(draw, (1065, 620), (1185, 735), color="#EF4444", label="Mismatch", label_offset=(0, 24), font=badge_font)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")
    print(f"Saved workflow diagram to {output_path}")


if __name__ == "__main__":
    generate_diagram(Path("docs/workflow_diagram.png"))
