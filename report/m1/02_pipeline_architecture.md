# End-to-End Crawling Pipeline

## Pipeline stages, data flow, and interfaces

`src/crawling/pipeline.py` is the command-line entry point and coordinator for Milestone 1. The official run reads the assigned ranges CSV. Before network access, `load_input` validates the range, normalizes arXiv IDs, removes duplicates, and computes an input fingerprint. The pipeline stores this definition in `input.json` so that a resumed run can verify it is continuing the same assignment.

The implementation has two phases separated by a discovery barrier:

```text
Assigned IDs/ranges
       │
       ▼
Input validation and normalization
       │
       ▼
Phase 1: arXiv discovery ──► discovered papers and version lists
       │                         (discovery.jsonl)
       │ discovery complete
       ▼
Phase 2: each discovered publication
       ├──► normalized publication metadata ──► metadata.json
       ├──► each version: download ──► extraction ──► vN/source_status.json
       └──► bounded queue ──► reference crawler ──► references.json
                                      │
                                      ▼
                         status manifest and run summary
```

In **Phase 1**, the pipeline requests metadata for candidate IDs in batches through the discovery adapter. For each resolved publication, it determines the available version list and records the discovery outcome in `discovery.jsonl`. Downstream work starts only after discovery completes; an unresolved discovery batch pauses the run for later resumption. This barrier makes the set of publications and expected versions auditable before source processing begins.

In **Phase 2**, discovered publications are streamed in bounded batches. `DefaultSourceProcessor` combines the downloader, archive processor, and metadata writer: it first saves normalized publication metadata, then attempts each versioned source, extracts retained text files when a download succeeds, and writes a status for processed versions. Download failures are recorded in the run manifest even when processing could not start. The pipeline records one paper-level source outcome in `manifest.jsonl`. The official runs used four source workers and bounded queues; completed archive bytes remain on disk rather than in those queues.

Reference retrieval is coordinated alongside source processing. The pipeline places publication IDs into a bounded queue, and a consumer sends batches to the Semantic Scholar crawler. This allows reference requests to overlap source work while bounding queued work. Reference results are stored at publication level and update the same manifest independently of the source outcome. The module pages for [entry discovery](03_entry_discovery.md), [source downloading](04_source_downloader.md), [source processing and metadata](05_source_processing_and_metadata.md), and [reference crawling](06_reference_crawling.md) describe their internal logic.

## Configuration, logging, statistics, and resumption

`PipelineConfig` and `src/crawling/config.py` centralize storage paths, batching and concurrency, request and retry settings, and resource limits. The pipeline checkpoints discovery and downstream progress so `--resume` can verify the input fingerprint and continue unfinished work without repeating completed stages. The effective configuration used for measurement belongs in the *Scraper Performance* section.

`src/crawling/logger.py` records the run's events, while `src/crawling/stats.py` collects counts, timing, memory, and disk measurements. These components support monitoring and later evaluation; the run artifacts and their validation are described in *Working Corpus and Validation*.

## Cross-module handling of incomplete versions

The pipeline records a separate outcome for each expected version and keeps publication-level source, metadata, and reference outcomes distinct. A version without usable TeX remains in the inventory, while failed work stays visible for retry or investigation. The final corpus analysis compares expected versions with their manifest outcomes and on-disk status records. The meanings of the statuses and the observed integrity exceptions are given in *Working Corpus and Validation*.
