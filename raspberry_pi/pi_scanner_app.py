"""Raspberry Pi Linux Security & Admin Scanner App (Tkinter + OpenCV / Picamera2)."""

from __future__ import annotations

import argparse
import io
import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

import cv2
import numpy as np
from PIL import Image, ImageTk
import requests

try:
    from picamera2 import Picamera2
    HAS_PICAMERA2 = True
except ImportError:
    HAS_PICAMERA2 = False


class CameraSource:
    """Unified camera wrapper supporting Raspberry Pi Picamera2 and OpenCV VideoCapture."""

    def __init__(self, camera_index: int = 0) -> None:
        self.camera_index = camera_index
        self.picam = None
        self.cap = None
        self.active = False

    def start(self) -> bool:
        if self.active:
            return True
        if HAS_PICAMERA2:
            try:
                self.picam = Picamera2()
                cfg = self.picam.create_preview_configuration(main={"size": (800, 600), "format": "RGB888"})
                self.picam.configure(cfg)
                self.picam.start()
                self.active = True
                return True
            except Exception:
                self.picam = None

        self.cap = cv2.VideoCapture(self.camera_index)
        if self.cap and self.cap.isOpened():
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 800)
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 600)
            self.active = True
            return True
        if self.cap:
            self.cap.release()
            self.cap = None
        return False

    def read_bgr(self) -> np.ndarray | None:
        if not self.active:
            return None
        if self.picam is not None:
            rgb = self.picam.capture_array()
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        if self.cap is not None:
            ok, frame = self.cap.read()
            return frame if ok else None
        return None

    def stop(self) -> None:
        self.active = False
        if self.picam is not None:
            try:
                self.picam.stop()
            except Exception:
                pass
            self.picam = None
        if self.cap is not None:
            self.cap.release()
            self.cap = None


