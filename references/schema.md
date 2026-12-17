# Annotation Package Schema

The output of the `biomodel-annotator` skill is an **annotation package**: a directory named `metadata-package/`, written **inside the model's own directory** (the repo/folder being annotated), holding three files. Every leaf value field carries `value`, `source`, and `confidence` siblings unless noted. Ontology-mapped fields additionally carry `iri`, `ontology_label`, `ontology`, and `mapping_confidence`.

## Package layout

```
<model-dir>/
  metadata-package/
    metadata.yaml    # schema_version + model (Section A) + provenance (identity/ontology bits)
    execution.yaml   # schema_version + execution (Section B) + io (Section C) + provenance (validation bits)
    README.md        # human-readable model-card summary; not validated
```

The four logical sections below (`model`, `execution`, `io`, `provenance`) are the field definitions; they are **distributed across the two YAML files** as shown. `provenance` is split: the identity/ontology sub-blocks live in `metadata.yaml`, the `validation` result lives in `execution.yaml`, and a small run-stamp (`annotated_at`, `annotated_by`, `source_root`, `human_review_required`) is repeated in both so each file stands alone.

### metadata.yaml

```yaml
schema_version: "0.1"
model: { ... }        # Section A — see below
provenance:           # identity/ontology subset (see provenance below)
  annotated_at: ...
  annotated_by: ...
  source_root: ...
  files_inspected: [ ... ]
  ontology_lookups: { ... }
  unmapped_fields: [ ... ]
  partial_annotation_scope: { ... }
  human_review_required: true
```

### execution.yaml

```yaml
schema_version: "0.1"
execution: { ... }    # Section B — see below
io: { ... }           # Section C — see below
provenance:           # validation subset (see provenance below)
  annotated_at: ...
  annotated_by: ...
  source_root: ...
  validation: { ... }
  human_review_required: true
```

## Section A — `model`

