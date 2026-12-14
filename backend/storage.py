from __future__ import annotations

import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .schemas import (
    ApprovalRequest,
    Asset,
    AuditEvent,
    BrowserProfile,
    ModelDefinition,
    ModelProvider,
    Project,
    QualityCheck,
    Task,
    UserPreference,
)
from .security.secrets_vault import redact_secrets


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WorkspaceStorage:
    """Transactional local SQLite storage with versioned schema migrations."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._apply_migrations()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _apply_migrations(self) -> None:
        mig_dir = Path(__file__).resolve().parent / "migrations"
        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            frozen_mig = Path(sys._MEIPASS) / "backend" / "migrations"
            if frozen_mig.exists():
                mig_dir = frozen_mig
        sql_files = sorted(mig_dir.glob("*.sql"))
        with self._connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
            )
            applied = {
                row["version"] for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for f in sql_files:
                ver = int(f.name.split("_")[0])
                if ver not in applied:
                    conn.executescript(f.read_text(encoding="utf-8"))
                    conn.execute(
                        "INSERT OR REPLACE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                        (ver, utc_now()),
                    )

    # --- Preferences ---
    def get_preferences(self) -> UserPreference:
        with self._connect() as conn:
            row = conn.execute("SELECT payload_json FROM user_preferences WHERE id = 1").fetchone()
            if not row:
                pref = UserPreference()
                self.save_preferences(pref)
                return pref
            return UserPreference.model_validate_json(row["payload_json"])

    def save_preferences(self, pref: UserPreference) -> UserPreference:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO user_preferences (id, payload_json, updated_at)
                VALUES (1, ?, ?)
                ON CONFLICT(id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (pref.model_dump_json(), utc_now()),
            )
        return pref

    # --- Providers & Models ---
    def upsert_provider(self, provider: ModelProvider) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_providers (provider_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(provider_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (provider.provider_id, provider.model_dump_json(), utc_now()),
            )

    def list_providers(self) -> List[ModelProvider]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload_json FROM model_providers ORDER BY provider_id").fetchall()
            return [ModelProvider.model_validate_json(r["payload_json"]) for r in rows]

    def upsert_model(self, model: ModelDefinition) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO model_definitions (model_id, provider_id, payload_json, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (model.model_id, model.provider_id, model.model_dump_json(), utc_now()),
            )

    def list_models(self) -> List[ModelDefinition]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload_json FROM model_definitions ORDER BY model_id").fetchall()
            return [ModelDefinition.model_validate_json(r["payload_json"]) for r in rows]

    # --- Browser Profiles ---
    def upsert_browser_profile(self, profile: BrowserProfile) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO browser_profiles (profile_id, payload_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(profile_id) DO UPDATE SET payload_json = excluded.payload_json, updated_at = excluded.updated_at
                """,
                (profile.profile_id, profile.model_dump_json(), utc_now()),
            )

    def list_browser_profiles(self) -> List[BrowserProfile]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload_json FROM browser_profiles ORDER BY profile_id").fetchall()
            return [BrowserProfile.model_validate_json(r["payload_json"]) for r in rows]

    def get_browser_profile(self, profile_id: str) -> Optional[BrowserProfile]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM browser_profiles WHERE profile_id = ?", (profile_id,)
            ).fetchone()
            return BrowserProfile.model_validate_json(row["payload_json"]) if row else None

    # --- Projects ---
    def upsert_project(self, project: Project) -> Project:
        now = utc_now()
        if not project.created_at:
            project.created_at = now
        project.updated_at = now
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, title, directory, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    title = excluded.title,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (project.project_id, project.title, project.directory, project.model_dump_json(), project.created_at, now),
            )
        return project

    def list_projects(self) -> List[Project]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload_json FROM projects ORDER BY updated_at DESC").fetchall()
            return [Project.model_validate_json(r["payload_json"]) for r in rows]

    # --- Tasks ---
    def save_task(self, task: Task) -> Task:
        now = utc_now()
        if not task.created_at:
            task.created_at = now
        task.updated_at = now
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO tasks (task_id, project_id, correlation_id, state, payload_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    state = excluded.state,
                    payload_json = excluded.payload_json,
                    updated_at = excluded.updated_at
                """,
                (task.task_id, task.project_id, task.correlation_id, task.state, task.model_dump_json(), task.created_at, now),
            )
        return task

    def get_task(self, task_id: str) -> Optional[Task]:
        with self._connect() as conn:
            row = conn.execute("SELECT payload_json FROM tasks WHERE task_id = ?", (task_id,)).fetchone()
            return Task.model_validate_json(row["payload_json"]) if row else None

    def list_tasks(self, limit: int = 50) -> List[Task]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM tasks ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [Task.model_validate_json(r["payload_json"]) for r in rows]

    # --- Approvals ---
    def save_approval(self, req: ApprovalRequest) -> ApprovalRequest:
        if not req.created_at:
            req.created_at = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO approvals (approval_id, task_id, decision, payload_json, created_at, decided_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(approval_id) DO UPDATE SET
                    decision = excluded.decision,
                    payload_json = excluded.payload_json,
                    decided_at = excluded.decided_at
                """,
                (req.approval_id, req.task_id, req.decision, req.model_dump_json(), req.created_at, req.decided_at),
            )
        return req

    def list_approvals(self, task_id: Optional[str] = None) -> List[ApprovalRequest]:
        with self._connect() as conn:
            if task_id:
                rows = conn.execute(
                    "SELECT payload_json FROM approvals WHERE task_id = ? ORDER BY created_at DESC", (task_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT payload_json FROM approvals ORDER BY created_at DESC LIMIT 50").fetchall()
            return [ApprovalRequest.model_validate_json(r["payload_json"]) for r in rows]

    # --- Assets & Quality Checks ---
    def save_asset(self, asset: Asset) -> Asset:
        if not asset.created_at:
            asset.created_at = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO assets (asset_id, project_id, file_path, sha256, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (asset.asset_id, asset.project_id, asset.file_path, asset.sha256, asset.model_dump_json(), asset.created_at),
            )
        return asset

    def list_assets(self, project_id: Optional[str] = None) -> List[Asset]:
        with self._connect() as conn:
            if project_id:
                rows = conn.execute(
                    "SELECT payload_json FROM assets WHERE project_id = ? ORDER BY created_at DESC", (project_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT payload_json FROM assets ORDER BY created_at DESC LIMIT 100").fetchall()
            return [Asset.model_validate_json(r["payload_json"]) for r in rows]

    def save_quality_check(self, check: QualityCheck) -> QualityCheck:
        if not check.created_at:
            check.created_at = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO quality_checks (check_id, task_id, result, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (check.check_id, check.task_id, check.result, check.model_dump_json(), check.created_at),
            )
        return check

    def list_quality_checks(self, task_id: str) -> List[QualityCheck]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM quality_checks WHERE task_id = ? ORDER BY created_at ASC", (task_id,)
            ).fetchall()
            return [QualityCheck.model_validate_json(r["payload_json"]) for r in rows]

    # --- Chat & Audit Trail ---
    def add_chat(self, project_id: str, role: str, content: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO chat_messages (project_id, role, content, created_at) VALUES (?, ?, ?, ?)",
                (project_id, role, redact_secrets(content), utc_now()),
            )

    def get_chat(self, project_id: str, limit: int = 100) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, project_id, role, content, created_at FROM chat_messages WHERE project_id = ? ORDER BY id ASC LIMIT ?",
                (project_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def record_audit(self, ev: AuditEvent) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO audit_trail (correlation_id, task_id, node_id, category, action, outcome, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.correlation_id,
                    ev.task_id,
                    ev.node_id,
                    ev.category,
                    ev.action,
                    ev.outcome,
                    redact_secrets(ev.details),
                    now,
                ),
            )

    def list_audit(self, limit: int = 100) -> List[AuditEvent]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_trail ORDER BY event_id DESC LIMIT ?", (limit,)).fetchall()
            return [AuditEvent(**dict(r)) for r in reversed(rows)]
