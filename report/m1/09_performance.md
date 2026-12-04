---
jupytext:
  text_representation:
    format_name: myst
kernelspec:
  display_name: Python 3
  language: python
  name: python3
---

# Scraper Performance

## Google Colab CPU-only testbed and measurement method

The five official runs used the default Google Colab CPU-only runtime, with no custom hardware settings (12-13 GB available RAM and ~107 GB disk capacity).

(m1-observation-window)=
## Collection dates

The five official M1 runs took place on the dates below (Vietnam time, UTC+07:00). The dates are derived from the creation time in each run's `run_state.json`.

```{code-cell} ipython3
:tags: [remove-input]
from pathlib import Path
import pandas as pd
from IPython.display import HTML, display
def show_table(frame, *, total=False):
    frame = frame.copy()
    frame.columns.name = None
    wrapper = 'report-table-wrap has-total' if total else 'report-table-wrap'
    table = frame.to_html(index=False, classes='report-table', border=0, escape=True)
    display(HTML(f'<div class="{wrapper}">{table}</div>'))


m1_data = next(p for p in (Path('../data/m1'), Path('data/m1'), Path('book/data/m1')) if p.is_dir())
runs = pd.read_csv(m1_data / 'runs.csv.gz')
run_dates = pd.DataFrame({
    'Range': runs.range_id,
    'Run date (Vietnam time)': pd.to_datetime(runs.created_at_utc, utc=True)
        .dt.tz_convert('Asia/Ho_Chi_Minh').dt.strftime('%d %b %Y'),
}).set_index('Range')
show_table(run_dates.reset_index())
```

The version and reference counts reported in this chapter reflect the data obtained on these run dates. Later arXiv revisions and Semantic Scholar updates may change those counts.

## End-to-end configuration and measurement

In the final M1 benchmark, the pipeline processed five ranges of 5,000 discovered papers each. Discovery used the arXiv metadata API (`/api/query`) with a three-second interval between requests. Four source workers downloaded individual versions directly from `/src/{versioned_id}`. The source downloader had no fixed pause between requests (a zero-second initial interval), but it could slow down, pause, and retry after rate-limit responses. Semantic Scholar reference requests ran alongside source processing with separate pacing and retry rules. The running time and resource measurements below describe this setup. Its source-download pacing was less conservative than the three-second interval recommended in the [M1 specification](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/crawling/).

`stats.py` samples the pipeline process's resident memory (RSS) periodically through `psutil`. The reported average is the arithmetic mean of samples; the peak is the largest sample. Disk metrics sample filesystem use and directory sizes. `disk_peak_used_bytes` refers to the whole monitored filesystem and can include files outside this run; `disk_growth_bytes` estimates the rise in used space during a run. `final_corpus_size_bytes` is the size of that range's retained corpus; `final_run_output_bytes` is the separate run-log directory. These measures are kept distinct in the table below.

## End-to-end and per-paper running time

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
from IPython.display import display

m1_data = next(p for p in (Path('../data/m1'), Path('data/m1'), Path('book/data/m1')) if p.is_dir())
runs = pd.read_csv(m1_data / 'runs.csv.gz')
papers = pd.read_csv(m1_data / 'papers.csv.gz')
time_table = pd.DataFrame({
    'Discovery (min)': (runs.discovery_seconds / 60).round(2),
    'End-to-end (h)': (runs.wall_seconds / 3600).round(2),
    'Wall / paper (s)': (runs.wall_seconds / runs.found_papers).round(2),
    'Source / paper (s)': papers.groupby('range_id').source_seconds.mean().reindex(runs.range_id).round(2).to_numpy(),
})
time_table.index = runs.range_id
time_table.loc['Total / overall'] = [round(runs.discovery_seconds.sum() / 60, 2),
    round(runs.wall_seconds.sum() / 3600, 2),
    round(runs.wall_seconds.sum() / runs.found_papers.sum(), 2),
    round(papers.source_seconds.mean(), 2)]
