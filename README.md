# SENTINEL-ID — Fake ID Card Detector

Real-time **Face + ID Card Verification System** built with **FastAPI**, **OpenCV (YuNet + SFace)**, a **Raspberry Pi Linux Camera App**, and **Adafruit IO** cloud logging.

---

## Quick Start (Run in 3 Steps)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Start the backend & web portal (auto-downloads AI models on first run)
python run_server.py
```

3. Open **`http://localhost:8000`** in your browser *(or `http://<YOUR-PC-IP>:8000` from another device)*.

---

## Default Login & Reset Key

| Account | Username | Password | Notes |
| :--- | :--- | :--- | :--- |
| **Admin** | `admin` | `admin` | Full control (enroll, delete, operators, logs) |
| **Security Operator** | *(Created by Admin)* | *(Set by Admin)* | Gate scanner access only |
| **Admin Reset Key** | — | `123456` | Used on **Forgot Admin Password** |

---

## System Diagrams

### 1. End-to-End Flow Graph
![Workflow Diagram](docs/workflow_diagram.png)

### 2. System Block Diagram
![Block Diagram](docs/block_diagram.png)

> **How Adafruit IO fits in:** Adafruit IO is a free IoT cloud dashboard—it cannot run AI models directly. The **Python Backend** runs the YuNet + SFace face/ID check locally (on your PC or Raspberry Pi) and automatically sends each scan result (`VALID` / `INVALID`, student name, ID, and confidence %) to **Adafruit IO**.

---

## Step-by-Step User Manual

### Part 1: Admin Portal (`http://localhost:8000`)

1. **Sign In** with `admin` / `admin`.
   - *Forgot password?* Click **Forgot Admin Password**, enter Org Key **`123456`**, and set a new password.
2. **Initial Empty State**:
   - On first launch, a banner warns **"No Reference Data Enrolled (0 records)"**.
   - Scanning is blocked (`NO_DATA`) until at least 1 student or staff member is added.
3. **Add Students / Staff** *(Student Directory tab)*:
   - Enter **Student ID** (e.g., `STU001`), **Full Name**, **Department**, and **Category**.
   - Upload a **Reference Face Photo** (or click **Capture via Webcam**).
   - Click **Enroll & Generate QR Card**.
   - Click **View QR Card** -> **Download PNG** if you want a printable ID card with a signed QR code.
4. **Delete or Shuffle Data** *(Student Directory tab)*:
   - Click **Delete** on any student card to remove them immediately.
   - Click **Clear All** to wipe the list and enroll a fresh batch.
5. **Create Security Operator Logins** *(Security Operators tab)*:
   - Enter a **Security ID** (e.g., `gate1_sec`), **Full Name**, and **Password**.
   - Click **Create Operator Account**. You can disable, reset passwords, or delete operators anytime.

---

### Part 2: Security Operator Scanning

Operators can scan using **either** the **Raspberry Pi App** or the **Gate Scanner** tab in a web browser:

1. **Sign In** using the **Security ID & Password** created by the Admin.
2. **Check Status Banner**: Confirm it shows **Green (`Ready`)** and not **Amber (`No Data Enrolled`)**.
3. **Capture 2 Photos**:
   - Click **Take Live Pic** *(capture the person's face)*.
   - Click **Take ID Card Pic** *(capture the ID card flat in front of the camera)*.
   - *(Tip: Use **Upload** / **Load File** if testing with saved images.)*
4. **Click `VERIFY ID & FACE NOW`**:
   - **GREEN (`VALID`)**: Live face, ID card photo, QR code, and database record all match -> displays Name, ID, and confidence %.
   - **RED (`INVALID`)**: Fake, photo-swapped, tampered, or deleted student -> displays exact mismatch reason.

---

### Part 3: Raspberry Pi Setup (Linux)

Run these commands on your Raspberry Pi (with a Pi Camera or USB webcam attached):

```bash
cd ~/TCG
chmod +x raspberry_pi/install_rpi.sh
./raspberry_pi/install_rpi.sh
```

**Launch the Pi Scanner App:**
- **If backend runs on your PC** (replace with your PC's Wi-Fi IP):
  ```bash
  source ~/TCG/.venv/bin/activate
  python3 raspberry_pi/pi_scanner_app.py --server http://192.168.1.50:8000
  ```
- **If backend runs on the Raspberry Pi itself**:
  - Terminal 1: `source ~/TCG/.venv/bin/activate && python3 run_server.py`
  - Terminal 2: Double-click **Fake ID Card Scanner** on the Raspberry Pi Desktop.

---

### Part 4: Adafruit IO Free Cloud Setup

1. Create a free account at [io.adafruit.com](https://io.adafruit.com) and copy your **Username** and **Active Key** (*My Key* icon).
2. In the Admin Portal, open **Audit & Adafruit IO**.
3. Check **Enable Real-Time Adafruit IO Cloud Telemetry**, paste your **Username** and **Key**, and click **Test Adafruit IO Connection**.
4. Click **Save Configuration**. Every scan now pushes live data to 5 feeds:

| Feed Key | Data Sent |
| :--- | :--- |
| `id-detector-status` | `VALID`, `INVALID`, or `NO_DATA` |
| `id-detector-student` | `STU001 \| Aarav Sharma` |
| `id-detector-confidence` | Match score (`0–100`) |
| `id-detector-enrolled` | Total enrolled students |
| `id-detector-log` | Full JSON scan summary |

---

## 5-Student Accuracy Test Checklist

- [ ] **Step 1 (Empty Check):** Start fresh with 0 records -> confirm **"No Data"** warning appears.
- [ ] **Step 2 (Add 5):** Enroll 5 students (`STU001`–`STU005`) and download their QR ID cards.
- [ ] **Step 3 (Valid Check):** Scan Student 1's face + Student 1's card -> turns **GREEN (`VALID`)**.
- [ ] **Step 4 (Fake Check):** Scan Student 1's face + Student 2's card -> turns **RED (`INVALID`)**.
- [ ] **Step 5 (Delete & Shuffle):** Delete 1 student & re-scan (turns **RED**), then click **Clear All**, enroll 5 new students, and verify again.

To run the automated test suite anytime:
```bash
python tests/test_e2e.py
```

---

<details>
<summary><strong>Project Files & Troubleshooting Reference (Click to expand)</strong></summary>

### Folder Overview
- `backend/` — FastAPI server (`main.py`), SQLite DB (`database.py`), Auth (`auth.py`), AI engine (`verifier.py`), QR card generator (`id_card_generator.py`), Adafruit IO client (`adafruit_client.py`)
- `frontend/` — Modern Admin & Web Scanner UI (`index.html`, `styles.css`, `app.js`)
- `raspberry_pi/` — Linux Tkinter camera app (`pi_scanner_app.py`) & setup script (`install_rpi.sh`)
- `docs/` — Flow graph (`workflow_diagram.png`) & block diagram (`block_diagram.png`)
- `tests/test_e2e.py` — Automated biometric verification tests

### Common Fixes
- **Browser webcam blocked on LAN IP:** Browsers block camera access on non-HTTPS LAN URLs. Use `http://localhost:8000` on the host, use **Upload**, or use `pi_scanner_app.py` on the Raspberry Pi.
- **Pi can't connect to PC backend:** Allow port `8000` in your PC firewall and make sure both devices are on the same Wi-Fi.
- **Card face not detected:** Hold the card flat without plastic glare. The backend automatically tests 90°/180°/270° rotations.

</details>
