# StrictDoc Low-Level Requirements Specification (L3)

**Grammar**: strictdoc_22_l3_low_level_requirements.gra.md \
**Version**: Git commit: @GIT_VERSION, Git branch: @GIT_BRANCH \
**Date**: @GIT_COMMIT_DATETIME \
**Prefix**: SDOC-LLR- \
**Enable MID**: True

**Type**: TEXT \
**MID**: 1ea652f0284940b6913a0a224492759f

The level 3 low-level requirements specification of StrictDoc (L3/LLR) is
derived from StrictDoc's L2 high-level (L2/HLR) requirements specification. The
purpose of L3/LLR is to provide the lowest-level requirements from which
StrictDoc's source code can be directly implemented without further information.

It is at the L3 level that the StrictDoc requirements are specified for the
actual software implementers, including both the StrictDoc developers and AI
agents such as Codex. At the same time, the L2/HLR requirements provide the
framework for the WHAT and WHY of the implementation instructions that are
specified by this L3/LLR.

NOTE: This specification level is under construction. Many L2/HLR requirements
will be gradually moved to be here at the L3/HLR level.

## Markdown text markup

**Type**: SECTION \
**MID**: 408105d13e234f8aa73d017404eb5349

### Read Markdown markup

**MID**: 34246811634c493dbc771ae4c8bc3b14 \
**UID**: SDOC-LLR-183 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-202`

**Statement**: StrictDoc shall support reading Markdown files into in-memory SDoc documents.

### Write Markdown markup

**MID**: 476d094833ac4b02af1d72ad27710b36 \
**UID**: SDOC-LLR-197 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-202`

**Statement**: StrictDoc shall support writing in-memory SDoc documents to Markdown files.

### Markdown files discovery

**MID**: bc3b1411634c493dbc771ae4c8bc3b14 \
**UID**: SDOC-LLR-192 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-202`
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-115`

**Statement**: StrictDoc shall discover Markdown files `*.md` and `*.markdown` using the
same mechanism as used for SDoc files.

### Identical Markdown content by import/export roundtrip

**MID**: 245378eed60245378de2e099facd196d \
**UID**: SDOC-LLR-196 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**:

StrictDoc shall ensure that identical Markdown content is produced every time
StrictDoc reads a Markdown file and then writes it to another Markdown file.

The following aspects shall additionally apply:

- For MVP, line-endings should support both LF (Linux/macOS-style) and CRLF
  (Windows-style).
- The `export --formats=markdown` shall work for any format readable by
  StrictDoc, including Markdown itself, SDoc, RDF (future growth), ReqIF, etc.

NOTE: The write-back to Markdown file must happen through proper AST
serialization, not just by giving back the original read Markdown source.

Exceptions:

Edge cases related to handling non-default input formats are postponed after the
Markdown MVP is implemented. For example:

- Markdown reader encounters content format #3 (implicit field; see the Markdown
  Specification in spec/Markdown.md), but writer always emits #1/#2 for content
  via [LINK: SDOC-LLR-198]. In this case the content will not be identical, but
  it is accepted for an MVP implementation.

**Rationale**: A consistent import/export roundtrip implementation and testing reduces the risk
of the Markdown bi-directional import/export corruption.

### One Markdown file — One SDoc document

**MID**: 54321111634c493dbc771ae4c8bc3b14 \
**UID**: SDOC-LLR-189 \
**Status**: Active

**Statement**: StrictDoc shall parse Markdown files using the "one Markdown file — one SDoc
document" principle.

### Reading rules — Default grammar for MVP

**MID**: 11133111634c493dbc771ae4c8bc3b14 \
**UID**: SDOC-LLR-190 \
**Status**: Active

**Statement**:

When a parsing Markdown file, StrictDoc shall generate an SDoc document using
the default SDoc grammar according to the following rules:

- The only supported node for MVP shall be REQUIREMENT, TEXT and SECTION nodes
  with no other nodes supported.
- A valid SDoc node shall be recognized as REQUIREMENT. The Markdown's node
  title becomes the REQUIREMENT node's TITLE.
- If a Markdown node cannot be recognized as a valid SDoc node, the node shall
  recognize the said Markdown node's title as a SECTION node with a TITLE field
  set to the title and the node's body as a regular (non-normative) TEXT SDoc
  node, not as a normative SDoc node. The TEXT node's statement shall contain
  the Markdown node's body.
- All field names shall be capitalized when created to SDoc field objects. For
  example, `Statement` becomes `STATEMENT`. At the same time, the original
  field names must be written to the document's grammar as-is. For example, a
  `**Rationale**:` becomes `RATIONALE` in the SDoc field name and
  `Rationale` in the human title.
- StrictDoc shall defer the validation of MID/UID uniqueness across nodes to the
  TraceabilityIndexBuilder class.
