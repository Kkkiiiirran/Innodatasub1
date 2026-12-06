# WarehouseRoute Technical Architecture & Gate Comparison

## 1. Domain Motivation & Visual Realism

In automated warehousing and fulfillment centers, Autonomous Mobile Robots (AMRs) follow dynamic floor-plan bulletins combining static storage rack footprints, temporary OSHA hazard cones, directional one-way aisles, metric scale bars, and non-North-up engineering sheet orientations (ISO 3691-4, ANSI MH16.1, ISO 7010). Misreading a rotated compass arrow, overlooking a floor chevron, or miscalibrating the scale bar leads directly to collisions, deadlocks, or battery exhaustion mid-aisle.

`WarehouseRoute` renders deterministic `1600x1200` engineering CAD floor plans (`Agg` backend, `metadata={"Software": None}`) across three difficulty tiers (`8x8`, `10x10`, `12x12`), three color/CAD themes (`warehouse_light`, `blueprint_amber`, `monochrome_cad`), and four answer-preserving nuisance perturbations (`nuisance_theme`, `nuisance_border`, `nuisance_jpeg`, `nuisance_rot90`).

## 2. Dual Solvers & Zero-JSON Pixel-Only Witness

- **Primary solver (`gen/solver.py::solve_primary`):** Builds a directed NetworkX walkable aisle graph respecting rack footprints, hazard blocks, and one-way chevron entry/exit constraints.
- **Independent solver (`gen/solver.py::solve_independent`):** Re-implements grid propagation via NumPy integer wavefront expansion directly over canonical `data/<task_id>.json`.
- **Pixel-only witness (`validate/witness.py`):** Reads **only the rendered PNG** with zero access to JSON:
  1. Removes optional `48 px` outer padding and detects `90°` sheet rotations via header/panel border band localization.
  2. Locates interior gridlines by searching mid-gray vertical/horizontal line periodicity (`8x8`, `10x10`, `12x12`) and infers `(grid_x0, grid_y0, cell_px)`.
  3. Extracts North orientation (`0°/90°/180°/270°`) from arrowhead ink mass asymmetry in the upper-right compass rose.
  4. Calibrates `meters_per_cell` from longest-run scale bar length + zero-mean normalized cross-correlation (NCC) over rendered `DejaVu Sans Mono` tick digits (`0`, `N M`).
  5. Classifies every cell from pixel crops into `rack`, `marker` (`ST/DK/B1-B3/E1-E3/C1` via NCC glyph matching), `hazard` (symmetric X-cone geometry), or directional `chevron` (centroid offset relative to bounding box), then solves from pixels alone.

## 3. Pilot Gate Metrics & Comparison Against PipingFlow

`WarehouseRoute` passed all **Gate 1** integrity requirements (`16/16` pytest, `25/25` witness agreement, `150/150` mutation detection, `0` SHA mismatches, exact deterministic rebuild). Under the **Gate 2** pilot evaluation (`google:gemini-3.5-flash-lite`, `n=25` pilot tasks / `65` calls):

- **`C0` Blind:** `35.0%` (`7/20`, driven by `4/4` blind guessing `YES` on `multi_stop_feasibility`).
- **`C1` Visual:** `32.0%` overall (`8/25`), `25.0%` matched (`5/20`); Tier 1 `40.0%` -> Tier 2 `28.57%` -> Tier 3 `25.0%`.
- **`C3` Oracle-Perception Text:** `45.0%` (`9/20`, `perception_gap_c3_minus_c1 = +20.0pp`, `reasoning_gap_1_minus_c3 = 55.0%`).
- **Counterfactual Twins:** `0.0%` twin pair accuracy (`0/10`), `60.0%` collapse rate, `40.0%` visual sensitivity, `60.0%` nuisance flip rate.

While `WarehouseRoute` exposes severe spatial routing failures (`0%` on both `shortest_legal_steps` and `scale_distance_m` in `C1`), `PipingFlow` demonstrated a larger multimodal gain (`+20.0pp` vs `-10.0pp`), stronger visual perception gap (`+30.0pp` reaching `70%` in `C3` vs `45%`), sharper monotonic tier slope (`47.5pp` vs `15.0pp`), and higher twin visual sensitivity (`80%` vs `40%`), earning selection as the primary final package under Section 7.