```yaml
model:
  name: { value, source, confidence } # REQUIRED
  short_description: { value, source, confidence } # REQUIRED
  long_description: { value, source, confidence } # REQUIRED
  version: { value, source, confidence } # REQUIRED
  external_identifier:                          # REQUIRED
    scheme: "biomodels", "doi", "url", "other", null  # REQUIRED
    value: ... # REQUIRED
    source: ... # REQUIRED
  model_class:                         # OPTIONAL. list, ontology-mapped to MAMO. Length 1 for pure-paradigm models, ≥2 for hybrids (e.g. agent-based + ODE).
    - value: "agent-based model" # REQUIRED
      iri: "http://identifiers.org/mamo/MAMO_0000028" # OPTIONAL
      ontology_label: "agent-based model" # OPTIONAL
      ontology: "mamo" # OPTIONAL 
      mapping_confidence: high # OPTIONAL
      source: ... # REQUIRED
      confidence: ... # REQUIRED
  formalism:                           # OPTIONAL. list, ontology-mapped to MAMO/KISAO. Each formalism the model uses (ODE, SDE, Boolean, Markov chain, ...). Length 1 for single-paradigm models, ≥2 for hybrids. Paired conceptually with model_class but kept separate because model_class is the modeling *approach* (agent-based, constraint-based) while formalism is the *mathematical machinery* (ODE, SDE). 
    - value: ... # REQUIRED
      iri: ... # OPTIONAL
      ontology_label: ... # OPTIONAL
      ontology: "mamo", "kisao" # OPTIONAL
      mapping_confidence: ... # OPTIONAL
      source: ... # REQUIRED
      confidence: ... # REQUIRED 
  determinism: "deterministic", "stochastic", "hybrid", "unknown" # OPTIONAL
  time_dynamics: "continuous", "discrete", "event-driven", "static", "unknown" # OPTIONAL
  spatial: "non-spatial", "well-mixed", "compartmental", "1D", "2D", "3D", "lattice", "off-lattice", "unknown" # OPTIONAL
  multiscale: true | false | unknown # REQUIRED
  model_scales:                      # REQUIRED. the scale(s) of the model (e.g., "molecular", "cellular", "tissue", "individual", "population"). list
    - { ... } # REQUIRED
  biology:
    species:                         # OPTIONAL. Host or model organism (e.g., "SARS-CoV-2", "HIV-1", "Homo sapiens"). list, ontology-mapped to NCBITaxon
      - { value, iri, ontology_label, ontology, mapping_confidence, source, confidence } #  REQUIRED.
    infectious_agent:                # OPTIONAL. pathogen or organism of study. list, ontology-mapped to NCBI Taxonomy IDs
      - { value, iri, ontology_label, ontology, mapping_confidence, source, confidence } # REQUIRED.
    health_condition:                 # OPTIONAL. mapped to disease or clinical indication. list, ontology mapped to Mondo Disease Ontology (MONDO), Human Phenotype Ontology (HPO), or and Disease Ontology (DOID)
      - { value, iri, ontology_label, ontology, mapping_confidence, source, confidence } # REQUIRED
    topic_category:                    #OPTIONAL . domain-level filtering and support topic-based navigation. list, mapped to EDAM Ontology
      - { value, iri, ontology_label, ontology, mapping_confidence, source, confidence } # REQUIRED
    biological_processes:              # OPTIONAL. list, ontology-mapped to GO
      - { value, iri, ontology_label, ontology, mapping_confidence, source, confidence } # REQUIRED.
    molecular_entities:                # OPTIONAL. list, ontology-mapped to ChEBI; small molecules, ions, drugs
      - { value, iri, ontology_label, ontology, mapping_confidence, source, confidence } # REQUIRED.
    proteins_genes:                    # OPTIONAL. list, free-text + UniProt / Ensembl identifiers when available
      - { value, identifier: { scheme, value }, source, confidence } # REQUIRED.
  authors:                              # REQUIRED. who created the model (intellectual authorship). Author identity is separate from how to reach a current maintainer; do not put email here unless the user has no separate contacts block.
    - name: ... # REQUIRED
      affiliation: ... # REQUIRED
      orcid: ...                     # OPTIONAL.  # full ORCID URL
      role: "author", "co-author", "principal investigator", "developer", null # OPTIONAL.
      source: ... # REQUIRED        
  contacts:                             # REQUIRED. how to reach someone about the model now — may overlap with authors, may not. Keeps "who wrote it" separate from "who to email about it".
    - name: ... # REQUIRED
      role: "corresponding author", "maintainer", "support", "submitter", null # REQUIRED
      email: ... # REQUIRED
      affiliation: ... # REQUIRED
      source: ... # REQUIRED
  license: # REQUIRED
    spdx_id: "MIT", "Apache-2.0", "GPL-3.0-or-later" , ... #REQUIRED
    source: ... # REQUIRED 
    confidence: ... # REQUIRED 
  publications:                          # REQUIRED. papers, preprints
    - title: ...  # REQUIRED
      doi: ...  # OPTIONAL 
      pmid: ... # OPTIONAL 
      url: ...  # REQUIRED
      source: ... # REQUIRED
  related_resources:                   # OPTIONAL. data, prior models the curators want linked
    - qualifier: "bqmodel:isDerivedFrom", "bqbiol:isVersionOf", ... # REQUIRED 
      identifier: { scheme, value } # REQUIRED 
      source: ... # REQUIRED
  funding:                             # OPTIONAL. Grant numbers or funding acknowledgments (e.g., "NIAID U19 AI123456").
    - funding_organization:  ...   # REQUIRED 
      grant_number: ... # REQUIRED 
      acknowledgment: .... # REQUIRED

  
  
```

## Section B — `execution`

