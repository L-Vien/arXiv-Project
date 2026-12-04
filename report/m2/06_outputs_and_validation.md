# Parsed Corpus, Export, and Validation

## Output tables

The [M2 requirement](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/parsing/) defines three tables:

| Table | One row represents | Required fields |
| --- | --- | --- |
| `elements` | A distinct cleaned element within a publication | `element_id`, `arxiv_id`, `kind`, `content` |
| `hierarchy` | A node-parent edge in one version | `arxiv_id`, `version`, `element_id`, `parent_id` |
| `bibtex` | A unified reference within a publication | `arxiv_id`, `citation_key`, `entry_type`, `title`, `authors`, `year`, `doi`, `journal`, `url` |

An `element_id` identifies one cleaned element within a publication. The same ID can occur under different parents in the hierarchy of different versions; a document root has no parent edge. Each BibTeX entry has a canonical citation key, while `bibtex_provenance.jsonl` retains the source representation for auditing.

## Version records and validation

`version_manifest.jsonl` records the outcome of every expected version, including versions without TeX. Its **33,792 rows match the 33,792 expected M1 versions**: 31,929 produced trees, 1,862 are explicitly empty, and one has no identifiable root. An empty version contributes no hierarchy rows but remains in the coverage denominator.

Validation runs after gathering, hierarchy construction, reference consolidation, normalization, and deduplication. It checks the following contracts:

| Check | Detects |
| --- | --- |
| Source bundles and raw trees | Invalid or missing roots, source-file relationships, and malformed tree structure. |
| Reference bundle and citation coverage | Duplicate or unsafe citation keys and citations that do not resolve to a canonical bibliography entry. |
| Normalized versions | Invalid node kinds and IDs, missing parent links, and incompatible version records. |
| Publication output | Duplicate versions or element IDs, hierarchy edges pointing to unknown nodes or versions, multiple parents, self-parent links, and cycles. |

All five range reports passed with **zero validation errors**, but they retain **14,075 warning instances**. A warning may record a partial bibliography or an unresolved citation without invalidating every element of the publication. `passed` confirms consistency under these implemented checks; it does not measure the semantic correctness of every heading, sentence, reference identity, or caption. The exported hierarchy also has no explicit sibling-order column, so consumers must preserve row order when reconstructing sibling sequence.

## Working files and report inputs

```text
range-XX/
├── elements.jsonl
├── hierarchy.jsonl
├── bibtex.jsonl
├── bibtex_provenance.jsonl
├── version_manifest.jsonl
├── statistics.json
├── validation_report.json
└── benchmark.json
```

The full range directories remain the working corpus for M3. The book uses compact counts and timings to generate its figures and tables; the [per-publication extract](../data/m2/publications.csv.gz) makes version coverage inspectable for all 25,000 IDs.
