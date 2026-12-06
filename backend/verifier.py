"""High-accuracy YuNet + SFace + QR/ID-Card Fake ID Verification Engine."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from backend.database import get_settings, list_students
from backend.id_card_generator import verify_qr_payload
from backend.model_loader import ensure_models


class FaceAndIDVerifier:
    """Thread-safe OpenCV YuNet + SFace face & ID card verification engine."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._yunet_path: Path | None = None
        self._sface_path: Path | None = None
        self._recognizer: Any = None
        self._qr_detector = cv2.QRCodeDetector()

    def _ensure_loaded(self) -> None:
        if self._recognizer is not None:
            return
        with self._lock:
            if self._recognizer is not None:
                return
            yunet_path, sface_path = ensure_models()
            self._yunet_path = yunet_path
            self._sface_path = sface_path
            self._recognizer = cv2.FaceRecognizerSF.create(str(sface_path), "")

    def is_ready(self) -> bool:
        try:
            self._ensure_loaded()
            return True
        except Exception:
            return False

    @staticmethod
    def decode_image(image_bytes: bytes) -> np.ndarray | None:
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        if arr.size == 0:
            return None
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return img

    @staticmethod
    def _resize_for_detection(img: np.ndarray, min_side: int = 480, max_side: int = 1280) -> np.ndarray:
        h, w = img.shape[:2]
        longest = max(h, w)
        if longest > max_side:
            scale = max_side / float(longest)
            return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
        if longest < min_side:
            scale = min_side / float(longest)
            return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
        return img

    def _detect_best_face(self, img: np.ndarray, score_threshold: float = 0.72) -> tuple[np.ndarray, np.ndarray] | None:
        self._ensure_loaded()
        resized = self._resize_for_detection(img)
        h, w = resized.shape[:2]
        detector = cv2.FaceDetectorYN.create(
            str(self._yunet_path),
            "",
            (w, h),
            score_threshold,
            0.3,
            5000,
        )
        _, faces = detector.detect(resized)
        if faces is None or len(faces) == 0:
            return None
        # Pick largest high-confidence face (area * confidence)
        best_face = max(faces, key=lambda f: float(f[2] * f[3]) * float(f[-1]))
        return resized, best_face

    def extract_embedding_live(self, img: np.ndarray) -> tuple[list[float] | None, float]:
        """Extract normalized 128-D SFace embedding from a live camera / portrait photo."""
        detected = self._detect_best_face(img, score_threshold=0.72)
        if detected is None:
            detected = self._detect_best_face(img, score_threshold=0.58)
        if detected is None:
            return None, 0.0
        resized, face = detected
        with self._lock:
            aligned = self._recognizer.alignCrop(resized, face)
            feat = self._recognizer.feature(aligned)
        vec = feat.flatten().astype(np.float32)
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec = vec / norm
        return vec.tolist(), float(face[-1])

    def extract_embedding_from_card(self, card_img: np.ndarray) -> tuple[list[float] | None, float]:
        """Extract portrait face embedding from an ID card (handles small prints & rotations)."""
        # Try normal orientation first, then upscaled, then 90/180/270 rotations
        candidates: list[np.ndarray] = [
            card_img,
            cv2.resize(card_img, (0, 0), fx=1.6, fy=1.6, interpolation=cv2.INTER_CUBIC),
        ]
        # Also enhance contrast for laminated/glare cards
        lab = cv2.cvtColor(card_img, cv2.COLOR_BGR2LAB)
        l_ch, a_ch, b_ch = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = cv2.cvtColor(cv2.merge([clahe.apply(l_ch), a_ch, b_ch]), cv2.COLOR_LAB2BGR)
        candidates.append(enhanced)

        for rot in (cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_180, cv2.ROTATE_90_COUNTERCLOCKWISE):
            candidates.append(cv2.rotate(card_img, rot))

        for threshold in (0.68, 0.52):
            for cand in candidates:
                detected = self._detect_best_face(cand, score_threshold=threshold)
                if detected is not None:
                    resized, face = detected
                    with self._lock:
                        aligned = self._recognizer.alignCrop(resized, face)
                        feat = self._recognizer.feature(aligned)
                    vec = feat.flatten().astype(np.float32)
                    norm = float(np.linalg.norm(vec))
                    if norm > 0:
                        vec = vec / norm
                    return vec.tolist(), float(face[-1])
        return None, 0.0

    @staticmethod
    def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
        a = np.asarray(vec_a, dtype=np.float32)
        b = np.asarray(vec_b, dtype=np.float32)
        denom = float(np.linalg.norm(a) * np.linalg.norm(b))
        if denom == 0.0:
            return 0.0
        return float(np.dot(a, b) / denom)

    def decode_qr(self, card_img: np.ndarray) -> str:
        """Detect and decode QR code on an ID card using multiple preprocessing passes."""
        passes: list[np.ndarray] = [card_img]
        gray = cv2.cvtColor(card_img, cv2.COLOR_BGR2GRAY)
        passes.append(gray)
        passes.append(cv2.resize(gray, (0, 0), fx=1.5, fy=1.5, interpolation=cv2.INTER_CUBIC))
        passes.append(cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 21, 5))

        for img_pass in passes:
            try:
                data, _, _ = self._qr_detector.detectAndDecode(img_pass)
                if data and data.strip():
                    return data.strip()
            except Exception:
                continue
        return ""

    @staticmethod
    def compute_card_visual_similarity(scanned_card: np.ndarray, ref_card_path: str) -> float:
        """Compare scanned ID card layout/texture against stored reference ID card via ORB."""
        if not ref_card_path or not Path(ref_card_path).exists():
            return 0.0
        ref_img = cv2.imread(ref_card_path)
        if ref_img is None:
            return 0.0

        orb = cv2.ORB_create(nfeatures=600)
        g1 = cv2.cvtColor(cv2.resize(scanned_card, (640, 400)), cv2.COLOR_BGR2GRAY)
        g2 = cv2.cvtColor(cv2.resize(ref_img, (640, 400)), cv2.COLOR_BGR2GRAY)
        kp1, des1 = orb.detectAndCompute(g1, None)
        kp2, des2 = orb.detectAndCompute(g2, None)
        if des1 is None or des2 is None or len(kp1) < 10 or len(kp2) < 10:
            return 0.0

        bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
        matches = bf.knnMatch(des1, des2, k=2)
        good = []
        for pair in matches:
            if len(pair) == 2:
                m, n = pair
                if m.distance < 0.75 * n.distance:
                    good.append(m)
        ratio = min(1.0, len(good) / 60.0)
        return round(ratio, 4)

    @staticmethod
    def _to_percent(cosine_score: float) -> float:
        # Map SFace cosine similarity (~0.20..0.85) into intuitive 0..100% confidence
        scaled = max(0.0, min(1.0, (cosine_score + 0.1) / 0.85))
        return round(scaled * 100.0, 1)

    def verify(
        self,
        live_image_bytes: bytes,
        id_card_bytes: bytes,
        claimed_student_id: str | None = None,
    ) -> dict[str, Any]:
        """Run full multi-stage face + ID card + QR + DB verification."""
        students = list_students(include_embeddings=True)
        enrolled_count = len(students)

        if enrolled_count == 0:
            return {
                "status": "NO_DATA",
                "color": "amber",
                "valid": False,
                "student_id": "",
                "name": "",
                "department": "",
                "role_type": "",
                "reason": "No reference data enrolled in database. Please ask Admin to add students/staff first.",
                "live_vs_ref_score": 0.0,
                "card_vs_ref_score": 0.0,
                "live_vs_card_score": 0.0,
                "overall_confidence": 0.0,
                "qr_verified": "N/A",
                "card_visual_score": 0.0,
                "enrolled_count": 0,
            }

        live_img = self.decode_image(live_image_bytes)
        card_img = self.decode_image(id_card_bytes)
        if live_img is None:
            return self._invalid_result("Uploaded live photo is invalid or corrupted.", enrolled_count)
        if card_img is None:
            return self._invalid_result("Uploaded ID card image is invalid or corrupted.", enrolled_count)

        live_emb, live_det_conf = self.extract_embedding_live(live_img)
        if live_emb is None:
            return self._invalid_result(
                "No clear face detected in the live camera photo. Please face the camera directly.",
                enrolled_count,
            )

        card_emb, card_det_conf = self.extract_embedding_from_card(card_img)
        if card_emb is None:
            return self._invalid_result(
                "No portrait photo detected on the ID card. Please hold the ID card flat and clearly in frame.",
                enrolled_count,
            )

        settings = get_settings()
        face_thresh = float(settings.get("face_match_threshold", "0.40"))
        card_live_thresh = float(settings.get("card_to_live_threshold", "0.36"))
        card_ref_thresh = float(settings.get("card_to_ref_threshold", "0.36"))

        live_vs_card = self.cosine_similarity(live_emb, card_emb)

        # Match against all enrolled students
        best_student: dict[str, Any] | None = None
        best_live_score = -1.0
        best_card_score = -1.0

        for st in students:
            ref_emb = json.loads(st["face_embedding"])
            s_live = self.cosine_similarity(live_emb, ref_emb)
            s_card = self.cosine_similarity(card_emb, ref_emb)
            if st.get("card_face_embedding"):
                stored_card_emb = json.loads(st["card_face_embedding"])
                s_card = max(s_card, self.cosine_similarity(card_emb, stored_card_emb))
            if s_live > best_live_score:
                best_live_score = s_live
                best_card_score = s_card
                best_student = st

        assert best_student is not None

        # Decode any QR code on the scanned ID card
        raw_qr = self.decode_qr(card_img)
        qr_authentic, qr_student_id, qr_status = verify_qr_payload(raw_qr)

        # Optional reference card visual score
        ref_card_path = best_student.get("id_card_image_path") or best_student.get("generated_card_path") or ""
        card_visual_score = self.compute_card_visual_similarity(card_img, ref_card_path)

        # Check 1: Does live person match the photo printed on the ID card?
        if live_vs_card < card_live_thresh:
            return {
                "status": "INVALID",
                "color": "red",
                "valid": False,
                "student_id": best_student["student_id"] if best_live_score >= face_thresh else "",
                "name": best_student["name"] if best_live_score >= face_thresh else "",
                "department": best_student.get("department", "") if best_live_score >= face_thresh else "",
                "role_type": best_student.get("role_type", "") if best_live_score >= face_thresh else "",
                "reason": (
                    f"FAKE / MISMATCH: Live face does NOT match the photo on the ID card "
                    f"(similarity {live_vs_card:.2f} < {card_live_thresh:.2f})."
                ),
                "live_vs_ref_score": round(best_live_score, 4),
                "card_vs_ref_score": round(best_card_score, 4),
                "live_vs_card_score": round(live_vs_card, 4),
                "overall_confidence": self._to_percent(min(live_vs_card, max(0.0, best_live_score))),
                "qr_verified": qr_status,
                "card_visual_score": card_visual_score,
                "enrolled_count": enrolled_count,
            }

        # Check 2: Does live face match an enrolled person in the database?
        if best_live_score < face_thresh:
            return {
                "status": "INVALID",
                "color": "red",
                "valid": False,
                "student_id": "",
                "name": "",
                "department": "",
                "role_type": "",
                "reason": (
                    f"NOT FOUND: Person does not match any enrolled student/staff "
                    f"(best match {best_live_score:.2f} < {face_thresh:.2f})."
                ),
                "live_vs_ref_score": round(best_live_score, 4),
                "card_vs_ref_score": round(best_card_score, 4),
                "live_vs_card_score": round(live_vs_card, 4),
                "overall_confidence": self._to_percent(best_live_score),
                "qr_verified": qr_status,
                "card_visual_score": card_visual_score,
                "enrolled_count": enrolled_count,
            }

        # Check 3: Does ID card portrait also match that enrolled student?
        if best_card_score < card_ref_thresh:
            return {
                "status": "INVALID",
                "color": "red",
                "valid": False,
                "student_id": best_student["student_id"],
                "name": best_student["name"],
                "department": best_student.get("department", ""),
                "role_type": best_student.get("role_type", ""),
                "reason": (
                    f"TAMPERED ID: ID card photo does not match enrolled record for "
                    f"{best_student['name']} ({best_card_score:.2f} < {card_ref_thresh:.2f})."
                ),
                "live_vs_ref_score": round(best_live_score, 4),
                "card_vs_ref_score": round(best_card_score, 4),
                "live_vs_card_score": round(live_vs_card, 4),
                "overall_confidence": self._to_percent(best_card_score),
                "qr_verified": qr_status,
                "card_visual_score": card_visual_score,
                "enrolled_count": enrolled_count,
            }

        # Check 4: Optional claimed Student ID entered by security operator
        if claimed_student_id and claimed_student_id.strip():
            if claimed_student_id.strip().lower() != best_student["student_id"].lower():
                return {
                    "status": "INVALID",
                    "color": "red",
                    "valid": False,
                    "student_id": best_student["student_id"],
                    "name": best_student["name"],
                    "department": best_student.get("department", ""),
                    "role_type": best_student.get("role_type", ""),
                    "reason": (
                        f"ID NUMBER MISMATCH: Claimed ID '{claimed_student_id.strip()}' "
                        f"does not match biometric identity '{best_student['student_id']}'."
                    ),
                    "live_vs_ref_score": round(best_live_score, 4),
                    "card_vs_ref_score": round(best_card_score, 4),
                    "live_vs_card_score": round(live_vs_card, 4),
                    "overall_confidence": self._to_percent(best_live_score),
                    "qr_verified": qr_status,
                    "card_visual_score": card_visual_score,
                    "enrolled_count": enrolled_count,
                }

        # Check 5: QR Code integrity (if a QR code is present on the ID card)
        if raw_qr:
            if not qr_authentic:
                return {
                    "status": "INVALID",
                    "color": "red",
                    "valid": False,
                    "student_id": best_student["student_id"],
                    "name": best_student["name"],
                    "department": best_student.get("department", ""),
                    "role_type": best_student.get("role_type", ""),
                    "reason": "FORGED QR CODE: ID card carries an invalid/tampered QR signature.",
                    "live_vs_ref_score": round(best_live_score, 4),
                    "card_vs_ref_score": round(best_card_score, 4),
                    "live_vs_card_score": round(live_vs_card, 4),
                    "overall_confidence": self._to_percent(best_live_score),
                    "qr_verified": qr_status,
                    "card_visual_score": card_visual_score,
                    "enrolled_count": enrolled_count,
                }
            if qr_student_id and qr_student_id.lower() != best_student["student_id"].lower():
                return {
                    "status": "INVALID",
                    "color": "red",
                    "valid": False,
                    "student_id": best_student["student_id"],
                    "name": best_student["name"],
                    "department": best_student.get("department", ""),
                    "role_type": best_student.get("role_type", ""),
                    "reason": (
                        f"QR ID MISMATCH: QR code encodes '{qr_student_id}' "
                        f"but face belongs to '{best_student['student_id']}'."
                    ),
                    "live_vs_ref_score": round(best_live_score, 4),
                    "card_vs_ref_score": round(best_card_score, 4),
                    "live_vs_card_score": round(live_vs_card, 4),
                    "overall_confidence": self._to_percent(best_live_score),
                    "qr_verified": "QR_MISMATCH",
                    "card_visual_score": card_visual_score,
                    "enrolled_count": enrolled_count,
                }

        overall_raw = (best_live_score * 0.45) + (best_card_score * 0.30) + (live_vs_card * 0.25)
        return {
            "status": "VALID",
            "color": "green",
            "valid": True,
            "student_id": best_student["student_id"],
            "name": best_student["name"],
            "department": best_student.get("department", ""),
            "role_type": best_student.get("role_type", "Student"),
            "reason": "Verified: Live face, ID card portrait, and enrolled database match.",
            "live_vs_ref_score": round(best_live_score, 4),
            "card_vs_ref_score": round(best_card_score, 4),
            "live_vs_card_score": round(live_vs_card, 4),
            "overall_confidence": self._to_percent(overall_raw),
            "qr_verified": qr_status if raw_qr else "NOT_PRESENT",
            "card_visual_score": card_visual_score,
            "enrolled_count": enrolled_count,
            "detection_confidence": {
                "live_face": round(live_det_conf, 3),
                "card_face": round(card_det_conf, 3),
            },
        }

    @staticmethod
    def _invalid_result(reason: str, enrolled_count: int) -> dict[str, Any]:
        return {
            "status": "INVALID",
            "color": "red",
            "valid": False,
            "student_id": "",
            "name": "",
            "department": "",
            "role_type": "",
            "reason": reason,
            "live_vs_ref_score": 0.0,
            "card_vs_ref_score": 0.0,
            "live_vs_card_score": 0.0,
            "overall_confidence": 0.0,
            "qr_verified": "N/A",
            "card_visual_score": 0.0,
            "enrolled_count": enrolled_count,
        }


verifier = FaceAndIDVerifier()
