# Standardization and Full-Text Deduplication Module

<!-- Owner: TV4 — Quốc Học; implementation: normalization.py and deduplication.py. Receives citation maps from TV5. -->

This module converts the Hierarchical Parser's version-level `RawTree` objects into standardized, sentence-granular `NormalizedVersion` trees and deduplicates identical content across versions of each publication. Deduplication operates at the normalized element level rather than treating an entire document version as a single comparison unit. It is implemented as two pure, stateless components:

- `src/parsing/normalization.py`: removes nonsemantic LaTeX formatting and comments, normalizes inline and block mathematics, applies the Reference Extraction module's canonical citation maps, splits prose paragraphs into sentence leaves, extracts figure/table captions, and flattens each cleaned tree in pre-order (`normalize_tree()`).
- `src/parsing/deduplication.py`: merges exact `(kind, content)` matches across versions within each publication, assigns deterministic element identifiers, and emits version-specific `HierarchyRow` records (`deduplicate_publication()`).

```{mermaid}
flowchart LR
    T3["Hierarchical Parser: RawTree (per version)"] --> N["Normalization (normalization.py)"]
    T5["Reference Extraction: citation maps"] --> N
    N --> NV["NormalizedVersion (per version)"]
    NV --> D["Publication-level deduplication (deduplication.py)"]
    D --> E["elements table (ElementRow)"]
    D --> H["hierarchy table (HierarchyRow)"]
```

*Figure 1. End-to-end data flow of the Standardization and Full-Text Deduplication module from hierarchy and reference inputs to the deduplicated `elements` and `hierarchy` tables.*

## LaTeX cleanup and math normalization

### Protected-span cleanup pipeline

To clean raw LaTeX without corrupting semantic spans, `normalization.py` uses a Private-Use-Area placeholder mechanism (`_Protector`, delimiting general spans with `\ue000...\ue001` and footnotes with `\ue002...\ue003`, restored recursively up to 4 levels deep). Each text fragment passes through two stages:

1. **Pre-cleaning (`_pre_clean`)**:
   - Normalizes line endings (`\r\n` and `\r` to `\n`).
   - Protects `\url{...}`, `\href{...}{...}`, and bare `http(s)://...` URLs behind placeholders so `%` characters or dots inside URLs are not stripped or split.
   - Removes line comments (`(?<!\\)%[^\n]*`), `\iffalse ... \fi` dead-code blocks, and `\begin{comment} ... \end{comment}` environments.
   - Drops macro, environment, and layout definitions together with their arguments via `_drop_definitions()` (`\newcommand`, `\renewcommand`, `\providecommand`, `\DeclareMathOperator`, `\newtheorem`, `\newenvironment`, `\renewenvironment`, `\setlength`, `\setcounter`, `\addtolength`, `\def`, `\let`, including optional bracket parameters).
   - Expands common display-math shorthand macros when both delimiters appear in order: `\be...\ee` and `\beq...\eeq` into `equation`; `\bea...\eea`, `\bq...\eq`, and `\ba...\ea` into `eqnarray`.

2. **Text cleanup (`_prepare_text`)**:
   - Canonicalizes inline math and protects it behind placeholders before touching surrounding text.
   - Strips legacy scoped font declarations (`{\bf ...}`, `{\it ...}`, `{\em ...}`, etc.) while keeping their inner text.
   - Unwraps single-argument formatting wrappers via balanced-brace matching (`_find_group()`), including `\textbf`, `\textit`, `\emph`, `\textsc`, `\textrm`, `\textsf`, `\texttt`, `\textsl`, `\textup`, `\textmd`, `\textnormal`, `\underline`, `\uline`, `\mbox`, `\hbox`, `\mathrm`, `\textgreek`, and `\abstract` (see Limitations below regarding two-argument `\textcolor`).
   - Drops non-prose commands with their arguments (`\label`, `\index`, `\vspace`, `\hspace`, `\pagestyle`, `\phantom`, and front-matter/file directives such as `\title`, `\author`, `\affiliation`, `\thanks`, `\input`, `\usepackage`, `\bibliography`, `\nocite`).
   - Removes residual environment markers (`\begin{...}`, `\end{...}`), bare layout/font-size switches (`\noindent`, `\centering`, `\small`, `\Large`, `\newpage`, `\quad`, `\toprule`, etc.), line breaks (`\\`, `\\[opt]`), and spacing escapes (`\,`, `\;`, `\:`, `\!`, `\ `).
   - Rewrites citation commands via the Reference Extraction module's `rewrite_citations()` and protects both citations and `\footnote{...}` behind placeholders.
   - Normalizes non-breaking spaces (`~` to space), TeX quotes (`` `` `` and `''` to `"`), escaped punctuation (`\%`, `\&`, `\#`, `\_`), and collapses all runs of whitespace into single spaces.

