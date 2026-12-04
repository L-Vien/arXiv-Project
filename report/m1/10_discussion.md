# Discussion and Handoff to Milestone 2

## Main findings and limitations

The final crawl resolved 25,000 publications and recorded an outcome for all 33,792 expected source versions. These totals describe the November 2026 run dates listed in [Scraper Performance](m1-observation-window); later arXiv revisions or Semantic Scholar updates can change the corresponding live counts. Its publication metadata is complete in the working corpus. At source level, 33,668 versions (99.63%) were processed as `ok` or `no_tex`, but only 31,931 (94.49%) have a nominal TeX-ready status. The distinction matters for M2: `no_tex` represents a genuine source outcome, while the 124 `missing` versions represent failed retrievals. The complete source outcome rate at publication level is 99.54%; the all-stage success rate, also requiring metadata and reference lookup, is 99.49%.

Filtering the extracted sources reduced recorded bytes by 95.18%, leaving a mean of 254,624 bytes per discovered paper across all its usable versions. The reference crawler stored 863,677 objects and succeeded for 99.95% of publications, but only 47.66% of reference objects have an arXiv ID for the final `references` table. An arXiv ID is a data-availability constraint, not a reference-crawl failure.

Two integrity exceptions remain in the final corpus. One `ok` version has a retained-byte count that differs from the files on disk; another lists a TeX file that is absent. The first should have its status size recomputed after inspection. The second should be re-extracted or marked unsuitable for parsing until the listed `main.tex` is restored. The 124 missing-source versions and 13 unsuccessful reference lookups should remain explicit in downstream data-quality counts. Semantic Scholar reference records are publication-level and may omit or delay some citations, especially for recent submissions; this crawl does not validate the semantic accuracy of each reference or submission date.

## Parsing input contract

M2 receives the final working corpus by publication and version. For each discovered publication it can read normalized `metadata.json`, `references.json`, and the expected version list. It should classify versions before parsing:

| Final status | M2 action |
| --- | --- |
| `ok` with retained TeX present | Parse the retained TeX files and keep the version ID attached to its output. |
| `no_tex` | Preserve the version in coverage statistics as an intentionally empty parsing input. |
| `missing` | Preserve the version as unavailable source; do not treat it as an empty document. |
| `extract_error` or inconsistent `ok` record | Flag for reprocessing or manual inspection before parsing. |
