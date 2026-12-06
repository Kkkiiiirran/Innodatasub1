# WarehouseRoute Human Visual Audit Sheet

Inspect each CAD floor plan against the deterministic reference answer and planted decoy.

## `wr_3123_shortest_legal_steps_t1_A` (Tier 1 | `shortest_legal_steps` | base)
- **Image:** `tasks/pilot/images/wr_3123_shortest_legal_steps_t1_A.png` (grid=8x8, north=0deg, scale=3m/cell)
- **Question:** Find the minimum number of orthogonal aisle grid steps from ST to B2. You cannot enter dark storage racks or red X hazard barriers, and you may enter or leave any one-way chevron cell strictly in the direction its arrow points. Give only an integer step count (e.g. FINAL ANSWER: 99). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `11`
- **Planted Decoys:** `['7']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3123_shortest_legal_steps_t1_B` (Tier 1 | `shortest_legal_steps` | twin)
- **Image:** `tasks/pilot/images/wr_3123_shortest_legal_steps_t1_B.png` (grid=8x8, north=0deg, scale=3m/cell)
- **Question:** Find the minimum number of orthogonal aisle grid steps from ST to B2. You cannot enter dark storage racks or red X hazard barriers, and you may enter or leave any one-way chevron cell strictly in the direction its arrow points. Give only an integer step count (e.g. FINAL ANSWER: 99). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `7`
- **Planted Decoys:** `[]`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3157_rotated_compass_exit_t2_A` (Tier 2 | `rotated_compass_exit` | base)
- **Image:** `tasks/pilot/images/wr_3157_rotated_compass_exit_t2_A.png` (grid=10x10, north=180deg, scale=6m/cell)
- **Question:** Starting from B1, first identify which Emergency Exit (E1, E2, ...) is legally reachable in the fewest orthogonal aisle steps (avoiding dark racks, red X hazard barriers, and opposing one-way aisle chevrons). Using the printed NORTH ORIENTATION compass rose (not page-up!), what is the 8-point compass direction (N, NE, E, SE, S, SW, W, NW) from B1 toward that nearest reachable exit? Give one compass code (e.g. FINAL ANSWER: NE). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `N`
- **Planted Decoys:** `['S']`
- **Advisory Flags:** `['non_zero_compass_rotation_trap']`
- [ ] Visually confirmed legible with unique answer

## `wr_3157_rotated_compass_exit_t2_B` (Tier 2 | `rotated_compass_exit` | twin)
- **Image:** `tasks/pilot/images/wr_3157_rotated_compass_exit_t2_B.png` (grid=10x10, north=180deg, scale=6m/cell)
- **Question:** Starting from B1, first identify which Emergency Exit (E1, E2, ...) is legally reachable in the fewest orthogonal aisle steps (avoiding dark racks, red X hazard barriers, and opposing one-way aisle chevrons). Using the printed NORTH ORIENTATION compass rose (not page-up!), what is the 8-point compass direction (N, NE, E, SE, S, SW, W, NW) from B1 toward that nearest reachable exit? Give one compass code (e.g. FINAL ANSWER: NE). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `W`
- **Planted Decoys:** `['E']`
- **Advisory Flags:** `['non_zero_compass_rotation_trap']`
- [ ] Visually confirmed legible with unique answer

## `wr_3288_scale_distance_m_t3_A` (Tier 3 | `scale_distance_m` | base)
- **Image:** `tasks/pilot/images/wr_3288_scale_distance_m_t3_A.png` (grid=12x12, north=180deg, scale=5m/cell)
- **Question:** Determine the shortest legal AMR path distance in METERS from ST to DK, obeying dark racks, red X hazard barriers, and one-way aisle chevrons. Calibrate grid cell size visually against the printed SCALE BAR (METERS) in the right panel. Give only an integer in meters (e.g. FINAL ANSWER: 999). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `90`
- **Planted Decoys:** `['180']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3288_scale_distance_m_t3_B` (Tier 3 | `scale_distance_m` | twin)
- **Image:** `tasks/pilot/images/wr_3288_scale_distance_m_t3_B.png` (grid=12x12, north=180deg, scale=5m/cell)
- **Question:** Determine the shortest legal AMR path distance in METERS from ST to DK, obeying dark racks, red X hazard barriers, and one-way aisle chevrons. Calibrate grid cell size visually against the printed SCALE BAR (METERS) in the right panel. Give only an integer in meters (e.g. FINAL ANSWER: 999). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `100`
- **Planted Decoys:** `['200', '90']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3419_multi_stop_feasibility_t1_A` (Tier 1 | `multi_stop_feasibility` | base)
- **Image:** `tasks/pilot/images/wr_3419_multi_stop_feasibility_t1_A.png` (grid=8x8, north=90deg, scale=5m/cell)
- **Question:** Can an AMR execute the exact pickup sequence ST -> B1 -> B2 -> DK within a maximum battery range of 105 meters, obeying dark racks, red X hazard barriers, one-way aisle chevrons, and the printed SCALE BAR (METERS)? Answer YES or NO (e.g. FINAL ANSWER: YES). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `YES`
- **Planted Decoys:** `['NO']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3419_multi_stop_feasibility_t1_B` (Tier 1 | `multi_stop_feasibility` | twin)
- **Image:** `tasks/pilot/images/wr_3419_multi_stop_feasibility_t1_B.png` (grid=8x8, north=90deg, scale=5m/cell)
- **Question:** Can an AMR execute the exact pickup sequence ST -> B1 -> B2 -> DK within a maximum battery range of 105 meters, obeying dark racks, red X hazard barriers, one-way aisle chevrons, and the printed SCALE BAR (METERS)? Answer YES or NO (e.g. FINAL ANSWER: YES). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `NO`
- **Planted Decoys:** `['YES']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3550_barrier_impact_t2_A` (Tier 2 | `barrier_impact` | base)
- **Image:** `tasks/pilot/images/wr_3550_barrier_impact_t2_A.png` (grid=10x10, north=90deg, scale=4m/cell)
- **Question:** If a new hazard barrier completely closes checkpoint C1, which single bin among [B1, B2, B3] would become completely unreachable by any legal route from ST (obeying racks, existing hazards, and one-way aisle chevrons)? Give the single bin ID (e.g. FINAL ANSWER: B9), or NONE if all remain reachable. End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `B1`
- **Planted Decoys:** `['B2', 'B3']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3550_barrier_impact_t2_B` (Tier 2 | `barrier_impact` | twin)
- **Image:** `tasks/pilot/images/wr_3550_barrier_impact_t2_B.png` (grid=10x10, north=90deg, scale=4m/cell)
- **Question:** If a new hazard barrier completely closes checkpoint C1, which single bin among [B1, B2, B3] would become completely unreachable by any legal route from ST (obeying racks, existing hazards, and one-way aisle chevrons)? Give the single bin ID (e.g. FINAL ANSWER: B9), or NONE if all remain reachable. End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `NONE`
- **Planted Decoys:** `['B1', 'B2', 'B3']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer

## `wr_3681_shortest_legal_steps_t3_A` (Tier 3 | `shortest_legal_steps` | base)
- **Image:** `tasks/pilot/images/wr_3681_shortest_legal_steps_t3_A.png` (grid=12x12, north=180deg, scale=3m/cell)
- **Question:** Find the minimum number of orthogonal aisle grid steps from ST to DK. You cannot enter dark storage racks or red X hazard barriers, and you may enter or leave any one-way chevron cell strictly in the direction its arrow points. Give only an integer step count (e.g. FINAL ANSWER: 99). End your response with one final line exactly in the form: FINAL ANSWER: <value>
- **Gold Reference Answer:** `16`
- **Planted Decoys:** `['10']`
- **Advisory Flags:** `['none']`
- [ ] Visually confirmed legible with unique answer