### Inline and block mathematics normalization

- **Inline math (`_canon_inline`)**: Both `$...$` and `\(...\)` are standardized to `$...$`. Embedded `\label{...}` commands and math noise (`\nonumber`, `\notag`, `\centering`, `\toprule`, `\midrule`, `\bottomrule`) are removed, and internal whitespace is collapsed to single spaces.
- **Block math (`normalize_block_formula` / `_canon_block`)**: Comments, `\label{...}`, math noise, and leading column-count arguments in `alignat` (`{n}`) are removed, internal whitespace is collapsed, and every display-math form is wrapped in canonical `\begin{equation}...\end{equation}`:
  - `$$...$$`, `\[...\]`, `equation`/`equation*`, and `displaymath` map directly to `\begin{equation}...\end{equation}`.
  - Multi-line alignment environments preserve their inner structure using standard AMS inner environments: `align`, `flalign`, `alignat`, and `eqnarray` (starred or unstarred) wrap their body in `\begin{aligned}...\end{aligned}`; `gather`/`gather*` wraps in `\begin{gathered}...\end{gathered}`; `multline`/`multline*` wraps in `\begin{multlined}...\end{multlined}`.

### Before/after normalization examples

The examples below reflect exact outputs produced by `normalization.py` (with `citation_map = {"smith2020": "smith2020_a", "jones2021": "smith2020_a"}`):

**Example 1 — Inline formatting, comments, inline math, and citation cleanup**

- *Before*:
  ```latex
  We compute \( \alpha + \beta \label{eq:ab} \nonumber \) using \textbf{gradient} descent% draft note
  and \emph{SGD}~\cite{smith2020, jones2021}.
  ```
- *After*:
  ```text
  We compute $\alpha + \beta$ using gradient descent and SGD \cite{smith2020_a}.
  ```

**Example 2 — Multi-line block mathematics (`align*` to canonical `equation` + `aligned`)**

- *Before*:
  ```latex
  \begin{align*}
    y &= Wx + b \label{eq:lin} \nonumber \\
    \hat{y} &= \sigma(y) % activation
  \end{align*}
  ```
- *After*:
  ```latex
  \begin{equation}\begin{aligned}y &= Wx + b \\ \hat{y} &= \sigma(y)\end{aligned}\end{equation}
  ```

**Example 3 — Shorthand display-math alias expansion**

- *Before*:
  ```latex
  \be E = mc^2 \ee
  ```
- *After*:
  ```latex
  \begin{equation}E = mc^2\end{equation}
  ```

## Sentence leaves and final element kinds

### Protected sentence splitting

Raw paragraphs are decomposed by `_paragraph_units()` in three nested layers before sentence segmentation:

1. Embedded float environments (`figure`, `table`, `algorithm`, `wrapfigure`, `wraptable`, `sidewaysfigure`, `sidewaystable`, `deluxetable`, `longtable`, `tabular`, `tabularx`, `tabulary`, `supertabular`) are extracted into `figure` units.
2. Embedded display-math blocks are extracted into `block_formula` units; leading punctuation immediately following a display equation (e.g., `,` or `.`) is trimmed from the trailing prose segment.
3. Any stray `\item` markers left inside a paragraph act as hard boundaries before `_prepare_text()` and `split_sentences()` run.

