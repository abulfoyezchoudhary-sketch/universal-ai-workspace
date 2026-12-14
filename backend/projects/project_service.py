from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, Tuple

from ..schemas import Asset, Project, UserPreference
from ..security.policy_engine import SecurityPolicyEngine
from ..storage import WorkspaceStorage

PROJECT_SUBFOLDERS = [
    "brief",
    "references",
    "prompts",
    "source",
    "generated",
    "working",
    "renders",
    "exports",
    "reports",
    "backups",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class ProjectMediaService:
    """
    Manages structured project directories, atomic file writes, backups, SHA-256 asset tracking,
    disk-space checks, and real FFmpeg media inspection/processing (Part 10 & Part 12).
    """

    def __init__(self, workspace_root: Path, storage: WorkspaceStorage, policy: SecurityPolicyEngine) -> None:
        self.workspace_root = workspace_root.resolve()
        self.storage = storage
        self.policy = policy

    def create_project(self, title: str, brief: str, prefs: UserPreference) -> Project:
        safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in title).strip("_")[:48] or "project"
        proj_id = f"proj_{uuid.uuid4().hex[:8]}"
        root = self.workspace_root / "Projects" / f"{safe_name}_{proj_id[-4:]}"
        self.policy.check_disk_space(root.parent, prefs.min_free_disk_mb)
        for sub in PROJECT_SUBFOLDERS:
            (root / sub).mkdir(parents=True, exist_ok=True)

        project = Project(project_id=proj_id, title=title, brief=brief, directory=str(root.resolve()))
        self.storage.upsert_project(project)
        self.atomic_write_text(root / "brief" / "brief.md", f"# {title}\n\n{brief}\n", prefs, project_id=proj_id, origin="generated")
        return project

    def atomic_write_text(
        self,
        dest_path: Path,
        content: str,
        prefs: UserPreference,
        project_id: str,
        origin: str = "report",
        task_id: str | None = None,
        node_id: str | None = None,
    ) -> Asset:
        validated = self.policy.validate_path_in_scope(dest_path, prefs)
        self.policy.check_disk_space(validated.parent, prefs.min_free_disk_mb)
        validated.parent.mkdir(parents=True, exist_ok=True)

        # Backup existing file before overwriting
        if validated.exists():
            backup_dir = validated.parent.parent / "backups"
            backup_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(validated, backup_dir / f"{validated.stem}_{uuid.uuid4().hex[:6]}{validated.suffix}")

        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=str(validated.parent), delete=False) as tf:
            tf.write(content)
            tmp_name = tf.name
        os.replace(tmp_name, str(validated))

        asset = Asset(
            asset_id=f"asset_{uuid.uuid4().hex[:10]}",
            project_id=project_id,
            file_path=str(validated),
            file_type=validated.suffix.lstrip(".") or "txt",
            size_bytes=validated.stat().st_size,
            sha256=sha256_file(validated),
            origin=origin,  # type: ignore[arg-type]
            task_id=task_id,
            node_id=node_id,
        )
        return self.storage.save_asset(asset)

    def probe_media(self, path: Path) -> Dict[str, Any]:
        if not path.exists() or path.stat().st_size == 0:
            raise FileNotFoundError(f"Media file missing or empty: {path}")
        res = subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"ffprobe failed (corrupt or unsupported format): {res.stderr.strip()}")
        data = json.loads(res.stdout)
        streams = data.get("streams", [])
        fmt = data.get("format", {})
        v = next((s for s in streams if s.get("codec_type") == "video"), None)
        a = next((s for s in streams if s.get("codec_type") == "audio"), None)
        return {
            "format_name": fmt.get("format_name", ""),
            "duration_sec": float(fmt.get("duration") or 0.0),
            "size_bytes": int(fmt.get("size") or path.stat().st_size),
            "width": int(v.get("width", 0)) if v else 0,
            "height": int(v.get("height", 0)) if v else 0,
            "has_video": bool(v),
            "has_audio": bool(a),
        }

    def transcode_sample_media(
        self,
        input_path: Path,
        output_path: Path,
        prefs: UserPreference,
        project_id: str,
        width: int = 1280,
        height: int = 720,
    ) -> Tuple[Asset, Dict[str, Any]]:
        in_valid = self.policy.validate_path_in_scope(input_path, prefs)
        out_valid = self.policy.validate_path_in_scope(output_path, prefs)
        self.policy.check_disk_space(out_valid.parent, prefs.min_free_disk_mb)
        out_valid.parent.mkdir(parents=True, exist_ok=True)

        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(in_valid),
            "-vf",
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            str(out_valid),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if res.returncode != 0:
            raise RuntimeError(f"FFmpeg processing failed: {res.stderr.strip()}")
        meta = self.probe_media(out_valid)
        asset = Asset(
            asset_id=f"asset_{uuid.uuid4().hex[:10]}",
            project_id=project_id,
            file_path=str(out_valid),
            file_type=out_valid.suffix.lstrip(".") or "mp4",
            size_bytes=out_valid.stat().st_size,
            sha256=sha256_file(out_valid),
            origin="transformed",
        )
        self.storage.save_asset(asset)
        return asset, meta