show_table(time_table.rename_axis('Range').reset_index(), total=True)
```

### Throughput normalized by completed range

The table below divides each range's discovered publications and expected version records by its end-to-end wall time. It measures completed workload per hour, including discovery, source processing, reference lookups, and waiting. It is not a per-request network speed.

```{code-cell} ipython3
:tags: [remove-input]
hours = runs.wall_seconds / 3600
throughput = pd.DataFrame({
    'Range': runs.range_id,
    'Versions / paper': (runs.expected_versions / runs.found_papers).round(2),
    'Papers / wall hour': (runs.found_papers / hours).round(1),
    'Versions / wall hour': (runs.expected_versions / hours).round(1),
})
throughput.loc[len(throughput)] = [
    'Overall', round(runs.expected_versions.sum() / runs.found_papers.sum(), 2),
    round(runs.found_papers.sum() / hours.sum(), 1),
    round(runs.expected_versions.sum() / hours.sum(), 1),
]
show_table(throughput, total=True)
```

Across ranges with the same 5,000-paper target, workload is not identical: expected versions rise from 6,096 in `range-01` to 7,714 in `range-05`. Comparing wall time without version count and reference volume would therefore overstate any speed difference.

### Time spent in each stage

The following values are wall-clock durations for each stage of a range. They include waiting for network responses and rate limits, rather than summing CPU work across papers.

```{code-cell} ipython3
:tags: [remove-input]
stage_table = pd.DataFrame({
    'Discovery (min)': (runs.discovery_seconds / 60).round(2).to_numpy(),
    'Source stage (min)': (runs.source_stage_seconds / 60).round(2).to_numpy(),
    'References stage (min)': (runs.reference_stage_seconds / 60).round(2).to_numpy(),
    'End-to-end wall (min)': (runs.wall_seconds / 60).round(2).to_numpy(),
}, index=runs.range_id)
stage_table.index.name = 'Range'
show_table(stage_table.reset_index())
```

Source processing and reference crawling overlap after discovery. Their stage durations therefore must not be added to each other or to discovery to obtain the end-to-end time. In every range, discovery is much shorter than either downstream stage; `range-05` has the longest source and reference stages and the longest overall run.

```{code-cell} ipython3
:tags: [remove-input]
wall_hours = runs.wall_seconds / 3600
fig, ax = plt.subplots(figsize=(9, 4.6))
bars = ax.bar(runs.range_id, wall_hours, width=0.62, color='#197d8c')
ax.bar_label(bars, labels=[f'{value:.2f} h' for value in wall_hours],
             padding=4, fontsize=9, color='#334155')
ax.set(ylabel='End-to-end wall time (hours)', ylim=(0, wall_hours.max() * 1.16),
       title='Elapsed runtime for each 5,000-paper range')
ax.set_axisbelow(True)
ax.grid(axis='y')
fig.tight_layout()
plt.show()
```

The five runs took 18.51 hours in total; their summed discovery time was 28.80 minutes. Dividing summed end-to-end wall time by 25,000 required papers gives 2.66 seconds per paper as a throughput-normalized average. The source-work timer recorded a separate mean of 3.46 seconds per paper. These are different metrics because source workers run concurrently and source processing overlaps reference lookup. The manifest does not record a complete, individually attributable end-to-end latency for each paper, so the report does not present one. The slowest run, `range-05`, took 4.61 hours; the other runs took about 3.34–3.69 hours.

```{code-cell} ipython3
:tags: [remove-input]
source_times = papers.source_seconds.clip(upper=60)
median_source = papers.source_seconds.median()
p95_source = papers.source_seconds.quantile(0.95)
fig, ax = plt.subplots(figsize=(9, 4.6))
ax.hist(source_times, bins=np.arange(0, 62, 2),
        color='#1d9d8b', edgecolor='#ffffff', linewidth=0.8)
