---
jupytext:
  text_representation:
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---

# Parsing Results and Data Analysis

The five completed M2 ranges process the same 25,000 publications and 33,792 expected versions recorded in M1. A *parsed* version produced a hierarchy, including versions marked partial; a strict `ok` version has no partial status. These are different measures of success.

## Version and publication coverage

```{code-cell} ipython3
:tags: [remove-input]
from pathlib import Path
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from IPython.display import HTML, display

plt.rcParams.update({
    'figure.facecolor': '#ffffff', 'axes.facecolor': '#ffffff',
    'axes.edgecolor': '#cbd5e1', 'axes.labelcolor': '#334155',
    'xtick.color': '#475569', 'ytick.color': '#475569',
    'text.color': '#1e293b', 'axes.titlesize': 13,
    'axes.titleweight': 'bold', 'font.size': 10,
    'axes.spines.top': False, 'axes.spines.right': False,
    'grid.color': '#e2e8f0',
})

def show_table(frame, *, total=False):
    frame = frame.copy()
    frame.columns.name = None
    wrapper = 'report-table-wrap has-total' if total else 'report-table-wrap'
    table = frame.to_html(index=False, classes='report-table', border=0, escape=True)
    display(HTML(f'<div class="{wrapper}">{table}</div>'))

m2_data = next(p for p in (Path('../data/m2'), Path('data/m2'), Path('book/data/m2')) if p.is_dir())
runs = pd.read_csv(m2_data / 'runs.csv.gz')
papers = pd.read_csv(m2_data / 'publications.csv.gz', dtype={'arxiv_id': str})
versions = pd.read_csv(m2_data / 'versions.csv.gz', dtype={'arxiv_id': str})
kinds = pd.read_csv(m2_data / 'element_kinds.csv')
diagnostics = pd.read_csv(m2_data / 'diagnostics.csv')

coverage = pd.DataFrame({
    'Range': runs.range_id,
    'Expected versions': runs.expected_versions,
    'Parsed trees': runs.parsed_versions,
    'Strict ok': runs.versions_ok,
    'Empty no TeX': runs.versions_empty_no_tex,
    'Failed root': runs.versions_root_not_found,
})
coverage.loc[len(coverage)] = {
    'Range': 'Total',
    'Expected versions': runs.expected_versions.sum(),
    'Parsed trees': runs.parsed_versions.sum(),
    'Strict ok': runs.versions_ok.sum(),
    'Empty no TeX': runs.versions_empty_no_tex.sum(),
    'Failed root': runs.versions_root_not_found.sum(),
}
show_table(coverage, total=True)
```

The manifest covers **all 33,792 expected versions**. Trees were produced for **31,929 (94.49%)**; 1,862 versions are empty and one has no detectable root. Among 31,930 versions with nonempty TeX, **25,141 (78.74%)** are strictly `ok`. The other parsed versions retain partial status: 6,385 for bibliography extraction and 403 for structural parsing. A partial status does not mean that the entire tree is unusable, but it should not be counted as a fully clean parse.

```{code-cell} ipython3
:tags: [remove-input]
import plotly.graph_objects as go

status_columns = [
    ('versions_ok', 'Strict ok', '#197d8c'),
    ('versions_bibtex_partial', 'Partial bibliography', '#e9a23b'),
    ('versions_partial_parse', 'Partial structure', '#d58a37'),
    ('versions_empty_no_tex', 'Empty no TeX', '#9aaabd'),
    ('versions_root_not_found', 'Root not found', '#d45d5d'),
]
fig = go.Figure()
for column, label, color in status_columns:
    fig.add_bar(
        x=runs.range_id, y=runs[column], name=label,
        marker_color=color,
        hovertemplate='%{x}<br>%{y:,} versions<extra>' + label + '</extra>',
    )
fig.update_layout(
    barmode='stack', template='plotly_white', height=470,
    title='Effective version outcomes by range',
    xaxis_title='Range', yaxis_title='Expected versions',
    legend=dict(orientation='h', y=-0.22),
    margin=dict(l=55, r=20, t=65, b=95),
)
display(HTML(fig.to_html(
    full_html=False, include_plotlyjs=True,
    config={'displayModeBar': True, 'responsive': True},
)))
```

*Interactive figure generated during book compilation. Hover to inspect counts, click a legend item to hide or show a status, and use the toolbar to zoom. The table above provides the same totals without requiring JavaScript.*

The 1,862 empty records comprise 1,737 M1 `no_tex` sources, 124 M1 `missing` sources, and one M1 `ok` version (`2512.12559` v1) whose retained TeX file was absent. The single root failure is `2609.25098` v1. These outcomes remain explicit in the version count rather than being dropped.

Among the 31,930 nonempty-TeX inputs, the parser produced 31,929 trees (99.997% observed root-detection coverage). This rate measures whether a tree was emitted; it does **not** measure whether all heading levels, included sections, or parent relations match a manually annotated gold standard. The 403 partial structural versions and one root failure identify cases needing closer inspection. Bibliography partial outcomes are a separate source of non-`ok` status.

```{code-cell} ipython3
:tags: [remove-input]
publication_table = pd.DataFrame({
    'Range': runs.range_id,
    'Publications': runs.publications,
    'Ok': papers.status.eq('ok').groupby(papers.range_id).sum().reindex(runs.range_id).to_numpy(),
    'Partial': runs.partial_publications,
    'Empty': runs.empty_publications,
    'Failed': runs.failed_publications,
})
publication_table['Ok rate'] = (100 * publication_table.Ok / publication_table.Publications).map('{:.2f}%'.format)
totals = publication_table.select_dtypes('number').sum().to_dict()
totals.update({'Range': 'Total', 'Ok rate': f"{100 * papers.status.eq('ok').mean():.2f}%"})
show_table(pd.concat([publication_table, pd.DataFrame([totals])], ignore_index=True), total=True)
```