```yaml
execution:
  status: "characterized" | "partially_characterized" | "not_determined"  # REQUIRED
  language:                            # REQUIRED (sub-field `name` required). ontology-mapped to SWO if possible
    name: "Python" | "Julia" | "R" | "MATLAB" | "C++" | ...  # REQUIRED
    version_constraint: ">=3.10,<3.13"
    iri: ...
    ontology: "swo"
    source: ...
  environment_kind:                    # REQUIRED. ontology-mapped to EDAM operation/format where it fits, else free
    value: "conda" | "pip" | "docker" | "singularity" | "nextflow" | "snakemake" | "jupyter" | "native"
    source: ...
  dependencies:                        # OPTIONAL
    runtime:                           # Python pip / Julia / R / etc.
      - name: "numpy"
        version_constraint: ">=1.24"
        source: "pyproject.toml:42"
    optional:
      - { name, version_constraint, group, source }
    system:                            # apt-get, brew, OS-level libs (BLAS, MPI, CUDA toolkit)
      - { name, version_constraint, source }
  containers:                          # OPTIONAL
    - kind: "docker" | "singularity"
      file: "Dockerfile" | "container.def"
      image_name: ...
      source: ...
  compute:                             # OPTIONAL
    cpu_cores: { value, source, confidence }      # use null if not stated. value is a single integer — never a range ("4-8") or prose ("~4").
    memory_gb: { value, source, confidence }      # value is a single number — never a range or prose.
    gpu_required: { value, source, confidence }   # boolean
    parallelism: "single" | "multi-thread" | "multi-process" | "MPI" | "GPU" | "distributed"
    typical_runtime: { value, unit, source, confidence }  # unit e.g. "minutes", "hours". value is a single number ("30", not "~30 minutes" or "10-20") — put approximations/ranges in notes instead.
  model_files:                         # OPTIONAL. For model-file artifacts (SBML, CellML, NeuroML, COMBINE archives); null for code repos. Tells consumers which file IS the model and which are derived conversions. All paths repo-relative.
    master: "<model file>"             # REQUIRED in block. the model file (COMBINE manifest master="true", else the lone model file)
    format: "<format name + version>"  # REQUIRED in block. format and version/level of the master, as the format names them
    simulation_experiment: "<experiment file>"  # OPTIONAL. simulation-experiment file (e.g. SED-ML); null if none
    derived_exports: ["<export file>"] # OPTIONAL. conversions of the master that entry_points run; [] if none
    reference_result: "<figure or data file>"  # OPTIONAL. figure/data showing the expected result of a run; null if none
    source: "<manifest or master file>"  # REQUIRED in block
    confidence: ...                    # REQUIRED in block
  entry_points:                        # REQUIRED (non-empty list). one entry per runnable module/command the user might invoke. ORDER IS MEANINGFUL: consumers start from entry_points[0] — put entries that run unattended on open-source software first, proprietary/GUI-only last.
    - command: "python run_model.py <config>"   # REQUIRED. BASE invocation ONLY — interpreter + script/module, plus <PLACEHOLDER> tokens for required positionals. Do NOT inline flags/options as free-text (no "[--foo]", no "--config config.yaml"); every flag/option/positional goes in `arguments` below. ONE EXCEPTION: a flag without which the program cannot run unattended (batch/headless mode, e.g. "xppaut -silent", "matlab -batch") stays in `command`. SECOND EXCEPTION: a file that IS this record's model (`model_files.master`, or the entry's own `source`) is written into `command` by name, never as a <PLACEHOLDER> or an `arguments` item — it is not an input, and a blank for it invites running another model under this record's name. The program must be a real executable named by a source or a framework reference's runner table — never a descriptive placeholder or invented tool.
      purpose: "Run the main simulation"          # REQUIRED. what the entry does. NEVER its run/verification status ("not yet validated", "verified by …", "candidate"): `confidence` says whether the annotator ran it, and a build agent records its own result on the entry. Status written as prose goes stale the moment the entry is run.
      arguments:                       # REQUIRED whenever the entry parses args (argparse/click/sys.argv/documented console-script flags); [] otherwise. One item per flag/option/positional. Enumerate them — do NOT bake them into `command`.
        - name: "--duration"           # REQUIRED. canonical token: a flag EXACTLY as typed on the CLI ("--duration", "-n") or a bare positional name ("config"). NOT a doc label like "--duration / -d" or "-d, --duration".
          description: "Simulation duration in seconds"  # OPTIONAL
          default: 10.0                # OPTIONAL. default value; use false for a presence flag that is off by default.
          enums: null                  # OPTIONAL. list of allowed values when constrained (e.g. ["--variable", "--expression"] or ["fast","slow"]); null if unconstrained.
          data_type: "float"           # OPTIONAL. "bool" (presence flag, e.g. --topology), else "int" | "float" | "str" | "path".
          position: 0                  # OPTIONAL. positional index (>=1, unique per entry) for positional args; 0 or omit for options/flags.
          user_can_override: true      # OPTIONAL. may the caller change this at run time.
      default_output_location: "out/run_model/"  # OPTIONAL. repo-relative path this entry writes results to (dir or file). Must be relative to the repo root — never absolute. Omit/null if the entry writes nothing or the location can't be determined.
      source: "run_model.py"           # REQUIRED. the file that makes this runnable: the module path with the __main__ block, or the config declaring the script (pyproject.toml/setup.py). NOT a README line ref.
      confidence: ...                  # REQUIRED. high = declared script or verified __main__/runnable file; inferred = command reconstructed without confirming the file runs. A simulator applied to a model file (the annotator never runs it) is always inferred.
  tests:                               # OPTIONAL
    framework: "pytest" | "unittest" | "Test.jl" | ...
    invocation: "pytest tests/"
    source: ...
  notes: ...                           # OPTIONAL. free text for anything that doesn't fit
```

