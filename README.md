# S-NLP research group website

This is a static GitHub Pages site. Open `index.html` locally or run `python3 -m http.server 8000` from the repository root and visit <http://localhost:8000>. No Node.js, Google API key or Codex session is needed.

## Publish new papers

1. Edit the first tab of the group workbook. Add one row per venue appearance using the format below. Save the sheet.
2. From the repository root on an up-to-date checkout of `main`, install the Excel reader once. Use Python 3.9 or newer. On Windows, use `py` in place of `python3`.

   ```sh
   python3 -m pip install "openpyxl>=3.1,<4"
   ```

3. Copy the Google Sheets sharing URL. Replace the quoted example with the actual URL, keeping the quotes. The script downloads the Excel export into memory and reads the first tab. It never edits Google Sheets.

   ```sh
   python3 tools/import_publications.py "https://docs.google.com/spreadsheets/d/SHEET_ID/edit"
   ```

   For a private sheet or a failed download, use **File → Download → Microsoft Excel (.xlsx)**. Save it outside the public repository. Run this alternative command with the downloaded file.

   ```sh
   python3 tools/import_publications.py "/path/to/group-workbook.xlsx"
   ```

4. Review the row warnings, totals and `git diff --stat`. Open the homepage and click the latest year. Check the new titles, authors, links and ranks in the archive. Correct mistakes in the sheet and repeat the import. To verify without writing files, repeat the command with `--check`. Exit codes are 0 for up to date, 1 for pending changes and 2 for an input or validation error.
5. Stage the generated files, inspect the staged diff, then publish. GitHub Pages deploys from `main`. Changes to the spreadsheet alone do not trigger a deployment.

   ```sh
   git add assets/publications.js assets/bibtex.js assets/paper-search.js tools/catalogue-edits.json tools/paper-notes.json tools/research.json tools/publication-coverage.csv papers/ research/ sitemap.xml *.html
   git diff --cached --stat
   git commit -m "Refresh S-NLP publications"
   git push origin main
   ```

## Worksheet format

The first row holds the headers. Order, capitalization and extra spaces in headers do not matter. Extra columns are ignored. Use `--sheet "publications"` to select a tab explicitly if the tabs move. A missing or duplicate recognized header that prevents correct mapping stops the build.

| Required header | Example | How the site uses it |
| --- | --- | --- |
| Type | Conference | Conference, Workshop and Journal count as papers. Edited volumes, monographs, books and theses are separate. Blank defaults to Conference with a warning. |
| Year | 2027 | Four-digit publication year. This value wins if a citation mentions another year. Check the warning before publishing. |
| Rank | A* | Blank and dash become Unranked. Other labels are preserved. |
| Short | ACL | Venue abbreviation. Keep it consistent across duplicate rows. |
| Bibliographical information | A. Author and B. Author (2027): An example paper. In Proceedings of ACL. | Full public citation. Put an ordinary hyperlink on this cell or supply a URL column. |

Optional columns

