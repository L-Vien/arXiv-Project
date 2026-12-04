---
jupytext:
  text_representation:
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---

# Parser Performance

## Testbed and measurement

The five official ranges ran on Google Colab in CPU-only mode. Each recorded environment had Python **3.13.18** and two logical CPUs; the parser used two worker processes and batches of eight publications. Each range contained 5,000 publications. End-to-end wall time covers the full run. Mean publication time includes processing, validation, export, and per-publication statistics. Process-tree RSS was sampled every **0.05 seconds**, and output size covers the completed range directory.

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
```

## Running time

```{code-cell} ipython3
:tags: [remove-input]
timing = pd.DataFrame({
    'Range': runs.range_id,
    'Publications': runs.publications,
    'Versions': runs.expected_versions,
    'Wall time (min)': (runs.wall_seconds / 60).round(2),
    'Mean / publication (s)': runs.mean_publication_seconds.round(2),
})
timing.loc[len(timing)] = [
    'Total / weighted mean', runs.publications.sum(), runs.expected_versions.sum(),
    round(runs.wall_seconds.sum() / 60, 2),
    round((runs.mean_publication_seconds * runs.publications).sum() / runs.publications.sum(), 2),
]
show_table(timing, total=True)
```

The five separate ranges took **271.57 minutes** in total, or **50.09–64.79 minutes** each. Their weighted mean publication time was **1.29 seconds**, including empty and failed publications. Publication timings from two workers overlap, so their mean should not be interpreted as wall time divided by 25,000.

For comparison across these completed ranges, the following rates divide publication and expected-version counts by each range's wall time. They include all parser stages, validation, and export; they are throughput measures rather than per-item latency.

```{code-cell} ipython3
:tags: [remove-input]
hours = runs.wall_seconds / 3600
rate = pd.DataFrame({
    'Range': runs.range_id,
    'Versions / publication': (runs.expected_versions / runs.publications).round(2),
    'Publications / wall hour': (runs.publications / hours).round(1),
    'Versions / wall hour': (runs.expected_versions / hours).round(1),
})
rate.loc[len(rate)] = [
    'Overall', round(runs.expected_versions.sum() / runs.publications.sum(), 2),
    round(runs.publications.sum() / hours.sum(), 1),
    round(runs.expected_versions.sum() / hours.sum(), 1),
]
show_table(rate, total=True)
```

```{code-cell} ipython3
:tags: [remove-input]
fig, ax = plt.subplots(figsize=(9, 4.6))
wall_minutes = runs.wall_seconds / 60
bars = ax.bar(runs.range_id, wall_minutes, width=0.62, color='#197d8c')
ax.bar_label(bars, labels=[f'{value:.1f}' for value in wall_minutes],
             padding=4, fontsize=9, color='#334155')
ax.set(ylabel='End-to-end wall time (minutes)', title='Parser runtime by 5,000-publication range',
       ylim=(0, wall_minutes.max() * 1.15))
ax.set_axisbelow(True)
ax.grid(axis='y')
fig.tight_layout()
plt.show()
```

```{code-cell} ipython3
:tags: [remove-input]
publication_times = papers.elapsed_seconds.clip(upper=10)
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.hist(publication_times, bins=np.arange(0, 10.51, 0.5),
        color='#1d9d8b', edgecolor='#ffffff', linewidth=0.8)
ax.axvline(papers.elapsed_seconds.median(), color='#e9a23b', linestyle='--',
           linewidth=1.8, label=f'Median: {papers.elapsed_seconds.median():.2f} s')
ax.set(xlim=(0, 10.5), xlabel='Publication processing time (seconds; 10+ in final bin)',
       ylabel='Publications', title='Distribution of per-publication processing time')
ax.set_axisbelow(True)
ax.grid(axis='y')
ax.legend(frameon=False)
fig.tight_layout()
plt.show()
```

Individual publication times are right-skewed: the median is **0.61 seconds**, the 99th percentile **7.05 seconds**, and the slowest observation about **650.54 seconds**. The final histogram bin groups observations of 10 seconds or more; none are omitted.

## Memory and output size

```{code-cell} ipython3
:tags: [remove-input]
resource = pd.DataFrame({
    'Range': runs.range_id,
    'Peak process-tree RSS (MiB)': (runs.peak_rss_bytes / 2**20).round(1),
    'Final output (GiB)': (runs.output_bytes / 2**30).round(2),
})
resource.loc[len(resource)] = [
    'Overall', round(runs.peak_rss_bytes.max() / 2**20, 1),
    round(runs.output_bytes.sum() / 2**30, 2),
]
show_table(resource, total=True)
```

```{code-cell} ipython3
:tags: [remove-input]
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6))
labels = runs.range_id.str[-2:]
for ax, values, color, ylabel, title in [
    (axes[0], runs.peak_rss_bytes / 2**20, '#197d8c', 'Peak RSS (MiB)', 'Process-tree memory'),
    (axes[1], runs.output_bytes / 2**30, '#d58a37', 'Final output (GiB)', 'Range storage'),
]:
    bars = ax.bar(labels, values, width=0.62, color=color)
    ax.bar_label(bars, labels=[f'{value:.2f}' for value in values],
                 padding=4, fontsize=9, color='#334155')
    ax.set(xticks=np.arange(len(labels)), xticklabels=labels, ylabel=ylabel,
           title=title, ylim=(0, values.max() * 1.18))
    ax.set_axisbelow(True)
    ax.grid(axis='y')
fig.suptitle('Observed resource usage by range', fontsize=13, fontweight='bold')
fig.tight_layout()
plt.show()
```

The largest sampled process-tree RSS was **1,575.4 MiB** in range-02. The five final range directories total **5.48 GiB**. RSS measures the parser process tree rather than total Colab RAM; final directory size is not a measure of the highest disk use during processing.

## Main workload

The following stage durations sum work recorded by the parent and both workers. Stages for different publications overlap, so their totals may exceed wall time and must not be added as a wall-time breakdown.

```{code-cell} ipython3
:tags: [remove-input]
stages = pd.DataFrame({
    'Range': runs.range_id,
    'References (worker-min)': (runs.references_seconds / 60).round(1),
    'Hierarchy (worker-min)': (runs.hierarchy_seconds / 60).round(1),
    'Gathering (worker-min)': (runs.gather_seconds / 60).round(1),
    'Normalization (worker-min)': (runs.normalization_seconds / 60).round(1),
})
stages.loc[len(stages)] = [
    'Total', round(runs.references_seconds.sum() / 60, 1),
    round(runs.hierarchy_seconds.sum() / 60, 1),
    round(runs.gather_seconds.sum() / 60, 1),
    round(runs.normalization_seconds.sum() / 60, 1),
]
show_table(stages, total=True)
```

Reference processing used the most cumulative worker time (**321.0 minutes**), followed by hierarchy construction (**128.7 minutes**). This identifies the largest measured workload in the final configuration; the five ranges differ in version and bibliography volume, so their timings are not a controlled scaling comparison. Comparisons with another parser would also require the same corpus snapshot, output schema, acceptance rules, CPU allocation, worker count, and measurement method; no such peer benchmark is available here. The table reports observed efficiency and a reproducible baseline without claiming a relative rank.
