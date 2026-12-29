"""Command-line interface for stl-mini-preflight."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

import trimesh

from .checks import SCALE_BOUNDS_MM, PreflightReport, run_preflight


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stl-mini-preflight",
        description="Run MP001-MP006 printability QA checks on a 3D miniature STL.",
    )
    parser.add_argument("stl_path", type=Path, help="Path to the .stl mesh file to inspect.")
    parser.add_argument(
        "--scale",
        choices=sorted(SCALE_BOUNDS_MM.keys()),
        default="32mm",
        help="Target miniature scale bounds for MP004 (default: 32mm).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON output.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat WARNING findings as failures (exit code 1).",
    )
    return parser


def format_text_report(report: PreflightReport, strict: bool = False) -> str:
    status = "PASS" if report.passed(strict=strict) else "FAIL"
    ext = report.extents_mm
    lines = [
        f"[{status}] {report.source} (scale={report.scale})",
        (
            f"  Geometry: {report.vertices:,} verts | {report.faces:,} faces | "
            f"{ext[0]:.2f} x {ext[1]:.2f} x {ext[2]:.2f} mm | vol={report.volume_mm3:.2f} mm^3"
        ),
    ]
    if not report.findings:
        lines.append("  Checks: MP001-MP006 all passed cleanly.")
    else:
        for finding in report.findings:
            lines.append(f"  [{finding.severity}] {finding.code} ({finding.name}): {finding.message}")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    stl_path: Path = args.stl_path
    if not stl_path.is_file():
        print(f"Error: File not found: {stl_path}", file=sys.stderr)
        return 2

    try:
        loaded = trimesh.load(str(stl_path), force="mesh")
    except Exception as exc:  # pragma: no cover - defensive IO guard
        print(f"Error: Failed to load mesh '{stl_path}': {exc}", file=sys.stderr)
        return 2

    if not isinstance(loaded, trimesh.Trimesh) or len(loaded.faces) == 0:
        print(f"Error: '{stl_path}' does not contain a valid triangle mesh.", file=sys.stderr)
        return 2

    report = run_preflight(loaded, source=str(stl_path), scale=args.scale)

    if args.as_json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(format_text_report(report, strict=args.strict))

    return 0 if report.passed(strict=args.strict) else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