`split_sentences()` scans for candidate boundaries matching `([.!?]+)(["')\]]*)((?:\s*\ue002\d+\ue003)*)\s+` (allowing closing quotes/brackets and trailing protected footnotes to stay attached to the ending sentence). A candidate boundary is accepted by `_is_boundary()` only when:

- The next token begins with an uppercase letter, a digit, an opening quote/bracket (`"`, `'`, `(`, `[`), or a protected placeholder (`_PH_OPEN`).
- When the punctuation is `.`, the immediately preceding word is **not**:
  - a non-splitting abbreviation in `_NEVER_SPLIT` (`eg`, `ie`, `cf`, `vs`, `fig`, `figs`, `eq`, `eqs`, `sec`, `secs`, `tab`, `ref`, `refs`, `vol`, `pp`, `p`, `ch`, `dr`, `mr`, `mrs`, `ms`, `prof`, `approx`, `resp`, `viz`, `ca`, `inc`, `ltd`, `jr`, `sr`, `thm`, `lem`, `prop`, `cor`),
  - a soft abbreviation in `_SOFT_ABBREV` (`etc`, `al`) followed by a lowercase word (splits only when the next character is uppercase), or
  - a single-letter uppercase author initial (e.g., `J. Smith`).

Because inline math, citations, URLs, and footnotes are already replaced by single-token placeholders, and decimal numbers (e.g., `98.5`, `2.3`) are not followed by whitespace, none of these constructs trigger false sentence breaks. Fragments containing no alphanumeric characters are discarded after placeholder restoration.

**Example 4 — Sentence splitting with protected spans**

- *Before*:
  ```latex
  As shown in Fig. 1 and Sec. 2.3 (cf. \cite{lee2024}), the accuracy reaches 98.5\% on https://arxiv.org/abs/2609.07834. However, J. Smith et al. observed higher variance when $k = 3.5$.
  ```
- *After* (2 `sentence` leaves):
  1. `As shown in Fig. 1 and Sec. 2.3 (cf. \cite{lee2024}), the accuracy reaches 98.5% on https://arxiv.org/abs/2609.07834.`
  2. `However, J. Smith et al. observed higher variance when $k = 3.5$.`

### Figure/table conversion and removal of `paragraph` nodes

- **Figure and table content (`normalize_figure_content`)**: Comments are stripped first, then all `\caption*?[short]{...}` mandatory arguments are extracted using balanced-brace matching, cleaned with `normalize_text()` (preserving inline math and rewritten citations), and joined with a single space. If a float lacks a `\caption`, embedded `tabular`/`tabularx`/`longtable`/`array` blocks and `\includegraphics` commands are stripped and any remaining text is normalized; if neither a caption nor residual text remains, `normalize_figure_content()` returns an empty string `""`.
  - *Before*: `\begin{figure}[t]\centering\includegraphics[width=0.8\linewidth]{fig1.pdf}\caption[Short]{Training loss of \textbf{Model A} over $T = 100$ epochs~\cite{smith2020}.}\label{fig:loss}\end{figure}`
  - *After* (`figure` leaf): `Training loss of Model A over $T = 100$ epochs \cite{smith2020_a}.`
- **No `paragraph` nodes in the final tree**: During `_normalize_node()`, every `paragraph` node is replaced by its generated `sentence`, `block_formula`, and `figure` leaves (plus any nested children) and spliced directly into its parent node. Similarly, `list` and `list_item` nodes convert any leading text content into child leaves and clear their own `content` to `None`. Existing `sentence` nodes are cleaned idempotently without re-splitting.

After `clean_tree()`, `_flatten()` performs an iterative pre-order walk assigning `order = 0, 1, ...` and `local_id = "n<order>"`. Only seven node kinds remain valid in a `NormalizedVersion`:

| Category | Valid `NodeKind` Values | `content` Stored |
| --- | --- | --- |
| Content-bearing nodes | `heading`, `sentence`, `block_formula`, `figure` | Normalized `str` (typically non-empty; may be `""` in edge cases such as captionless figures or headings stripped to empty text) |
| Structural container nodes | `document`, `list`, `list_item` | Empty string `""` |

