"""Cross-platform launcher for the Fake ID Card Detector Backend & Web Portal."""

import socket
import uvicorn


def _get_lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"


if __name__ == "__main__":
    lan_ip = _get_lan_ip()
    print("=" * 64)
    print("  Fake ID Card Detector Server Starting")
    print(f"  Local Portal:      http://localhost:8000")
    print(f"  LAN / Pi Portal:   http://{lan_ip}:8000")
    print("  Default Admin:     admin / admin   (Org Reset Key: 123456)")
    print("=" * 64)
    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=False)
