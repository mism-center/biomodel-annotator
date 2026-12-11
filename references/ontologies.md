# Ontology Routing Guide

For each ontology-mappable field in the annotation schema, this file specifies the canonical ontology to consult via the EBI OLS (`ols-ontology` MCP) and offers query tips. Use `ols-ontology:searchClasses` with the `ontologyId` filter for the targeted searches; fall back to `searchClassesWithEmbeddingModel` when the lexical search misses.

## How to query OLS via MCP

**Run this once at the start of Pass 4** to find out whether the embedding fallback is available in your deployment:

```
ols-ontology:listEmbeddingModels()
# Returns e.g. [{model: "...", can_embed: true|false}, ...]
```

If at least one model has `can_embed: true`, the embedding fallback is available — note the model id and use it in `searchClassesWithEmbeddingModel`. If all models report `can_embed: false`, embedding fallback is unavailable in this deployment; record this in `provenance.ontology_lookups.embedding_fallback_used: false`, and skip the embedding step (go straight from "lexical missed" to "leave null, `mapping_confidence: none`, record the attempt in `provenance.unmapped_fields`"). Either way, record what `listEmbeddingModels` returned in `provenance.ontology_lookups.embedding_models_available`.

```
# Targeted lexical search inside one ontology
ols-ontology:searchClasses(query="agent-based model", ontologyId="mamo", pageSize=5)

# Semantic / embedding fallback (only if a can_embed=true model exists)
ols-ontology:searchClassesWithEmbeddingModel(query="...", model="<can_embed_true_model>", ontologyId="mamo")

# Get full details for a hit
ols-ontology:fetch(id="mamo+http://identifiers.org/mamo/MAMO_0000024")
```