For `empty_no_tex` and `root_not_found` versions without a tree, the integrated pipeline creates an empty `NormalizedVersion` directly instead of calling `normalize_tree()`. It preserves the version status for coverage statistics and emits no element or hierarchy rows.

## Citation-key rewrite and cross-version content deduplication

### Applying canonical citation maps during normalization

`normalization.py` delegates citation rewriting to the shared `rewrite_citations(content, citation_map)` helper (`src/parsing/citation_rewrite.py`) whenever `_prepare_text()` encounters a LaTeX citation command (`\[A-Za-z]*[Cc]ite[A-Za-z]*\*?` with up to two optional `[...]` prenote/postnote arguments). Inside each `{key1, key2, ...}` group, keys are trimmed, mapped via `citation_map.get(key, key)`, and deduplicated in order so that alias keys pointing to the same canonical BibTeX entry collapse cleanly while keeping optional arguments intact (for example, `\citep[see][p. 2]{old_key}` becomes `\citep[see][p. 2]{canonical_key}`).

Performing citation rewriting **before** deduplication allows sentences that use different local BibTeX keys across versions to be recognized as identical, provided Reference Extraction has mapped those keys to the same canonical reference and the remaining normalized `(kind, content)` matches exactly.

### Exact publication-scoped deduplication and deterministic IDs

