"""Synthetic in-memory trimesh unit tests for MP001-MP006 and CLI."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
import trimesh

from stl_mini_preflight.checks import run_preflight
from stl_mini_preflight.cli import main


def _make_clean_mini_mesh(height_mm: float = 36.0, radius_mm: float = 12.5) -> trimesh.Trimesh:
    """Create a watertight, single-shell cylinder >= 5,000 faces resting flat at z=0."""
    # sections=80 -> 320 faces; subdivide twice -> 5,120 faces (>= 5,000 MP006 floor)
    cyl = trimesh.creation.cylinder(radius=radius_mm, height=height_mm, sections=80)
    cyl.apply_translation([0.0, 0.0, height_mm / 2.0])
    cyl = cyl.subdivide().subdivide()
    return cyl


def test_clean_32mm_mini_passes_all_checks() -> None:
    mesh = _make_clean_mini_mesh(height_mm=36.0, radius_mm=12.5)
    report = run_preflight(mesh, scale="32mm")
    assert report.findings == []
    assert report.passed(strict=True)


def test_mp001_detects_open_hole() -> None:
    mesh = _make_clean_mini_mesh()
    # Delete 1 face to open a boundary hole
    mesh.update_faces(np.arange(len(mesh.faces)) != 0)
    report = run_preflight(mesh, scale="32mm")
    codes = {f.code for f in report.findings}
    assert "MP001" in codes
    assert not report.passed()


def test_mp002_detects_floating_island() -> None:
    main_body = _make_clean_mini_mesh()
    stray_twig = trimesh.creation.icosphere(subdivisions=1, radius=1.0)
    stray_twig.apply_translation([20.0, 0.0, 25.0])
    combined = trimesh.util.concatenate([main_body, stray_twig])

    report = run_preflight(combined, scale="32mm")
    mp002 = [f for f in report.findings if f.code == "MP002"]
    assert len(mp002) == 1
    assert mp002[0].details["component_count"] == 2
    assert not report.passed()


def test_mp003_detects_dangling_vertex_below_plinth() -> None:
    mesh = _make_clean_mini_mesh()
    # Pull a single bottom vertex 2 mm downward so bottom slice has only 1 vertex
    verts = mesh.vertices.copy()
    bottom_idx = int(np.argmin(verts[:, 2]))
    verts[bottom_idx, 2] -= 2.0
    broken = trimesh.Trimesh(vertices=verts, faces=mesh.faces.copy(), process=False)

    report = run_preflight(broken, scale="32mm")
    codes = {f.code for f in report.findings}
    assert "MP003" in codes
    assert not report.passed()


def test_mp004_detects_meter_scale_export_blunder() -> None:
    mesh = _make_clean_mini_mesh(height_mm=36.0)
    mesh.apply_scale(0.001)  # Blender meters instead of millimeters (0.036 mm)

    report = run_preflight(mesh, scale="32mm")
    codes = {f.code for f in report.findings}
    assert "MP004" in codes
    assert not report.passed(strict=True)


def test_mp005_detects_inverted_normals() -> None:
    mesh = _make_clean_mini_mesh()
    mesh.invert()

    report = run_preflight(mesh, scale="32mm")
    codes = {f.code for f in report.findings}
    assert "MP005" in codes
    assert not report.passed()


def test_mp006_warns_on_low_poly_proxy() -> None:
    low_poly = trimesh.creation.cylinder(radius=12.5, height=36.0, sections=16)
    low_poly.apply_translation([0.0, 0.0, 18.0])

    report = run_preflight(low_poly, scale="32mm")
    codes = {f.code for f in report.findings}
    assert "MP006" in codes
    assert report.passed(strict=False)
    assert not report.passed(strict=True)


def test_cli_json_and_exit_codes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    stl_file = tmp_path / "clean_mini.stl"
    _make_clean_mini_mesh().export(stl_file)

    rc = main([str(stl_file), "--scale", "32mm", "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["errors"] == 0
    assert payload["warnings"] == 0

    missing_rc = main([str(tmp_path / "does_not_exist.stl")])
    assert missing_rc == 2
