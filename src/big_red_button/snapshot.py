"""Snapshot orchestration, persistence, and post-processing."""

from __future__ import annotations

import platform
import subprocess  # nosec B404
import textwrap
import time
import webbrowser
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import collectors
from .models import CollectorResult, Config, SnapshotBundle, SnapshotManifest
from .utils import write_json, write_text


@dataclass(frozen=True)
class CollectorSpec:
    """Definition for an individual collector execution."""

    name: str
    filename: str
    runner: Callable[[Config], Any]
    required: bool
    timeout_seconds: int
    collector_version: str = "1"


COLLECTOR_REGISTRY: tuple[CollectorSpec, ...] = (
    CollectorSpec(
        name="system_info",
        filename="system_info.json",
        runner=lambda _config: collectors.collect_system_info(),
        required=True,
        timeout_seconds=5,
    ),
    CollectorSpec(
        name="cpu_memory",
        filename="cpu_memory.json",
        runner=lambda config: collectors.collect_cpu_memory(
            config.cpu_sample_count, config.cpu_sample_interval
        ),
        required=True,
        timeout_seconds=120,
    ),
    CollectorSpec(
        name="disks",
        filename="disks.json",
        runner=lambda _config: collectors.collect_disks(),
        required=True,
        timeout_seconds=20,
    ),
    CollectorSpec(
        name="network",
        filename="network.json",
        runner=lambda config: collectors.collect_network(config.storage_hosts),
        required=True,
        timeout_seconds=30,
    ),
    CollectorSpec(
        name="processes",
        filename="processes.json",
        runner=lambda config: collectors.collect_processes(
            config.max_processes
        ),
        required=True,
        timeout_seconds=20,
    ),
    CollectorSpec(
        name="gpu_info",
        filename="gpu_info.json",
        runner=lambda _config: collectors.collect_gpu_info(),
        required=False,
        timeout_seconds=30,
    ),
    CollectorSpec(
        name="temperatures",
        filename="temperatures.json",
        runner=lambda _config: collectors.collect_temperatures(),
        required=False,
        timeout_seconds=10,
    ),
    CollectorSpec(
        name="foreground_app",
        filename="foreground_app.json",
        runner=lambda _config: collectors.collect_foreground_app(),
        required=False,
        timeout_seconds=10,
    ),
    CollectorSpec(
        name="installed_apps",
        filename="installed_apps.json",
        runner=lambda _config: collectors.detect_installed_apps(),
        required=False,
        timeout_seconds=15,
    ),
)


def prompt_user_context() -> dict[str, Any]:
    """Prompt user for context about the performance issue."""
    print()
    print("=" * 70)
    print("Performance Snapshot")
    print("=" * 70)
    print("This will collect system info and bundle it for support.")
    print()

    app_name = input(
        "1/4 Which app were you using? "
        "(e.g. Pro Tools, Resolve, Nuke, Houdini, Maya): "
    ).strip()

    print()
    print("2/4 Briefly describe what you were doing and what went wrong.")
    print("Type your description; end with an empty line:")
    print()

    lines = []
    while True:
        try:
            line = input()
        except EOFError:
            break
        if line == "":
            break
        lines.append(line)

    description = "\n".join(lines).strip()

    print()
    print("3/4 Roughly how long had the issue been happening?")
    print("  1) < 1 minute")
    print("  2) 1-5 minutes")
    print("  3) 5-15 minutes")
    print("  4) 15+ minutes")
    dur_choice = input("Choose 1-4 (or press Enter to skip): ").strip()

    duration_map = {
        "1": "< 1 minute",
        "2": "1-5 minutes",
        "3": "5-15 minutes",
        "4": "15+ minutes",
    }
    duration = duration_map.get(dur_choice)

    print()
    print("4/4 How severe was the performance issue?")
    print("  1) Annoying but workable")
    print("  2) Significantly impacting work")
    print("  3) Work is blocked / app frozen")
    severity_choice = input("Choose 1-3 (or press Enter to skip): ").strip()

    severity_map = {
        "1": "Annoying but workable",
        "2": "Significantly impacting work",
        "3": "Work is blocked / app frozen",
    }
    severity = severity_map.get(severity_choice)

    return {
        "app_name": app_name,
        "description": description,
        "duration_hint": duration,
        "severity": severity,
    }


def _run_collector(spec: CollectorSpec, config: Config) -> CollectorResult:
    start = time.perf_counter()
    try:
        data = spec.runner(config)
        ok = True
        error = None
    except Exception as e:
        data = None
        ok = False
        error = str(e)

    duration_ms = int((time.perf_counter() - start) * 1000)
    return CollectorResult(
        ok=ok,
        data=data,
        error=error,
        duration_ms=duration_ms,
        collector_version=spec.collector_version,
    )


def collect_snapshot_data(config: Config) -> SnapshotBundle:
    """Collect all configured metrics into an in-memory snapshot bundle."""
    print()
    print("Collecting snapshot data...")

    collector_files = {spec.name: spec.filename for spec in COLLECTOR_REGISTRY}
    manifest = SnapshotManifest.create(
        studio_name=config.studio_name,
        host=platform.node(),
        platform_name=f"{platform.system()} {platform.release()}",
        collector_files=collector_files,
    )

    results: dict[str, CollectorResult] = {}
    for spec in COLLECTOR_REGISTRY:
        print(f"Collecting {spec.name}...")
        result = _run_collector(spec, config)
        results[spec.name] = result
        if result.ok:
            print(f"  {spec.name}: OK ({result.duration_ms}ms)")
        else:
            status = "FAILED" if spec.required else "SKIPPED/FAILED"
            print(f"  {spec.name}: {status} ({result.duration_ms}ms)")

    return SnapshotBundle(
        manifest=manifest,
        collectors=results,
        user_context={},
    )