class FakeIDScannerApp(tk.Tk):
    def __init__(self, default_server: str) -> None:
        super().__init__()
        self.title("Fake ID Card Detector — Raspberry Pi Terminal")
        self.geometry("1080x700")
        self.configure(bg="#0B1120")

        self.server_url = tk.StringVar(value=default_server.rstrip("/"))
        self.token: str = ""
        self.user: dict | None = None

        self.camera = CameraSource()
        self.current_frame_bgr: np.ndarray | None = None
        self.live_bytes: bytes | None = None
        self.card_bytes: bytes | None = None

        self._preview_photo = None
        self._live_thumb = None
        self._card_thumb = None

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._build_login_screen()

    def _clear_root(self) -> None:
        self.camera.stop()
        for child in self.winfo_children():
            child.destroy()

    @staticmethod
    def _encode_bgr_jpg(frame: np.ndarray) -> bytes:
        ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        if not ok:
            raise RuntimeError("Failed to encode image.")
        return buf.tobytes()

    @staticmethod
    def _bytes_to_photo(img_bytes: bytes, size: tuple[int, int]) -> ImageTk.PhotoImage:
        im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
        im.thumbnail(size, Image.Resampling.LANCZOS)
        return ImageTk.PhotoImage(im)

    def _api_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    # ------------------------------------------------------------------
    # Login & Role Selection Screen
    # ------------------------------------------------------------------
    def _build_login_screen(self) -> None:
        self._clear_root()
        wrapper = tk.Frame(self, bg="#0B1120")
        wrapper.pack(expand=True, fill="both", padx=30, pady=30)

        card = tk.Frame(wrapper, bg="#131C31", highlightbackground="#29354D", highlightthickness=2, padx=28, pady=24)
        card.place(relx=0.5, rely=0.5, anchor="center", width=480)

        tk.Label(card, text="Fake ID Card Detector", font=("Segoe UI", 20, "bold"), bg="#131C31", fg="#F8FAFC").pack(anchor="w")
        tk.Label(card, text="Raspberry Pi Security & Admin Terminal", font=("Segoe UI", 10), bg="#131C31", fg="#94A3B8").pack(anchor="w", pady=(2, 16))

        tk.Label(card, text="Backend Server URL", font=("Segoe UI", 10, "bold"), bg="#131C31", fg="#CBD5E1").pack(anchor="w")
        tk.Entry(card, textvariable=self.server_url, font=("Segoe UI", 11), bg="#0F172A", fg="#F8FAFC", insertbackground="#F8FAFC").pack(fill="x", pady=(4, 12))

        tk.Label(card, text="Login As Role", font=("Segoe UI", 10, "bold"), bg="#131C31", fg="#CBD5E1").pack(anchor="w")
        self.role_var = tk.StringVar(value="security")
        role_row = tk.Frame(card, bg="#131C31")
        role_row.pack(fill="x", pady=(4, 12))
        tk.Radiobutton(
            role_row, text="Security / Operator", variable=self.role_var, value="security",
            bg="#131C31", fg="#E2E8F0", selectcolor="#1E293B", activebackground="#131C31", font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=(0, 18))
        tk.Radiobutton(
            role_row, text="Admin", variable=self.role_var, value="admin",
            bg="#131C31", fg="#E2E8F0", selectcolor="#1E293B", activebackground="#131C31", font=("Segoe UI", 10, "bold"),
        ).pack(side="left")

        tk.Label(card, text="Security ID / Username", font=("Segoe UI", 10, "bold"), bg="#131C31", fg="#CBD5E1").pack(anchor="w")
        self.user_entry = tk.Entry(card, font=("Segoe UI", 11), bg="#0F172A", fg="#F8FAFC", insertbackground="#F8FAFC")
        self.user_entry.pack(fill="x", pady=(4, 10))

        tk.Label(card, text="Password", font=("Segoe UI", 10, "bold"), bg="#131C31", fg="#CBD5E1").pack(anchor="w")
        self.pass_entry = tk.Entry(card, show="*", font=("Segoe UI", 11), bg="#0F172A", fg="#F8FAFC", insertbackground="#F8FAFC")
        self.pass_entry.pack(fill="x", pady=(4, 14))
        self.pass_entry.bind("<Return>", lambda _e: self._do_login())

        self.login_status_lbl = tk.Label(card, text="", font=("Segoe UI", 9), bg="#131C31", fg="#FCA5A5", wraplength=420)
        self.login_status_lbl.pack(anchor="w", pady=(0, 8))

        tk.Button(
            card, text="Sign In", command=self._do_login,
            bg="#2563EB", fg="#FFFFFF", font=("Segoe UI", 12, "bold"), relief="flat", pady=9, cursor="hand2",
        ).pack(fill="x")

        btn_row = tk.Frame(card, bg="#131C31")
        btn_row.pack(fill="x", pady=(12, 0))
        tk.Button(
            btn_row, text="Reset Admin Password (Org Key: 123456)", command=self._open_reset_dialog,
            bg="#1E293B", fg="#93C5FD", font=("Segoe UI", 9), relief="flat", cursor="hand2",
        ).pack(side="left")
        tk.Button(
            btn_row, text="Open Web Portal", command=lambda: webbrowser.open(self.server_url.get().strip()),
            bg="#1E293B", fg="#CBD5E1", font=("Segoe UI", 9), relief="flat", cursor="hand2",
        ).pack(side="right")

    def _do_login(self) -> None:
        base = self.server_url.get().strip().rstrip("/")
        self.server_url.set(base)
        uname = self.user_entry.get().strip()
        pwd = self.pass_entry.get()
        if not uname or not pwd:
            self.login_status_lbl.config(text="Please enter username / Security ID and password.")
            return
        try:
            resp = requests.post(
                f"{base}/api/auth/login",
                json={"username": uname, "password": pwd},
                timeout=8,
            )
            data = resp.json()
            if resp.status_code != 200:
                self.login_status_lbl.config(text=data.get("detail", "Login failed."))
                return
            self.token = data["access_token"]
            self.user = data["user"]
            if self.role_var.get() == "admin" and self.user["role"] != "admin":
                self.login_status_lbl.config(text="This account is a Security Operator, not Admin.")
                return
            if self.user["role"] == "admin" and self.role_var.get() == "admin":
                self._build_admin_menu()
            else:
                self._build_scanner_screen()
        except Exception as exc:
            self.login_status_lbl.config(text=f"Connection error: {exc}")

    def _open_reset_dialog(self) -> None:
        win = tk.Toplevel(self)
        win.title("Reset Admin Password")
        win.geometry("380x270")
        win.configure(bg="#131C31")

        tk.Label(win, text="Admin Username", bg="#131C31", fg="#CBD5E1").pack(anchor="w", padx=18, pady=(14, 2))
        u_ent = tk.Entry(win, bg="#0F172A", fg="#F8FAFC")
        u_ent.insert(0, "admin")
        u_ent.pack(fill="x", padx=18)

        tk.Label(win, text="Org Reset Key (Demo: 123456)", bg="#131C31", fg="#CBD5E1").pack(anchor="w", padx=18, pady=(10, 2))
        k_ent = tk.Entry(win, show="*", bg="#0F172A", fg="#F8FAFC")
        k_ent.pack(fill="x", padx=18)

        tk.Label(win, text="New Password", bg="#131C31", fg="#CBD5E1").pack(anchor="w", padx=18, pady=(10, 2))
        p_ent = tk.Entry(win, show="*", bg="#0F172A", fg="#F8FAFC")
        p_ent.pack(fill="x", padx=18)

        def submit_reset() -> None:
            try:
                r = requests.post(
                    f"{self.server_url.get().rstrip('/')}/api/auth/reset-admin",
                    json={"username": u_ent.get().strip(), "org_key": k_ent.get().strip(), "new_password": p_ent.get()},
                    timeout=8,
                )
                d = r.json()
                if r.status_code == 200:
                    messagebox.showinfo("Success", d["message"])
                    win.destroy()
                else:
                    messagebox.showerror("Error", d.get("detail", "Reset failed"))
            except Exception as exc:
                messagebox.showerror("Error", str(exc))

        tk.Button(win, text="Reset Admin Password", command=submit_reset, bg="#2563EB", fg="#FFF", relief="flat", pady=7).pack(fill="x", padx=18, pady=16)

    # ------------------------------------------------------------------
    # Admin Quick Launcher Screen
    # ------------------------------------------------------------------
    def _build_admin_menu(self) -> None:
        self._clear_root()
        frame = tk.Frame(self, bg="#0B1120")
        frame.pack(expand=True, fill="both")

        card = tk.Frame(frame, bg="#131C31", highlightbackground="#29354D", highlightthickness=2, padx=28, pady=24)
        card.place(relx=0.5, rely=0.5, anchor="center", width=520)

        tk.Label(card, text=f"Welcome, {self.user['username']} (ADMIN)", font=("Segoe UI", 18, "bold"), bg="#131C31", fg="#F8FAFC").pack(anchor="w")
        tk.Label(
            card,
            text="Manage students/staff, create security operators, or configure Adafruit IO in the Admin Web Portal, or launch the Gate Scanner below.",
            font=("Segoe UI", 10), bg="#131C31", fg="#94A3B8", wraplength=460, justify="left",
        ).pack(anchor="w", pady=(6, 18))

        tk.Button(
            card, text="Open Admin Web Portal in Browser",
            command=lambda: webbrowser.open(self.server_url.get().strip()),
            bg="#2563EB", fg="#FFFFFF", font=("Segoe UI", 12, "bold"), relief="flat", pady=10, cursor="hand2",
        ).pack(fill="x", pady=(0, 10))

        tk.Button(
            card, text="Launch Camera Scanner Mode",
            command=self._build_scanner_screen,
            bg="#059669", fg="#FFFFFF", font=("Segoe UI", 12, "bold"), relief="flat", pady=10, cursor="hand2",
        ).pack(fill="x", pady=(0, 10))

        tk.Button(
            card, text="Logout", command=self._logout,
            bg="#334155", fg="#FFFFFF", font=("Segoe UI", 10), relief="flat", pady=7,
        ).pack(fill="x")

    def _logout(self) -> None:
        self.token = ""
        self.user = None
        self.live_bytes = None
        self.card_bytes = None
        self._build_login_screen()

    # ------------------------------------------------------------------
    # Gate Scanner Screen
    # ------------------------------------------------------------------
    def _build_scanner_screen(self) -> None:
        self._clear_root()
        self.live_bytes = None
        self.card_bytes = None

        # Top Bar
        top = tk.Frame(self, bg="#131C31", padx=16, pady=10)
        top.pack(fill="x")
        tk.Label(
            top, text=f"ID Gate Scanner  |  Operator: {self.user['username']} ({self.user['role'].upper()})",
            font=("Segoe UI", 13, "bold"), bg="#131C31", fg="#F8FAFC",
        ).pack(side="left")

        tk.Button(top, text="Logout", command=self._logout, bg="#DC2626", fg="#FFF", relief="flat", padx=12).pack(side="right")
        if self.user["role"] == "admin":
            tk.Button(
                top, text="Open Admin Web Portal",
                command=lambda: webbrowser.open(self.server_url.get().strip()),
                bg="#2563EB", fg="#FFF", relief="flat", padx=12,
            ).pack(side="right", padx=(0, 8))

        # DB Status Banner
        self.status_banner = tk.Label(
            self, text="Checking enrolled database...", font=("Segoe UI", 11, "bold"),
            bg="#78350F", fg="#FDE68A", pady=7,
        )
        self.status_banner.pack(fill="x")

        # Main 2-column area
        body = tk.Frame(self, bg="#0B1120", padx=16, pady=14)
        body.pack(expand=True, fill="both")
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        # Left column: Live Camera + Captures
        left = tk.Frame(body, bg="#131C31", padx=14, pady=14, highlightbackground="#29354D", highlightthickness=1)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

        self.cam_label = tk.Label(left, text="Starting Camera...", bg="#020617", fg="#94A3B8", width=62, height=18)
        self.cam_label.pack(fill="both", expand=True)

        cap_row = tk.Frame(left, bg="#131C31", pady=10)
        cap_row.pack(fill="x")
        cap_row.columnconfigure(0, weight=1)
        cap_row.columnconfigure(1, weight=1)

        # Slot 1: Live Face
        s1 = tk.Frame(cap_row, bg="#1A2640", padx=8, pady=8)
        s1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        tk.Label(s1, text="1. Person Live Photo", font=("Segoe UI", 10, "bold"), bg="#1A2640", fg="#F8FAFC").pack()
        self.live_thumb_lbl = tk.Label(s1, text="Not captured", bg="#090E1A", fg="#64748B", height=6)
        self.live_thumb_lbl.pack(fill="x", pady=6)
        b1 = tk.Frame(s1, bg="#1A2640")
        b1.pack(fill="x")
        tk.Button(b1, text="Take Live Pic", command=self._capture_live, bg="#2563EB", fg="#FFF", relief="flat", pady=5).pack(side="left", expand=True, fill="x", padx=(0, 4))
        tk.Button(b1, text="Load File", command=self._load_live_file, bg="#334155", fg="#FFF", relief="flat", pady=5).pack(side="left")

        # Slot 2: ID Card
        s2 = tk.Frame(cap_row, bg="#1A2640", padx=8, pady=8)
        s2.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        tk.Label(s2, text="2. ID Card Photo", font=("Segoe UI", 10, "bold"), bg="#1A2640", fg="#F8FAFC").pack()
        self.card_thumb_lbl = tk.Label(s2, text="Not captured", bg="#090E1A", fg="#64748B", height=6)
        self.card_thumb_lbl.pack(fill="x", pady=6)
        b2 = tk.Frame(s2, bg="#1A2640")
        b2.pack(fill="x")
        tk.Button(b2, text="Take ID Card Pic", command=self._capture_card, bg="#7C3AED", fg="#FFF", relief="flat", pady=5).pack(side="left", expand=True, fill="x", padx=(0, 4))
        tk.Button(b2, text="Load File", command=self._load_card_file, bg="#334155", fg="#FFF", relief="flat", pady=5).pack(side="left")

        tk.Button(
            left, text="VERIFY ID & FACE NOW", command=self._verify_now,
            bg="#059669", fg="#FFFFFF", font=("Segoe UI", 14, "bold"), relief="flat", pady=10, cursor="hand2",
        ).pack(fill="x", pady=(4, 0))

        # Right column: Result Panel
        self.result_panel = tk.Frame(body, bg="#131C31", padx=18, pady=18, highlightbackground="#29354D", highlightthickness=2)
        self.result_panel.grid(row=0, column=1, sticky="nsew")
        self._render_result_placeholder()

        # Start camera + poll status
        cam_ok = self.camera.start()
        if not cam_ok:
            self.cam_label.config(text="No camera detected — use 'Load File' buttons below to test with images.")
        self._refresh_scanner_status()
        self._update_camera_loop()

    def _refresh_scanner_status(self) -> None:
        try:
            r = requests.get(
                f"{self.server_url.get().rstrip('/')}/api/scanner/status",
                headers=self._api_headers(),
                timeout=5,
            )
            if r.status_code == 200:
                d = r.json()
                if d["has_data"]:
                    self.status_banner.config(text=d["message"], bg="#064E3B", fg="#6EE7B7")
                else:
                    self.status_banner.config(text=d["message"], bg="#78350F", fg="#FDE68A")
        except Exception as exc:
            self.status_banner.config(text=f"Backend unreachable: {exc}", bg="#7F1D1D", fg="#FCA5A5")

    def _update_camera_loop(self) -> None:
        if not hasattr(self, "cam_label") or not self.cam_label.winfo_exists():
            return
        frame = self.camera.read_bgr()
        if frame is not None:
            self.current_frame_bgr = frame
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            im = Image.fromarray(rgb)
            im.thumbnail((560, 340), Image.Resampling.BILINEAR)
            self._preview_photo = ImageTk.PhotoImage(im)
            self.cam_label.config(image=self._preview_photo, text="")
        self.after(35, self._update_camera_loop)

    def _capture_live(self) -> None:
        if self.current_frame_bgr is None:
            messagebox.showwarning("No Camera", "Camera frame unavailable. Use 'Load File' instead.")
            return
        self.live_bytes = self._encode_bgr_jpg(self.current_frame_bgr)
        self._live_thumb = self._bytes_to_photo(self.live_bytes, (190, 110))
        self.live_thumb_lbl.config(image=self._live_thumb, text="", height=0)

    def _capture_card(self) -> None:
        if self.current_frame_bgr is None:
            messagebox.showwarning("No Camera", "Camera frame unavailable. Use 'Load File' instead.")
            return
        self.card_bytes = self._encode_bgr_jpg(self.current_frame_bgr)
        self._card_thumb = self._bytes_to_photo(self.card_bytes, (190, 110))
        self.card_thumb_lbl.config(image=self._card_thumb, text="", height=0)

    def _load_live_file(self) -> None:
        path = filedialog.askopenfilename(title="Select Live Face Photo", filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.webp")])
        if not path:
            return
        with open(path, "rb") as f:
            self.live_bytes = f.read()
        self._live_thumb = self._bytes_to_photo(self.live_bytes, (190, 110))
        self.live_thumb_lbl.config(image=self._live_thumb, text="", height=0)

    def _load_card_file(self) -> None:
        path = filedialog.askopenfilename(title="Select ID Card Photo", filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.webp")])
        if not path:
            return
        with open(path, "rb") as f:
            self.card_bytes = f.read()
        self._card_thumb = self._bytes_to_photo(self.card_bytes, (190, 110))
        self.card_thumb_lbl.config(image=self._card_thumb, text="", height=0)

    def _render_result_placeholder(self) -> None:
        for w in self.result_panel.winfo_children():
            w.destroy()
        self.result_panel.config(bg="#131C31", highlightbackground="#29354D")
        tk.Label(self.result_panel, text="Awaiting Verification", font=("Segoe UI", 18, "bold"), bg="#131C31", fg="#F8FAFC").pack(pady=(80, 10))
        tk.Label(
            self.result_panel,
            text="1) Take Live Pic\n2) Take ID Card Pic\n3) Click 'VERIFY ID & FACE NOW'",
            font=("Segoe UI", 12), bg="#131C31", fg="#94A3B8", justify="center",
        ).pack()

    def _verify_now(self) -> None:
        if not self.live_bytes or not self.card_bytes:
            messagebox.showwarning("Missing Photos", "Please capture or load BOTH the Live Face photo and the ID Card photo.")
            return
        try:
            resp = requests.post(
                f"{self.server_url.get().rstrip('/')}/api/scanner/verify",
                headers=self._api_headers(),
                files={
                    "live_image": ("live.jpg", self.live_bytes, "image/jpeg"),
                    "id_card_image": ("card.jpg", self.card_bytes, "image/jpeg"),
                },
                timeout=20,
            )
            res = resp.json()
            if resp.status_code != 200:
                messagebox.showerror("Verification Error", res.get("detail", "Verification failed"))
                return
            self._render_result(res)
            self._refresh_scanner_status()
        except Exception as exc:
            messagebox.showerror("Network Error", str(exc))

    def _render_result(self, res: dict) -> None:
        for w in self.result_panel.winfo_children():
            w.destroy()

        status_str = res["status"]
        if status_str == "VALID":
            bg, border, fg = "#064E3B", "#10B981", "#ECFDF5"
            headline = f"VALID: {res['name']}"
        elif status_str == "NO_DATA":
            bg, border, fg = "#78350F", "#F59E0B", "#FEF3C7"
            headline = "NO DATA ENROLLED"
        else:
            bg, border, fg = "#7F1D1D", "#EF4444", "#FEE2E2"
            headline = "INVALID / FAKE ID"

        self.result_panel.config(bg=bg, highlightbackground=border)
        tk.Label(self.result_panel, text=status_str, font=("Segoe UI", 13, "bold"), bg="#000000", fg=fg, padx=14, pady=4).pack(anchor="w")
        tk.Label(self.result_panel, text=headline, font=("Segoe UI", 21, "bold"), bg=bg, fg="#FFFFFF", wraplength=340, justify="left").pack(anchor="w", pady=(12, 4))

        if res.get("student_id"):
            tk.Label(
                self.result_panel,
                text=f"ID: {res['student_id']}  |  {res.get('role_type', '')}  |  {res.get('department', '')}",
                font=("Segoe UI", 12, "bold"), bg=bg, fg=fg,
            ).pack(anchor="w", pady=(0, 10))

        tk.Label(
            self.result_panel,
            text=res.get("reason", ""),
            font=("Segoe UI", 11), bg=bg, fg=fg, wraplength=340, justify="left",
        ).pack(anchor="w", pady=(4, 16))

        scores_text = (
            f"Overall Confidence: {res.get('overall_confidence', 0)}%\n"
            f"Live vs Enrolled Ref: {round(res.get('live_vs_ref_score', 0) * 100)}%\n"
            f"ID Card vs Enrolled Ref: {round(res.get('card_vs_ref_score', 0) * 100)}%\n"
            f"Live Face vs ID Card: {round(res.get('live_vs_card_score', 0) * 100)}%\n"
            f"QR Integrity: {res.get('qr_verified', 'N/A')}"
        )
        tk.Label(
            self.result_panel, text=scores_text, font=("Consolas", 11), bg="#090E1A", fg="#E2E8F0",
            padx=12, pady=12, justify="left", anchor="w",
        ).pack(fill="x", pady=(6, 14))

        tk.Button(
            self.result_panel, text="Clear / Next Scan", command=self._render_result_placeholder,
            bg="#0F172A", fg="#FFFFFF", font=("Segoe UI", 11, "bold"), relief="flat", pady=8,
        ).pack(fill="x")

    def _on_close(self) -> None:
        self.camera.stop()
        self.destroy()


def main() -> None:
    parser = argparse.ArgumentParser(description="Raspberry Pi Fake ID Card Scanner App")
    parser.add_argument("--server", default=os.environ.get("ID_DETECTOR_SERVER", "http://localhost:8000"), help="Backend URL")
    args = parser.parse_args()
    app = FakeIDScannerApp(default_server=args.server)
    app.mainloop()


if __name__ == "__main__":
    main()
