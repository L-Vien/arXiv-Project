---
jupytext:
  text_representation:
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---

# Crawling Results and Data Analysis

All results below come from the five official M1 runs. A *paper* means a discovered base arXiv ID; a *version* means one requested `vN` source. The counts are historical snapshots from the run dates listed in [Scraper Performance](m1-observation-window): version totals were observed during arXiv discovery, and reference totals during the Semantic Scholar lookups. They should not be read as live arXiv or Semantic Scholar counts.

## Assigned, discovered, and crawled papers and versions

```{code-cell} ipython3
:tags: [remove-input]
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
plt.rcParams.update({
    'figure.facecolor': '#ffffff', 'axes.facecolor': '#ffffff',
    'axes.edgecolor': '#cbd5e1', 'axes.labelcolor': '#334155',
    'xtick.color': '#475569', 'ytick.color': '#475569',
    'text.color': '#1e293b', 'axes.titlesize': 13,
    'axes.titleweight': 'bold', 'font.size': 10,
    'axes.spines.top': False, 'axes.spines.right': False,
    'grid.color': '#e2e8f0',
})
from IPython.display import HTML, display
def show_table(frame, *, total=False):
    frame = frame.copy()
    frame.columns.name = None
    wrapper = 'report-table-wrap has-total' if total else 'report-table-wrap'
    table = frame.to_html(index=False, classes='report-table', border=0, escape=True)
    display(HTML(f'<div class="{wrapper}">{table}</div>'))


m1_data = next(p for p in (Path('../data/m1'), Path('data/m1'), Path('book/data/m1')) if p.is_dir())
runs = pd.read_csv(m1_data / 'runs.csv.gz')
papers = pd.read_csv(m1_data / 'papers.csv.gz')
versions = pd.read_csv(m1_data / 'versions.csv.gz')
source_complete = papers.source_status.isin(['success', 'success_with_no_tex'])
all_complete = source_complete & (papers.metadata_status == 'success') & (papers.reference_status == 'success')
coverage = runs[['range_id', 'found_papers', 'expected_versions']].copy()
coverage['Source-complete papers'] = source_complete.groupby(papers.range_id).sum().reindex(coverage.range_id).to_numpy()
coverage['All-stage complete papers'] = all_complete.groupby(papers.range_id).sum().reindex(coverage.range_id).to_numpy()
for status, label in [('ok', 'TeX versions'), ('no_tex', 'No-TeX versions'), ('missing', 'Missing-source versions')]:
    coverage[label] = versions.status.eq(status).groupby(versions.range_id).sum().reindex(coverage.range_id).to_numpy()
coverage['Source-complete rate'] = (100 * coverage['Source-complete papers'] / coverage.found_papers).map('{:.2f}%'.format)
coverage = coverage.rename(columns={'range_id':'Range', 'found_papers':'Discovered papers', 'expected_versions':'Expected versions'})
total = coverage.drop(columns=['Range', 'Source-complete rate']).sum(numeric_only=True)
total['Range'] = 'Total'
total['Source-complete rate'] = f"{100 * source_complete.sum() / len(papers):.2f}%"
show_table(pd.concat([coverage, pd.DataFrame([total])], ignore_index=True), total=True)
```

The range boundaries define a *numeric candidate space*, which is distinct from the discovery journal's found records. In a cross-month run, the first-month probe stops at a successfully empty batch; the full numeric span is therefore not necessarily queried.

```{code-cell} ipython3
:tags: [remove-input]
candidate_space = runs[['range_id', 'candidate_ids', 'found_papers']].rename(columns={
    'range_id': 'Range',
    'candidate_ids': 'Numeric ID span',
    'found_papers': 'Discovered publications',
})
show_table(candidate_space)
```

The two cross-month ranges have much larger numeric spans than the 5,000 papers found in each. Dividing discovered publications by that full span would not measure discovery recall or request success. The version-outcome denominator instead comes from the latest revision reported for each discovered publication.

