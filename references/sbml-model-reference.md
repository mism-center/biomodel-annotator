# SBML model reference

Format-specific heuristics for annotating models whose **master artifact is an SBML file**: curated BioModels entries, other COMBINE archives with an SBML master, and lone SBML files. Loaded conditionally from `SKILL.md` Pass 0 dispatch only when the SBML signal matches. This file adds *where to look* and *how to interpret* for SBML; it does **not** redefine schema fields. Field names, envelopes (`{value, source, confidence}`) and the split across `metadata.yaml`/`execution.yaml` all come from `references/schema.md`. When this file and `schema.md` disagree on a field's shape, `schema.md` wins.

**Why this file exists.** The platform runs models with no person at the keyboard, and consumers (envbuild, the registry) start from `entry_points[0]`. An SBML model is not itself a program: every entry point is a *tool applied to a model file*. The annotator never runs these tools, so the only defence against a first entry that cannot run is the runner table and ordering rule below.

---

## Detection (Pass 0)

Treat the model as SBML if **either** holds:

- A COMBINE `manifest.xml` whose `master="true"` content has an SBML format (`http://identifiers.org/combine.specifications/sbml...`).
- No manifest, and the artifact is an SBML document: the input is a single `.xml`/`.sbml` file whose root element is `<sbml`, or the folder's only model file is one (no `setup.py`/`pyproject.toml`/other code that runs it).

**BioModels sub-signal** (any): `curation_notes.txt`, a `BIOMD\d+` identifier in file names or the manifest, or a `*_url.xml` master. When it matches, also apply the BioModels notes at the end of this file.

## The master file and `model_files` (Pass 2)

- The **master** is the manifest's `master="true"` SBML (else the lone SBML file). Read its root `<sbml level="L" version="V">`.
- Fill the optional `execution.model_files` block (shape in `schema.md`):
  - `master`: the master file, repo-relative.
  - `format`: `"SBML Level L Version V"`.
  - `simulation_experiment`: the `.sedml` file, or null.
  - `derived_exports`: every file that matched a runner-table row in tiers 2–3 (the sources of those entry points), in table order.
  - `reference_result`: `curation_image.png` (BioModels) or another figure the manifest or notes name as the expected result; else null.
  - `source`: `manifest.xml` (or the master file when there is no manifest); `confidence: high` when read from the manifest.
- `execution.language`: `name: SBML`, `version_constraint: "Level L Version V"`, `source` = the master file. Never the language of an export (not MATLAB, not Octave).
- `execution.environment_kind`: `native` when `entry_points[0]` calls a system tool; `pip` when it is the tier-4 Python candidate. `source` = the `source` file of `entry_points[0]` (never this reference file).

## Runner table — the only source of entry-point commands (Pass 2)

`<name>` is the export file's base name exactly as it appears in the folder. Every command below is **complete as written**: the flags shown are batch-mode flags without which the tool cannot run unattended, so they stay in `command` (the `schema.md` batch-flag exception). Do not drop them and do not add others.

| tier | tool | file it runs | `command` template | status |
|---|---|---|---|---|
| 1 | SED-ML runner on the master | `*.sedml` | *(none yet)* | — |
| 2 | XPPAUT | `<name>.ode` | `xppaut -silent <name>.ode` | candidate |
| 2 | GNU Octave | `<name>-octave.m` | `octave-cli <name>-octave.m` | candidate |
| 2 | COPASI (command-line engine) | `<name>.cps` | `CopasiSE <name>.cps` | candidate |
| 2 | Scilab | `<name>.sci` | `scilab-cli -nb -quit -f <name>.sci` | candidate (flags unverified) |
| 3 | MATLAB (proprietary) | `<name>-matlab.m`, `<name>.m` | `matlab -batch "run('<file>')"` | candidate |
| 4 | libroadrunner, fallback only | master SBML | `python -c "import roadrunner,sys; print(roadrunner.RoadRunner(sys.argv[1]).simulate(0, float(sys.argv[2]), 1000))" <master>.xml <END_TIME>` | candidate |

Rules:

