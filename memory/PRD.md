# Ramp Assembler — PRD

## Problem
Load a top-view ramp plan (DXF) + a library of 3D STEP files per section. The system reads the
plan, matches each piece to its 3D file, and assembles an interactive 3D model. Ramps pitch at
1 inch rise per 1 foot of run; platforms are flat. Height chains piece-to-piece (each piece starts
at the previous piece's end elevation). Plans can turn multiple times. A mapping sheet (CSV/XLSX)
maps plan descriptions to 3D files. Output: interactive 3D viewer + downloadable assembled GLB.

## Users
Accessibility-ramp designers / fabricators.

## Architecture
- Backend: FastAPI. DXF parsing via `ezdxf`, STEP->GLB via `cascadio` (OpenCASCADE), procedural
  geometry + assembly math via `trimesh`/`numpy`. MongoDB for plans/library/mappings.
  Files (STEP source, converted GLB) in Emergent object storage; GLBs served through the backend
  (`GET /api/files/models/{name}`) with lazy placeholder generation for unmatched pieces.
- Frontend: React + @react-three/fiber + @react-three/drei. Dark CAD UI (IBM Plex/JetBrains Mono,
  cyan accent). Left dock = uploads (plan/mapping/STEP library); right dock = assembly report +
  piece sequence + inspector; full-screen 3D viewport with grid/gizmo/orbit controls.
- Assembly math: backend computes per-piece transform (entry_x, entry_z, base_elev, heading) plus
  rise; frontend positions each GLB at [entry_x, base_elev, entry_z], rotationY = -heading, and
  draws support legs to the ground so height growth is visible.

## Implemented (2026-06)
- DXF parser: rectangles + text labels -> ordered pieces; headings from each rectangle's own edge
  orientation (incoming flow) -> clean 0/±90 turns at corner platforms.
- Height chaining + 1in/ft pitch, cumulative elevation; summary metrics.
- STEP upload -> cascadio conversion -> object storage; mapping (label -> file) resolution.
- Procedural placeholder ramp/platform GLBs (always renderable without any STEP upload).
- Interactive 3D viewer, piece selection + inspector, assembled GLB export.
- Demo seed (sample DXF with 2 turns + mapping). Tested 100% (backend 8/8, frontend all flows).

## Known limitations / Backlog
- Uploaded STEP models are normalized only by bounding box (min-corner to origin, centered width);
  real STEP local frames may need per-model orientation/scale controls (P1).
- No plan-delete or piece-reorder UI; sequence comes straight from DXF ordering (P2).
- DXF parser assumes each piece is a closed 4-point rectangle with a size/type text label (P1: support
  blocks/INSERTs and richer label formats).
- Reseeding changes the demo plan id (P2: upsert-by-name for stable ids).

## Next tasks
- STEP orientation/scale overrides in the library.
- Editable piece sequence (reorder / override type & length) in the UI.
- Turn-angle override + free-angle turns (non-90).

## Update 2026-06 (b)
- Plan upload switched from DXF to **PDF** (vector): parsed with PyMuPDF (`pdf_parser.py`) —
  rectangle paths = footprints, words grouped per-rectangle = labels. Shared ordering/heading/turn
  logic factored into `dxf_parser.assemble_pieces`; drawing-units-per-foot auto-detected from
  labeled pieces (works for PDF points and DXF units). DXF still accepted as a bonus.
- Sample plan now generated as a vector PDF (`seed.sample_pdf_bytes`); `GET /api/samples/pdf`.
- Assembly export is now a **STEP** file (`step_export.py`, OpenCASCADE via cadquery-ocp):
  dimensionally-accurate B-rep solids (ramp wedges + platform boxes + support legs), placed with
  the same chaining/pitch math. `GET /api/plan/{id}/export` -> application/step.

## Update 2026-06 (c) — Use REAL uploaded STEP geometry
- Uploaded STEP files are now parsed with OpenCASCADE (cadquery-ocp) and normalized into the
  canonical frame: auto-detect length->X / up->Y / width->Z, uniform-scale so length matches the
  piece's length_ft, rest at origin with the entry-end deck top at y=0 (`step_export.process_uploaded_step`).
- The normalized solid is stored as BOTH a GLB (live viewer) and a STEP (assembly), so the viewer
  and the exported STEP show the SAME real geometry. Library docs gain `step_filename`.
- `/api/plan/{id}/export` stitches the actual uploaded STEP solids (via `build_step` + shape_resolver)
  into one combined STEP compound, positioned with the chaining/pitch/turn transforms; unmatched
  pieces fall back to procedural primitives (with support legs). Verified: export grows ~454KB -> >1MB
  when a real part is matched. STEP written with FT units.
- PDF parser hardened (`dxf_parser._clean_rects` / `_keeps_piece`): dedupe repeated vector
  rectangles, drop enclosing sheet borders, and keep only labeled/reasonably-sized piece rects
  (fixes real PDFs that over-segmented into ~70 duplicate/junk pieces). Sample still parses to 7.

## Update 2026-06 (d) — Build tab (manual layout from library)
- New left-dock tabs: Import (PDF/mapping/STEP upload) and Build.
- Build tab: "New Empty Layout" (POST /api/plan/create), Quick Add (generic ramp/platform by length/width),
  and a clickable Library palette — clicking any item appends it to the current layout (PUT /api/plan/{id}/pieces),
  updating the 3D viewer + Assembly Report live. Library items append with their description as the label so they
  render with the real uploaded STEP geometry (resolved=true).
- Right panel is editable in Build mode: per-piece turn controls (left/straight/right = +90/0/-90) and delete.
- Endpoints added: POST /api/plan/create. Frontend uses planPiecesRef to avoid race on rapid clicks.
- Verified 100% by testing agent (tab switch, add, turn, delete, palette, import regression). No JS errors.

## Update 2026-06 (e) — spacing/pitch fixes + legs removed
- Removed support legs from both the 3D viewer (Scene.js) and the STEP export (step_export.build_step).
- Ramp geometry now uses the 4.76 deg pitch (tan=1/12): horizontal run = length*cos, rise = length*sin.
  compute_assembly advances the cursor by the run (not full length) so pieces connect exactly; geometry
  constants COS_A/SIN_A in geometry.py; run_for()/rise_for() shared by placeholders, assembly + STEP.
- Platforms stay flat: advance by full nominal length (no trig) and their footprint is 3 inches larger
  in both directions (PLATFORM_OVERSIZE=0.25 ft).
- Uploaded STEP parts are scaled to the correct horizontal run (run_for) during normalization.
- Placeholder model filenames versioned (placeholder2_*) to bust the object-storage cache.
- Viewer: fixed auto-framing (Bounds `fit` without `clip` + a Refit helper that re-fits after the async
  GLBs load) so the assembly is reliably visible on load. run_ft added to assembly API for the viewer.

## Update 2026-06 (f) — exact STEP dimensions (fix horizontal gaps between ramps)
- Root cause of the horizontal gap between chained real ramps: `_canonicalize` scaled each uploaded
  STEP so its *bounding box* X-span == nominal run. Real ramps have overhanging/intersecting parts
  (rails, tabs) that make the bbox longer than the deck, so the fit-scale SHRANK the whole part and the
  real deck ended up shorter than cos(4.76)*length -> gap.
- Fix (`step_export._canonicalize`): removed the fit-to-bbox scaling. Now only a pure axis permutation
  (length->X, up->Y, width->Z) + a unit conversion (mm->ft, MM_PER_FT=304.8) are applied, preserving
  the part's EXACT real dimensions. Reader unit forced to MM (`xstep.cascade.unit`). Assembly spacing
  stays the nominal cos(4.76)*length (run_for) which the real deck already matches; overhanging parts
  are kept exact and overlap naturally as intended.
- NOTE: normalization happens at UPLOAD time, so STEP parts must be re-uploaded to pick up this fix.
- Verified with a targeted backend test (part w/ overhang stays true size, not shrunk).

## Update 2026-06 (g) — bulk STEP import + filename auto-parsing
- Replaced the single-file STEP form (description/type/length/width inputs + type dropdown) with TWO
  dedicated multi-file import sections in the Import tab: "Ramp Import (STEP)" and "Platform Import (STEP)".
  The section itself sets the piece type (no more dropdown).
- Each section accepts MANY .step/.stp files at once (multi-select or drag-drop). For every file the
  metadata is auto-derived (no typing): description = filename (ext stripped), length_ft = 1st number in
  the name, width_ft = 2nd number (default 4 if absent). `parseStepName` in App.js; files with no length
  number are skipped with a toast.
- App.handleUploadSteps(type, files) uploads each file sequentially via the existing POST /api/library/upload
  (OCP is CPU-heavy, so sequential), then refreshes library + assembly once; summary toast reports count.
- Shared "3D Library (N)" list below both sections (shows type dot, description, length×width, delete).
- Verified end-to-end via Playwright: 2 ramps + 1 platform uploaded in two multi-file drops, all parsed
  correctly (8×4, 10×4 ramps; 5×6 platform). No compile errors.

## Update 2026-06 (h) — fixed STEP axis mapping (no more rotated short ramps)
- Replaced the bbox-based axis auto-detect in `step_export._canonicalize` (it guessed largest extent =
  length, which rotated short ramps whose width > length) with a FIXED axis permutation based on the
  user's file standard: file X=width, Y=length, Z=up -> canonical X=length, Y=up, Z=width (det +1).
- Filename parsing convention UNCHANGED per user (1st number=length, 2nd number=width); user names files
  to match. Do NOT change the parser.
- Verified with a backend test: a 3ft-wide x 1ft-long x 0.2ft-up part maps to canonical X=1, Y=0.2, Z=3.
- NOTE: still applies at UPLOAD time — re-upload parts to pick up the new mapping.

## Update 2026-06 (i) — starter import, platform drop/gaps, lateral adjust, named async export
- **Starter import**: 3rd import section ("Starter Import"); behaves exactly like a ramp (sloped, cos/sin
  chaining) but the stored length = parsed filename length − 0.25 ft (App.handleUploadSteps). geometry.SLOPED
  = (ramp, starter) everywhere (run_for/rise_for/build_piece_glb/placeholder regex/build_step/summary).
- **Platform drop + gaps** (geometry.compute_assembly rewritten to a moving connection-point model):
  a platform's deck sits PLATFORM_DROP_FT = 34" BELOW the current continuous deck elevation; its near edge
  sits RAMP_PLAT_GAP_FT = 0.5" from the previous ramp end; it does NOT change the continuous deck elevation.
  The ramp AFTER a platform resumes at the SAME elevation the previous ramp ended at, and starts 0.5" past the
  platform's far (oversized) edge. Ramp→ramp still chains seamlessly. Verified numerically.
- **Lateral adjust**: per-piece `lateral_in` (inches), starts centered; Left/Right buttons in RightPanel move
  1"/click (App.handleSetLateral persists). Applied as a width-direction offset baked into entry_x/entry_z, so
  it shows in both the viewer and the exported STEP. Non-propagating (only shifts that piece).
- **Named + async export** (fixes a 502): real-part assemblies are huge (~36MB/part B-rep) so a synchronous
  build (~57s + ~200-350MB) blew past the 60s origin timeout. Now:
  POST /api/plan/{id}/export {filename} -> starts a background build (run_in_executor) to local disk
  (tempfile ramp_exports/{job}.step, pruned >30min); GET /api/export/{job}/status polls; GET
  /api/export/{job}/download streams via FileResponse (TTFB ~0.14s, no timeout). Frontend: a popup names the
  file, shows "Building…", polls, then downloads. step_export refactored: _build_compound + build_step_to_file
  + shape_to_step_file (writes STEP straight to disk, no 300MB in memory). Verified end-to-end externally
  (200MB file, HTTP 200, custom filename).
- NOTE: the assembly changes (drop/gaps/lateral/starter-as-ramp) apply LIVE (no re-upload needed).

## Update 2026-06 (j) — forward/backward nudge buttons
- Added per-piece `forward_in` (inches) alongside `lateral_in`: moves a piece along its OWN flow axis
  (local +X after -heading rotation). RightPanel "fwd/back" row (ChevronUp=forward, ChevronDown=back),
  App.handleSetForward persists ±1"/click; baked into entry_x/entry_z so it shows in viewer + export.
  Verified: forward +12in -> entry_x +1ft; UI persists (shows -1" after net -1 clicks).
- PENDING (user prefers): auto-maintain 0.5" clearance between a rotated ramp and the platform it sits on
  so rotation never intersects. Needs a screenshot/clearer geometry of the ramp-on-platform configuration
  before implementing; forward/backward buttons are the accepted manual fallback for now.

## Update 2026-06 (k) — auto 0.5" clearance for rotated ramps off a platform
- When a ramp/starter immediately follows a platform and is rotated (turn applied at the platform), it is
  auto-pushed along the platform's forward direction by (ramp_width/2)*|sin(phi)|, phi = ramp heading -
  platform heading. This keeps the whole rotated footprint's nearest corner at the existing 0.5" gap from
  the platform edge; pivot stays the centerline entry (per user). Straight (phi=0) -> 0 push (unchanged).
  The push propagates to the connection point (real translation); manual lateral/forward offsets remain
  non-propagating fine-tuning on top. `auto_clear_in` returned per piece + shown in the inspector.
- Verified numerically (90deg -> push = W/2 = 24in; straight -> 0) and visually (turned ramp clears the
  platform in a near top-down view). Forward/backward nudge buttons retained for manual fine-tuning.

## Update 2026-06 (l) — CORRECTED turn-off-platform geometry + offset propagation
- Replaced update (k)'s "push along forward" model (it mis-placed the ramp). New model in
  compute_assembly: a platform now routes its OUTGOING ramp based on its turn:
  * turn = 0 (straight): leaves at the far edge, centered, same direction (unchanged).
  * turn = +/-90 (left/right): leaves from the platform's SIDE edge, CENTERED along the platform length
    (L/2), flush + 0.5" gap, perpendicular. Side = sign(turn) * (W/2 + ox + gap) along platform lateral;
    right(-90) -> -localZ, left(+90) -> +localZ (matches the side the ramp heads toward, = sin(turn)).
  So the default (lateral center, fwd 0) now looks correct right out of the rotate button on either side
  (matches user's "what it needs to be" screenshot). auto_clear_in field removed.
- **Offset propagation**: lateral/forward nudges now PROPAGATE — the next piece starts at the ACTUAL
  moved end of the previous ramp (new_cx/cz computed from entry incl. offsets). Platform offsets propagate
  through its outgoing connection too.
- Verified numerically (straight far-edge center; right/left side-edge at +/-2.667' for a 5' platform;
  r3 begins exactly at r2's moved end) and visually top-down on a clean Ramp->Plat(turn)->Ramp plan.

## Update 2026-06 (m) — export as ONE combined component (no break-apart in CAD)
- The STEP was being written as an assembly of separate products (one per piece), so CAD imported each
  piece as its own body and they'd scatter. Fix in step_export.shape_to_step_file: construct the
  STEPControl_Writer FIRST (this registers the STEP static params), then set
  Interface_Static.SetCVal_s("write.step.assembly", "Off"). Now the whole compound is written as a single
  flat product (all solids under one PRODUCT, 0 NEXT_ASSEMBLY_USAGE_OCCURRENCE).
- NOTE: the 0.5" gaps mean a true single fused solid isn't geometrically possible (and booleaning the
  ~36MB parts is crash-prone); this writes one product/component containing all the solids, which is what
  stops the break-apart.
- Verified: placeholder 3-piece -> 1 PRODUCT / 0 assembly links / 3 solids; real 10-part 347MB export ->
  1 PRODUCT / 0 assembly links. Units still FT.

## Update 2026-06 (n) — U-turn (180°) switchback option
- Added a 4th turn button under Piece Sequence: U-turn 180° (IterationCw icon); TurnIcon shows it in the
  sequence list for |deg|~180.
- geometry.compute_assembly platform branch handles abs(turn)~pi: the outgoing ramp reverses direction and
  runs back parallel, flush (+0.5" gap) against the platform's FAR lateral edge beside the incoming ramp.
  Lateral offset = W_plat/2 + ox + gap + next_ramp_w/2 (peeks pieces[idx+1] width so the ramp's inner edge
  lands exactly gap past the platform's far edge). Exits at the near edge (back = ox+gap), heading += 180.
- Verified numerically (ramp2 inner edge = platform far edge + gap; heading 180) and visually (clean
  Ramp->Plat(U-turn)->Ramp renders as a parallel switchback).

## Update 2026-06 (o) — download popup opens with empty filename; FIXED export units (mm -> feet)
- Download popup: filename box now opens EMPTY (placeholder "assembly" still shown as hint) instead of
  prefilling the plan name.
- UNITS BUG: exported STEP measured in mm (~304.8x too small) — a 5ft piece came out ~5mm. Cause: the
  whole pipeline carries coordinates as feet-valued numbers, but OCCT's STEP writer assumes its internal
  unit is mm and rescales on write. Fix: step_export._build_compound scales the assembled compound
  feet->mm (x MM_PER_FT=304.8) before the final Transfer; writer keeps write.step.unit='FT'. Output now
  has coordinate value ~5 with a FOOT CONVERSION_BASED_UNIT (= 1524mm physical). Per-part storage path
  (shape_to_step_bytes on canonicalized feet shapes) is unchanged — the scale is applied ONLY in the
  assembly export (_build_compound), preserving the store/re-read balance.
- Verified by testing_agent (iteration_4.json, 7/7): deterministic 5x3 placeholder -> FOOT unit +
  coords -0.125..5.125; real 'My Ramp' export -> FOOT unit, max coord ~21.58 ft. Async export flow intact.

## 2026-06 — Deselect pieces
- Selected section can be deselected: click it again, Deselect button in inspector, Esc key, or click empty 3D space. Frees panel space so per-piece move/turn controls stay visible.
