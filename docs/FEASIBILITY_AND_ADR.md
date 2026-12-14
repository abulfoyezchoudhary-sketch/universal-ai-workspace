# Technical Feasibility Report & Architecture Decision Record (Stage 0)

## 1. Detected Development Environment
- **OS:** Debian GNU/Linux 12 (bookworm), kernel `6.12.105+`, `x86_64`
- **CPU / RAM / Disk:** 2 vCPUs, 7.8 GiB RAM (7.0 GiB available), 20G volume (7.1G free)
- **GPU:** No NVIDIA GPU detected
- **Runtimes:** Python 3.11.2, Node.js v18.20.4, npm 9.2.0, git 2.39.5, FFmpeg 5.1.9
- **Installed Browsers:** `/usr/bin/chromium` and `/usr/bin/google-chrome` (Chromium 156.0.8078.114)
- **Key Python Libraries Available:** FastAPI, Uvicorn, Pydantic v2, httpx, websockets, cryptography, NumPy, SciPy, sqlite3

## 2. Technical Feasibility Report

| Feature or Integration | Supported Implementation Method | Requirements or Credentials | Status |
|---|---|---|---|
| Local Desktop Shell & Installer | Electron (`desktop/main.js`, `electron-builder`) | Node.js 18+ & `npm install` on target OS | Implementable (source & scripts delivered; native installer build runs on target OS) |
| Local Backend & Durable SQLite | Python FastAPI + SQLite WAL + versioned migrations | Python 3.11+ | **Verified** |
| Encrypted Secrets Vault & Policy Engine | `cryptography.fernet` + deterministic path/tool/injection checks | None (local key file, 0600 permissions) | **Verified** |
| Live Browser Manager (Isolated Profiles) | Native Chrome DevTools Protocol (CDP) over WebSocket + Playwright adapter | Installed Chromium/Chrome/Edge; manual user sign-in inside isolated profile | **Verified** (live Chromium 156 tested) |
| Desktop Application Discovery & Control | OS PATH discovery + controlled subprocess launch + Emergency Stop | Installed desktop/CLI apps | **Verified** (foundation tested; OS-specific UI Automation adapters per platform) |
| Media Engine (Inspect, Transcode, Verify) | FFmpeg + FFprobe CLI | FFmpeg on PATH | **Verified** |
| Local Open-Weight Models (Ollama) | OpenAI-compatible HTTP adapter (`http://127.0.0.1:11434/v1`) | Local Ollama server & downloaded weights | Implementable (untested live without running Ollama daemon) |
| Cloud Open-Weight APIs (Groq/OpenRouter) | OpenAI-compatible HTTPS adapter + Vault key | User-supplied API key | Implementable (error paths 401/429/503/malformed JSON verified via MockTransport) |
| Consumer-only Web AI Services (e.g. Google Flow / Flow Music) | No official public API; permitted manual browser handoff only | User account & service ToS compliance | **Blocked / Unsupported** for headless API automation |

## 3. Architecture Decision Record (ADR)
- **Desktop Shell:** Electron chosen over Tauri for mature cross-platform Node/Python process supervision, Chromium window management, and NSIS/DMG/AppImage packaging without requiring a Rust toolchain on every contributor machine.
- **Local Backend:** Python + FastAPI chosen for native access to SQLite, `cryptography`, `websockets` (CDP), `httpx`, NumPy/SciPy audio analysis, and FFmpeg orchestration in a single clean local process.
- **Database:** Local SQLite with WAL mode and numbered SQL migrations (`001_initial_schema.sql`) — zero external DB server required for a single-user desktop app.
- **Browser Automation:** Native CDP driver (`websockets`) paired with optional Playwright support so Chromium/Chrome/Edge automation works out-of-the-box without mandatory multi-hundred-MB browser redownloads.
