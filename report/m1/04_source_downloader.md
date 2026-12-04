# Source Downloader Module

The **Source Downloader** retrieves the source files associated with each discovered arXiv paper and its revisions. It operates between the **Discovery** stage, which supplies paper metadata and version information, and the **Source Processor**, which extracts the text-based files required by subsequent stages. The downloader is responsible for obtaining the bytes, checking their validity, managing a reusable download cache, and reporting failures. It does not parse scientific content or extract references.

## Downloading each version

Given paper metadata containing the base arXiv ID and its
revision list, `build_versioned_ids()` generates a separate
identifier for each version. For an individual version,
`download_version()` first calls `is_download_complete()` to
check whether a valid cached source file already exists.
If the cache is valid, the function returns the existing
`.source` file path without sending another HTTP request.

On a cache miss, `download_version()` constructs a
version-specific URL using `build_source_url()` and sends
an HTTP request to
`https://export.arxiv.org/src/{versioned_id}`. The response
is streamed in **64 KiB chunks** into a temporary
`.source.part` file. The downloader rejects empty responses,
checks the received byte count against `Content-Length`
when available, and validates the detected source format.
After successful validation, the temporary file is renamed
to `.source`, an integrity marker is written, and the final
file path is returned. If downloading or validation fails,
the function raises an exception for the caller to handle.

```{mermaid}
flowchart TD
    A["Paper metadata"] --> B["build_versioned_ids()"]
    B --> C["Select versioned ID"]
    C --> D{"Valid cached source?"}
    D -->|Yes| E["Return cached .source path"]
    D -->|No| F["Build version-specific URL"]
    F --> G["Stream response to .source.part"]
    G --> H{"Length and format valid?"}
    H -->|Yes| I["Save .source and .source.ok"]
    H -->|No| J["Raise exception"]
    I --> K["Return .source path"]
```

*Figure 1. Source downloading workflow. The downloader
checks the per-version cache, retrieves missing source
files, validates the downloaded content, and returns
the source file path upon successful completion.*

### Source format validation

Source responses do not always have the same file format. Rather than relying on the `.source` filename, `detect_source_format()` examines the downloaded bytes and classifies the response as GZIP, TAR, plain TeX, PDF, HTML, or unknown. `validate_source()` applies the corresponding checks:

| Detected format | Downloader behavior |
| --- | --- |
| GZIP | Reads the compressed stream to detect truncation; checks for unexpected HTML after decompression; validates TAR members when the payload is a TAR archive. |
| TAR | Opens the archive and reads its regular-file members to detect invalid or truncated content. |
| Plain TeX | Accepts the source when recognizable TeX commands are detected. |
| PDF | Accepts the response when the PDF signature is detected and logs a warning indicating that the source is non-TeX. |
| HTML or unrecognized format | Rejects the response rather than treating an error page or unrelated bytes as a source file. |

Validation concerns the **downloaded file**, not whether a paper is useful for later TeX analysis. Consequently, a valid PDF-only response is not counted as a corrupt download simply because it contains no `.tex` file.

### Version-specific requests

An arXiv paper can have several revisions. The
`build_versioned_ids()` function generates a separate
versioned identifier for each entry in the `versions`
list supplied through paper metadata. The integrated pipeline downloads each resulting ID through `download_version()`. For example, the following metadata produces three distinct versioned IDs:
```python
paper = {
    "arxiv_id": "2607.28694",
    "versions": ["v1", "v2", "v3"],
}
build_versioned_ids(paper)
# ["2607.28694v1", "2607.28694v2", "2607.28694v3"]
```

| Versioned ID | Request URL | Cached source filename |
| --- | --- | --- |
| `2607.28694v1` | `https://export.arxiv.org/src/2607.28694v1` | `2607.28694v1.source` |
| `2607.28694v2` | `https://export.arxiv.org/src/2607.28694v2` | `2607.28694v2.source` |
| `2607.28694v3` | `https://export.arxiv.org/src/2607.28694v3` | `2607.28694v3.source` |

`validate_versioned_id()` checks the ID format before a URL is constructed. Separate filenames and completion markers prevent one revision from overwriting another. They also make recovery **version-specific**: a missing or invalid `v2` cache entry can be downloaded again without discarding valid copies of `v1` or `v3`. This is particularly important because the manuscript and bibliography may change between revisions.

## Retries, rate limits, and failures

In the integrated run, `pipeline.py` calls `download_version()` directly and manages retries around it. It can retry transient network failures, HTTP 429, selected HTTP 5xx responses, timeouts, and incomplete transfers up to five times after the first attempt. Ordinary retryable errors use backoff. For HTTP 429, the pipeline respects a usable `Retry-After` value and the shared rate limiter can impose a longer cooldown or pause the run at a checkpoint. Permanent HTTP errors and invalid source formats remain explicit failures.

The official M1 runs used four source workers and an initial source-request interval of **0 seconds**. Rate-limit responses can still increase the effective delay. The benchmark section reports this setting because it materially affects throughput and comparability.