ax.axvline(median_source, color='#e9a23b', linestyle='--', linewidth=1.8,
           label=f'Median: {median_source:.2f} s')
ax.axvline(p95_source, color='#d45d5d', linestyle='--', linewidth=1.8,
           label=f'95th percentile: {p95_source:.2f} s')
ax.set(xlim=(0, 62), xlabel='Source work per paper (seconds; 60+ in final bin)',
       ylabel='Papers', title='Distribution of source-processing time')
ax.set_axisbelow(True)
ax.grid(axis='y')
ax.legend(frameon=False)
fig.tight_layout()
plt.show()
```

The source-work distribution is right-skewed: the median is about 1.24 seconds, while the 99th percentile is about 39.34 seconds. The final histogram bin groups observations above 60 seconds; none are dropped.

## RAM and disk footprint

```{code-cell} ipython3
:tags: [remove-input]
resource_table = pd.DataFrame({
    'Peak RSS (MB)': runs.peak_rss_mb.round(2),
    'Mean RSS (MB)': runs.average_rss_mb.round(2),
    'Peak disk used (GiB)': (runs.disk_peak_used_bytes / 2**30).round(2),
    'Disk growth (GiB)': (runs.disk_growth_bytes / 2**30).round(2),
    'Corpus (GiB)': (runs.final_corpus_bytes / 2**30).round(2),
    'Logs (MiB)': (runs.final_run_output_bytes / 2**20).round(2),
})
resource_table.index = runs.range_id
show_table(resource_table.rename_axis('Range').reset_index())
```

```{code-cell} ipython3
:tags: [remove-input]
fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.6))
labels = runs.range_id.str[-2:]
for ax, values, color, ylabel, title in [
    (axes[0], runs.peak_rss_mb, '#197d8c', 'Peak process RSS (MB)', 'Memory peak'),
    (axes[1], runs.disk_growth_bytes / 2**30, '#d58a37', 'Disk growth (GiB)', 'Additional disk use'),
]:
    bars = ax.bar(labels, values, width=0.62, color=color)
    ax.bar_label(bars, labels=[f'{value:.2f}' for value in values],
                 padding=4, fontsize=9, color='#334155')
    ax.set(ylabel=ylabel, title=title, ylim=(0, values.max() * 1.19))
    ax.set_axisbelow(True)
    ax.grid(axis='y')
fig.suptitle('Resource usage by range', fontsize=13, fontweight='bold')
fig.tight_layout()
plt.show()
```

The largest sampled process RSS was 140.69 MB (`range-04`). The time-weighted mean of the five per-run sampled averages is about 115.99 MB. The largest sampled filesystem-used value was 12.30 GiB (`range-03`), while the largest within-run disk growth was 4.08 GiB (`range-05`). Summing the final retained corpus sizes for the five ranges gives 6.45 GiB; the five run-log directories add 46.34 MiB. The sampled peak filesystem use should not be read as the pipeline's own storage footprint.

## Bottleneck and comparability limits

Discovery takes roughly 5.4–6.2 minutes per range, a small fraction of end-to-end wall time. Source and reference stage intervals both last most of each run and overlap; adding them would double-count elapsed time. `range-05` has the highest reference HTTP 429 count and the longest wall time. These runs describe achieved throughput for this corpus and configuration, not a controlled scaling experiment.

## Comparison with other scrapers

A peer scraper can be compared fairly only on the same assigned ID ranges and observation window, with the same definitions of discovered publications, expected versions, source outcomes, and reference coverage. Hardware, worker count, API keys, cache state, and effective request pacing also need to be reported. No peer run with those conditions is available in the supplied evidence, so this report does not assign a relative ranking. The per-range wall time, normalized throughput, completion rates, and memory/disk measurements above provide a reproducible comparison baseline. The zero-second initial source-request interval in these runs must be disclosed alongside any claimed speed advantage.
