---
jupytext:
  text_representation:
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---

# Working Corpus and Validation

## Publication and version records

The final M1 working corpus contains five `range-XX` directories. Each publication directory is named from its base arXiv ID (for example, `2310-12345`) and contains shared `metadata.json` and `references.json`. Each expected revision has a `vN` directory with `source_status.json` and the retained source files, when any exist. Publication metadata and references are stored once per publication because Semantic Scholar returns a publication-level reference list; the source files and status are version-specific.

```text
<corpus>/range-XX/<paper-id>/
├── metadata.json
├── references.json
├── v1/
│   ├── source_status.json
│   └── retained .tex, .bib, or .bbl files (if present)
└── v2/ ...
```

A version is `ok` when the source processor retained a TeX file, `no_tex` when the source was processed but no TeX was available, and `missing` when the requested source could not be supplied. `extract_error` is reserved for extraction failures. For the 124 permanent download failures, the current integrated pipeline records processing `not_started` in the run manifest and does not call the extractor. The supplied final corpus snapshot also contains `missing` status files for these versions. Those files are inventory records in the snapshot, not evidence that `Pipeline.run()` created a processor result for a failed download. Both records describe the same unavailable versions, not two failed versions. A present `source_status.json` therefore proves that an outcome was recorded, but it does not prove that TeX is available.

## Published table contracts

The working JSON files are the source for the final dataset tables defined in the [M1 requirement](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/crawling/). M1 does not submit the dataset tables yet.

| Table | Grain and columns |
| --- | --- |
| `papers` | One row per base arXiv ID: `arxiv_id`, `title`, `authors`, `submission_date`, `revised_dates`, `venue` |
| `references` | One row per cited paper with an arXiv ID: `arxiv_id` (citing paper), `ref_arxiv_id`, `ref_title`, `ref_authors`, `ref_submission_date`, `ref_s2_id` |

The final corpus has normalized metadata for all 25,000 discovered publications. Its reference files contain all 863,677 crawled reference objects, of which 411,635 have an arXiv ID and can enter the specified `references` table. A `success` reference status means the Semantic Scholar lookup returned successfully; it does not mean every reference has an arXiv ID. The 13 `not_found` publications have no successful reference metadata lookup.

## Corpus integrity checks and interpretation

The final corpus was checked at three levels: publication metadata presence, outcome coverage for every expected version, and agreement between each `ok` version's retained-file list and files on disk. These checks answer different questions. A version with `no_tex` is a recorded, intentional lack of TeX; a version with `missing` is an unavailable download; an `ok` status still needs physical-file verification before parsing.

| Check | Observed result | Interpretation |
| --- | ---: | --- |
| Normalized publication metadata | 25,000 / 25,000 | Every discovered publication has its M1 metadata record. |
| Version outcomes | 33,792 / 33,792 | Every discovered revision has a status in the final inventory. |
| Source available (`ok` or `no_tex`) | 33,668 / 33,792 | 124 version sources were unavailable. |
| TeX status (`ok`) | 31,931 / 33,792 | Availability of extractable TeX is lower than outcome coverage. |
| `ok` versions with a retained-file inconsistency | 2 | One byte-count mismatch and one missing TeX file require review. |

The two file-level exceptions show why status counts alone do not certify a parse-ready corpus. The [M2 results](../m2/07_results.md) retain the missing-file case as an empty parsing input.
