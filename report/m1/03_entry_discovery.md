# Entry Discovery Module

## Assigned ID resolution and paper metadata

The official M1 pipeline reads five assigned arXiv ID ranges from `input/member_ranges.csv`. It found 25,000 publications, 5,000 in each range; these are discovered papers, not the count of every numeric candidate ID in a cross-month range. Metadata discovery must resolve IDs reliably, retain accurate publication and revision information, and keep the run resumable at this scale.

The integrated discovery adapter uses the arXiv metadata API through the `arxiv` Python client. Its client configuration spaces metadata requests by three seconds. `pipeline.py` controls range validation, batching, retry, checkpoints, and downstream scheduling.

### Input Validation

Before initiating the metadata discovery process, the system validates the input parameters to ensure that the assigned ID range is valid and supported.

The validation process consists of the following checks:

- **Required boundaries:** Ensure that both start and end month and ID are present in the assigned range record.

- **Month format:** Both start_month and end_month must follow the YYYY-MM format, with the month component ranging from 01 to 12.

- **Date ordering:** The starting month must not be later than the ending month.

- **Supported date range:** The assigned ID range must fall within either a single month or two consecutive months.

- **Paper ID validity:** Both start_id and end_id must be within the range of 1 to 99999, consistent with the five-digit sequence component of the default arXiv identifier format (YYMM.XXXXX).

### Generate arXiv IDs

The pipeline constructs modern arXiv IDs in `YYMM.XXXXX` form from the assigned boundaries. `YY` is the two-digit year, `MM` the month, and `XXXXX` a zero-padded sequence number. Month indices allow the range to cross a year boundary without changing this ID format.

For a single-month range, it scans from the starting ID to the explicit ending ID. For a two-month range, it probes consecutive IDs in the first month until a successfully resolved batch is empty (or the month limit is reached), then scans the second month from `00001` to the assigned ending ID. An unresolved request error is never treated as an empty month boundary. Thus the numeric span between two boundaries may be larger than the IDs actually requested.

### Batch Processing

Candidate IDs are grouped into batches of 100 for arXiv metadata requests. The adapter extracts the returned records and checks intermediate revision metadata before a paper can be marked `found`. The integrated discovery journal distinguishes `found`, `not_found`, `retryable_failed`, `rate_limited`, and `permanent_failed` results.

The pipeline allows up to five retries after the initial request. Failed batches can be subdivided to the fallback size of 25 so one problematic request need not invalidate an entire 100-ID batch. It applies backoff and can pause at a checkpoint after repeated rate limits. Single-month and two-month ranges use the boundary rules described above; both pass successful records to the same downstream pipeline.

### Checkpoint and discovery outputs

The integrated run writes these artifacts:

| File | Purpose |
| --- | --- |
| `input.json` | Validated assignment and input fingerprint. |
| `discovery.jsonl` | Per-ID status; a `found` record includes nested metadata and the complete expected version list. |
| `run_state.json` | Current phase, batch progress, and work pending retry. |
| `manifest.jsonl` | Later source, metadata, and reference outcomes by publication. |
| `summary.json` | Counts and measurements written at checkpoints and on exit. |

For a `found` record, the nested `metadata` object contains `arxiv_id`, `title`, `authors`, `submission_date`, `revised_dates`, `venue`, and `versions`. The first date belongs in `submission_date`; revision dates follow in order in `revised_dates`. A single-version paper has an empty revision-date list. `discovery.jsonl` also retains unresolved statuses, so missing IDs and failed requests are not confused. The pipeline verifies the saved input fingerprint before `--resume` continues, preventing two different assignments from being mixed in one run directory.

### Metadata schema in a `found` record

The `metadata` object inside a `found` journal record has the fields below. This is the structure that the integrated pipeline passes to downstream source and metadata processing.

| Field | Type | Meaning |
| --- | --- | --- |
| `arxiv_id` | String | Base arXiv ID without a version suffix. |
| `title` | String | Paper title returned by discovery. |
| `authors` | List of strings | Author names. |
| `submission_date` | String | First submission date (`YYYY-MM-DD`). |
| `revised_dates` | List of strings | Dates of subsequent revisions in version order. |
| `venue` | String or null | Journal reference, when supplied. |
| `versions` | List of strings | Complete sequence from `v1` through the latest revision. |

The journal record also carries `arxiv_id`, `status`, `attempts`, and `retryable` outside the nested metadata object. For a single-version paper, `versions` is `["v1"]` and `revised_dates` is empty.

## Complete version enumeration

<!-- Explain latest-version detection and construction/verification of every version ID. -->

After resolving a paper's metadata, the system performs version enumeration to identify and retrieve its complete revision history.

First, the latest version is determined from the version suffix of the paper's arXiv identifier (e.g., v1, v2, v3). If no explicit version suffix is present, the system treats the paper as version v1.

Based on the detected latest version, the system constructs the corresponding version identifiers, covering the sequence from v1 to the latest available version. The latest version's metadata is obtained from the initial discovery result, while intermediate versions (from v2 to the version immediately preceding the latest one) are retrieved through additional batch API requests.

The system then verifies the completeness of the retrieved revision metadata. For each paper, it checks whether all expected intermediate versions have been successfully retrieved. If any required revision metadata is missing or its retrieval fails, the corresponding paper is classified as failed rather than being stored as a complete record.

For successfully processed papers, the system consolidates the version history into the final metadata record, including:

- **versions:** A sequential list of all version identifiers, from v1 to the latest version.

- **revised_dates:** The update dates associated with each revision after the initial submission, including the latest version's update date.

This process ensures that each successfully stored paper record contains a complete and consistent representation of its version history.

## Errors, limits, and module handoff

### Request pacing and unresolved IDs

The arXiv metadata client uses a three-second delay between API requests. The pipeline owns up to five retries after the initial request, fallback batch subdivision, backoff, and checkpointing. It records IDs with successful empty responses as `not_found`; request or revision errors remain distinguishable as failure statuses in `discovery.jsonl`.

### Cross-month boundary limitation

The first-month scan stops after a successfully empty batch. This assumes that no valid first-month IDs occur beyond that empty batch. Consequently, 5,000 found papers per range and complete version lists for those papers do not by themselves establish recall over every syntactically possible ID past the stopping point.

### Module handoff

For each `found` paper, the integrated pipeline reads the metadata and expected version list from its discovery journal. It schedules one source request for every version and one Semantic Scholar reference lookup for the base publication ID. The downloader receives the version IDs scheduled from the integrated discovery results.