- If a given field name appears more than once in a node, StrictDoc shall raise
  a StrictDocSemanticError.
- If a node is otherwise invalid and also has duplicate fields, the parser shall
  treat this node as SECTION and TEXT without raising errors.
- All SDoc node fields, REQUIREMENT/TEXT/SECTION, must store all field values'
  Markdown content verbatim, without any pre-processing. This includes
  preserving original whitespace/line endings exactly.

### Writing rules — Default grammar for MVP

**MID**: c144739494ad4f75b65b9286248005eb \
**UID**: SDOC-LLR-198 \
**Status**: Active

**Statement**:

When writing an SDoc document to a markdown file, StrictDoc shall generate the
Markdown markup according to the following rules:

- The meta fields shall be written:
  - Using the format #2 for new documents not coming from file system (using backslashes for all meta-field lines but last one).
  - Using the format that was auto-detected during reading a Markdown file in case the file is already on the disk and follows a certain convention. The detection shall be detected at a file level and memorized individually by each SDoc document.
- The content fields shall be written using formats #1 (Explicit field name) for
  single-paragraph fields and #2 (Explicit field name with a line break) for
  multi-paragraph fields. A multi-paragraph field is one that results in
  multiple markdown paragraphs/blocks each separated visually by a full empty
  line.
- StrictDoc shall write the SDoc fields as Markdown fields based on SDoc human
  title as recorded in the document grammar element field human title. If a
  human title is missing in the grammar, the field name shall be used.
- All fields shall be printed in the same order like they are stored in an SDoc
  node. Meta vs content decision shall be based on a standard
  SDocNode/GrammarElement decision for multiline index.
- The node level shall be used for defining the Markdown node level. The
  document title becomes the top-level section level 1. SDoc node level 1
  becomes `##`, level 2 becomes `###`, etc.

### Robust Markdown backend

**MID**: 987111ede0f2477181bfc7667684df59 \
**UID**: SDOC-LLR-187 \
**Status**: Active

**Statement**: StrictDoc shall employ a well-maintained Markdown library with Python support.

## HTML2PDF export

**Type**: SECTION \
**MID**: 65cfed23d9bb404cad88dadc95feb0d1

### Use of html2pdf4doc

**MID**: 95f0e0198d8446a38eb1c7fc0f409522 \
**UID**: SDOC-LLR-203

**Statement**:

StrictDoc shall export HTML documents using html2pdf4doc library with the
following document types supported already:

- StrictDoc's main DOC document type/screen.

**Rationale**: html2pdf4doc is part of the StrictDoc project that is developed by the core
team. It allows printing PDF pages directly from StrictDoc HTML and gives the
developers a full control over the printing mechanics.

### Use of PyPDF for PDF postprocessing

**MID**: 335b11da872245c0bf09c82d5909db0e \
**UID**: SDOC-LLR-204 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-203`

**Statement**:

StrictDoc shall employ the PyPDF library for the following tasks:

- Rewriting all StrictDoc's LINK/ANCHOR to documents of the same project tree
  into the PDF anchors.

**Rationale**: The extra processing with PyPDF is needed because there are limitations of what
developers can do when printing HTML to PDF with html2pdf4doc based on Google
Chrome Driver.

### Cross-linking PDF documents from one project tree

**MID**: 272338e1e8f244eca573348660464b09 \
**UID**: SDOC-LLR-205 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-203`

**Statement**:

When exporting HTML documents to PDF, StrictDoc shall rewrite all LINK/ANCHOR to
documents of the same project tree into the PDF document links/anchors according
to the following rule:

- The Chrome Driver resolves the relative links to other documents with full
  paths, e.g.,
  `file:///<full-path-to-another-SDoc-document>-PDF.html#<anchor>`.
