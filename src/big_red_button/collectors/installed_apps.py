"""Installed creative applications detector."""

import os
import platform
from glob import glob
from pathlib import Path
from typing import Any, Dict

from ..utils import safe_run


def detect_installed_apps() -> Dict[str, Any]:
    """Detect installed creative applications and their versions.

    Returns:
        Dict containing detected applications.
    """
    apps = {}
    system = platform.system()

    if system == "Darwin":
        # macOS: Check common application paths
        app_paths = {
            "Pro Tools": "/Applications/Pro Tools.app",
            "DaVinci Resolve": "/Applications/DaVinci Resolve/"
            "DaVinci Resolve.app",
            "Nuke": "/Applications/Nuke*/Nuke*.app",
            "Houdini": "/Applications/Houdini/Houdini*.app",
            "Maya": "/Applications/Autodesk/maya*/Maya.app",
        }

        for app_name, path_pattern in app_paths.items():
            matched_paths = sorted(glob(path_pattern))
            if matched_paths:
                app_path = matched_paths[0]
                # Try to get version
                version_result = safe_run(
                    ["mdls", "-name", "kMDItemVersion", app_path]
                )
                version = (
                    version_result["stdout"].strip()
                    if version_result["returncode"] == 0
                    else "unknown"
                )
                apps[app_name] = {
                    "path": str(Path(app_path)),
                    "version": version,
                }

    elif system == "Windows":
        # Windows: Check registry or common paths
        common_paths = {
            "Pro Tools": r"C:\Program Files\Avid\Pro Tools",
            "DaVinci Resolve": (
                r"C:\Program Files\Blackmagic Design" r"\DaVinci Resolve"
            ),
            "Nuke": r"C:\Program Files\Nuke",
            "Houdini": r"C:\Program Files\Side Effects Software",
            "Maya": r"C:\Program Files\Autodesk\Maya",
        }

        for app_name, path in common_paths.items():
            if os.path.exists(path):
                apps[app_name] = {"path": path, "version": "detected"}

    return apps