## Section C — `io`

```yaml
io:
  inputs:
    parameters:                        # scalar/array configuration values
      - name: "k_run"
        description: "Run-mode tumble rate"
        default_value: 1.0
        unit:                          # ontology-mapped to UO
          value: "per second"
          iri: "http://purl.obolibrary.org/obo/UO_0000106"
          ontology_label: "per second"
          ontology: "uo"
          mapping_confidence: high
        biological_meaning:            # ontology-mapped to GO/SBO when applicable
          value: "rotational diffusion rate"
          iri: ...
        source: ...
        confidence: ...
    initial_conditions:                # populations, fields, state files
      - name: "initial_agent_count"
        value: 100
        unit: { ... }
        source: ...
    data_inputs:                       # external files
      - name: "ligand_field.csv"
        purpose: ...
        format:                        # ontology-mapped to EDAM:format
          value: "CSV"
          iri: "http://edamontology.org/format_3752"
          ontology_label: "Comma-separated values"
          ontology: "edam"
        required: true | false
        source: ...
  outputs:
    - name: "agent_trajectories"
      description: "Position over time for each agent"
      quantity_kind:                   # ontology-mapped to GO/SBO/SIO
        value: "spatial position"
        iri: ...
      unit: { ... }                    # UO
      format: { ... }                  # EDAM:format
      destination: "output/<timestamp>/"
      source: ...
  experiment_protocol:                 # MIASE-style: how a typical run is set up
    description: ...
    timestep: { value, unit, source, confidence }  # value is a single number, never a range or "examples: ..." list
    duration: { value, unit, source, confidence }  # value is a single number, never a range ("300-700") or a list of examples — pick one representative value; put the rest in description
    observables: [ ... ]
    source: ...
```

## `provenance`