`deduplicate_publication(versions, arxiv_id)` processes a publication's `NormalizedVersion` sequence in ascending version order (`v1`, `v2`, ...) and each version's nodes in ascending `order` (document pre-order). Using `publication_key(arxiv_id)` (`.` replaced by `-`, `/` replaced by `_`, matching M1's `paper_dir_name`), it constructs the `elements` and `hierarchy` tables under four rules:

1. **Publication-scoped exact `(kind, content)` matching**: Content-bearing nodes (`heading`, `sentence`, `block_formula`, `figure`) are indexed in a per-publication registry by `(kind, content, occurrence_index)`. Two versions sharing the same `(kind, content)` reuse the exact same `element_id`. Content is never merged across different publications, and identical strings with different `kind` (e.g., a `heading` and a `sentence`) are never merged.
2. **Repeated content within a single version**: `occurrence_index` counts how many times `(kind, content)` has already appeared within the *current* version. If the same sentence or formula appears `k` times inside `v1`, each occurrence receives its own distinct `element_id` (`index = 0, 1, ..., k-1`), and the `i`-th occurrence in `v2` matches the `i`-th occurrence in `v1`. This preserves a valid tree structure while still deduplicating across versions.
3. **Version-scoped structural containers**: Structural nodes (`document`, `list`, `list_item`) hold empty content and may have different children across revisions, so each version receives its own structural IDs.
4. **Deterministic ID format and version-specific hierarchy**:

| Node Kind | ID Pattern | Scope | Example (`arxiv_id = 2609.07834`) |
| --- | --- | --- | --- |
| `document` (root) | `<pub>#root-v<ver>` | Per version | `2609-07834#root-v1` |
| `heading` | `<pub>#h<n>` | Shared across versions | `2609-07834#h1` |
| `sentence` | `<pub>#s<n>` | Shared across versions | `2609-07834#s1` |
| `block_formula` | `<pub>#bf<n>` | Shared across versions | `2609-07834#bf1` |
| `figure` | `<pub>#f<n>` | Shared across versions | `2609-07834#f1` |
| `list` | `<pub>#l<n>-v<ver>` | Per version | `2609-07834#l1-v1` |
| `list_item` | `<pub>#li<n>-v<ver>` | Per version | `2609-07834#li1-v1` |

For every non-root node, `deduplicate_publication()` appends one `HierarchyRow(arxiv_id, version, element_id, parent_id)` in `(version, order)` emission order. Because the `hierarchy` schema stores only these four columns (without an explicit `order` or `sibling_index` field), preserving sibling order relies on maintaining the emitted row order during export (`export.py`) and downstream reads.

### Output contracts

| Output Artifact | Key Fields (`contracts.py`) |
| --- | --- |
| `NormalizedVersion` | `arxiv_id`, `version`, `status`, `root_local_id`, `nodes`, `raw_element_count`, `diagnostics` |
| `elements` (`ElementRow`) | `element_id`, `arxiv_id`, `kind`, `content` |
| `hierarchy` (`HierarchyRow`) | `arxiv_id`, `version`, `element_id`, `parent_id` |

**Example 5 — Cross-version deduplication and hierarchy mapping (`2609.07834`)**

Suppose `v1` and `v2` share the section heading `"Introduction"` and first sentence `"We study citation matching."`, while `v2` revises the second sentence:

- **`elements` table (deduplicated at publication level)**:
  - `2609-07834#root-v1` (`document`, `""`)
  - `2609-07834#root-v2` (`document`, `""`)
  - `2609-07834#h1` (`heading`, `"Introduction"`) — shared by `v1` and `v2`
  - `2609-07834#s1` (`sentence`, `"We study citation matching."`) — shared by `v1` and `v2`
  - `2609-07834#s2` (`sentence`, `"Our method is fast."`) — `v1` only
  - `2609-07834#s3` (`sentence`, `"Our method is fast and accurate."`) — `v2` only
- **`hierarchy` table (version-specific parent links in document order)**:
  - `v1`: `(h1 -> root-v1)`, `(s1 -> h1)`, `(s2 -> h1)`
  - `v2`: `(h1 -> root-v2)`, `(s1 -> h1)`, `(s3 -> h1)`

Finally, `deduplicate_publication()` enforces strict structural contracts before returning `DeduplicatedPublication`, raising `ValueError` on mismatched `arxiv_id`, duplicate version numbers, missing or multiple roots, duplicate `local_id`, a parent appearing after its child in `order`, or any disallowed `NodeKind` (such as an unexpanded `paragraph`). Empty versions (`nv.nodes == ()`) remain in `DeduplicatedPublication.versions` without emitting element or hierarchy rows.

### Observed deduplication behavior (`range-02`) and limitations

On the `range-02` run (`2609.07834`–`2609.12833`; 5,000 publications, 6,234 versions including 5,954 parsed TeX versions and 280 `empty_no_tex` versions, with 0 validation errors), normalization and deduplication produced **3,280,271** elements before deduplication and **2,731,786** elements after deduplication. In `statistics.py`, the reported `deduplication_ratio` is defined as the **retention ratio**:

$$
\text{Deduplication Ratio} = \frac{\text{Elements after dedup}}{\text{Elements before dedup}} = \frac{2{,}731{,}786}{3{,}280{,}271} \approx 0.8328,
$$

which corresponds to a **16.72% reduction** (`548,485` redundant element instances eliminated across revisions; full five-range corpus metrics are reported in the Milestone 2 Results chapter).

Known limitations of the current implementation include:

- **Exact string matching only**: Deduplication requires identical `(kind, content)` after normalization; even minor wording or punctuation edits between revisions produce distinct elements rather than near-duplicate matches.
- **Heuristic sentence segmentation**: Regex- and list-based boundary detection handles standard scientific prose well, but unusual LaTeX macros or domain-specific abbreviations outside `_NEVER_SPLIT` / `_SOFT_ABBREV` can still cause occasional over- or under-splitting.
- **Order-based occurrence alignment**: Repeated identical strings within a version are paired across versions by occurrence index (`0, 1, ...`) rather than tree position or semantic alignment.
- **Multi-argument formatting macros**: `_unwrap()` consumes a single mandatory `{...}` group; for two-argument commands such as `\textcolor{red}{important}` (currently listed in `_UNWRAP_CMDS`), only the first brace pair is unwrapped, leaving `red{important}` in the normalized text.
- **Implicit sibling ordering in `hierarchy`**: Because `HierarchyRow` omits an explicit `sibling_index` column, any external re-sorting of `hierarchy` rows breaks sibling order unless original row order is preserved.

