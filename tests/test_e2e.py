"""End-to-end verification tests for Fake ID Card Detector."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import cv2
import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from sklearn.datasets import fetch_olivetti_faces

# Ensure project root is importable and isolate test database
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import backend.config as cfg  # noqa: E402


def _make_portrait_jpg(face_float_64x64: np.ndarray) -> bytes:
    """Pad & upscale an Olivetti 64x64 grayscale face into a clear 320x320 RGB JPEG."""
    face_u8 = np.clip(face_float_64x64 * 255.0, 0, 255).astype(np.uint8)
    face_bgr = cv2.cvtColor(face_u8, cv2.COLOR_GRAY2BGR)
    face_220 = cv2.resize(face_bgr, (220, 220), interpolation=cv2.INTER_CUBIC)
    canvas = np.full((340, 340, 3), 235, dtype=np.uint8)
    canvas[60:280, 60:280] = face_220
    ok, buf = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
    assert ok
    return buf.tobytes()


def run_all_tests() -> None:
    # Isolate test DB & media inside tests/.tmp_data so workspace data stays clean
    test_data = ROOT / "tests" / ".tmp_data"
    if test_data.exists():
        import shutil
        shutil.rmtree(test_data)

    cfg.DATA_DIR = test_data
    cfg.UPLOADS_DIR = test_data / "uploads"
    cfg.FACES_DIR = cfg.UPLOADS_DIR / "faces"
    cfg.CARDS_DIR = cfg.UPLOADS_DIR / "id_cards"
    cfg.GENERATED_CARDS_DIR = cfg.UPLOADS_DIR / "generated_cards"
    cfg.SCANS_DIR = test_data / "scans"
    cfg.DB_PATH = test_data / "test_detector.db"
    cfg.SECRET_KEY_PATH = test_data / ".session_secret"

    import backend.database as db
    import backend.main as main_mod
    db.DB_PATH = cfg.DB_PATH
    main_mod.DATA_DIR = cfg.DATA_DIR
    main_mod.FACES_DIR = cfg.FACES_DIR
    main_mod.CARDS_DIR = cfg.CARDS_DIR
    main_mod.GENERATED_CARDS_DIR = cfg.GENERATED_CARDS_DIR
    main_mod.SCANS_DIR = cfg.SCANS_DIR

    # Load real human face dataset (40 distinct people, 10 photos each)
    print("Loading Olivetti faces dataset for real biometric face verification...")
    faces = fetch_olivetti_faces(shuffle=False)
    imgs = faces.images  # shape (400, 64, 64), 10 images per subject (0..9, 10..19, ...)

    with TestClient(main_mod.app) as client:
        # 1. Health check before any enrollment
        h = client.get("/api/health").json()
        assert h["ok"] is True
        assert h["model_ready"] is True
        assert h["enrolled_count"] == 0
        assert h["has_data"] is False
        print("[PASS] 1. Empty initial DB state verified ('No data enrolled yet').")

        # 2. Admin login & Org Key 123456 password reset
        bad_reset = client.post(
            "/api/auth/reset-admin",
            json={"username": "admin", "org_key": "999999", "new_password": "hacked"},
        )
        assert bad_reset.status_code == 403

        ok_reset = client.post(
            "/api/auth/reset-admin",
            json={"username": "admin", "org_key": "123456", "new_password": "newadminpass"},
        )
        assert ok_reset.status_code == 200

        login_new = client.post("/api/auth/login", json={"username": "admin", "password": "newadminpass"})
        assert login_new.status_code == 200
        # Reset back to admin/admin
        client.post(
            "/api/auth/reset-admin",
            json={"username": "admin", "org_key": "123456", "new_password": "admin"},
        )
        admin_login = client.post("/api/auth/login", json={"username": "admin", "password": "admin"}).json()
        admin_hdr = {"Authorization": f"Bearer {admin_login['access_token']}"}
        print("[PASS] 2. Admin login & Org Key (123456) password reset verified.")

        # 3. Create Security Operator & verify RBAC
        op_res = client.post(
            "/api/admin/operators",
            headers=admin_hdr,
            json={"username": "gate_sec1", "password": "secpass1", "full_name": "Gate Officer 1"},
        )
        assert op_res.status_code == 200
        op_login = client.post("/api/auth/login", json={"username": "gate_sec1", "password": "secpass1"}).json()
        op_hdr = {"Authorization": f"Bearer {op_login['access_token']}"}

        # Operator cannot access admin endpoints
        assert client.get("/api/admin/students", headers=op_hdr).status_code == 403

        # Operator scanning while DB is empty -> NO_DATA
        sample_jpg = _make_portrait_jpg(imgs[0])
        no_data_scan = client.post(
            "/api/scanner/verify",
            headers=op_hdr,
            files={
                "live_image": ("live.jpg", sample_jpg, "image/jpeg"),
                "id_card_image": ("card.jpg", sample_jpg, "image/jpeg"),
            },
        ).json()
        assert no_data_scan["status"] == "NO_DATA"
        assert no_data_scan["color"] == "amber"
        print("[PASS] 3. Operator RBAC & NO_DATA warning on empty DB verified.")

        # 4. Enroll 5 distinct students (subjects 0, 1, 2, 3, 4; pose 0 for enrollment)
        batch1 = [
            ("STU001", "Aarav Sharma", "Computer Science", 0),
            ("STU002", "Priya Nair", "Electronics", 1),
            ("STU003", "Rohan Verma", "Mechanical", 2),
            ("STU004", "Meera Iyer", "Biotech", 3),
            ("STU005", "Kabir Khan", "Civil Engg", 4),
        ]
        card_bytes_map: dict[str, bytes] = {}
        for sid, name, dept, subj_idx in batch1:
            enroll_photo = _make_portrait_jpg(imgs[subj_idx * 10 + 0])
            res = client.post(
                "/api/admin/students",
                headers=admin_hdr,
                data={"student_id": sid, "name": name, "department": dept, "role_type": "Student"},
                files={"face_image": (f"{sid}.jpg", enroll_photo, "image/jpeg")},
            )
            assert res.status_code == 200, res.text
            # Download generated official QR ID card PNG
            card_resp = client.get(f"/api/admin/students/{sid}/id-card", headers=admin_hdr)
            assert card_resp.status_code == 200
            card_bytes_map[sid] = card_resp.content

        assert client.get("/api/health").json()["enrolled_count"] == 5
        print("[PASS] 4. Enrolled 5 students & generated official QR ID cards.")

        # 5. Test live verification for all 5 using a DIFFERENT pose (pose 1) + their generated ID card!
        for sid, name, _, subj_idx in batch1:
            live_pose2 = _make_portrait_jpg(imgs[subj_idx * 10 + 1])
            ver = client.post(
                "/api/scanner/verify",
                headers=op_hdr,
                files={
                    "live_image": ("live.jpg", live_pose2, "image/jpeg"),
                    "id_card_image": ("card.png", card_bytes_map[sid], "image/png"),
                },
            ).json()
            assert ver["status"] == "VALID", f"Expected VALID for {sid}, got: {ver}"
            assert ver["color"] == "green"
            assert ver["student_id"] == sid
            assert ver["name"] == name
            assert ver["qr_verified"] == "VERIFIED_SIGNED_QR"
        print("[PASS] 5. All 5 genuine students verified GREEN (different pose + QR ID card).")

        # 6. Test Fake / Swapped ID Card: Student 1's live face + Student 2's ID Card -> RED INVALID
        fake_scan = client.post(
            "/api/scanner/verify",
            headers=op_hdr,
            files={
                "live_image": ("live.jpg", _make_portrait_jpg(imgs[0 * 10 + 2]), "image/jpeg"),
                "id_card_image": ("card.png", card_bytes_map["STU002"], "image/png"),
            },
        ).json()
        assert fake_scan["status"] == "INVALID"
        assert fake_scan["color"] == "red"
        print(f"[PASS] 6. Swapped/Fake ID caught RED: {fake_scan['reason']}")

        # 7. Delete STU003 and verify STU003 now fails RED
        del_res = client.delete("/api/admin/students/STU003", headers=admin_hdr)
        assert del_res.status_code == 200
        assert del_res.json()["enrolled_count"] == 4

        deleted_scan = client.post(
            "/api/scanner/verify",
            headers=op_hdr,
            files={
                "live_image": ("live.jpg", _make_portrait_jpg(imgs[2 * 10 + 2]), "image/jpeg"),
                "id_card_image": ("card.png", card_bytes_map["STU003"], "image/png"),
            },
        ).json()
        assert deleted_scan["status"] == "INVALID"
        assert deleted_scan["color"] == "red"
        print(f"[PASS] 7. Deleted student rejected RED: {deleted_scan['reason']}")

        # 8. Clear all & enroll a shuffled new batch of 5 subjects (subjects 10, 11, 12, 13, 14)
        clr = client.delete("/api/admin/students", headers=admin_hdr)
        assert clr.status_code == 200
        assert clr.json()["enrolled_count"] == 0

        batch2 = [
            ("STU101", "Ananya Rao", "AI & DS", 10),
            ("STU102", "Vikram Joshi", "Robotics", 11),
            ("STU103", "Sneha Patel", "Physics", 12),
            ("STU104", "Arjun Menon", "Math", 13),
            ("STU105", "Divya Das", "Chemistry", 14),
        ]
        for sid, name, dept, subj_idx in batch2:
            enroll_photo = _make_portrait_jpg(imgs[subj_idx * 10 + 0])
            res = client.post(
                "/api/admin/students",
                headers=admin_hdr,
                data={"student_id": sid, "name": name, "department": dept, "role_type": "Student"},
                files={"face_image": (f"{sid}.jpg", enroll_photo, "image/jpeg")},
            )
            assert res.status_code == 200
            card_png = client.get(f"/api/admin/students/{sid}/id-card", headers=admin_hdr).content
            ver = client.post(
                "/api/scanner/verify",
                headers=op_hdr,
                files={
                    "live_image": ("live.jpg", _make_portrait_jpg(imgs[subj_idx * 10 + 2]), "image/jpeg"),
                    "id_card_image": ("card.png", card_png, "image/png"),
                },
            ).json()
            assert ver["status"] == "VALID", f"Shuffled batch failed for {sid}: {ver}"
            assert ver["student_id"] == sid

        logs = client.get("/api/admin/logs?limit=20", headers=admin_hdr).json()["logs"]
        assert len(logs) >= 12
        print(f"[PASS] 8. Shuffled 5-student batch verified & {len(logs)} audit log entries recorded.")

    # Clean up temporary test directory
    import shutil
    shutil.rmtree(test_data, ignore_errors=True)
    print("\nALL END-TO-END TESTS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    run_all_tests()