```yaml
provenance:
  annotated_at: "2026-05-13T12:00:00Z"
  annotated_by: "biomodel-annotator/0.1 via Claude"
  source_root: "/path/or/url"
  files_inspected:
    - "README.md"
    - "pyproject.toml"
    - "src/run.py"
  validation:                            # REQUIRED. result of the final Sections A & B validation gate (scripts/validate.py)
    method: "cli" | "manual"             # "cli" = ran scripts/validate.py; "manual" = checked by hand against schema.md REQUIRED list
    status: "pass" | "fail"              # final status when the annotation was written (should be "pass")
    flagged_fields: []                   # field paths the gate reported missing/empty and you then fixed; empty list if clean first pass
  ontology_lookups:
    service: "EBI OLS via ols-ontology MCP"
    embedding_models_available: ["llama-embed-nemotron-8b_pca512", "..."]  # what listEmbeddingModels returned this run
    embedding_fallback_used: true | false        # were any mapping_confidence: low results produced via embedding search?
  unmapped_fields:                       # required for reproducibility — every ontology-eligible field that ended with `iri: null` lands here, with the queries tried. Empty list means full coverage.
    - field_path: "model.biology.molecular_entities[0]"
      attempted_queries:
        - { ontology: "chebi", query: "methylaspartate", strategy: "lexical", hits: 5, accepted: false, reason: "all hits were stereoisomers; no canonical alpha-methyl-DL-aspartate match" }
        - { ontology: "chebi", query: "alpha-methylaspartate", strategy: "lexical", hits: 0, accepted: false, reason: "no hits" }
        - { ontology: "chebi", query: "...", strategy: "embedding", hits: 0, accepted: false, reason: "embedding fallback unavailable (no can_embed=true model)" }
  partial_annotation_scope:              # if the run intentionally annotated a subset (e.g. only one of several processes in a multi-process repo), state what was IN scope. Empty/null means full coverage.
    in_scope: ["src/processes/module_a.py"]
    deferred:
      - path: "src/processes/module_b.py"
        reason: "same parameter/config pattern as module_a; deferred for token budget"
      - path: "src/processes/module_c.py"
        reason: "same pattern; deferred"
  human_review_required: true
  notes: ...
```

## Conventions reminder

- Every leaf with a `value` should also have `source` (file:line or file) and `confidence`.
- Ontology-mapped fields additionally have `iri`, `ontology_label`, `ontology`, `mapping_confidence`.
- Lists may be empty (`[]`) — emit them empty rather than omitting.
- If a whole section is determinable, set its `status` to `not_determined` and explain in `notes`.
- Use null, not empty strings, for unknown values.
- Numeric leaf fields (`execution.compute.cpu_cores`/`memory_gb`/`typical_runtime`,
  `io.experiment_protocol.timestep`/`duration`) must hold a single JSON
  number. If the source states a range, approximation, or several examples
  (e.g. "~30 minutes", "0.01–10 depending on process", "examples: 60, 500,
  2500, 4000"), extract the single most representative value into `value`
  and put the full range/approximation text in `description` — a range or
  prose string in these fields breaks downstream type validation in the
  registry API (confirmed live: `d1cd5d1a-...` and `42e1c7ea-...` both had
  `GET /models/{id}` 500 for exactly this reason — see
  `Docs/rangefix/Range-Value-Fix-Plan.md`).

## Strict definitions for `mapping_confidence` (reproducibility-critical)

Every ontology-eligible value MUST be attempted. The four values have *exact* meanings — they are not interchangeable:

| value | meaning |
|---|---|
| `high` | OLS returned a hit whose canonical label matches the input term exactly (case-insensitive, ignoring trailing punctuation). |
| `medium` | OLS returned a close match (lexical) requiring a judgment call — e.g. plural vs singular, hyphenation, near-synonym. |
| `low` | Hit came from the embedding fallback (`searchClassesWithEmbeddingModel`), not lexical. |
| `none` | Lexical search was attempted (and, if available, embedding fallback was attempted), and no acceptable hit was found. The `unmapped_fields` block in provenance MUST record this attempt with at least one query. |

**`mapping_confidence: none` does NOT mean "I didn't try."** If a field was not attempted (e.g. due to budget), it must not appear in the output at all — instead, the containing scope (process, section, file) must be listed in `provenance.partial_annotation_scope.deferred` with a reason. This separation makes the output reproducible: two runs over the same input must produce the same `mapping_confidence` distribution, modulo OLS service changes.