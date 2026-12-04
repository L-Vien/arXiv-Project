# Multi-File Gathering Module

## Root-file detection and compilation path

<!-- Find the file containing \documentclass; transitively resolve active \input/\include with relative paths and .tex extensions. -->

### Reading files safely
 
Before the module looks for any command in a file, it cleans the text in two ways. First, it removes comments: everything from a percent sign to the end of the line is dropped, except where the percent sign is escaped, and line numbers are preserved so that later messages can point to the right line. Second, it blanks out the contents of environments that LaTeX does not execute, namely verbatim, lstlisting and comment blocks. As a result, an include or a document-class declaration that only appears in a comment or in a code listing is treated as if it were not there.

Files are decoded as UTF-8 first, then Windows-1252, then Latin-1. The module never substitutes unreadable characters with a placeholder, because that would silently destroy accented characters. When a file is not valid UTF-8, an informational note records which encoding was used.

### Choosing the root file
 
The root file is the one that starts the document, recognisable by a document-class declaration. The module picks it in several steps:
 
1. It gathers every .tex file that declares a document class.
2. If some of them also contain the beginning of the document body, only those are kept.
3. If more than one candidate remains, it traces what each candidate includes and removes any candidate that is itself included by another one. This handles the common case of a standalone figure file that is also pulled into the main paper.
4. It also considers "outer wrappers": substantial files that end the document, contain titles, abstracts or sections, and include a file that declares the document class.
5. Finally, the remaining candidates are ranked by a score, and the highest score wins. If scores tie, the shallowest folder wins, and then the alphabetical order of the path decides, so the result never depends on the order in which the operating system lists files.
The score rewards signals that a file is the main paper and penalises signals that it is a side document:
 
| Signal | Effect on score |
|---|---|
| File is main.tex in the top-level folder | **+500** |
| Name contains words such as main, manuscript, paper, article, arxiv, final or draft | **+100** |
| Name contains words such as supplement, cover letter, response, rebuttal, template, checklist, preamble or figure | **−300** |
| File sits inside a folder named archive, backup, old or scratch | **−300** |
| Name contains the word old | **−100** |
| Name carries a revision number such as v3 or rev2 | **+ the number (at most 20)** |
| Number of section-level commands | **+5 each (at most 100)** |
| Has an abstract / a title / a bibliography command / an end-of-document marker | **+20 / +10 / +10 / +10** |
| File length | **+1 per 5,000 characters (at most 30)** |
| Depth of the folder | **−5 per level** |
 
If several candidates were competing, the module leaves a warning naming the winner. If the two best scores are identical, it adds a second warning saying that the choice is low-confidence, and this is treated as a sign that content may be wrong or missing.
 
### Fallback for old document formats
 
Some old arXiv papers do not use a LaTeX document class at all. If no ordinary root exists, the module looks for three narrow patterns: a disguised document-class command written with the csname trick, an AMS-TeX file (a document-style command together with a document or end-of-document marker), and a Plain TeX file (ending with the bye command). A file found this way is accepted as the root, but the module records a warning and marks the whole result as only partially parsed, since the rest of the pipeline cannot be certain it understands these formats.
 
### Following the includes
 
Starting from the root, the module reads the file from top to bottom and, whenever it meets an include command, it jumps into that file before continuing. This is a depth-first walk, so the files come out in the same order in which a reader would meet their text. Three kinds of include are understood: the braced input command, the braced include command, and the Plain TeX form where the file name follows input without braces.
 
To find the target file, the module imitates LaTeX. It looks first in the folder of the root file (because LaTeX resolves relative paths from the folder where compilation happens), then in the folder of the file that contains the include, and finally in the top of the source folder. For each folder it first tries the name with ".tex" added and only then the bare name. If nothing matches, it tries again while ignoring upper and lower case, since an author on macOS or Windows may have written "Intro" for a file called intro.tex. The path stored in the output always uses the real spelling found on disk.
 
Some authors store folder names in simple macros, for example defining a macro for "sections" and writing the include as that macro followed by "/method". The module remembers such definitions as it reads, but only when the value is a plain relative path. It then substitutes them into later include targets. Anything more complicated, such as macros with arguments, is not expanded.
 
