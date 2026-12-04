# Discussion and Handoff to Milestone 3

## Findings and limitations

M2 preserved all **25,000 M1 publications** and **33,792 expected version records**. It produced trees for **31,929 versions**; 1,862 were explicitly empty and one had no identifiable root. Within-publication deduplication reduced normalized element occurrences by **20.70%** and raw bibliography entries by **24.03%**, while version-specific hierarchy edges retain where shared elements appear.

Only **25,141 versions** are strictly `ok`; another 6,788 produced trees but have partial bibliography or structural status. All five validation reports passed with zero errors, yet **14,075 warnings** remain, mainly about bibliography conversion and citation keys. Validation confirms the implemented structural checks, not the semantic accuracy of every reference or sentence. Exact-content matching also leaves near-duplicates separate.

LaTeX submissions use different templates, custom macros, and bibliography formats, so reference fields such as `title`, `authors`, `doi`, `journal`, and `url` cannot always be extracted reliably. The parser keeps raw evidence and diagnostics for partial or text-only entries; for an unstructured `\bibitem`, it leaves `title` empty rather than guessing. The publication's own title and authors come from M1 arXiv metadata, not M2 LaTeX parsing.

Each 5,000-publication range took about **50–65 minutes** with two CPU workers. The highest sampled process-tree RSS was about **1.54 GiB**. Reference processing used the most cumulative worker time; these measurements describe the completed corpus and configuration, not a scaling experiment.

## Handoff to M3

M3 uses the `elements`, `hierarchy`, and unified `bibtex` tables without re-parsing LaTeX. The version manifest, BibTeX provenance, and validation report identify empty or partial inputs and provide traceability for citation keys. Matching results should retain those quality flags when analyzed; a warning is a reason to inspect a case, not automatically to discard it. The full parsed corpus remains group working data, while the book contains only compact report inputs.
