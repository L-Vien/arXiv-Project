# Scope, Data Sources, and Tools

## Assigned ID ranges and required version coverage

The project input is a set of five assigned arXiv ID ranges. The pipeline defines candidate IDs from these boundaries, validates and deduplicates them, and resolves publications through arXiv. For a cross-month range, it stops probing the first month at a successfully empty batch, so the full numeric candidate space is not necessarily queried. The report distinguishes candidate IDs, discovered publications, and discovered versions throughout its analysis.

For each discovered publication, the collection unit is the *version*, from `v1` through the latest revision returned by discovery. A versioned identifier is requested separately from arXiv, and each expected version receives a version-level outcome in the run manifest. Processed versions with valid sources but no TeX remain in the corpus as `no_tex`; download and extraction failures remain visible in the manifest, even when no version directory was completed. This preserves the denominator needed to assess coverage and provides Milestone 2 with an honest inventory of usable and empty inputs. The all-version requirement and the treatment of non-TeX sources come from the [Milestone 1 specification](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/crawling/).

## Inputs, interfaces, and tools

The pipeline uses three external interfaces for distinct purposes:

1. **arXiv metadata API.** The discovery adapter uses the `arxiv` Python client to resolve candidate IDs, obtain titles, authors, submission and revision dates, and determine available versions. It also checks intermediate revisions when constructing the version history.
2. **arXiv versioned source endpoint.** The downloader requests `https://export.arxiv.org/src/{versioned_id}` through Python's `urllib.request`. It passes each downloaded response to the source processor, which identifies the source format and extracts text files without editing their LaTeX content.
3. **Semantic Scholar Graph API.** The reference crawler uses its Paper Batch endpoint through `requests` to obtain structured references for a publication. Its reference records can include arXiv and Semantic Scholar identifiers. This lookup is keyed by the publication's base arXiv ID, whereas source retrieval is version-specific.


## Working corpus and expected downstream tables

The source processor retains `.tex` and `.bib` files and excludes figure binaries and other non-text assets while preserving figure-related LaTeX commands inside retained TeX files. The current implementation also keeps `.bbl` files as a bibliography fallback when a source does not provide a `.bib` file or embedded `\bibitem` entries. This additional text file is distinct from the `.tex`/`.bib`. PDF-only and other non-TeX versions produce status records rather than TeX content.

The working corpus groups data by publication. A publication-level `metadata.json` stores the normalized base arXiv ID, title, authors, first submission date, revision dates, and optional venue. A publication-level `references.json` keeps crawled reference metadata, including references without arXiv identifiers. Each processed version has its own directory containing retained source files, when available, and `source_status.json`; a failed download can leave that expected directory absent until retry, while the run manifest still records the version outcome. This organization keeps version-specific source evidence together while avoiding a duplicate copy of shared publication metadata in every version directory.

At the final dataset submission, the M1 data contributes the `papers` and `references` tables specified by the course. `papers` represents publications; `references` contains crawled references with an arXiv ID and the ID of their citing publication. References without an arXiv ID remain useful working data but do not become rows in that table.
