# References

The following sources document the project requirements, data interfaces, source formats, and software used in the M1 and M2 implementation and report. Online documentation was checked on 4 December 2026.

## Project requirements

1. University of Science, VNU-HCMC, Faculty of Information Technology. [Project Milestone 1 — Data Crawling](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/crawling/). Defines the source-collection, version-coverage, metadata, reference, and reporting requirements for M1.
2. University of Science, VNU-HCMC, Faculty of Information Technology. [Project Milestone 2 — Hierarchical Parsing and Standardization](https://hcmus-cs-ta.github.io/lab-book/intro-ds/statement/parsing/). Defines the multi-file parsing, hierarchy, standardization, deduplication, output-table, and benchmark requirements for M2.

## Data sources and APIs

3. arXiv. [arXiv API User's Manual](https://info.arxiv.org/help/api/user-manual.html). Documents metadata queries and the API response used for paper discovery and version information in M1.
4. arXiv. [Submit TeX/LaTeX](https://info.arxiv.org/help/submit_tex.html). Describes arXiv source submissions, including TeX files and bibliography files encountered by the M1 downloader and M2 parser.
5. Semantic Scholar. [Academic Graph API documentation](https://api.semanticscholar.org/api-docs/). Documents the paper and reference metadata interface used by the M1 reference crawler.

## LaTeX and bibliography formats

6. The LaTeX Project. [Core Documentation](https://www.latex-project.org/help/documentation/). Reference for the document commands and environments considered by M2's compilation-path and hierarchy parsers.
7. Patashnik, O. (1988). [*BIBTEXing*](https://tug.ctan.org/biblio/bibtex/contrib/doc/btxdoc.pdf). Reference for BibTeX entries, fields, and generated bibliography files processed in M2.
8. CTAN. [The biblatex Package](https://ctan.org/pkg/biblatex). Documentation for the biblatex/Biber bibliography format represented by some `.bbl` inputs in M2.

## Implementation and report tools

9. Schwab, L., and contributors. [*arxiv.py*](https://github.com/lukasschwab/arxiv.py). Python client used for arXiv metadata discovery in M1.
10. Python Software Foundation. [*urllib.request*](https://docs.python.org/3/library/urllib.request.html) and [*tarfile*](https://docs.python.org/3/library/tarfile.html) documentation. Standard-library interfaces used to download and inspect source archives in M1.
11. Reitz, K., and contributors. [Requests documentation](https://requests.readthedocs.io/en/latest/). HTTP client used for Semantic Scholar requests in M1.
12. Rodolà, G., and contributors. [psutil documentation](https://psutil.io/). Process and system measurements used in M1 performance reporting.
13. Executable Books Community. [Jupyter Book 1 documentation](https://jupyterbook.org/v1/intro.html). Book format and executable-page framework used for the M1/M2 report.
14. The pandas development team. [pandas documentation](https://pandas.pydata.org/docs/); NumPy Developers. [NumPy documentation](https://numpy.org/doc/stable/). Data analysis tools used to calculate report tables and statistics.
15. Matplotlib Development Team. [Matplotlib documentation](https://matplotlib.org/stable/); Plotly Technologies Inc. [Plotly Python documentation](https://plotly.com/python/). Visualization tools used for the report's static and interactive figures.
