from __future__ import annotations

import uuid
from pathlib import Path
from typing import List, Optional

from ..projects.project_service import ProjectMediaService
from ..schemas import QualityCheck
from ..storage import WorkspaceStorage


class QualityVerificationService:
    """
    Independent evidence-based Quality & Verification Service (Part 14).
    Validates file integrity, expected formats, required content, and readable exports.
    """

    def __init__(self, storage: WorkspaceStorage, media: ProjectMediaService) -> None:
        self.storage = storage
        self.media = media

    def verify_report_file(
        self,
        task_id: str,
        report_path: Path,
        required_substrings: Optional[List[str]] = None,
    ) -> List[QualityCheck]:
        checks: List[QualityCheck] = []
        exists_ok = report_path.exists() and report_path.is_file() and report_path.stat().st_size > 0
        checks.append(
            self.storage.save_quality_check(
                QualityCheck(
                    check_id=f"qc_{uuid.uuid4().hex[:8]}",
                    task_id=task_id,
                    criterion="Report file exists and is non-empty",
                    method="filesystem_stat",
                    result="passed" if exists_ok else "failed",
                    evidence=f"{report_path} ({report_path.stat().st_size if exists_ok else 0} bytes)",
                    severity="critical" if not exists_ok else "info",
                    mandatory=True,
                )
            )
        )

        if not exists_ok:
            return checks

        ext_ok = report_path.suffix.lower() in (".md", ".txt", ".json", ".html")
        checks.append(
            self.storage.save_quality_check(
                QualityCheck(
                    check_id=f"qc_{uuid.uuid4().hex[:8]}",
                    task_id=task_id,
                    criterion="Report file has expected text/document format",
                    method="extension_and_utf8_decode",
                    result="passed" if ext_ok else "failed",
                    evidence=f"Extension={report_path.suffix}",
                    severity="high" if not ext_ok else "info",
                    mandatory=True,
                )
            )
        )

        try:
            text = report_path.read_text(encoding="utf-8")
            readable = True
        except Exception as exc:
            text = ""
            readable = False
            checks.append(
                self.storage.save_quality_check(
                    QualityCheck(
                        check_id=f"qc_{uuid.uuid4().hex[:8]}",
                        task_id=task_id,
                        criterion="Report file can be opened and decoded as UTF-8",
                        method="utf8_read",
                        result="failed",
                        evidence=f"Decode error: {exc}",
                        severity="critical",
                        mandatory=True,
                    )
                )
            )

        if readable and required_substrings:
            missing = [s for s in required_substrings if s not in text]
            checks.append(
                self.storage.save_quality_check(
                    QualityCheck(
                        check_id=f"qc_{uuid.uuid4().hex[:8]}",
                        task_id=task_id,
                        criterion="Report contains all required evidence sections",
                        method="substring_verification",
                        result="passed" if not missing else "failed",
                        evidence="All required sections present" if not missing else f"Missing: {missing}",
                        severity="high" if missing else "info",
                        mandatory=True,
                    )
                )
            )

        return checks

    def verify_media_export(
        self,
        task_id: str,
        media_path: Path,
        expected_ext: str = ".mp4",
        require_video: bool = True,
    ) -> QualityCheck:
        if media_path.suffix.lower() != expected_ext.lower():
            return self.storage.save_quality_check(
                QualityCheck(
                    check_id=f"qc_{uuid.uuid4().hex[:8]}",
                    task_id=task_id,
                    criterion=f"Export matches required format {expected_ext}",
                    method="format_check",
                    result="failed",
                    evidence=f"Found extension '{media_path.suffix}' instead of '{expected_ext}'",
                    severity="high",
                    mandatory=True,
                )
            )
        try:
            info = self.media.probe_media(media_path)
            ok = (not require_video) or bool(info["has_video"])
            return self.storage.save_quality_check(
                QualityCheck(
                    check_id=f"qc_{uuid.uuid4().hex[:8]}",
                    task_id=task_id,
                    criterion="Exported media file opens cleanly and passes ffprobe stream check",
                    method="ffprobe_integrity",
                    result="passed" if ok else "failed",
                    evidence=f"duration={info['duration_sec']}s, {info['width']}x{info['height']}, video={info['has_video']}, audio={info['has_audio']}",
                    severity="info" if ok else "critical",
                    mandatory=True,
                )
            )
        except Exception as exc:
            return self.storage.save_quality_check(
                QualityCheck(
                    check_id=f"qc_{uuid.uuid4().hex[:8]}",
                    task_id=task_id,
                    criterion="Exported media file opens cleanly and passes ffprobe stream check",
                    method="ffprobe_integrity",
                    result="failed",
                    evidence=f"Export corrupt or unopenable: {exc}",
                    severity="critical",
                    mandatory=True,
                )
            )