```{code-cell} ipython3
:tags: [remove-input]
status_counts = (versions.groupby(['range_id', 'status']).size()
                 .unstack(fill_value=0).reindex(columns=['ok', 'no_tex', 'missing'], fill_value=0))
x = np.arange(len(status_counts))
bottom = np.zeros(len(status_counts))
fig, ax = plt.subplots(figsize=(9, 4.8))
for status, label, color in [
    ('ok', 'TeX available', '#197d8c'),
    ('no_tex', 'No TeX', '#e9a23b'),
    ('missing', 'Source missing', '#d45d5d'),
]:
    counts = status_counts[status].to_numpy()
    ax.bar(x, counts, bottom=bottom, width=0.62, color=color, label=label)
    bottom += counts
for position, total_count in zip(x, bottom):
    ax.text(position, total_count + 75, f'{int(total_count):,}',
            ha='center', va='bottom', fontsize=9, color='#334155')
ax.set(xticks=x, xticklabels=status_counts.index, ylabel='Expected versions',
       ylim=(0, max(bottom) * 1.10), title='Source outcome by range')
ax.set_axisbelow(True)
ax.grid(axis='y')
ax.legend(frameon=False, ncol=3, loc='upper center', bbox_to_anchor=(0.5, -0.14))
fig.tight_layout()
plt.show()
```

Of 25,000 discovered papers, 24,885 (99.54%) have a complete source outcome, including papers whose source contains no TeX. All three publication-level stages are successful for 24,872 papers (99.49%). At version level, 33,668 of 33,792 requests (99.63%) ended in `ok` or `no_tex`; 31,931 (94.49% of expected versions) contain TeX. Thus the record-completion rate is higher than the usable-TeX rate. The 124 missing-source versions occur in 115 papers, including 111 partial and four fully failed source outcomes.

## Source size before and after filtering

The byte comparison uses the source processor's `raw_size` and `kept_size` for versions with `ok` status. `raw_size` is the extracted source content before removing figures and other files; it is not the compressed download size. The paper mean sums all `ok` versions of each discovered paper and divides by 25,000, so papers with no usable TeX contribute zero to both means. This keeps the denominator aligned with the required papers. `kept_size` is the processor's recorded size; the two file-level exceptions are documented in [Working Corpus and Validation](07_corpus_and_validation.md).

```{code-cell} ipython3
:tags: [remove-input]
size = papers.groupby('range_id')[['raw_bytes_ok', 'kept_bytes_ok']].agg(['sum', 'mean'])
size.columns = ['raw_sum', 'raw_mean', 'kept_sum', 'kept_mean']
size['Reduction'] = (100 * (1 - size.kept_sum / size.raw_sum)).map('{:.2f}%'.format)
size_table = pd.DataFrame({
    'Mean raw bytes / paper': size.raw_mean.round().astype(int),
    'Mean retained bytes / paper': size.kept_mean.round().astype(int),
    'Reduction': size.Reduction,
})
size_table.loc['Total'] = [round(papers.raw_bytes_ok.mean()), round(papers.kept_bytes_ok.mean()),
                           f"{100 * (1 - papers.kept_bytes_ok.sum() / papers.raw_bytes_ok.sum()):.2f}%"]
show_table(size_table.rename_axis('Range').reset_index(), total=True)
```

```{code-cell} ipython3
:tags: [remove-input]
x = np.arange(len(size))
width = 0.34
fig, ax = plt.subplots(figsize=(9, 4.8))
raw_bars = ax.bar(x - width / 2, size.raw_mean / 1_000_000, width,
                  color='#2f6690', label='Before filtering')
kept_bars = ax.bar(x + width / 2, size.kept_mean / 1_000_000, width,
                   color='#1d9d8b', label='Retained text')
ax.bar_label(raw_bars, fmt='%.2f', padding=3, fontsize=9, color='#334155')
ax.bar_label(kept_bars, fmt='%.2f', padding=3, fontsize=9, color='#334155')
ax.set(xticks=x, xticklabels=size.index, ylabel='Mean MB per discovered paper',
       ylim=(0, size.raw_mean.max() / 1_000_000 * 1.18),
       title='Extracted source size before and after filtering')
ax.set_axisbelow(True)
ax.grid(axis='y')
ax.legend(frameon=False, ncol=2, loc='upper center', bbox_to_anchor=(0.5, -0.14))
fig.tight_layout()
plt.show()
```