```{mermaid}
flowchart TD
    A["Pipeline source worker"] --> B["Call download_version()"]
    B --> C{"Download result?"}
    C -->|Success| D["Return validated source path"]
    C -->|HTTP 404| E["Try download_pdf() for this version"]
    C -->|Retryable error| F["Pipeline backoff or cooldown"]
    C -->|Permanent error| G["Record failure in manifest"]
    F --> H{"Retries remaining?"}
    H -->|Yes| B
    H -->|No| G
    E --> I{"Valid PDF?"}
    I -->|Yes| D
    I -->|No| G
```

*Figure 2. Retry and PDF-fallback behavior used by the integrated pipeline. The source downloader raises errors; `pipeline.py` decides whether to retry, fall back to PDF, or record the failed version.*

### Safe downloads, integrity checks, and cache reuse

The downloader does not treat a partially written file as a successful download. A new transfer clears stale `.part` content before beginning and removes the temporary file after an unsuccessful attempt. Only a file that passes the length and format checks is promoted to the final `.source` path.

`write_integrity_marker()` creates `<versioned_id>.source.ok` with the file size, modification timestamp, SHA-256 digest, completion timestamp, and a `downloaded` status. The marker is written through a temporary file and renamed to reduce the risk of partially written metadata. `verify_integrity()` can compare the source against this metadata; the full verification path recalculates SHA-256. For faster cache checks, `fast=True` may accept a matching file size and modification timestamp without recomputing the hash. Legacy markers without a checksum are not considered sufficient evidence of a completed download.

The downloader supports cache reuse through
`is_download_complete()`, which checks the downloaded source
file and its corresponding integrity marker. If the cache is
valid, `download_version()` returns the existing file path
without issuing another HTTP request.

If the cached file is missing or fails verification, the
downloader starts a new transfer. It does not resume a
partially downloaded file from the point of interruption.
### PDF handling


The downloader supports PDF responses through two mechanisms.
First, when the version-specific `/src/` endpoint returns a
PDF file, `download_version()` accepts the response after
`validate_source()` identifies its PDF signature. The file
is stored as a `.source` artifact, and a warning is logged
to indicate that the downloaded content is non-TeX.

Second, the module provides `download_pdf()` to retrieve
a specific arXiv version directly from
`https://export.arxiv.org/pdf/{versioned_id}`.
The function checks for an existing valid PDF cache before
downloading. On a cache miss, it streams the response into
a temporary `.pdf.part` file, verifies transfer completeness
and the `%PDF-` signature, then finalizes the `.pdf` file
and writes an integrity marker.

When `/src/` returns HTTP 404, the integrated pipeline calls `download_pdf()` for the same version. Both downloading mechanisms preserve the retrieved file without attempting to extract TeX content.

## Download output contract

The integrated pipeline uses validated per-version source artifacts and PDF fallback artifacts. Temporary `.part` files are never treated as completed downloads.

| Artifact or result | Used by the pipeline for |
| --- | --- |
| `<versioned_id>.source` and `.source.ok` | Validated `/src/` bytes and integrity marker for cache reuse. |
| `<versioned_id>.source.part` | Temporary transfer file, removed after failure. |
| `<versioned_id>.pdf` and `.pdf.ok` | Validated version-specific PDF fallback and marker after `/src/` HTTP 404. |
| `<versioned_id>.pdf.part` | Temporary PDF transfer file. |
| `manifest.jsonl` version result | Download and processing outcome, timing, and error status. |

A valid PDF is passed to the source processor as `no_tex`. If no archive or PDF is available, processing remains `not_started` in the run manifest. The downloader itself does not extract TeX or references.

### Observability and evaluation

In the integrated pipeline, source downloads are performed
through direct calls to `download_version()` and, when PDF
fallback is required, `download_pdf()`. The pipeline
coordinates retries separately and records downloader-related
metrics for performance evaluation.

The following metrics are available for the Milestone 1
experimental results:

| Metric | What it indicates |
| --- | --- |
| `source_download_time_seconds` | Accumulated time spent in version-download calls, including retry delays controlled by the pipeline. |
| `downloader_http_429_count` | Number of recorded HTTP 429 responses during source/PDF attempts. |
| `downloader_retry_count` | Number of scheduled retries. |
| `downloader_retry_sleep_seconds` | Accumulated scheduled retry delay. |
| `downloader_rate_limit_sleep_seconds` | Scheduled retry delay specifically attributed to HTTP 429. |
| `downloader_cache_hit_count` / `downloader_cache_miss_count` | Cache reuse versus attempted downloads. |
| `pdf_fallback_success_count` | Number of successful PDF fallbacks. |
| `source_time_seconds`, `completed_versions`, `failed_versions` | Source-stage duration and version-level processing outcomes. |

Because multiple source workers and other pipeline stages may overlap, these metrics should not be treated as interchangeable: **summed per-download time is not the same as overall wall-clock runtime**. Numerical results should be reported from the corresponding benchmark output, together with the worker count, request-interval configuration, cache state (cold or resumed), number of discovered papers, and total number of versions. No benchmark measurements are inferred from the implementation alone.
