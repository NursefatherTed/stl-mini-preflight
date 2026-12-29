"""Headless STL preflight QA checks for 3D-printable miniatures."""

from .checks import Finding, PreflightReport, run_preflight

__all__ = ["Finding", "PreflightReport", "run_preflight"]
__version__ = "0.1.0"