At publication level, `empty` means none of that publication's versions produced a tree. All **25,000 publications** have their expected versions recorded: 1,432 are entirely empty, while another 138 combine empty and parsed versions. The [per-publication extract](../data/m2/publications.csv.gz) provides the expected, processed, parsed, and empty counts for each ID.

## Hierarchy composition

```{code-cell} ipython3
:tags: [remove-input]
kind_total = kinds.groupby('kind', as_index=False)['count'].sum().sort_values('count', ascending=False)
kind_total['Share'] = (100 * kind_total['count'] / kind_total['count'].sum()).map('{:.2f}%'.format)
show_table(kind_total.rename(columns={'kind': 'Element kind', 'count': 'Elements'}))
```

The final store contains **12,647,754 distinct elements**; sentences account for **77.82%**. Paragraphs are intermediate nodes whose prose becomes sentence leaves, so they do not appear as a final kind. The **15,917,059 hierarchy edges** count node-parent relations by version, not distinct stored content.

```{code-cell} ipython3
:tags: [remove-input]
fig, ax = plt.subplots(figsize=(9, 4.6))
ordered = kind_total.iloc[::-1]
bars = ax.barh(ordered.kind, ordered['count'] / 1_000_000, color='#197d8c', height=0.66)
ax.bar_label(bars, fmt='%.2f', padding=4, fontsize=9, color='#334155')
ax.set(xlabel='Distinct elements (millions)', title='Composition of the parsed element store')
ax.set_axisbelow(True)
ax.grid(axis='x')
fig.tight_layout()
plt.show()
```

## Counts before and after deduplication

Element counts before deduplication sum normalized node occurrences across versions; counts after deduplication represent distinct stored elements. The bibliography comparison uses entries admitted to consolidation after within-version .bib precedence, and the final unified entries. These denominators differ, so the two reduction rates describe separate operations.

```{code-cell} ipython3
:tags: [remove-input]
dedup = pd.DataFrame({
    'Range': runs.range_id,
    'Elements before': runs.elements_before,
    'Elements after': runs.elements_after,
    'Element reduction': (100 * (1 - runs.elements_after / runs.elements_before)).map('{:.2f}%'.format),
    'References before': runs.references_before,
    'References after': runs.references_after,
    'Reference reduction': (100 * (1 - runs.references_after / runs.references_before)).map('{:.2f}%'.format),
})
dedup.loc[len(dedup)] = [
    'Total', runs.elements_before.sum(), runs.elements_after.sum(),
    f"{100 * (1 - runs.elements_after.sum() / runs.elements_before.sum()):.2f}%",
    runs.references_before.sum(), runs.references_after.sum(),
    f"{100 * (1 - runs.references_after.sum() / runs.references_before.sum()):.2f}%",
]
show_table(dedup, total=True)
```

```{code-cell} ipython3
:tags: [remove-input]
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.5))
x = np.arange(len(runs))
width = 0.34
for ax, before, after, scale, title, ylabel in [
    (axes[0], runs.elements_before, runs.elements_after, 1_000_000, 'Elements', 'Millions'),
    (axes[1], runs.references_before, runs.references_after, 1_000, 'BibTeX entries', 'Thousands'),
]:
    ax.bar(x - width / 2, before / scale, width, color='#2f6690', label='Before')
    ax.bar(x + width / 2, after / scale, width, color='#1d9d8b', label='After')
    ax.set(xticks=x, xticklabels=runs.range_id.str[-2:], title=title, ylabel=ylabel)
    ax.set_axisbelow(True)
    ax.grid(axis='y')
axes[0].legend(frameon=False, ncol=2)
fig.suptitle('Stored rows before and after deduplication', fontsize=13, fontweight='bold')
fig.tight_layout()
plt.show()
```

Across the five ranges, exact matching after cleanup removed **3,301,234 element occurrences (20.70%)**. Bibliography consolidation reduced **1,390,510 raw entries to 1,056,340 unified entries (24.03%)**. Later ranges have more versions per publication and show larger reductions. This is an observed association; the counts measure storage reuse, not the correctness of every merge.

The two reductions answer different grading questions. Reference consolidation first groups bibliography records within a publication by DOI, arXiv URL, or normalized title–authors–year, chooses a canonical citation key, and fills missing fields from other versions. Standardization then rewrites `\cite` keys using those maps; full-text deduplication reuses an element only when its cleaned `(kind, content)` and occurrence index for that same pair match across versions. The 24.03% bibliography reduction and 20.70% element reduction are therefore separate ratios with separate denominators. Neither ratio alone is an accuracy score: false merges and missed near-duplicates would need manual examples to assess.

## Diagnostics

```{code-cell} ipython3
:tags: [remove-input]
warning_table = (diagnostics.groupby('code', as_index=False)['count'].sum()
                 .sort_values('count', ascending=False).head(6))
show_table(warning_table.rename(columns={'code': 'Diagnostic code', 'count': 'Warnings'}))
```

The five validation reports contain **zero errors** and **14,075 warning instances**. `BIBTEX_PARTIAL` is the largest category; invalid or unresolved citation keys are also common. A publication may contribute several warnings, so these counts are not numbers of affected publications. The corresponding partial outcomes remain visible for M3.
