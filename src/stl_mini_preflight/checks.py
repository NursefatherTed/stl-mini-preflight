"""Core MP001-MP006 geometry checks for 3D-printable miniature STLs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import trimesh

SCALE_BOUNDS_MM: dict[str, tuple[float, float]] = {
    "32mm": (28.0, 50.0),
    "75mm": (68.0, 110.0),
}

PLINTH_SLICE_TOLERANCE_MM = 0.10
PLINTH_MIN_SPAN_MM = 10.0
MIN_TRIANGLE_BUDGET = 5_000
MAX_TRIANGLE_BUDGET = 1_500_000


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str  # "ERROR" | "WARNING"
    name: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PreflightReport:
    source: str
    scale: str
    vertices: int
    faces: int
    extents_mm: list[float]
    volume_mm3: float
    findings: list[Finding] = field(default_factory=list)

    @property
    def error_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "ERROR")

    @property
    def warning_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "WARNING")

    def passed(self, strict: bool = False) -> bool:
        if self.error_count > 0:
            return False
        if strict and self.warning_count > 0:
            return False
        return True

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "scale": self.scale,
            "vertices": self.vertices,
            "faces": self.faces,
            "extents_mm": [round(float(v), 4) for v in self.extents_mm],
            "volume_mm3": round(float(self.volume_mm3), 4),
            "errors": self.error_count,
            "warnings": self.warning_count,
            "findings": [f.to_dict() for f in self.findings],
        }


def check_mp001_watertight_manifold(mesh: trimesh.Trimesh) -> Finding | None:
    """MP001: Watertight shell with every edge shared by exactly 2 faces."""
    edges = mesh.edges_sorted
    if len(edges) == 0:
        return Finding(
            code="MP001",
            severity="ERROR",
            name="Watertight & Manifold Shell",
            message="Mesh contains zero edges.",
            details={"boundary_edges": 0, "non_manifold_edges": 0},
        )

    _, counts = np.unique(edges, axis=0, return_counts=True)
    boundary_edges = int(np.sum(counts == 1))
    non_manifold_edges = int(np.sum(counts > 2))

    if (not mesh.is_watertight) or boundary_edges > 0 or non_manifold_edges > 0:
        return Finding(
            code="MP001",
            severity="ERROR",
            name="Watertight & Manifold Shell",
            message=(
                f"Mesh is not watertight/manifold "
                f"(boundary_edges={boundary_edges}, non_manifold_edges={non_manifold_edges})."
            ),
            details={
                "is_watertight": bool(mesh.is_watertight),
                "boundary_edges": boundary_edges,
                "non_manifold_edges": non_manifold_edges,
            },
        )
    return None


def check_mp002_single_component(mesh: trimesh.Trimesh) -> Finding | None:
    """MP002: Ensure the mesh is a single connected shell (no stray floating islands)."""
    components = mesh.split(only_watertight=False)
    if len(components) <= 1:
        return None

    sorted_parts = sorted(components, key=lambda c: len(c.vertices), reverse=True)
    stray_islands = []
    for idx, part in enumerate(sorted_parts[1:], start=1):
        bounds = part.bounds
        stray_islands.append(
            {
                "island": idx,
                "vertices": int(len(part.vertices)),
                "faces": int(len(part.faces)),
                "bounds_min_mm": [round(float(v), 3) for v in bounds[0]],
                "bounds_max_mm": [round(float(v), 3) for v in bounds[1]],
            }
        )

    return Finding(
        code="MP002",
        severity="ERROR",
        name="Single Connected Component",
        message=(
            f"Found {len(components)} connected components "
            f"({len(stray_islands)} stray island(s) alongside main shell)."
        ),
        details={"component_count": len(components), "stray_islands": stray_islands},
    )


def check_mp003_plinth_contact(mesh: trimesh.Trimesh) -> Finding | None:
    """MP003: Bottom slice (z <= min_z + 0.10 mm) spans >= 10 mm in X/Y with >= 3 non-collinear verts."""
    verts = mesh.vertices
    if len(verts) < 3:
        return Finding(
            code="MP003",
            severity="ERROR",
            name="Flat Plinth Bottom Contact",
            message="Mesh has fewer than 3 vertices.",
        )

    min_z = float(verts[:, 2].min())
    contact_verts = verts[verts[:, 2] <= min_z + PLINTH_SLICE_TOLERANCE_MM]
    count = int(len(contact_verts))
    if count < 3:
        return Finding(
            code="MP003",
            severity="ERROR",
            name="Flat Plinth Bottom Contact",
            message=(
                f"Only {count} vertex(es) within {PLINTH_SLICE_TOLERANCE_MM:.2f} mm of min_z "
                f"({min_z:.3f} mm); likely a dangling vertex or tilted base."
            ),
            details={"contact_vertices": count, "min_z_mm": round(min_z, 4)},
        )

    xy = contact_verts[:, :2]
    x_span = float(xy[:, 0].max() - xy[:, 0].min())
    y_span = float(xy[:, 1].max() - xy[:, 1].min())

    # Check non-collinearity via 2D centered singular values
    centered = xy - xy.mean(axis=0)
    singular_vals = np.linalg.svd(centered, compute_uv=False)
    is_non_collinear = bool(len(singular_vals) >= 2 and singular_vals[1] > 1e-3)

    if x_span < PLINTH_MIN_SPAN_MM or y_span < PLINTH_MIN_SPAN_MM or not is_non_collinear:
        return Finding(
            code="MP003",
            severity="ERROR",
            name="Flat Plinth Bottom Contact",
            message=(
                f"Bottom contact slice (z <= min_z + {PLINTH_SLICE_TOLERANCE_MM:.2f} mm) "
                f"spans {x_span:.2f} x {y_span:.2f} mm (need >= {PLINTH_MIN_SPAN_MM:.0f} x "
                f"{PLINTH_MIN_SPAN_MM:.0f} mm and >= 3 non-collinear vertices)."
            ),
            details={
                "contact_vertices": count,
                "x_span_mm": round(x_span, 3),
                "y_span_mm": round(y_span, 3),
                "non_collinear": is_non_collinear,
            },
        )
    return None


def check_mp004_scale_bounds(mesh: trimesh.Trimesh, scale: str) -> Finding | None:
    """MP004: Verify Z-height falls within expected miniature scale bounds."""
    if scale not in SCALE_BOUNDS_MM:
        raise ValueError(f"Unsupported scale '{scale}'. Expected one of: {list(SCALE_BOUNDS_MM)}")

    low_mm, high_mm = SCALE_BOUNDS_MM[scale]
    z_height = float(mesh.extents[2])
    if z_height < low_mm or z_height > high_mm:
        return Finding(
            code="MP004",
            severity="WARNING",
            name="Target Scale Bounds",
            message=(
                f"Z-height is {z_height:.3f} mm, outside {scale} target bounds "
                f"({low_mm:.0f}-{high_mm:.0f} mm). Check Blender mm/m export scale."
            ),
            details={"z_height_mm": round(z_height, 4), "min_mm": low_mm, "max_mm": high_mm},
        )
    return None


def check_mp005_winding_volume(mesh: trimesh.Trimesh) -> Finding | None:
    """MP005: Consistent outward winding and strictly positive enclosed volume."""
    volume = float(mesh.volume)
    consistent = bool(mesh.is_winding_consistent)
    if (not consistent) or volume <= 0.0:
        return Finding(
            code="MP005",
            severity="ERROR",
            name="Consistent Winding & Positive Volume",
            message=(
                f"Invalid normals/volume (volume={volume:.4f} mm^3, "
                f"winding_consistent={consistent}). Recalculate normals outside."
            ),
            details={"volume_mm3": round(volume, 4), "is_winding_consistent": consistent},
        )
    return None


def check_mp006_triangle_budget(mesh: trimesh.Trimesh) -> Finding | None:
    """MP006: Warn on over-dense voxel remeshes (>1.5M) or low-res proxies (<5k)."""
    face_count = int(len(mesh.faces))
    if face_count < MIN_TRIANGLE_BUDGET:
        return Finding(
            code="MP006",
            severity="WARNING",
            name="Triangle Budget Sanity",
            message=(
                f"Face count ({face_count:,}) is below {MIN_TRIANGLE_BUDGET:,}; "
                "possible low-res proxy cage export."
            ),
            details={"faces": face_count, "min_faces": MIN_TRIANGLE_BUDGET},
        )
    if face_count > MAX_TRIANGLE_BUDGET:
        return Finding(
            code="MP006",
            severity="WARNING",
            name="Triangle Budget Sanity",
            message=(
                f"Face count ({face_count:,}) exceeds {MAX_TRIANGLE_BUDGET:,}; "
                "consider decimating before slicing."
            ),
            details={"faces": face_count, "max_faces": MAX_TRIANGLE_BUDGET},
        )
    return None


def run_preflight(
    mesh: trimesh.Trimesh,
    source: str = "<in-memory>",
    scale: str = "32mm",
) -> PreflightReport:
    """Run all MP001-MP006 checks against a Trimesh object."""
    report = PreflightReport(
        source=source,
        scale=scale,
        vertices=int(len(mesh.vertices)),
        faces=int(len(mesh.faces)),
        extents_mm=[float(v) for v in mesh.extents],
        volume_mm3=float(mesh.volume),
    )

    checks = [
        check_mp001_watertight_manifold(mesh),
        check_mp002_single_component(mesh),
        check_mp003_plinth_contact(mesh),
        check_mp004_scale_bounds(mesh, scale=scale),
        check_mp005_winding_volume(mesh),
        check_mp006_triangle_budget(mesh),
    ]
    report.findings = [f for f in checks if f is not None]
    return report
