# Hierarchical Parser Module

<!-- Owner: TV3 — Bảo Nhi; implementation: hierarchy.py. Sentence splitting and final IDs belong to TV4. -->

The `hierarchy.py` module converts LaTeX source files into
a hierarchical document tree. It identifies headings, paragraphs,
lists, formulas, and figures while preserving their original order.
The result is a `RawTree` containing the parsed
document hierarchy, processing status, and diagnostics.

The parser receives a `SourceBundle` containing the main
LaTeX file and its related source files. It uses these
files to reconstruct the document structure without
performing additional file-system or network requests.

## Document structure and nesting

### From LaTeX files to a document tree

A paper may contain multiple `.tex` files. The parser starts
from `SourceBundle.root_file` and expands `\input{...}` and
`\include{...}` commands at their corresponding positions.
Source-file and line information is preserved for diagnostics.

The parser skips the preamble before `\begin{document}` and
stops at `\end{document}` when these markers are available.
Comments and selected conditional branches are excluded
from structural parsing. The module does not perform
full LaTeX compilation.

```{mermaid}
flowchart TD
    A["SourceBundle"]
    B["parse_structure()"]
    C["_expand_bundle(): expand included files"]
    D["_parse_expanded(): build document hierarchy"]
    E["RawTree"]
    F["Diagnostics"]

    A --> B
    B --> C
    C --> D
    D --> E
    C -.-> F
    D -.-> F
    F -.-> E
```

### Heading levels

The parser uses heading levels to determine the document
hierarchy. Each heading is attached to the nearest preceding
heading with a higher level. Headings at the same or higher
level close the previous heading branch.

| LaTeX command | Tree level |
| --- | ---: |
| `\part` | 1 |
| `\chapter` | 2 |
| `\section` | 3 |
| `\subsection` | 4 |
| `\subsubsection` | 5 |
| `\paragraph` | 6 |
| `\subparagraph` | 7 |

Both numbered and unnumbered headings are supported. For example, `\section{Introduction}` and `\section*{Introduction}` both become `heading` nodes. The `unnumbered` attribute records whether a heading uses `*`.

The parser also handles several special parts of a paper:

- `\begin{abstract}` becomes an **Abstract** heading.
- Common acknowledgements environments become an **Acknowledgements** heading.
- `\appendix` or an `appendices` environment marks later headings as appendix content using an attribute.
- Text between headings becomes `paragraph` nodes. A paragraph may still contain raw LaTeX commands and inline math.

For example, this LaTeX:

```latex
\section{Introduction}
This paper studies a new method.

\subsection{Main idea}
We explain the steps here.

\section{Experiments}
We test the method.
```

produces this heading structure (paragraph text is shortened in the diagram):

```{mermaid}
flowchart TD
    D["document"] --> I["heading: Introduction"]
    I --> P1["paragraph: This paper studies..."]
    I --> M["heading: Main idea"]
    M --> P2["paragraph: We explain..."]
    D --> E["heading: Experiments"]
    E --> P3["paragraph: We test..."]
```

## Lists, formulas, figures, and tables

### Lists and nested items

The parser recognizes standard list environments,
including `itemize`, `enumerate`, and `description`,
as well as some custom list environments.

Each list is represented by a `list` node, while
each `\item` is represented by a `list_item` node.
Text under an item belongs to that item, and nested
lists are attached to the item that contains them.

An optional label such as `\item[Important]` is stored in the item's `label` attribute. Some simple custom macros that open and close lists are also supported. If `\item` appears outside a recognized list, the parser records `ITEM_OUTSIDE_LIST` instead of creating a broken parent–child link.

### Display formulas

Display-math environments such as `equation`, `align`,
`gather`, and `eqnarray`, as well as `\[...\]` and `$$...$$`,
are represented as `block_formula` nodes.

The parser preserves the original LaTeX content and
delimiters. Inline math, such as `$x+y$`, remains
inside `paragraph` nodes rather than becoming
a separate `block_formula` node.

### Figures and tables

The parser recognizes environments such as `figure`,
`table`, `tabular`, and `longtable`. In the current
data model, both figures and tables are represented
as `figure` nodes.

The original environment name is stored in
`attributes["environment"]`, allowing later modules
to distinguish figures from tables.

The parser preserves the original LaTeX content
of each figure or table, including commands such
as `\caption{...}` when they are present.

This example shows how different content types stay under the same heading and keep their order:

