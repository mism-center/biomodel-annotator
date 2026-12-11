# Self-check for Validator._check_ontology_terms (iri on mapped terms,
# identifier on proteins_genes). No framework: run
# `python scripts/test_validate_ontology_terms.py`.
from pathlib import Path

from validate import Validator


def _flags(ann):
    """Return (missing, empty) field paths _check_ontology_terms reports."""
    v = Validator(input_path=Path("."))
    r = v._check_ontology_terms(ann)
    return r["missing"], r["empty"]


def _model_class(**term):
    return {"model": {"model_class": [{"value": "agent-based model", "source": "README.md",
                                       "confidence": "high", **term}]}}


def _proteins(*entries):
    return {"model": {"biology": {"proteins_genes": list(entries)}}}


def main() -> None:
    # Mapped term with its iri: clean.
    ok = _model_class(iri="http://identifiers.org/mamo/MAMO_0000024",
                      ontology_label="agent-based model", ontology="mamo",
                      mapping_confidence="high")
    assert _flags(ok) == ([], []), _flags(ok)

    # ontology_label without an iri key must be flagged as missing.
    label_only = _model_class(ontology_label="agent-based model", ontology="mamo")
    assert "model.model_class[0].iri" in _flags(label_only)[0], _flags(label_only)

    # mapping_confidence other than none with a blank iri must be flagged as empty.
    blank = _model_class(iri="", mapping_confidence="medium")
    assert "model.model_class[0].iri" in _flags(blank)[1], _flags(blank)

    # Unmapped term: no iri needed.
    unmapped = _model_class(iri=None, ontology_label=None, mapping_confidence="none")
    assert _flags(unmapped) == ([], []), _flags(unmapped)

    # mapping_confidence: none does not excuse a label without an iri.
    none_labelled = _model_class(iri=None, ontology_label="agent-based model",
                                 mapping_confidence="none")
    assert "model.model_class[0].iri" in _flags(none_labelled)[0], _flags(none_labelled)

    # io terms are checked too.
    io = {"io": {"inputs": {"parameters": [{
        "name": "k", "unit": {"value": "per second", "ontology_label": "per second",
                              "ontology": "uo", "mapping_confidence": "high"},
    }]}}}
    assert "io.inputs.parameters[0].unit.iri" in _flags(io)[0], _flags(io)

    # proteins_genes: complete identifier passes, with no iri; YAML may parse
    # numeric accessions (ncbigene, hgnc) as int.
    good = _proteins(
        {"value": "TNF", "identifier": {"scheme": "uniprot", "value": "P01375"},
         "mapping_confidence": "high", "source": "model.xml", "confidence": "high"},
        {"value": "TNF", "identifier": {"scheme": "ncbigene", "value": 7124},
         "mapping_confidence": "high", "source": "model.xml", "confidence": "high"},
    )
    assert _flags(good) == ([], []), _flags(good)

    # proteins_genes: Protein Ontology ids (generic term, isoform) under scheme pr.
    pr = _proteins(
        {"value": "tumor necrosis factor", "identifier": {"scheme": "pr", "value": "000000134"},
         "mapping_confidence": "high", "source": "README.md", "confidence": "high"},
        {"value": "TNFRSF8 isoform h2", "identifier": {"scheme": "pr", "value": "P28908-2"},
         "mapping_confidence": "medium", "source": "README.md", "confidence": "high"},
    )
    assert _flags(pr) == ([], []), _flags(pr)

    # proteins_genes: no identifier is fine only with mapping_confidence: none.
    unfound = _proteins({"value": "TNF", "identifier": None, "mapping_confidence": "none",
                         "source": "README.md", "confidence": "high"})
    assert _flags(unfound) == ([], []), _flags(unfound)

    bare = _proteins({"value": "TNF", "source": "README.md", "confidence": "high"})
    assert "model.biology.proteins_genes[0].identifier" in _flags(bare)[0], _flags(bare)

    claimed = _proteins({"value": "TNF", "identifier": None, "mapping_confidence": "high",
                         "source": "README.md", "confidence": "high"})
    assert "model.biology.proteins_genes[0].identifier" in _flags(claimed)[0], _flags(claimed)

    # proteins_genes: scheme outside the allowed set, or an empty value.
    bad_scheme = _proteins({"value": "TNF", "identifier": {"scheme": "UniProt", "value": "P01375"},
                            "mapping_confidence": "high"})
    assert _flags(bad_scheme)[1] == ["model.biology.proteins_genes[0].identifier.scheme"], \
        _flags(bad_scheme)

    unknown_scheme = _proteins({"value": "TNF", "identifier": {"scheme": "refseq", "value": "NP_000585"},
                                "mapping_confidence": "high"})
    assert _flags(unknown_scheme)[1] == ["model.biology.proteins_genes[0].identifier.scheme"], \
        _flags(unknown_scheme)

    no_value = _proteins({"value": "TNF", "identifier": {"scheme": "hgnc", "value": " "},
                          "mapping_confidence": "medium"})
    assert _flags(no_value)[1] == ["model.biology.proteins_genes[0].identifier.value"], \
        _flags(no_value)

    prefixed = _proteins({"value": "TNF", "identifier": {"scheme": "uniprot", "value": "uniprot:P01375"},
                          "mapping_confidence": "high"})
    assert _flags(prefixed)[1] == ["model.biology.proteins_genes[0].identifier.value"], \
        _flags(prefixed)

    unquoted = _proteins({"value": "TNF", "identifier": {"scheme": "pr", "value": 92},
                          "mapping_confidence": "high"})
    assert _flags(unquoted)[1] == ["model.biology.proteins_genes[0].identifier.value"], \
        _flags(unquoted)

    # The rule is part of the structural gate the CLI runs.
    v = Validator(input_path=Path("."))
    result = v._check_structural(None, None, label_only)
    assert result["status"] == "fail", result
    assert "model.model_class[0].iri" in result["missing_required_fields"], result

    print("ok")


if __name__ == "__main__":
    main()