Across the five ranges, the recorded mean extracted source is 5,278,811 bytes per discovered paper, versus 254,624 retained bytes. The aggregate reduction is 95.18% by bytes. This measures the filtered working source, not archive compression or total corpus storage.

## Reference volume and metadata coverage

Semantic Scholar lookups succeeded for 24,987 of 25,000 publications (99.948%). The final corpus contains 863,677 reference objects, averaging 34.55 per discovered paper, including papers with zero references. Of these objects, 411,635 (47.66%) have an arXiv ID. The final corpus records arXiv submission dates for those linked objects after the timed crawl; the report checks field presence, not independent date correctness.

```{code-cell} ipython3
:tags: [remove-input]
refs = papers.groupby('range_id').agg(
    papers=('arxiv_id', 'size'), successful_lookup=('reference_status', lambda s: s.eq('success').sum()),
    references=('references_count', 'sum'), with_arxiv_id=('references_with_arxiv_id', 'sum'))
refs['Mean references / paper'] = (refs.references / refs.papers).round(2)
refs['Lookup success'] = (100 * refs.successful_lookup / refs.papers).map('{:.2f}%'.format)
refs['References with arXiv ID'] = (100 * refs.with_arxiv_id / refs.references).map('{:.2f}%'.format)
refs_table = refs[['successful_lookup', 'references', 'Mean references / paper', 'Lookup success', 'References with arXiv ID']].copy()
refs_table.columns = ['Successful lookups', 'Reference objects', 'Mean / paper', 'Lookup success', 'With arXiv ID']
refs_table.loc['Total'] = [int(refs.successful_lookup.sum()), int(refs.references.sum()),
                           round(papers.references_count.mean(), 2),
                           f"{100 * papers.reference_status.eq('success').mean():.2f}%",
                           f"{100 * papers.references_with_arxiv_id.sum() / papers.references_count.sum():.2f}%"]
show_table(refs_table.rename_axis('Range').reset_index(), total=True)
```

```{code-cell} ipython3
:tags: [remove-input]
reference_counts = papers.references_count.clip(upper=150)
median_refs = int(papers.references_count.median())
p90_refs = int(papers.references_count.quantile(0.9))
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.hist(reference_counts, bins=np.arange(0, 156, 5),
        color='#197d8c', edgecolor='#ffffff', linewidth=0.8)
ax.axvline(median_refs, color='#e9a23b', linestyle='--', linewidth=1.8,
           label=f'Median: {median_refs}')
ax.axvline(p90_refs, color='#d45d5d', linestyle='--', linewidth=1.8,
           label=f'90th percentile: {p90_refs}')
ax.set(xlim=(0, 155), xlabel='References per paper (150+ grouped in final bin)',
       ylabel='Papers', title='Distribution of crawled reference counts')
ax.set_axisbelow(True)
ax.grid(axis='y')
ax.legend(frameon=False)
fig.tight_layout()
plt.show()
```

A successful lookup can return an empty list: 1,899 publications have zero recorded references. The reference count is publication-level and is not multiplied by the number of arXiv source versions.

## Failure categories and data quality

```{code-cell} ipython3
:tags: [remove-input]
failed = versions[versions.status == 'missing']
failures = (failed.groupby(['range_id', 'download_error_type']).size()
            .unstack(fill_value=0).rename(columns={'http_404':'HTTP 404',
                                                   'invalid_source_format':'Invalid source format'}))
failures.loc['Total'] = failures.sum()
show_table(failures.rename_axis('Range').reset_index(), total=True)
```

The 124 permanent source-download failures comprise 121 HTTP 404 responses and three responses with an invalid source format. Reference lookup returned `not_found` for 13 publications. The integrated run records download failures in the manifest with processing `not_started`; the supplied corpus snapshot marks the same versions `missing` for M2. These records describe the same failures and distinguish unavailable input from an intentionally empty non-TeX source. The two retained-file inconsistencies require a separate integrity check before treating all `ok` statuses as parse-ready.
