# Universal Autonomous AI Desktop Workspace (v0.1.0)

A local-first, modular personal desktop AI workspace combining an **Electron desktop shell**, **React + TypeScript frontend**, **Python/FastAPI local backend**, **SQLite durable task engine with versioned migrations**, **Fernet-encrypted Secrets Vault**, **deterministic Security & Policy Engine**, **Live Chromium/Chrome CDP Browser Manager**, **Desktop Control Foundation**, **FFmpeg Media Engine**, and **Evidence-Based Quality Verification**.

## Quick Start (Windows / macOS / Linux)

1. **Install Backend Dependencies**
   ```bash
   pip install -r requirements.txt
   ```
2. **Run the Automated Verification Suite (Appendix A + All 20 Appendix C Scenarios)**
   ```bash
   python3 tests/run_verification_suite.py
   ```
3. **Start the Local Backend**
   ```bash
   python3 -m uvicorn backend.api.server:app --host 127.0.0.1 --port 8780
   ```
4. **Install & Launch Frontend + Electron Desktop Shell**
   ```bash
   cd frontend && npm install && npm run dev
   cd ../desktop && npm install && npm start
   ```
5. **Build Installers**
   ```bash
   cd desktop
   npm run package:win   # Windows NSIS installer
   npm run package:mac   # macOS DMG
   npm run package:linux # Linux AppImage
   ```

## Documentation Index
- `docs/FEASIBILITY_AND_ADR.md` — Environment inspection, 4-column feasibility table, and Architecture Decision Record
- `docs/ARCHITECTURE.md` — Core services, communication contracts, and data models
- `docs/SECURITY.md` — Permission boundaries, Fernet secrets vault, prompt-injection defence, and audit trail
- `docs/INTEGRATIONS.md` — Honest connector and integration status matrix
- `docs/TESTING.md` — Verification layers, live Chromium tests, and all 20 Appendix C scenarios
- `docs/USER_GUIDE.md` — Daily operation, isolated profiles, approvals, and emergency stop
- `docs/DEVELOPMENT.md`, `docs/TROUBLESHOOTING.md`, `docs/CHANGELOG.md`, `docs/KNOWN_LIMITATIONS.md`
