"""Immutable filesystem persistence for M17 acceptance reports."""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import suppress
from pathlib import Path
from uuid import uuid4

from pydantic import ValidationError

from kri.contracts import (
    OBSERVATION_ID_PATTERN,
    AcceptanceReport,
    AcceptanceReportEnvelope,
)

MAX_ACCEPTANCE_REPORT_BYTES = 2 * 1024 * 1024


class AcceptanceReportStoreError(RuntimeError):
    """An immutable M17 report was missing, invalid, or could not be stored."""


def acceptance_report_digest(report: AcceptanceReport) -> str:
    """Return the canonical SHA-256 identity of one acceptance report."""

    encoded = json.dumps(
        report.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


class AcceptanceReportStore:
    """Atomic create-only storage for digest-validated M17 reports."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def _path(self, report_id: str) -> Path:
        if OBSERVATION_ID_PATTERN.fullmatch(report_id) is None:
            raise AcceptanceReportStoreError("invalid acceptance report ID")
        return self.directory / f"{report_id}.json"

    def save(self, report: AcceptanceReport) -> Path:
        try:
            validated = AcceptanceReport.model_validate(report.model_dump(mode="json"))
            envelope = AcceptanceReportEnvelope(
                report_sha256=acceptance_report_digest(validated), report=validated
            )
        except ValidationError as error:
            raise AcceptanceReportStoreError(
                f"invalid acceptance report: {error}"
            ) from error
        path = self._path(validated.report_id)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_ACCEPTANCE_REPORT_BYTES:
            raise AcceptanceReportStoreError("acceptance report exceeds the size limit")
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with temporary.open("w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path)
            temporary.unlink()
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except FileExistsError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise AcceptanceReportStoreError(
                f"acceptance report already exists: {validated.report_id}"
            ) from error
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise AcceptanceReportStoreError(str(error)) from error
        return path

    def load_envelope(self, report_id: str) -> AcceptanceReportEnvelope:
        path = self._path(report_id)
        try:
            if path.is_symlink():
                raise AcceptanceReportStoreError(
                    "acceptance report cannot be a symlink"
                )
            if path.stat().st_size > MAX_ACCEPTANCE_REPORT_BYTES:
                raise AcceptanceReportStoreError(
                    "acceptance report exceeds the size limit"
                )
            return AcceptanceReportEnvelope.model_validate_json(
                path.read_text(encoding="utf-8")
            )
        except FileNotFoundError as error:
            raise AcceptanceReportStoreError(
                f"acceptance report does not exist: {report_id}"
            ) from error
        except (OSError, ValidationError) as error:
            raise AcceptanceReportStoreError(
                f"invalid acceptance report: {error}"
            ) from error

    def load(self, report_id: str) -> AcceptanceReport:
        """Load and integrity-check one immutable report."""

        return self.load_envelope(report_id).report
