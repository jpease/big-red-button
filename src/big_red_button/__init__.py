"""Big Red Button - Performance snapshot tool for creative workstations."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("big-red-button")
except PackageNotFoundError:
    __version__ = "0.0.0+unknown"

__author__ = "Your Studio Name"
__description__ = (
    "One-click performance snapshot tool for artists "
    "experiencing performance issues"
)

from .cli import main

__all__ = ["main", "__version__"]
