# Scope and Overall Parsing Pipeline

## Input, scope, and expected output

Milestone 2 processes the LaTeX corpus collected in Milestone 1. The five completed ranges contain 25,000 publications and 33,792 expected versions. A publication is identified by its base arXiv ID, while each version is processed and recorded separately. This distinction matters because a publication can have several revisions, and some revisions may have no usable TeX source.

The goal is to turn the source files into a structured, standardized corpus that preserves both the content shared across revisions and the structure specific to each revision. The main outputs are `elements`, which stores distinct cleaned content within each publication; `hierarchy`, which records the parent relations for each version; and `bibtex`, which stores unified reference entries. Versions without usable TeX remain in the version inventory even though they produce no parsed elements. The resulting corpus is the working input for Milestone 3.

## Overall pipeline architecture

The pipeline connects five modules in a defined processing order. **Multi-file Gathering** identifies the main TeX file and follows the files included in its compilation path. **Hierarchical Parsing** turns that content into a raw document tree. Using the gathered files, **Reference Extraction and Deduplication** collects bibliography entries across the publication's versions and chooses canonical citation keys. **Standardization and Content Deduplication** then cleans the raw tree, applies the citation-key mappings, and stores identical cleaned elements only once within the publication. Finally, **Validation and Export** checks the relationships between outputs and writes the resulting records.

```text
M1 corpus: publications and expected versions
                     │
                     ▼
            Multi-file Gathering
                     │
                     ├───────────────┐
                     ▼               ▼
       Hierarchical Parsing    Reference Extraction
          (raw trees)           and Deduplication
                               (unified references,
                                citation-key maps)
                     └───────┬───────┘
                             ▼
             Standardization and Content Deduplication
                             │
                             ▼
                     Validation and Export
                             │
                             ▼
             elements · hierarchy · bibtex
             version manifest · run diagnostics
```

The modules operate at two related levels. File gathering and hierarchy construction work on individual versions; reference consolidation and content deduplication consider all versions of the same publication. Citation keys are standardized before cleaned text is compared, so a key change between revisions does not by itself create a different content element. A shared element can therefore appear once in `elements` but participate in different parent relations in the `hierarchy` of several versions. The following module pages explain the methods used within each stage.

## Incomplete inputs and run records

A version with no TeX is kept as an explicit empty outcome. A version whose root cannot be identified or whose bibliography is only partly parsed receives a distinguishable status and diagnostics. The pipeline preserves these outcomes rather than counting all versions as fully parsed. Validation checks the consistency of the exported elements, hierarchy, references, and version records before the range output is finalized.

Each run also produces a version manifest, a validation report, aggregate statistics, and benchmark measurements. Together, these records provide the denominators for the results in this chapter and make partial or empty outputs visible to downstream analysis. The next sections describe the three output tables and report the observed coverage, deduplication, and performance of the five completed ranges.

## Reproducibility and report generation

From the [source repository](https://github.com/L-Vien/arXiv-Project), install the project dependencies and use the tracked M1 corpus as input. The M2 command below reproduces the final run's two-worker, eight-publication batch configuration; `DATA_ROOT` should point to the directory containing `corpus/range-XX`.

```bash
python -m src.parsing.cli --corpus-dir "$DATA_ROOT/corpus" --output-dir "$DATA_ROOT/m2" --all --workers 2 --batch-size 8
```

The resulting range directories contain the three tables, version manifest, statistics, validation report, and benchmark record. This Jupyter Book generates its result tables and figures from the compact run extracts during compilation; the full corpus is not bundled into the book. The source repository's README documents environment setup and the command.
