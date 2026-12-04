# 🎓 IntelliProctor

**AI-powered online exam proctoring system.** IntelliProctor watches a candidate's webcam and microphone during an exam, detects suspicious behaviour in real time, scores it, and automatically terminates the session when the risk gets too high. Every incident is logged with a snapshot so an administrator can review it later.

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![MediaPipe](https://img.shields.io/badge/MediaPipe-0.10.x-0097A7)
![YOLOv8](https://img.shields.io/badge/YOLOv8-Ultralytics-111F68)
![SQLite](https://img.shields.io/badge/SQLite-SQLAlchemy-003B57?logo=sqlite&logoColor=white)

![IntelliProctor demo](assets/demo.gif)

*Live demo: holding up a phone raises the cheating score from 0 to 5 (Suspicious), then 10 (Violation), and each event is logged.*

---

## 📸 Screenshots

| Live proctoring | Violation warning | Admin dashboard |
|---|---|---|
| ![Live proctoring](assets/dashboard.png) | ![Violation warning](assets/violation.png) | ![Admin dashboard](assets/admin.png) |

---

## ✨ Features

**Detection**
- 👤 **Face presence**: flags a candidate whose face is missing for more than 8 seconds (MediaPipe Face Detection).
- 👀 **Gaze and head-pose tracking**: combines head yaw/pitch and iris position from MediaPipe Face Mesh; flags sustained looking away (4 seconds).
- 📱 **Phone detection**: YOLOv8 detects a mobile phone in frame.
- 👥 **Multiple people**: YOLOv8 detects more than one person in frame.
- 🎤 **Suspicious audio**: the browser's Web Audio API detects sustained speech (about 2 seconds above a volume threshold).
- 🪟 **Tab switching**: detects when the candidate leaves the exam tab or window.

**Scoring and enforcement**
- Cumulative risk score (0–20) instead of one-strike flagging, which avoids penalising brief glitches.
- Three states: **Normal**, **Suspicious** (score ≥ 5), **Violation** (score ≥ 10).
- **Auto-termination** when the score reaches 20.
- **Score recovery**: after 20 seconds of clean behaviour, the score drops by 1 every 10 seconds.
- Snapshot is saved only when a *new* violation reason appears, to avoid storing hundreds of near-identical images.

**Admin dashboard**
- Password-protected portal listing all sessions, with search by student or exam ID and a status filter.
- Per-session timeline of violations with snapshots (click to zoom).
- Score-over-time chart (Chart.js).

---

## 🧠 How it works

```mermaid
flowchart LR
    A[Browser<br/>webcam + mic + tab events] -- "JPEG frame every 2 s<br/>+ audio / tab flags" --> B[FastAPI<br/>/api/analyze]
    B --> C[Face detection<br/>MediaPipe]
    B --> D[Gaze tracking<br/>MediaPipe Face Mesh]
    B --> E[Phone / people<br/>YOLOv8]
    C & D & E --> F[ProctoringSession<br/>cumulative score]
    F --> G[(SQLite<br/>sessions + violations)]
    F --> H[snapshots/*.jpg]
    F -- "status, score, reasons" --> A
    G --> I[Admin dashboard]
```

### Scoring table

| Event | Points per analysed frame |
|---|---|
| Face missing > 8 s | +3 |
| Looking away > 4 s | +3 |
| Phone detected | +5 |
| Multiple persons detected | +5 |
| Suspicious audio | +3 |
| Tab switched / window blurred | +5 |

The total is capped at **20**. Reaching 20 terminates the exam.

---

## 🛠️ Tech stack

| Layer | Technology |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| AI / CV | MediaPipe, YOLOv8 (Ultralytics), OpenCV, PyTorch |
| Database | SQLite via SQLAlchemy ORM |
| Frontend | Vanilla HTML, CSS, JavaScript, Chart.js |
| Deployment | Render (backend, see `render.yaml`) |

---

## 📁 Project structure

```
IntelliProctor/
├── backend/
│   ├── main.py               # FastAPI app, CORS, static snapshot serving
│   ├── database.py           # SQLAlchemy engine and session
│   ├── models.py             # Session and Violation models
│   ├── requirements.txt
│   ├── ai/
│   │   ├── face_detection.py # Face presence check
│   │   ├── eye_tracking.py   # Head pose + iris gaze
│   │   ├── phone_detection.py# YOLOv8 phone / multi-person detection
│   │   └── cheating_logic.py # ProctoringSession: scoring and decay
│   ├── routers/
│   │   └── analyze.py        # API routes
│   ├── test_decay_sim.py     # Score decay simulation
│   └── test_db_manual.py     # Database and cascade-delete test
├── frontend/
│   ├── index.html, app.js    # Candidate exam interface
│   ├── admin.html, admin.js  # Admin dashboard
│   └── style.css
├── render.yaml               # Render deployment blueprint
└── README.md
```

---

## 🚀 Getting started

### Prerequisites
- Python 3.11 (recommended; MediaPipe is pinned to `<0.10.30`)
- A webcam and microphone
- A modern browser (Chrome or Edge recommended)

### 1. Clone

```bash
git clone https://github.com/VyomDesai02/IntelliProctor.git
cd IntelliProctor
```

### 2. Run the backend

```bash
cd backend
python -m venv venv

# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
uvicorn main:app --reload
```

The API runs at `http://localhost:8000`. The YOLOv8 weights (`yolov8s.pt`) are downloaded automatically by Ultralytics on first run, and the SQLite database (`proctoring.db`) is created automatically.

### 3. Run the frontend

In a second terminal:

```bash
cd frontend
python -m http.server 3000
```

Open **http://localhost:3000** and allow camera and microphone access.

> The frontend uses `http://localhost:8000/api` when served from `localhost` or `127.0.0.1`, and the deployed backend URL otherwise (see `API_URL` at the top of `app.js` and `admin.js`).

### 4. Admin dashboard

Open `http://localhost:3000/admin.html` (or use the link on the setup screen).

---

## ⚙️ Configuration

| Variable | Default | Description |
|---|---|---|
| `ADMIN_PASSWORD` | `admin123` | Admin dashboard password. **Set your own for any real deployment.** |
| `YOLO_MODEL` | `yolov8s.pt` | YOLO weights to load. Use `yolov8n.pt` on low-memory hosts. |

```bash
# macOS / Linux
export ADMIN_PASSWORD="a-strong-password"
# Windows PowerShell
$env:ADMIN_PASSWORD = "a-strong-password"
```

---

## 🔌 API reference

Base path: `/api`. Routes marked 🔒 require an `X-Admin-Token` header, obtained from `/admin/auth`.

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/session/start` | Start a session (`student_name`, `exam_id`); returns `session_id` |
| `POST` | `/analyze` | Analyse a base64 JPEG frame (`frame`, `session_id`, `noise_detected`, `tab_switched`); returns status, score, reasons |
| `POST` | `/session/{id}/end` | End a session; returns final score and duration |
| `POST` | `/admin/auth` | Exchange the admin password for a token |
| `GET` | `/sessions` 🔒 | List all sessions |
| `GET` | `/session/{id}` 🔒 | Session details with violation log |
| `POST` | `/session/reset` 🔒 | Clear all in-memory session state |

Interactive docs are available at `http://localhost:8000/docs` while the server runs.

---

## 🧪 Tests

Run from the `backend/` folder:

```bash
python test_decay_sim.py   # score build-up and grace-period decay
python test_db_manual.py   # DB models, relationships and cascade deletion
```

---

## ☁️ Deployment

The backend ships with a Render blueprint (`render.yaml`): it installs the CPU build of PyTorch, runs Uvicorn, and defaults to the smaller `yolov8n.pt` model for low-RAM hosts. Set `ADMIN_PASSWORD` in the Render dashboard. The static frontend can be hosted on Netlify or GitHub Pages; update `API_URL` in `app.js` and `admin.js` to your Render URL.

---

## ⚠️ Known limitations

- Live session state is held in memory, so the backend should run as a single worker and active sessions are lost on restart.
- Audio and tab-switch signals come from the browser and can be tampered with. IntelliProctor is a deterrent and review aid, not proof of cheating.
- Detection thresholds are tuned for a typical laptop webcam; lighting and camera angle affect accuracy.

---

## 🗺️ Roadmap

- [ ] Per-student authentication and exam scheduling
- [ ] Thread-safe detectors and a shared session store for multi-user scaling
- [ ] Exportable session reports (PDF/CSV)

---

## 👤 Author

**Vyom Desai**

[LinkedIn](https://www.linkedin.com/in/vyom-desai-01a34637a/?skipRedirect=true)