```latex
\section{Method}
First, prepare the data.
\begin{enumerate}
  \item Read the input.
  \item Process the input.
  \begin{itemize}
    \item Check the format.
  \end{itemize}
\end{enumerate}
\begin{equation}y = x + 1\end{equation}
\begin{table}\caption{Results}\end{table}
```

```{mermaid}
flowchart TD
    H["heading: Method"] --> P["paragraph: First, prepare..."]
    H --> L["list: enumerate"]
    L --> I1["list_item: Read the input"]
    L --> I2["list_item: Process the input"]
    I2 --> NL["list: itemize"]
    NL --> NI["list_item: Check the format"]
    H --> F["block_formula: y = x + 1"]
    H --> T["figure: environment = table"]
```

The tree stores children in source order. In the example, the paragraph comes first, then the list, then the formula, and finally the table.

### Handling incomplete LaTeX

Some LaTeX sources contain unmatched delimiters, unclosed
environments, or unsupported structural macros. The parser
records these problems using diagnostics such as
`UNCLOSED_MATH`, `UNCLOSED_ENV`, and
`UNSUPPORTED_STRUCTURAL_MACRO`.

When possible, the parser recovers at a safe structural
boundary and preserves the successfully parsed content.
Versions with recognized parsing problems are marked as
`partial_parse`. Recovery is limited to supported cases,
and unresolved problems remain in the diagnostics.

## Excluding references and producing RawTree

### Keeping the main paper separate from references

The parser excludes bibliography content from
the document tree. It:

- skips content inside `thebibliography` environments;
- skips a section named **References**, **Bibliography**, **Works Cited**, or another recognized reference title until the next heading at the same or higher level;
- ignores `\bibliography{...}` and `\printbibliography` commands when building the main tree;
- avoids treating `.bib` and `.bbl` files as document text during include expansion.

By excluding bibliography content, the parser
keeps the document tree focused on the main
content of the paper.

### Output contract and diagnostics

The main function is `parse_structure(source: SourceBundle) -> RawTree`. The output contains:

| Field | Meaning |
| --- | --- |
| `arxiv_id`, `version` | Identify the paper version. |
| `root` | The top `document` node, or `None` when there is no tree to parse. |
| `status` | Shows whether parsing was complete or only partial. |
| `diagnostics` | Reports problems with a code, message, and file/line when known. |

Each `TreeNode` contains its `kind`, `content`,
`children`, `level`, `source_file`, and `attributes`.

The parser represents parent-child relationships
through nested `children` lists. These relationships
form the document hierarchy stored in `RawTree`.
The parser does not assign final element IDs or
`parent_id` values.

Common status values are:

- `ok`: parsing finished without a diagnostic that requires partial status.
- `partial_parse`: the parser kept the available tree but found a supported error or limitation.
- `empty_no_tex`: there were no TeX files to parse. The integrated pipeline creates an empty `RawTree` without calling `parse_structure()` for this input.
- `root_not_found`: the required main TeX file could not be found. When the bundle has no files, the integrated pipeline creates an empty `RawTree` without calling `parse_structure()`.

Diagnostics describe problems detected during
structural parsing. Each diagnostic contains a
code and a message, together with the source
file and line number when available.

These diagnostics help identify parsing issues,
but they do not always show whether the problem
comes from the LaTeX source or the parser itself.

```{mermaid}
flowchart TD
    A["Issue found during parsing or review"] --> B{"What caused it?"}
    B -->|"Broken LaTeX syntax"| C["Source LaTeX problem"]
    B -->|"Valid but unknown command"| D["Unsupported parser syntax"]
    B -->|"Wrong nodes or links"| E["Parser tree problem"]
    C --> F["Keep valid nodes and record diagnostic"]
    D --> F
    E --> G["Fix parser and run regression tests"]
```

These three causes are review categories, not
automatic classifications returned by
`parse_structure()`.

A diagnostic describes what the parser detected.
To identify the actual cause, the LaTeX source,
diagnostics, and resulting `RawTree` must be examined.

When the parser detects a recoverable parsing issue,
it marks the result as `partial_parse` and preserves
the valid content whenever possible.

If the parser produces incorrect nodes or
parent-child relationships, the problem is treated
as a parser bug and requires a code fix and
a regression test.

### Validation of the document hierarchy

Unit tests cover different LaTeX structures,
including nested headings, lists, display formulas,
figures, and incomplete environments. They also
check whether the parser can recover from supported
errors without losing the remaining valid structure.

The resulting `RawTree` can be checked for missing
roots, invalid child relationships, shared nodes,
and cycles. These checks help identify structural
problems, but they do not guarantee that all
LaTeX content has been parsed correctly.