- `Title` and `Authors` override the parsed fields. Use them when a title contains an internal period followed by a space or the citation has unusual punctuation. If the citation lacks a parenthesized year, supply both fields as well as the full citation.
- `URL` accepts a plain HTTP or HTTPS link and takes precedence over the cell hyperlink. Exported formulas may lack cached values. Use plain values for reliable imports.
- `Topic` takes labels separated by `|`. These labels are searchable keywords. The area and topic displayed on each paper come from Findings. The importer retains the older keyword groups solely for saved filter URLs.
- Add the optional columns described under [Writing publication summaries](#writing-publication-summaries) to supply text for a paper’s permanent page.

Rows with no year, missing citations or incomplete author/title information are skipped with row numbers. Leave Year blank for drafts. A complete citation with a valid Year is public on import, regardless of other status columns. Matching normalized title, year and venue count once, keeping the first row. When Short is blank the citation distinguishes appearances.

## What gets rebuilt

- `assets/publications.js` drives archive cards, filters, sorting, search, totals and rank counts. Edit the spreadsheet instead of editing this file.
- The homepage has both HTML bars and a live JavaScript chart. Both start in 2019 and end at the latest paper year. The first complete 2027 paper creates a clickable 2027 bar automatically. Placeholder rows and edited volumes do not create bars. Gaps between years show zero. Earlier papers remain in the archive.
- The importer refreshes cache versions on all pages loading the catalogue. It regenerates `tools/publication-coverage.csv` with links, text sources and visual sources.
- Maintain Top papers rankings, Findings, alumni references, biographies and event descriptions separately. New papers appear in the archive without waiting for an editor to write a summary.

## Writing publication summaries

Use the following optional worksheet columns for a new paper. Enter plain text. Check the results against the paper itself.

| Column | What to include |
| --- | --- |
| Contribution | Explain the problem and what the authors did in one or two sentences. |
| Research impact | State a specific result, comparison or limitation. Include the evaluation setting when reporting numbers. |
| Potential application | Give one concrete example. Use “could” for a proposed use. |
| Abstract | Paste the complete abstract of the corresponding edition. Leave it blank if the text is unavailable. |
| Abstract source | Paste the HTTP or HTTPS URL of the abstract. The paper link is the default. Use the arXiv URL for a preprint so readers can identify the version. |
| Figure caption | Tell readers what to look for in the existing preview figure. |

For corrections kept in the repository, edit `tools/paper-notes.json`. Each key is the permanent filename without the directory or extension. The fields above map to `contribution`, `impact`, `application`, `abstract`, `source` and `caption`. Nonempty worksheet cells override the corresponding fields during that import. Keep these columns in future exports or save the text in the JSON file. The build works offline and warns with `Needs paper summary` and the filename stem if the summary is missing.

For a featured paper, the `highlight` field points to the article ID in `top-papers*.html`. Edit the three paragraphs, citation count and paired figures there to update both pages together. Add the abstract separately. For other papers, the first figure comes from the archive preview. To add a second, follow the `companion` example in `2026-drift-inspector` and commit the image too. Rebuild after any changes and check the generated page under `papers/`.

## Publication URLs and search metadata

Click a record’s title or year to open its permanent page. The importer writes a static HTML file under `papers/` for each record and adds links for visitors without JavaScript. Keep the existing `assets/publications.js` in the checkout when importing. It preserves assigned filenames across row reordering and new additions. The importer reuses an existing filename for a citation correction when the year, venue and title identify a unique record.

For title, venue or year corrections, set the optional `Permalink` column to the previous filename without `papers/` or `.html` before importing. Use lowercase letters, digits and hyphens. Check the original and updated records before using `--allow-removals`. The importer leaves retired files on disk to protect published links. Review any retired page separately if it needs a redirect or removal.

`tools/publication_pages.py` generates page descriptions, canonical URLs, Open Graph tags, JSON-LD and scholarly citation tags. The sitemap lists the main pages and one canonical page per publication when multiple archive appearances share an official BibTeX source. `robots.txt` points crawlers to the sitemap. If the domain changes, update `BASE` and `robots.txt`, then rerun the importer.

## Publication discovery

A title on Publications, Findings or Top papers opens the permanent S-NLP page. The archive also offers an **Original paper** link. If the external link is a preprint, workshop presentation or another edition, retain that description. Keep the underlying publication URL in the workbook and in the Findings reading list. On import, the builder preserves it in `data-source` and uses it to classify the paper even when the displayed link points to a local page. To correct an imported link, update its `data-source` and its catalogue URL together. For a new item, use the plain external link shown under Maintaining Findings.

The archive also has a [static index](https://s-nlp.github.io/publication-index.html) and a separate search file, `assets/paper-search.js`. It includes contributions, method aliases, abstracts and publication identifiers. Only the search page loads the complete text. The homepage, Resources and Findings use the smaller catalogue.

The `tools/paper-notes.json` fields below are optional. Identify a paper by its permanent filename stem and a resource by its article ID.

- `method` supplies the method or dataset name. `aliases` adds spellings or acronyms for search. The workbook columns **Method** and **Aliases** take precedence when filled.
- `related` is an ordered list of paper filename stems. By default the builder uses the paper’s specific Findings subtopic. It omits matching titles and URLs, shows up to three suggestions and uses each paper’s contribution to explain its relevance. Use an empty list to suppress suggestions when a topic has no natural follow-up.
- `published` links an earlier appearance to a reviewed publication. Never assign a later abstract, DOI or BibTeX to the earlier venue solely because the title matches.
- `doi` records a separately verified DOI when the original export omits it. This adds a citation tag without rewriting the verified BibTeX.
- The builder matches resource cards by their original paper URL and copies direct tool, dataset and demo links. Use `resourcePaper` for an alternate URL on the resource card, `implementation` to reference another paper’s tool, `links` for additional named URLs and `citeAs` to distinguish a toolkit, task, benchmark or dataset. An optional `dataset` array supplies the Hugging Face dataset ID and configuration for a Python example. Test it against an actual training row.
- `aclCopy` identifies an unchanged PDF licensed by the Association for Computational Linguistics under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The 13 copies included in this release are attributed on their individual paper pages. Check the paper’s own copyright notice and [Anthology terms](https://aclanthology.org/) before adding a file. Place the original beside the HTML page under the same stem, with extension `.pdf`. Save its exact ACL Anthology PDF URL as `source` and the file’s SHA-256 digest as `sha256`. The importer checks both before emitting a local `citation_pdf_url`. For external papers use ordinary links. The [Scholar guidelines](https://scholar.google.com/intl/en/scholar/inclusion.html) require the PDF metadata link to point to the same subdirectory.

### Research guides

Each key in `tools/research.json` is a Findings topic ID. Keep its `path` stable. The builder writes `research/<path>.html`, updates the sitemap and adds a comparison link in Findings. Specify the introduction, evaluation advice, three column headings and rows. Each row gives the source paper stem or external study URL, name, evidence and interpretation. Clearly distinguish measurements from different evaluations. Optional `citations` describe what each paper supports, and `example` selects a paper’s first figure. The reading list follows the same reviewed assignments as the archive. Add new comparisons deliberately after reading the study. Avoid editing generated pages by hand.

### Keeping repository and dataset citations consistent

After rebuilding the website, export a Markdown section for a project README or Hugging Face card. These examples use the archival BRIGHTER citation and the ICML publication of RAUQ.

```sh
python3 tools/project_citations.py 2025-brighter
python3 tools/project_citations.py 2026-efficient-hallucination-detection-for-llms-using-uncertainty-aware
```

The exporter checks the public page against the catalogue and reports the citation source. The BRIGHTER data and SemEval evaluation have different citations, as do the LM-Polygraph toolkit and benchmark. Choose the appropriate reference on Resources. In an implementation table, retain attribution to the specific method.

To update the preferred paper in a project’s existing CFF 1.2 file, install PyYAML and save the proposed file separately for review.

```sh
python3 -m pip install PyYAML
python3 tools/project_citations.py 2025-brighter --cff /path/to/project/CITATION.cff > proposed.cff
```

This preserves the project metadata and sets the preferred citation from a reviewed ACL Anthology or DBLP entry. Check author name order and formatting before publishing. The commands leave the other repository unchanged. Review generated citations when a venue publishes a final version or a verified export replaces a provisional citation.

## Maintaining BibTeX

Every import builds a copyable BibTeX entry for each record, including new rows. The archive button, copy confirmation and permanent page identify the source. Reviewed ACL Anthology and DBLP exports in `assets/bibtex.js` take priority and are copied verbatim. The import runs offline.

### When a paper has no reviewed export

The importer generates an entry using the title, authors or editors, year, publication type, short venue and available workbook link. The key is `snlp-` followed by the permanent filename without `.html`. Non-archival presentations use `@misc`. Check the result under **View BibTeX** on the paper page.

To supply a full proceedings title, pages or other confirmed details, find the paper's filename under `papers/`. Add an object under `citationFields` in `tools/catalogue-edits.json` keyed by that filename without `.html`. Use lowercase BibTeX field names and plain text strings, with `--` between page numbers and ` and ` between authors. The ICML 2026 entries show how to include page ranges and links from [PMLR](https://proceedings.mlr.press/v306/). Leave out unconfirmed fields. Include the exact edition's URL and DOI in the object if available. When an object is present, the importer skips the workbook link, which may point to a different edition.

Rerun the import and inspect the result. Review any field overrides when correcting a citation. For a venue correction that must survive future imports, the `venues` section records the old and new venue names and the existing permalink. Keep the corresponding preview key in `assets/paper-previews.js` in sync.

### Adding an ACL Anthology or DBLP export

Check the exact edition. A newer journal article, a workshop version and an arXiv preprint can share a title.

1. Import the workbook first. Find the publication filename under `papers/` or follow the year link in Publications. Take the filename without `.html`.
2. Find the exact edition on ACL Anthology or DBLP. Use the direct Anthology `.bib` link. For a DBLP record at `https://dblp.org/rec/KEY`, use `https://api.dblp.org/v1/rec/KEY.bib`. For older Anthology records with only an embedded citation, use `https://aclanthology.org/ID/#citeBibtex`.
3. Preview the source alongside the catalogue citation. Either example below prints an existing record without changing files.

   ```sh
   python3 tools/bibtex.py 2026-drift-inspector https://aclanthology.org/2026.emnlp-demos.13.bib
   python3 tools/bibtex.py 2026-factowl https://api.dblp.org/v1/rec/conf/sigir/SakhovskiySMKTP26.bib
   ```

4. Check the authors, title, venue, year and DOI where available. Leave uncertain matches out. To save a verified export, repeat the corresponding command with `--save`. The script checks the provider, record ID and required fields. The editor decides whether it is the right edition.
5. Rerun the workbook import. Check the page and click BibTeX in Publications. If clipboard access is unavailable the site opens a selected text box. The detail page also provides the source link and full text.

A change to the catalogue citation or saved export triggers `Review outdated BibTeX` on rebuild. The site then uses a generated citation until you review and save the export again. Keep the original export intact even if the group uses an event year and DBLP uses the volume’s publication year. The detail page explains year differences.

## Maintaining Findings

Each topic in `findings.html` has an article ID, a link from the research index and an expandable reading list. The research index supplies the area headings and topic names. Its links connect each heading to the corresponding article. The reading lists assign papers to these topics by publication URL. The importer uses the same URL as the publication card, including a preview link where one exists. Publications uses these assignments for the two filters, area sorting and links back to Findings. The Resources area filter looks up the same topic IDs.

1. Run the normal import. Look for `Needs Findings assignment` and `Findings reference absent from archive`. The last two columns of `tools/publication-coverage.csv` identify the article ID and subtopic for every mapped record. An empty assignment is expected for a thesis or edited volume.
2. Read the paper’s research question, method and evaluation. Choose the most specific applicable subtopic. For instance, an image generation benchmark that draws its prompts from WordNet belongs with image generation. Add a link from the taxonomy prose if it helps readers.
3. Inside the article’s `<details class="reading">`, add a list item beneath the appropriate `<h4>`. Use the publication URL from the coverage report. Escape special HTML characters. Update the number in the summary to match the number of list items. Add a short, sourced finding to the prose when the result changes or extends the story.

   ```html
   <li><a href="https://example.org/paper">Published title</a> <small>2027 · ACL</small></li>
   ```

4. Give each paper one primary placement. Repeated appearances sharing a URL use the same item. Two venue versions can share one item with a second link in its `<small>` element. Keep cross-references, preprints outside the catalogue and background reading outside the expandable list. For work published before April 2019, append `<span class="history">Before S-NLP</span>` inside the list item.
5. Rerun the importer and check the coverage report before committing. A new archive paper can appear while its editorial placement is pending. The importer warns about unmatched links and stops on duplicate assignments, invalid link formats, broken internal anchors or inconsistent list counts. It checks the stored URLs offline and does not check remote site availability.

Keep existing IDs stable. When adding a topic, include its article and exactly one index link under the appropriate area heading. Link the article back to its archive results with `publications.html?finding=ARTICLE_ID#matches`. The mobile selector and search index follow the research index automatically. The homepage links to three selected research guides. Update those links and any corresponding resource links if you rename a topic.

## Maintaining Resources

Edit `resources.html` to add or update a project. Copy a resource article, choose a unique, stable ID and list all applicable types in `data-types` using space-separated values from `Dataset`, `Model` and `Software`. Check the paper and each release link. Use a public project page or repository when a hosted demo has retired. The featured demo sits above the filterable library.

Link the project’s `resource-topic` to the corresponding `findings.html#ARTICLE_ID`. Add a return link to `resources.html#PROJECT_ID` in the article’s `topic-links`. Test both directions, the area selector and each resource type. The library remains readable with JavaScript disabled.

## Corrections and previews

The importer stops before writing if an existing year, venue, title or citation disappears or changes. Check for a partial export, an incorrect tab, or a parsing problem. For an intentional correction, review the listed records and use `--allow-removals --check` first. Then rerun with `--allow-removals` to apply it. Never use this option to bypass an unexplained drop in counts.

`assets/paper-previews.js` holds curated links, excerpts and illustrations. Keys are compact JSON arrays of year, venue, title and full citation, matching `JSON.stringify([year, venue, title, citation])`. Update the matching key when correcting these fields. Unmatched keys are reported and retained. A nonempty curated URL wins over the workbook URL. Store illustrations in `assets/figures`. Rerun the importer after preview edits and include the edited previews and images in the commit.

## Offline debugging

The file `tools/catalogue-edits.json` holds publication-title corrections and eight archival papers verified against the ACL Anthology and Dialogue proceedings. The supplement keeps them available when rebuilding from an older workbook. A matching title or URL in the workbook takes precedence. Give those rows the correct venue ranks in the workbook when available. If a replacement citation changes a preview key, follow the correction procedure above. The importer classifies the TextGraphs-17 proceedings as a volume.

Run the regression tests from the repository root. They create a temporary site, import a historical workbook, simulate a new year, and check duplicates, malformed inputs, removal protection, coverage and repeatability. They do not change your checkout.

```sh
python3 -B tools/test_import_publications.py
```

`tools/fixtures/publications.xlsx` is a sanitized first-tab snapshot from 14 December 2026. It retains the published citations, links and original row positions. Planning text and the misplaced citation are replaced with examples, duplicate citations use the published wording, and unrelated worksheets and metadata are omitted. Keep the original workbook private. The fixture is for debugging only. It will fall behind the live archive as papers are added.

The original sheet yielded 268 entries. With the verified supplement and the TextGraphs correction, the fixture yields 276 entries (254 paper appearances and 22 volumes or theses), including 46 papers in 2026. Findings groups multiple appearances by publication link. The homepage counts venue appearances. At that snapshot rows 52 and 113 repeat earlier appearances. Rows 85, 95 and 96 use Year 2025 but cite 2024. Row 107 has a citation in Short, so the importer uses SIGIR for BALI. Row 112 has no Type and defaults to Conference. Correct these in the source when appropriate. Row numbers may shift as the sheet changes.
