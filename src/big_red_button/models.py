"""Typed models for configuration and snapshot collection."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Config:
    """Validated application configuration."""

    support_email: str
    studio_name: str
    snapshot_root: Path
    storage_hosts: list[str] = field(default_factory=list)
    max_processes: int = 30
    cpu_sample_count: int = 10
    cpu_sample_interval: float = 1.0

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Config:
        support_email = str(raw.get("support_email", "")).strip()
        studio_name = str(raw.get("studio_name", "")).strip()

        if not support_email:
            raise ValueError("config missing required key: support_email")
        if not studio_name:
            raise ValueError("config missing required key: studio_name")

        snapshot_root_raw = raw.get("snapshot_root")
        if snapshot_root_raw is None:
            snapshot_root = Path.home() / "SupportSnapshots"
        else:
            snapshot_root = Path(str(snapshot_root_raw)).expanduser()

        storage_hosts_raw = raw.get("storage_hosts", [])
        storage_hosts = [str(host) for host in storage_hosts_raw]

        return cls(
            support_email=support_email,
            studio_name=studio_name,
            snapshot_root=snapshot_root,
            storage_hosts=storage_hosts,
            max_processes=int(raw.get("max_processes", 30)),
            cpu_sample_count=int(raw.get("cpu_sample_count", 10)),
            cpu_sample_interval=float(raw.get("cpu_sample_interval", 1.0)),
        )

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["snapshot_root"] = str(self.snapshot_root)
        return data


@dataclass(frozen=True)
class CollectorResult:
    """Standardized collector result envelope."""

    ok: bool
    data: Any
    error: str | None
    duration_ms: int
    collector_version: str = "1"

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "data": self.data,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "collector_version": self.collector_version,
        }


@dataclass(frozen=True)
class SnapshotManifest:
    """Metadata describing a single snapshot bundle."""

    created_at_utc: str
    host: str
    platform: str
    studio_name: str
    collector_files: dict[str, str]

    @classmethod
    def create(
        cls,
        studio_name: str,
        host: str,
        platform_name: str,
        collector_files: dict[str, str],
    ) -> SnapshotManifest:
        return cls(
            created_at_utc=datetime.now(timezone.utc).isoformat(),
            host=host,
            platform=platform_name,
            studio_name=studio_name,
            collector_files=collector_files,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SnapshotBundle:
    """In-memory snapshot bundle prior to disk write/post-processing."""

    manifest: SnapshotManifest
    collectors: dict[str, CollectorResult]
    user_context: dict[str, Any]

    def to_manifest_dict(self) -> dict[str, Any]:
        manifest = self.manifest.to_dict()
        manifest["collectors"] = {
            name: result.to_dict() for name, result in self.collectors.items()
        }
        return manifest