def write_snapshot(bundle: SnapshotBundle, config: Config) -> Path:
    """Write snapshot bundle to disk and return snapshot directory path."""
    snapshot_root = config.snapshot_root
    snapshot_root.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    snap_dir = snapshot_root / f"support_snapshot_{timestamp}"
    snap_dir.mkdir(parents=True, exist_ok=False)

    print()
    print(f"Writing snapshot in: {snap_dir}")

    for collector_name, result in bundle.collectors.items():
        filename = bundle.manifest.collector_files[collector_name]
        write_json(snap_dir / filename, result.to_dict())

    write_json(snap_dir / "user_context.json", bundle.user_context)
    write_json(snap_dir / "manifest.json", bundle.to_manifest_dict())

    readme = _build_snapshot_readme(bundle, config)
    write_text(snap_dir / "README.txt", readme)

    print("Snapshot write complete!")
    return snap_dir


def _build_snapshot_readme(bundle: SnapshotBundle, config: Config) -> str:
    status_lines = []
    for spec in COLLECTOR_REGISTRY:
        result = bundle.collectors.get(spec.name)
        if result and result.ok:
            status = "OK"
        elif spec.required:
            status = "FAILED (required)"
        else:
            status = "FAILED (optional)"
        status_lines.append(f"  - {spec.filename:<22} : {status}")

    return (
        textwrap.dedent(
            f"""
            Performance Snapshot
            ====================

            Studio: {config.studio_name}
            Created: {datetime.now().isoformat()}
            Host: {bundle.manifest.host}
            Platform: {bundle.manifest.platform}

            Collector status:
            {chr(10).join(status_lines)}

            Triage Steps:
              1. Check user_context.json for user's description and app
              2. Review manifest.json for failed collectors
              3. Review cpu_memory.json and processes.json for saturation
              4. Review gpu_info.json and temperatures.json for throttling
              5. Review disks.json and network.json for I/O/connectivity issues
        """
        ).strip()
        + "\n"
    )


def zip_snapshot(snap_dir: Path) -> Path:
    """Create a ZIP archive of the snapshot directory."""
    print("Creating ZIP archive...")
    zip_path = snap_dir.parent / f"{snap_dir.name}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in snap_dir.rglob("*"):
            if path.is_file():
                zf.write(path, arcname=path.relative_to(snap_dir.parent))
    return zip_path


def reveal_in_file_manager(path: Path) -> None:
    """Open file manager and highlight the specified file."""
    system = platform.system()
    if system == "Darwin":
        subprocess.run(["open", "-R", str(path)], check=False)  # nosec B603, B607
    elif system == "Windows":
        subprocess.run(["explorer", f'/select,"{path}"'], check=False)  # nosec B603, B607
    else:
        print(f"Please locate this file manually: {path}")


def open_email_draft(zip_path: Path, config: Config) -> None:
    """Open default email client with pre-filled support email."""
    subject = f"{config.studio_name} Performance Snapshot"
    body = (
        "A performance snapshot has been created.\n\n"
        f"Snapshot file: {zip_path.name}\n"
        f"Location: {zip_path.parent}\n\n"
        "Please attach this file to the email before sending.\n"
    )

    mailto_link = (
        f"mailto:{config.support_email}"
        f"?subject={quote(subject)}"
        f"&body={quote(body)}"
    )

    system = platform.system()
    try:
        if system == "Darwin":
            subprocess.run(["open", "-a", "Mail", mailto_link], check=True)  # nosec B603, B607
        elif system == "Windows":
            subprocess.run(["start", mailto_link], shell=True, check=True)  # nosec B602, B607
        elif system == "Linux":
            subprocess.run(["xdg-open", mailto_link], check=True)  # nosec B603, B607
        else:
            webbrowser.open(mailto_link)
    except subprocess.CalledProcessError as e:
        print(f"Error opening mail client: {e}")
        print("Attempting fallback with webbrowser module...")
        webbrowser.open(mailto_link)
    except FileNotFoundError:
        print(
            "Mail client command not found. Attempting fallback with webbrowser module..."
        )
        webbrowser.open(mailto_link)
    except Exception as e:
        print(f"An unexpected error occurred while opening mail client: {e}")
        print("Attempting fallback with webbrowser module...")
        webbrowser.open(mailto_link)


def post_process_snapshot(zip_path: Path, config: Config) -> None:
    """Run snapshot post-processing side effects."""
    reveal_in_file_manager(zip_path)
    open_email_draft(zip_path, config)


def create_snapshot(config: Config) -> Path:
    """Legacy convenience wrapper for the complete snapshot flow."""
    bundle = collect_snapshot_data(config)
    user_context = prompt_user_context()
    bundle = SnapshotBundle(
        manifest=bundle.manifest,
        collectors=bundle.collectors,
        user_context=user_context,
    )
    snap_dir = write_snapshot(bundle, config)
    print()
    print("Snapshot collection complete!")
    return snap_dir
