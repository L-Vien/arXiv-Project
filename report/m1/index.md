# Milestone 1 — Data Crawling

Milestone 1 builds the working corpus for the assigned arXiv publications. The crawler resolves the assigned ID ranges, identifies every available version of each discovered paper, retrieves its versioned source, and records publication and reference metadata. The resulting corpus preserves usable LaTeX and bibliography text for Milestone 2 while recording versions for which no TeX source is available. It remains working data for the later milestones. The scope follows the [Milestone 1 project statement](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/crawling/).

This chapter first defines the inputs and data sources, then explains how the end-to-end pipeline coordinates discovery, source processing, and reference crawling. The following module sections describe each component in detail. The chapter concludes with the corpus contract and validation, measured crawling results, performance, and limitations.