- The PDF postprocessing step shall convert these absolute ```file:///...` links to just relative paths: ``<relative-path-to-another-SDoc-document>.pdf```
  without the leading slash character.
- If one PDF is in a nested folder compared to another PDF, the link to this PDF
  anchor shall have relative `../` path components.

**Rationale**: Allows a reader to navigate between PDF documents of the same project as
requested by the parent requirement.

**Comment**: The PDF cross-document linking is supported by the PDF format natively but is
known to not work in all PDF viewers. For example, it is known to work well in
Linux PDF viewers, but not macOS Preview viewer.

## Command-line interface

**Type**: SECTION \
**MID**: 6b53bbdf370f49bba360f176d607d50c

### "new" command

**Type**: SECTION \
**MID**: 0a3dd77d161b443c88842a53d313eb0a

#### Create initial StrictDoc project

**MID**: 91644890fd304d86b2d756c5b1d8c9e8 \
**UID**: SDOC-LLR-208 \
**Status**: Active

**Statement**:

The "new" StrictDoc CLI command shall generate a documentation skeleton that
consists of the following artifacts in the provided input directory:

- `docs/` folder with the following content:
  - `high_level_requirements.md` that contains a dummy document with a requirement prefix `HLR-` and one high-level requirement with identifier `HLR-1`.
  - `low_level_requirements.md` that contains a dummy document with a requirement prefix `LLR-` and one low-level requirement with identifier `LLR-1` that has a Parent relation to the requirement `HLR-1`.
- `strictdoc_config.py` that is configured to read `.md` documents from the
  `docs/` folder.
- All documents must be configured with `ENABLE_MID: True`. All nodes must
  have valid unique MID identifiers.
- At the end of the execution, the `new` command shall print the instructions
  for running: 1) StrictDoc's static HTML export and 2) web server.

Example of the "new" command usage:

```bash
strictdoc new .
```

## Project config

**Type**: SECTION \
**MID**: eb0685f50def4479b361cc475d4bd795

### ProjectConfig

**Type**: SECTION \
**MID**: 17ee741a300748f2989cd85d0638906c

#### Config rule for custom node prefix

**MID**: 50d648852d7b4dafa2a3b87779d11f7e \
**UID**: SDOC-LLR-209 \
**Status**: Active

**Statement**:

The ProjectConfig shall provide an argument/property that allows a user to
define a custom Python function where a custom node prefix can be defined for
the following combination of inputs: (node, grammar_element, document,
traceability_index, project_config).

The return value of the function shall be a prefix string.

A user shall be able to optionally revert to the default behavior in the
function implementation. Example:

```py
def custom_node_prefix(
    node, grammar_element, document, traceability_index, project_config
):
    if document.reserved_uid == "MY_UID":
        return "MY_UID_PREFIX"
    # Default prefix.
    return None
```

#### Config rule for custom node UID

**MID**: 6a1cf6b5efc84fdca6a0ff5cc3f52f0c \
**UID**: SDOC-LLR-210 \
**Status**: Active

**Statement**:

The ProjectConfig shall provide an argument/property that allows a user to
define a custom Python function where a node's full UID can be composed from
its resolved prefix and next available number, for the following combination
of inputs: (prefix, next_number, node, grammar_element, document,
traceability_index, project_config).

The return value of the function shall be a UID string.

A user shall be able to optionally revert to the default behavior
(`f"{prefix}{next_number}"`) in the function implementation. Example:

```py
def custom_node_uid(
    prefix,
    next_number,
    node,
    grammar_element,
    document,
    traceability_index,
    project_config,
):
    if document.reserved_uid == "MY_UID":
        return f"{prefix}{next_number:04d}"
    # Default UID.
    return None
```

### strictdoc_config.py

**Type**: SECTION \
**MID**: e92f1e6fa2c84636a0a7c3d4d7cbe75f

#### strictdoc_config.py config file

**MID**: da446e6d3c6d4b13badd4a47bdbcc5a3 \
**UID**: SDOC-SRS-37 \
**Status**: Active
**Relations**:
- **Type**: `File` \
  **Path**: `strictdoc/core/project_config.py`
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-205`

**Statement**: StrictDoc shall support a configuration of project-level options through a
Python file named `strictdoc_config.py`.

## Assets

**Type**: SECTION \
**MID**: b0138705e9b24886bd2792faff067410

### Asset directory resolution

**MID**: 992a734673884c4a89ada5cb1fd640c4 \
**UID**: SDOC-LLR-211

**Statement**:

StrictDoc shall associate a local \_assets directory with every document to store assets.

Documents shall reference assets via relative paths.

**Rationale**:

- The local assets directory preserves compatibility with standard relative paths.

### Asset Exporting

**MID**: da0c32fb66434bcd80d959613a35a446 \
**UID**: SDOC-LLR-212

**Statement**:

When exporting, StrictDoc shall copy the contents of the Local Asset Directories to the output folder.

The directory structure of the assets within the output folder shall mirror their relative structure in the source project tree to preserve relative path integrity.

### Image upload

**Type**: SECTION \
**MID**: ce512ba0998d4ea1a85cfed432007922

#### Supported image formats

**MID**: 9413c36f26424fea9c520e4ff78e4089 \
**UID**: SDOC-LLR-218 \
**Status**: Active

**Statement**:

StrictDoc shall support the following image formats:

- SVG (`.svg`, `image/svg+xml`)
- PNG (`.png`, `image/png`)
- GIF (`.gif`, `image/gif`)
- JPG and JPEG (`.jpg` and `.jpeg`, `image/jpeg`)
- WebP (`.webp`, `image/webp`)
- AVIF (`.avif`, `image/avif`)

SVG is a vector format. PNG, GIF, JPG, JPEG, WebP and AVIF are raster formats.

#### Image upload

