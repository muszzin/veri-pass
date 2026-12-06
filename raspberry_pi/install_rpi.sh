#!/usr/bin/env bash
set -euo pipefail

echo "=== Installing Fake ID Card Detector for Raspberry Pi Linux ==="

sudo apt-get update
sudo apt-get install -y python3 python3-pip python3-venv python3-tk python3-opencv libgl1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"
python3 -m venv .venv --system-site-packages
source .venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

echo "Downloading OpenCV YuNet & SFace face models..."
python3 backend/model_loader.py

# Create Desktop launcher for the Scanner App
DESKTOP_DIR="$HOME/Desktop"
mkdir -p "$DESKTOP_DIR"
cat > "$DESKTOP_DIR/FakeIDScanner.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Fake ID Card Scanner
Comment=Launch Raspberry Pi Fake ID Card Detector App
Exec=$PROJECT_DIR/.venv/bin/python $PROJECT_DIR/raspberry_pi/pi_scanner_app.py --server http://localhost:8000
Terminal=false
Categories=Utility;Security;
EOF
chmod +x "$DESKTOP_DIR/FakeIDScanner.desktop"

echo ""
echo "Installation complete!"
echo "1) Start Backend + Web Portal:  source .venv/bin/activate && python3 run_server.py"
echo "2) Start Pi Scanner App:        source .venv/bin/activate && python3 raspberry_pi/pi_scanner_app.py"
echo "   (Or double-click 'FakeIDScanner' on the Raspberry Pi Desktop)"