Some targets are deliberately left alone. An include whose name still contains a macro, a parameter sign or a dollar sign is dynamic and cannot be resolved by reading text, so it is skipped with an informational note. An include of an image, style file, class file, data file or auxiliary file is not TeX source and is also skipped with a note. Includes of bibliography files are not reported here because the bibliography step handles them next. A handful of inputs, such as epsf, glyphtounicode, xy and tikz style files, normally come from the TeX installation rather than from the author's archive, so if they are missing the module only notes it and does not consider the paper incomplete.
 
### Collecting the bibliography
 
Bibliography files follow the same principle as source files: they are collected only when the paper actually uses them. The module looks for the following references:
 
- The standard bibliography command, which lists one or more .bib names (a placeholder for the job name is replaced by the root file's name).
- The biblatex resource commands, which name a .bib file directly.
- A direct input of a .bib or .bbl file.
- The root file's own .bbl file, which BibTeX generates and LaTeX reads automatically whenever a bibliography command or a print-bibliography command is present.
Targets that are remote addresses or contain dynamic parts are skipped with a note, and targets that try to leave the source folder are refused with a warning.
 
There is one deliberate exception for incomplete archives. Sometimes the declaration that connects a bibliography file to the paper is missing, even though the paper clearly cites works. If no declared bibliography was found, but the text contains real citation commands, the module collects all local .bib and .bbl files in alphabetical order and records an informational note. A request to cite everything does not count as evidence, since it does not point to a specific missing file.

## Comments, redundant files, cycles, and missing paths

<!-- Explain why commented includes and unreachable files are ignored and how errors/cycles are diagnosed. -->

### Why commented includes are ignored
 
LaTeX never reads a commented line, so an include that has been commented out is not part of the compilation path. The same is true for includes placed inside verbatim, listing or comment blocks, where the text is only displayed or skipped. Because the module cleans the text before it looks for commands, these includes never get followed and never produce a warning. This avoids pulling an old, discarded section into the output and avoids false alarms about files that the author deliberately removed.
 
### Why unreachable files are ignored
 
Only files that can be reached from the root through active includes are collected, together with the bibliography files that the paper references. Everything else in the archive is dropped: unused sections, notes, backups, spare .bib files, and supplementary documents that have their own document class. This mirrors what LaTeX itself does, since it would never open those files. Another root candidate that lost the selection is not collected either; it is only mentioned by name in the warning about multiple candidates.
 
### Include cycles
 
If file A includes file B and B includes A again (directly or through a longer chain), a naive walk would never end. The module keeps track of the chain of files it is currently inside. When an include would lead back to a file already in that chain, it stops following that include, records a warning showing the whole loop, and carries on with the rest of the document. A file that is included in several places without forming a loop is simply read once, at its first appearance, and not repeated.
 
### Missing and forbidden paths
 
When an include target cannot be found, the module records a warning that names the target, the file that contains it and the line number, then continues with the remaining includes. The same happens for a missing bibliography file. An include that is an absolute path, or one that would lead outside the source folder, is refused and also recorded as a warning. When a file exists but cannot be read, the problem is recorded as an error. If the root file itself cannot be read, there is nothing to gather, so the whole result is reported as an error and no files are returned.
 
### Diagnostic reference
 
Each note has a severity and a code. Notes marked in the last column are the ones that mean content may have been lost, and any one of them makes the final status "partial parse".
 
| Code | Severity | Meaning | Loses content? |
|---|---|---|---|
| **MISSING_INCLUDE** | warning | An included source file was not found | Yes |
| **FILE_READ_ERROR** | error | An included file exists but cannot be read | Yes |
| **PATH_TRAVERSAL** | warning | An include is absolute or leaves the source folder and was refused | Yes |
| **BIB_FILE_READ_ERROR** | warning | A referenced bibliography file cannot be read | Yes |
| **BIB_PATH_TRAVERSAL** | warning | A bibliography target leaves the source folder | Yes |
| **ROOT_SELECTION_LOW_CONFIDENCE** | warning | The best root candidates have equal scores | Yes |
| **MISSING_BIB_FILE** | warning or info | A referenced bibliography file is missing. It is a warning if no bibliography file was found at all, and only info if others were found | Only when it is a warning |
| **MISSING_SUPPORT_INCLUDE** | info | A missing input that normally comes from the TeX installation | No |
| **NONSTANDARD_TEX_ROOT** | warning | The root was found through the old-format fallback | Result is forced to partial parse |
| **MULTIPLE_ROOTS** | warning | Several root candidates existed; the chosen one is named | No |
| **ROOT_AMBIGUITY_RESOLVED** | info | Several files declared a document class and one was chosen | No |
| **ROOT_WRAPPER_SELECTED** | info | An outer wrapper file was chosen as the root | No |
| **INCLUDE_CYCLE** | warning | A loop of includes was detected and cut | No |
| **INCLUDE_SKIPPED_DYNAMIC** | info | The include target contains unexpanded macros | No |
| **NON_TEX_INCLUDE_SKIPPED** | info | The include target is not TeX source | No |
| **BIB_RESOURCE_SKIPPED** | info | A bibliography target is remote or dynamic | No |
| **UNDECLARED_BIB_RESOURCE_FALLBACK** | info | Local bibliography files were taken because citations exist | No |
| **ENCODING_FALLBACK** | info | A file was not valid UTF-8 | No |
| **ROOT_CANDIDATE_READ_ERROR** | error | A candidate file could not be read while looking for the root | Result is an error if no root is found |
| **ROOT_READ_ERROR** | error | The chosen root could not be read | Result is an error |
| **SOURCE_DIR_NOT_FOUND** | error | The source folder does not exist | Result is an error |
| **ROOT_NOT_FOUND** | warning | No root of any supported kind exists | Result is "root not found" |

## SourceBundle output and examples

<!-- Show ordered source files, root_file, status, and diagnostics; a generated example table is optional. -->

### What the module returns
 
The result is a single bundle describing one arXiv version. It holds the arXiv identifier and version number, an overall status, the path of the root file relative to the source folder, the list of gathered files, and the list of diagnostic notes.
 
The gathered files come in a fixed order. The root is first, followed by the included source files in the order in which the text of the paper reads. After all of the TeX files come the bibliography files. Each file carries its relative path, its full text, and a sequence number that runs continuously from 0 without gaps, so a later stage can reassemble the paper simply by reading the files in that order. The notes appear in the order in which they were produced: first those about choosing the root, then those from following includes, and last those about bibliographies.
 
### Meaning of the status
 
| Status | When it is used |
|---|---|
| **ok** | A root was found and none of the notes indicates lost content |
| **partial_parse** | A root was found, but at least one note indicates missing content, or the root came from the old-format fallback |
| **empty_no_tex** | The folder contains no .tex file at all |
| **root_not_found** | There are .tex files, but none can be recognised as a document start |
| **error** | The folder is missing, or a file needed to find or start from the root could not be read |
 
### Worked example
 
Imagine an archive laid out like this:
 
```
paper/
├── main.tex
├── intro.tex
├── sections/
│   └── method.tex
├── appendix.tex
├── notes_old.tex
├── supplement.tex
├── refs.bib
├── unused.bib
└── main.bbl
```
 
Suppose main.tex includes intro, sections/method and appendix, plus a section that does not exist in the archive, has a commented-out include of a draft introduction, and ends with a bibliography command naming refs. Suppose also that sections/method.tex includes a further file that is missing, and that supplement.tex has its own document class.
 
The module first finds two root candidates, main.tex and supplement.tex. It prefers main.tex because it is the top-level main file, whereas the supplement is penalised for its name, and it records a warning about multiple roots. It then reads main.tex from the top, follows the three existing includes in order, skips the commented-out include without comment, and records a warning for the missing section. Inside sections/method.tex it records a second warning for the missing file. At the end it collects refs.bib because the bibliography command names it, and main.bbl because a bibliography command is present. It leaves out notes_old.tex, supplement.tex and unused.bib, because nothing in the paper leads to them.
 
The resulting bundle is:
 
| Order | File | Why it is included |
|---|---|---|
| 0 | `main.tex` | Selected root |
| 1 | `intro.tex` | First include in the root |
| 2 | `sections/method.tex` | Second include in the root |
| 3 | `appendix.tex` | Include of the appendix |
| 4 | `refs.bib` | Named by the bibliography command |
| 5 | `main.bbl` | Generated bibliography of the root |
 
The status is **partial_parse**, because two missing includes mean that some text of the paper could not be gathered. Had every include been found, only informational notes and the multiple-roots warning would remain, and the status would be **ok**.