**MID**: 7768b2575117435e80c3b26515382b23 \
**UID**: SDOC-LLR-214 \
**Status**: Active

**Statement**:

The Web Editor shall support image upload in multi-line text fields via paste and drag-and-drop:

1. Intercept *drop* and *paste* events and prevent default browser behaviour.

2. Accept the supported image formats defined in [LINK: SDOC-LLR-218]. Validate both the filename extension and MIME type before starting the upload.
   For every unsupported file, do not create an upload placeholder or send the file to the endpoint. Show a notification that identifies the unsupported file and lists the supported formats.
   The user shall be able to dismiss the notification with its close control or by clicking outside it.

3. Upload images asynchronously to the backend `/actions/document/upload_asset` endpoint, passing the current requirement MID and the active document MID along.

4. Indicate upload progress via a temporary placeholder text.

5. On success, insert an image reference at the original cursor position, following the document's markup:

   - HTML: `<img src="./_assets/<node_specific_subfolder>/<filename>" />`
   - Markdown: `![](./_assets/<node_specific_subfolder>/<filename>)`

   For documents configured to use HTML or Markdown markup, always insert a
   direct reference to each uploaded file.

6. On failure, remove the upload placeholder and show a dismissible notification that identifies the affected files and reports the error.

7. When an upload overwrites an image already referenced in the edited field, do not insert another image reference. Show a dismissible notification that identifies the updated file.

**Rationale**: Supports standard editor interactions and removes manual file handling, improving usability and reducing potential for user errors.

#### Asset upload endpoint

**MID**: 7cdd7a0838fc4212a43b336eba5ccde8 \
**UID**: SDOC-LLR-215

**Statement**:

The StrictDoc web server shall provide an `/actions/document/upload_asset` endpoint that accepts image uploads and stores them in a node-specific subfolder.

The endpoint shall:

1. Accept only the supported image formats defined in [LINK: SDOC-LLR-218], and reject unsupported files before creating directories or writing file contents. Reject uploads for read-only nodes (i.e. autogen).
2. Sanitize the filename by replacing spaces with underscores.
3. Validate the requirement MIDs formally
4. Use the provided Document MID to resolve the correct document relative `_assets` directory.
5. Determine the exact target subfolder based on the Asset Path Resolution Strategy (see [LINK: SDOC-LLR-213]).
6. Store the file in the target folder, and overwrite any existing image file with the same name.
7. Sync the assets to the web server so it can be served immediately.
8. When successful, return HTTP 200 with the stored filename expressed as relative paths.
9. When unsuccessful, return an error response.

**Rationale**:

Defines a consistent and predictable storage model for image assets:

- preventing image filename collisions between requirements,
- allowing the user to update an image through re-uploading,
- allowing the user to upload images when creating a new requirement

#### Asset path resolution strategy

**MID**: 27981746203042b299b216295b6a7588 \
**UID**: SDOC-LLR-213

**Statement**:

When storing an uploaded asset, the system shall determine the correct node-specific subfolder within the document local `_assets` directory based on the following strategy:

- If the node has a permanent MID, or if MIDs are explicitly enabled in the document options, the subfolder shall be `_assets/<MID>/`. (This allows uploads for not-yet-existing requirements when MIDs are enabled).
- Otherwise, if the node exists and has a UID, the subfolder shall be `_assets/<UID>/`.
- Otherwise, if the node exists but lacks both a permanent MID and UID, the asset shall be stored in the document local `_assets/` directory.
- If the node does not yet exist and MIDs are disabled, the upload shall be rejected.

**Rationale**:

Defines a consistent storage model that prevents image filename collisions between requirements.

- Prioritizing the MID over the UID ensures asset paths remain stable even if a requirement's human-readable UID is changed later.
- When MIDs are disabled, the asset storage path depends entirely on the node's UID, which is only established after the node is created. Therefore, image upload attempts at node creation time must be rejected to prevent orphaned files.

#### Orphaned asset cleanup

**MID**: 82dd31e22ccf44bd8b6b924ae9591b0c \
**UID**: SDOC-LLR-217

**Statement**:

StrictDoc shall provide a CLI command `strictdoc manage assets` to identify and remove orphaned assets.

An asset file shall be considered orphaned if it is an image file, and not referenced by any requirement.

The command shall:

- Detect image references in nodes (for HTML or Markdown).
- List image files that are not referenced by any requirement.
- Remove such orphaned files upon user request.
- When removing files, also remove empty asset folders.

The command shall inspect only asset directories discovered by
`DocumentFinder` for the configured project input paths. Asset discovery
shall respect `include_doc_paths` and `exclude_doc_paths`.

The command shall recognize `_assets` references with no path prefix or a
`./` prefix.

**Rationale**: Prevents accumulation of orphaned assets. This would for instance happen if requirement creation is aborted after already having uploaded images.