- **Exhaustive within the table.** Emit one entry per file that matches a tier 2–3 row. Files no row matches (BioPAX `.owl`, `.pdf`, `.png`, `.svg`, author source zips) are not entry points; mention author sources in `execution.notes`.
- **Order = tier, then table row order.** This is fixed so two runs produce the same list. Tier 3 always comes after every tier 2 entry. The one exception: a tier-4 entry, when emitted, goes **first**.
- **Tier 1 is empty until a runner is approved.** Until a row exists, never emit a command for the `.sedml` file. Record it in `execution.notes` ("curated experiment is `<x>.sedml`; no approved SED-ML runner yet") and in `io.experiment_protocol` (below). envbuild validates candidates; when one passes, it is added here with status `approved`.
- **Tier 4 only when no open entry would produce output.** Tier 3 does not count: it is proprietary and cannot run on the open platform. That means either:
  - tiers 1–2 produced nothing (a lone SBML file, or exports that are all MATLAB); or
  - every tier 2 entry is `CopasiSE` on a `.cps` with no scheduled task, i.e. no `<Task ... scheduled="true">` in the file (grep it). Such a run exits without simulating; give `CopasiSE` the purpose "no task is scheduled in this .cps; exits without simulating".

  Keep every tier 2–3 entry for completeness, after the tier-4 entry.

  Write the master file's actual name where the table says `<master>.xml`: it is this record's own model, not an input, so it is never a `<PLACEHOLDER>` or an argument (a `<MODEL>` blank invites a caller to run another model under this record's name). `<END_TIME>` is the only argument: `position: 1`, `data_type: "float"`, `default` = the SED-ML `outputEndTime` or a horizon stated in `curation_notes.txt`; if neither exists, `default: null` and the description says "no simulation horizon in sources; caller must supply". Add `libroadrunner` to `dependencies.runtime`. `purpose` says what the entry integrates (e.g. "Integrate the SBML model with libroadrunner"), never whether it has been run: `confidence: inferred` already says the annotator did not run it, and envbuild records its result on the entry itself.
- **Never emit** `COPASI`/`CopasiUI` (GUI binaries), `sedml-run` or any other tool not in this table, or a descriptive placeholder such as "SBML-compatible simulator". If you believe a tool is missing from the table, say so in `execution.notes`. Do not emit it.
- **`confidence: inferred`** on every entry. The annotator does not execute the tool, so nothing has been verified runnable.
- **`purpose`** says what the entry integrates and any caveat: CopasiSE: "time-course task must be scheduled in the .cps to produce output"; MATLAB: "proprietary; not available on the open platform".
- **`arguments: []`** for tiers 2–3. **`default_output_location`**: `output.dat` for XPPAUT (its `-silent` default); null for the others unless the export file names an output file.
- `source` is the export file itself (tier 4: the master SBML).

## Dependencies (Pass 2)

- `dependencies.system`: one entry per distinct tool used by a tier 1, 2 or 4 entry, `source` = the first entry's source file. Names: `xppaut`, `octave`, `CopasiSE`, `scilab`. Write `CopasiSE` exactly, never `copasi`/`COPASI`: envbuild treats `copasi` as an unsupported toolchain.
- **Never list MATLAB** (or any tier-3 tool) as a dependency. envbuild classifies it as `unsupported_tool_dependency` and escalates the whole build, even when a tier 2 entry would run.
- The tool the curators used (e.g. "COPASI 4.5 Build 20", "SimBiology v5.1" from `curation_notes.txt`) is **not** a dependency. Record it in `execution.notes`.

## I/O (Pass 3)

- **`io.experiment_protocol` from SED-ML.** Read the first `<uniformTimeCourse>`:
  - `duration.value` = `outputEndTime − initialTime`.
  - `timestep.value` = `(outputEndTime − outputStartTime) / numberOfSteps` (`numberOfPoints` in SED-ML L1V1).
  - `source` = the `.sedml` file.
  - Put the KiSAO algorithm id and name in `description`.
  - `observables` = the `dataGenerator` variable targets.
- **Auto-generated SED-ML.** If the time course `id` starts with `auto_` (e.g. `auto_ten_seconds`), the file is a generic placeholder, not the curated experiment. Say so in `description`. If `curation_notes.txt` states the curated setup (a figure, a horizon), prefer those values, citing `curation_notes.txt` as `source`.
- **Parameters** = the master's global `<listOfParameters>` (`id`/`name` → `name`, `value` → `default_value`, `units` → unit). **Initial conditions** = species `initialConcentration`/`initialAmount`. The Pass 3 cap of 10 per file applies; record the rest in `provenance.partial_annotation_scope.deferred`.

## BioModels notes

- Export naming is regular: `<id>.ode` (XPP), `<id>-octave.m`, `<id>-matlab.m`, `<id>.m`, `<id>.sci`, `<id>.cps`, `<id>_url.sedml`. Match them against the runner table; do not assume all are present.
- `curation_notes.txt` says what the curators reproduced (figure, tool, settings). Use it for `io.experiment_protocol` and `execution.notes`, not for `dependencies`.
- `model.external_identifier`: `scheme: "biomodels"`, `value` = the `BIOMD\d+` id when present.

## Example — `execution` for a BioModels entry with XPP, Octave, COPASI and MATLAB exports

```yaml
execution:
  status: partially_characterized
  language: {name: SBML, version_constraint: "Level 2 Version 4", source: "khajanchi2017.xml"}
  environment_kind: {value: native, source: "khajanchi2017.ode"}   # entry_points[0] calls a system tool
  dependencies:
    runtime: []
    optional: []
    system:
      - {name: xppaut, version_constraint: null, source: "khajanchi2017.ode"}
      - {name: octave, version_constraint: null, source: "khajanchi2017-octave.m"}
      - {name: CopasiSE, version_constraint: null, source: "khajanchi2017.cps"}
  model_files:
    master: "khajanchi2017.xml"
    format: "SBML Level 2 Version 4"
    simulation_experiment: "khajanchi2017.sedml"
    derived_exports: ["khajanchi2017.ode", "khajanchi2017-octave.m", "khajanchi2017.cps", "khajanchi2017-matlab.m"]
    reference_result: "curation_image.png"
    source: "manifest.xml"
    confidence: high
  entry_points:
    - {command: "xppaut -silent khajanchi2017.ode", purpose: "Integrate the XPP export headless", arguments: [], default_output_location: "output.dat", source: "khajanchi2017.ode", confidence: inferred}
    - {command: "octave-cli khajanchi2017-octave.m", purpose: "Integrate the Octave export headless", arguments: [], source: "khajanchi2017-octave.m", confidence: inferred}
    - {command: "CopasiSE khajanchi2017.cps", purpose: "Run the COPASI file; time-course task must be scheduled in the .cps to produce output", arguments: [], source: "khajanchi2017.cps", confidence: inferred}
    - {command: "matlab -batch \"run('khajanchi2017-matlab.m')\"", purpose: "Run the MATLAB export (proprietary; not available on the open platform)", arguments: [], source: "khajanchi2017-matlab.m", confidence: inferred}
  notes: "Curated experiment is khajanchi2017.sedml (uniform time course 0-60, 1000 steps); no approved SED-ML runner yet, so it has no entry point. Curators used COPASI (curation_notes.txt)."
```
