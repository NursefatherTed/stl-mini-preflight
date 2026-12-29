# `stl-mini-preflight`

Headless Python CLI for 3D-printable miniature STL quality assurance (`MP001`–`MP006`).

## Installation

```bash
pip install -e ".[dev]"
```

## Usage

```bash
stl-mini-preflight path/to/miniature.stl --scale 32mm
stl-mini-preflight path/to/bust.stl --scale 75mm --json --strict
```

## Exit Codes

- `0`: Pass (no `ERROR` findings; and no `WARNING` findings when `--strict` is set)
- `1`: Failed preflight checks
- `2`: Invalid CLI usage or unreadable/non-mesh input file

## Rules

| Code | Severity | Check | Description |
| :--- | :--- | :--- | :--- |
| `MP001` | `ERROR` | Watertight & Manifold Shell | Fails if mesh is not watertight or has boundary/non-manifold edges (`face_count != 2`). |
| `MP002` | `ERROR` | Single Connected Component | Fails if `mesh.split(only_watertight=False)` returns more than 1 shell (catches floating islands). |
| `MP003` | `ERROR` | Flat Plinth Bottom Contact | Verifies `z <= min_z + 0.10 mm` spans `>= 10 mm` in X and Y with `>= 3` non-collinear vertices. |
| `MP004` | `WARNING` | Target Scale Bounds | Checks Z-height against `--scale 32mm` (`28–50 mm`) or `--scale 75mm` (`68–110 mm`). |
| `MP005` | `ERROR` | Consistent Winding & Positive Volume | Fails if `mesh.volume <= 0` or `not mesh.is_winding_consistent`. |
| `MP006` | `WARNING` | Triangle Budget Sanity | Warns if face count is `< 5,000` or `> 1,500,000`. |