Accept the top hit only when its label matches the input term closely (case-insensitive, ignoring trailing punctuation and plurals). Otherwise inspect the top 3–5 results and pick the best, or fall back to embedding search if available. Every accepted hit is recorded with its `iri` and canonical `ontology_label` (for `proteins_genes`, as an `identifier` instead; see [`proteins_genes` lookup](#proteins_genes-lookup)): `iri` is REQUIRED whenever `mapping_confidence` is not `none`, and `scripts/validate.py` fails a term that has `mapping_confidence` `high`/`medium`/`low` or an `ontology_label` but no `iri`. If still unconfident, leave `iri: null`, `ontology_label: null` and `mapping_confidence: none`, and **record the attempt in `provenance.unmapped_fields`** (with the queries you tried). Do not invent IRIs.

## Per-field ontology routing

### Section A — model

| Field | Ontology | OLS `ontologyId` | Notes |
|---|---|---|---|
| `model_class` | MAMO — Mathematical Modelling Ontology | `mamo` | "agent-based model", "ordinary differential equation model", "constraint-based model", "Boolean network model", "stochastic model". |
| `formalism` | MAMO + KISAO | `mamo`, `kisao` | KISAO is mostly *algorithms* (Gillespie, CVODE) but also includes formalisms. Try MAMO first for the formalism, KISAO for the solver. |
| `biology.species` | NCBI Taxonomy | `ncbitaxon` | Use scientific name when possible ("Escherichia coli", not "E. coli"). |
| `biology.cell_types` | Cell Ontology | `cl` | E.g. "neuron", "hepatocyte". |
| `biology.anatomy` | Uberon | `uberon` | Tissues, organs, anatomical regions. |
| `biology.biological_processes` | Gene Ontology — Biological Process | `go` | "chemotaxis", "signal transduction", "glycolysis". Accept only biological-process terms: confirm with `fetch` that the hit's `annotation.has_obo_namespace` is `biological_process`. A molecular-function or cellular-component hit is never placed in `biological_processes`; retry for the process instead, and if no BP term fits, the entry is `mapping_confidence: none` and goes in `provenance.unmapped_fields`. |
| `biology.molecular_entities` | ChEBI | `chebi` | Small molecules, ions, drugs. Proteins go in `proteins_genes`, not here. |
| `biology.proteins_genes.identifier` | Model files first; then PR — Protein Ontology | `pr` (only when no file states an accession) | Records an accession (`identifier: {scheme, value}`), not an IRI. Model files first, then OLS `pr`; see [`proteins_genes` lookup](#proteins_genes-lookup). |
| `biology` overall qualifier | SBO — Systems Biology Ontology | `sbo` | When the field is a *role* (e.g. "modifier", "product"), SBO is the right home. |

#### `proteins_genes` lookup

`proteins_genes` records an accession as `identifier: {scheme, value}`, not an IRI. `scheme` is a Bioregistry prefix, one of `uniprot`, `ensembl`, `ncbigene`, `hgnc`, `pr`; `value` is the bare local id, with no prefix or colon (`P01375`, not `uniprot:P01375`). Shape, examples and `mapping_confidence` meanings are in `references/schema.md`.

1. **Model files first.** Take the accession a model file states for the entry (e.g. SBML/CellML annotation URIs such as `http://identifiers.org/uniprot/P01375`). If one is found, use it and stop.
2. **Then OLS, Protein Ontology**, only when no file states one, with the same lexical-then-embedding strategy as every other field:

   ```
   ols-ontology:searchClasses(query="tumor necrosis factor", ontologyId="pr", pageSize=5)
   # with biology.species = Homo sapiens, also:
   ols-ontology:searchClasses(query="tumor necrosis factor (human)", ontologyId="pr", pageSize=5)
   ```

   - Accept only PR terms, whose IRI starts with `http://purl.obolibrary.org/obo/PR_`. A `pr` search also returns terms PR imports from other ontologies (e.g. `GO:0031264`); never accept those here.
   - PR has a generic term per protein (`tumor necrosis factor`, `PR:000000134`) and organism-specific terms whose label ends with the organism's common name in parentheses (`tumor necrosis factor (human)`, `PR:P01375`). When `biology.species` gives the protein's organism, query `<name> (<common name>)` as well and prefer that organism's term over the generic one. Otherwise take the generic term.
   - Accept an isoform term (`PR:P28908-2`) only when the model's files name that isoform.
   - Gene ids (HGNC, Ensembl, NCBI Gene) are not in OLS; they come only from step 1.
3. **Neither found:** `identifier: null`, `mapping_confidence: none`, and one `provenance.unmapped_fields` entry whose `attempted_queries` hold the `strategy: "source"` attempt and every PR query (lexical, and embedding if available).

A PR id, whether a file states it or OLS returns it, is recorded by its local id: the IRI's suffix after `PR_`, which is the CURIE after `PR:`. A plain UniProt accession (`PR:P36941`) → `{scheme: "uniprot", value: "P36941"}`. Any other PR id, a nine-digit PR id (`PR:000000134`) or an isoform (`PR:P28908-2`) → `{scheme: "pr", value: "000000134"}` / `{scheme: "pr", value: "P28908-2"}`. Never supply an accession that no file states and OLS did not return.

### Section B — execution

| Field | Ontology | OLS `ontologyId` | Notes |
|---|---|---|---|
| `language.name` | Software Ontology | `swo` | Search for "Python language", "R programming language", "Julia". SWO has both languages and tools. |
| `dependencies.runtime[].name` | Software Ontology | `swo` | **Scoped skip (constraint relaxation):** Attempt SWO mapping only for libraries in this well-known list: `numpy`, `scipy`, `pandas`, `matplotlib`, `vivarium-core`, `vivarium-cell`, `cobrapy`, `libsbml`, `neuron`, `nest-simulator`, `brian2`. For all others, immediately set `iri: null, mapping_confidence: none` without an OLS call, and record the category once in `provenance.partial_annotation_scope.deferred`: `{reason: "dependency_skip", scope: "runtime dependencies not in well-known-library list"}`. |
| `environment_kind` | EDAM (operation/format) + SWO | `edam`, `swo` | "Docker" / "Singularity" are in SWO. Pipeline systems (Nextflow, Snakemake) are in SWO too. |
| `compute.parallelism` | EDAM topic / NCIT | `edam`, `ncit` | Often not worth mapping — leave free-text if no good hit. |

### Section C — io

| Field | Ontology | OLS `ontologyId` | Notes |
|---|---|---|---|
| `inputs.parameters[].unit`, all `unit` fields | Units of Measurement | `uo` | Search for the human-readable unit ("per second", "molar", "millimolar"). Compound units (e.g. "m^3 / s") may not have an exact UO term — use the closest component and flag `mapping_confidence: low`. |
| `inputs.parameters[].biological_meaning` | GO / SBO / SIO | `go`, `sbo`, `sio` | "rate constant", "binding affinity", "concentration" — SBO has parameter roles, GO has biological processes. |
| `inputs.data_inputs[].format`, `outputs[].format` | EDAM format | `edam` | Use the `format_` subtree. "CSV" → format_3752, "HDF5" → format_3590, "SBML" → format_2585. |
| `outputs[].quantity_kind` | SIO / GO / SBO | `sio`, `go`, `sbo` | "concentration", "spatial position", "reaction flux". SIO covers generic scientific quantities well. |

### Section A — references qualifiers

When recording `related_resources`, use BioModels/MIRIAM qualifiers (these are not OLS-hosted but are a fixed controlled vocabulary):

- `bqbiol:is`, `bqbiol:hasPart`, `bqbiol:isPartOf`, `bqbiol:isVersionOf`, `bqbiol:hasVersion`, `bqbiol:isHomologTo`, `bqbiol:isDescribedBy`, `bqbiol:isEncodedBy`, `bqbiol:encodes`, `bqbiol:occursIn`, `bqbiol:hasProperty`, `bqbiol:isPropertyOf`, `bqbiol:hasTaxon`.
- `bqmodel:is`, `bqmodel:isDescribedBy`, `bqmodel:isDerivedFrom`, `bqmodel:isInstanceOf`, `bqmodel:hasInstance`.

Reference: https://co.mbine.org/standards/qualifiers

## Tips and gotchas

- **Don't over-map.** Software dependency names, license SPDX codes, file paths, version strings, command-line strings — these don't need IRIs.
- **Prefer specific over generic.** "Chemotaxis to cAMP" (GO:0043327) is better than "chemotaxis" (GO:0006935) when the model is specifically about a known chemoattractant. Read the OLS hit's definition before accepting it — don't accept ancestors like "taxis" (GO:0042330) when a more specific descendant exists.
- **Watch for obsolete entries.** OLS marks them; skip them and pick the active replacement.
- **Compound concepts.** A field like "tumble rate of E. coli during chemotaxis" needs decomposition: map "tumble" to GO if available, "E. coli" to NCBITaxon, "chemotaxis" to GO separately. The schema accommodates lists.
- **Embedding fallback.** When lexical search returns nothing useful, `searchClassesWithEmbeddingModel` will often find the right concept under a different name (e.g. "agent-based simulation" → "agent-based model"). First call `listEmbeddingModels` and pick one with `can_embed=true`.
- **Batch by ontology.** Resolve all NCBITaxon hits in a row, then all ChEBI, etc. Keeps the workflow tidy and avoids repeated MCP overhead.
