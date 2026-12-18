# StrictDoc High-Level Requirements (L2)

**Grammar**: strictdoc_21_l2_high_level_requirements.gra.md \
**Version**: Git commit: @GIT_VERSION, Git branch: @GIT_BRANCH \
**Date**: @GIT_COMMIT_DATETIME \
**Prefix**: SDOC-SRS- \
**Enable MID**: True

## SDoc data model

**Type**: SECTION \
**MID**: bd8a7931c1e04df9bf08d291488c67aa

### Data model

**MID**: e8d5b55055254144b96d1ffeb587ec72 \
**UID**: SDOC-SRS-18 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-88`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-58`

**Statement**: StrictDoc shall be based on a data model.

**Rationale**:

Designing StrictDoc with a goal of having a consistent data model ensures that
the tool:

1) can support a rich set of use cases,
2) model the existing documentation templates used by the industries,
3) interface well with other formats for storing documentation and requirements,
   e.g., ReqIF and SPDX.

**Comment**: Verification: data model diagram TBD.

### Requirement model

**MID**: 3b31cad22529476db01aca41caf39750 \
**UID**: SDOC-SRS-26 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-4`

**Statement**: StrictDoc's data model shall support modeling requirements.

### Requirement model fields

**MID**: 8e2ffffd33af4a969d5bb7ca40cb49a4 \
**UID**: SDOC-SRS-100 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-62`

**Statement**: StrictDoc's "Requirement" model shall support configurable fields system.

### Requirement model default fields

**MID**: 2d4020ba06d74571aef7aafe8604215b \
**UID**: SDOC-SRS-132 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-61`

**Statement**:

By default, the Requirement shall support the following fields:

- MID
- UID
- STATUS
- TITLE
- STATEMENT
- RATIONALE
- COMMENT.

**Rationale**: These fields are the most typical fields found in requirement documents.

### Document model

**MID**: f94419a390f2403daa3c4cd0e96f6cb6 \
**UID**: SDOC-SRS-98 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-64`

**Statement**: StrictDoc's data model shall support modeling documents.

### Document metadata

**MID**: 435f856197d743c1b9b1dcbe91a22863 \
**UID**: SDOC-SRS-110 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-53`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**:

StrictDoc's data model shall support a Document metadata model including at
least:

- UID
- Document version
- Document classification
- Document authors.

### Document configuration

**MID**: abcced8724d743c1b9b1dcbe91a22863 \
**UID**: SDOC-SRS-151 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-53`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**:

StrictDoc's data model shall support configuring the document options:

- Enable/disable MID
- Markup choice: Markdown (default) or HTML
- Levels (automatic or manual)
- Node style
- Default presentation view.

### Section model

**MID**: 63821c507d584cf985f05904710b9779 \
**UID**: SDOC-SRS-99 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-51`

**Statement**: StrictDoc's data model shall support a concept of a "Section" which nests other
Sections, Requirements, Texts.

**Rationale**: "Section" corresponds to a chapter or a section in a document and helps to
organize a document by grouping text nodes, requirements and other sections.

### Free text

**MID**: 899d2f68749b4be1a3124fe4d01de1aa \
**UID**: SDOC-SRS-135 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-3`

**Statement**: StrictDoc's data model shall support a "Free Text" model, representing
non-normative documentation content.

**Rationale**: Documentation comprises normative components, such as uniquely identifiable
elements like requirements or design items, and non-normative components,
including introductory text, overview chapters, and other content. The
non-normative parts help provide a general understanding for the reader but do
not contribute to traceability information. StrictDoc's free text is designed to
store this type of non-normative information in SDoc documents.

### Composeable document

**MID**: 983653fc26214f46977dc792d65ae65f \
**UID**: SDOC-SRS-109 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-52`
- **Type**: `Parent` \
  **ID**: `DO178-4`

**Statement**: StrictDoc's data model shall allow composing a Document from other Documents.

**Rationale**: The logic behind the parent requirement remains fully relevant. Additionally, an
alternative approach could involve using a dedicated entity, like "Fragment", to
allow a Document to be composed of includable sections or document fragments.
Managing composition at the Document level eliminates the need in additional
entities like "Fragment", streamlining both the conceptual understanding and the
practical implementation of composability.

**Comment**: The corresponding UI capability for Fragments CRUD is TBD.

### Requirement relations

**MID**: fad4cf5dcf4d40518c7c9826fd6bd18a \
**UID**: SDOC-SRS-31 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-7`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-48`

**Statement**: The StrictDoc data model shall support connecting requirements using Parent and
Child relations.

**Rationale**: Support of both Parent and Child relations allows to build typical requirements
relations such as child-to-parent and less common relations when one document
can have parent links to a parent document and child links to a child document
(e.g., the so-called "compliance" or "tailoring matrix" documents may use this
structure).

### Requirement relation roles

**MID**: 9930894b08c44f5eba996c0a255e9e3f \
**UID**: SDOC-SRS-101 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-8`

**Statement**:

Each SDoc relation shall be optionally configurable with a relation role.

NOTE: A relation role is a string value. Typical examples: "refines",
"verifies", "implements".

### Inline links

**MID**: fa090bc6976c4275aadbf522da6b920b \
**UID**: SDOC-SRS-149 \
**Status**: Active

**Statement**: StrictDoc shall support referencing any node by embedding a hyperlink within the
text content of another node.

**Rationale**: The inline links do not replace the relations between SDoc nodes. Instead, an
inline link could be an easy way to refer from one textual node to a chapter or
a document. A common use case is "See section ABC for more details".

### Inline anchors

**MID**: 54132bc6976c4275aadbf522da6b920b \
**UID**: SDOC-SRS-150 \
**Status**: Active

**Statement**: StrictDoc shall support adding anchors within the text content of any node, such
that these anchors can be referenced by inline links from other nodes.

**Rationale**: Anchors allow authors to define precise reference points within SDoc node
fields.

### Capability: Automatic generation of UID

**Type**: SECTION \
**MID**: 26a0233258ec4d7ab6338d915ddea3e6

#### Default UID generation algorithm

**MID**: 1ff58c59c8ab48cdabfba942ba98bab7 \
**UID**: SDOC-SRS-206 \
**Status**: Active

**Statement**:

StrictDoc shall generate a missing UID for a node according to the following
algorithm:

- The node's applicable UID prefix shall be resolved by evaluating, in order
  of precedence: the node's own PREFIX field, the grammar element's PREFIX
  property, the parent section's prefix, and the document's PREFIX setting,
  which shall default to "REQ-" if not configured.
- The highest numeric suffix currently in use with the resolved prefix shall
  be determined by scanning the entire document tree.
- The node shall be assigned a UID composed of the resolved prefix and the
  next unused integer suffix, computed as the highest existing suffix
  incremented by one, or one if no existing suffix is found.
- Where multiple nodes share the same resolved prefix and lack a UID,
  consecutive integer suffixes shall be assigned to them in document order.

#### Custom UID algorithms

**MID**: 4ed550f6074c4d8cb27196184f7fe234 \
**UID**: SDOC-SRS-207 \
**Status**: Active

**Statement**: StrictDoc shall allow a user to customize the UID algorithm to their needs.

**Comment**:

An example of a custom algorithm suggested by a user:

The expected behavior could be:

- The prefix of a type is defined in the grammar.
- A document can optionally define an additional prefix.
- If both prefixes are present, they are concatenated.
- If only the grammar prefix is present, it is used on its own.
- If only the document prefix is present, it is used on its own.
- If neither is present, the existing behavior should be preserved.

## SDoc text markup

**Type**: SECTION \
**MID**: cbc7f72c6e0b4c858817bf17357105a5

### SDoc markup language

**MID**: 27a6da48c65445539e536ee034921fb5 \
**UID**: SDOC-SRS-20 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-88`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/grammar/grammar.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/grammar/grammar_builder.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/reader.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/writer.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/processor.py`

**Statement**: StrictDoc shall implement its own text markup language called S-Doc
(strict-doc).

**Rationale**: The most commonly used Markdown format lacks the ability to store requirements
metadata. While the Markdown syntax can carry metadata only by convention, its visual appearance contradicts other
requirements of StrictDoc, such as the type-safety of the grammar and visual
readability. Therefore, a markup language tailored specifically to the needs of
the requirements tool provides direct control over the capabilities implemented
in both the markup and the user interface.

### Identical SDoc content by import/export roundtrip

**MID**: 1f147feed60245378de2e099facd196d \
**UID**: SDOC-SRS-136 \
**Status**: Active
**Relations**:
- **Type**: `File` \
  **Path**: `tests/unit/strictdoc/backend/sdoc/test_dsl_passthrough.py`
- **Type**: `File` \
  **Path**: `tests/unit/strictdoc/backend/sdoc/test_dsl_passthrough_document_views.py`
- **Type**: `File` \
  **Path**: `tests/unit/strictdoc/backend/sdoc/test_dsl_passthrough_grammar.py`
- **Type**: `File` \
  **Path**: `tests/unit/strictdoc/backend/sdoc/test_dsl_passthrough_relations.py`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: StrictDoc shall ensure that identical SDoc content is produced every time
StrictDoc reads an SDoc file and then writes it to another SDoc file.

**Rationale**: A consistent import/export roundtrip implementation and testing reduces the risk
of the SDoc bi-directional import/export corruption.

### SDoc and Git storage

**MID**: f48a57c0cd764951a667127ce92fdb12 \
**UID**: SDOC-SRS-127 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-87`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-84`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: StrictDoc shall assume and implement capabilities for storage of SDoc files
using Git version control system.

### SDoc file extension

**MID**: 9df34a7ab79842d99ee68303f334d4eb \
**UID**: SDOC-SRS-104 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`

**Statement**: The SDoc markup content shall be stored in files with .sdoc extension.

**Rationale**: Given that the name of the model is S-Doc (strict-doc), it is reasonable to make
the document files have the `.sdoc` extension. This helps to identify the
document files.

### One document per one SDoc file

**MID**: 8dd6dd3979484dadbe71ac91aab50608 \
**UID**: SDOC-SRS-105 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-64`
- **Type**: `Parent` \
  **ID**: `DO178-1`

**Statement**: StrictDoc's SDoc file shall represent content of a single document.

**Comment**: A "Document" corresponds to a "Document" of the SDoc data model.

### Fixed grammar

**MID**: e5e3033c13f24fa083423230da7994f7 \
**UID**: SDOC-SRS-19 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `DO178-2`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-55`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-54`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: StrictDoc's markup language shall be based on a well-defined grammar.

### Default grammar fields

**MID**: b97418ceccff438cb0457ed4bdf1be47 \
**UID**: SDOC-SRS-93 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-61`

**Statement**:

The StrictDoc grammar shall have at least the following fields activated by
default:

- UID
- STATUS
- TITLE
- STATEMENT
- RATIONALE
- COMMENT
- RELATIONS (references to other requirements)

### Custom grammar / fields

**MID**: 8924c29136944f65ac5efc8b6b90a07b \
**UID**: SDOC-SRS-21 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-62`

**Statement**: The SDoc markup shall support custom grammars.

**Rationale**: A custom grammar allows a user to define their own configuration of requirement
fields.

### Importable grammars

**MID**: 10d23bfbf4504c2e8c995ae89c500be4 \
**UID**: SDOC-SRS-122 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `DO178-9`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-52`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/grammar_reader.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/grammar/grammar_grammar.py`

**Statement**: StrictDoc shall support an inclusion of a grammar stored in a separate file.

**Rationale**: A single grammar defined for several documents helps to standardize the
structure of all documents in a documentation tree and removes the effort needed
to create identical grammars all the time.

### UID identifier format

**MID**: 5405c74a9eba4e9193007f01ea98bc85 \
**UID**: SDOC-SRS-22 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-89`

**Statement**: The SDoc markup shall only accept UID identifiers that consist of alphanumeric
characters separated by a limited set of ("\_", "-", ".") characters (TBD).

**Rationale**: A standardized UID format supports easier unique identification of requirements.
It is easier to visually identify UIDs that look similar and common to a given
industry.

**Comment**: This requirement may need a revision to accommodate for more UID formats.

### Format-specific markup-to-HTML fragment writers

**MID**: f871dfc381354daf820cc1e2b94fdb05 \
**UID**: SDOC-SRS-24 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-63`

**Statement**: StrictDoc shall render supported markup formats (Markdown and HTML) to
HTML fragments via dedicated format-specific writers selected by markup type.

### MathJAX

**MID**: b1b4f03d4e404a14be481626803fcfc2 \
**UID**: SDOC-SRS-27 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-63`

**Statement**: StrictDoc's markup language shall support integration with MathJax.

### No indentation

**MID**: 39f117b79cfa4a8485c458280b3d36ce \
**UID**: SDOC-SRS-23 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-55`

**Statement**: SDoc text markup blocks shall all start from column 1, i.e., the nesting of the
blocks is not allowed.

**Rationale**: Nesting large text blocks of free text and requirements compromises readability.

### Type-safe fields

**MID**: 98628e1db3ca4f52b7632674b69dd657 \
**UID**: SDOC-SRS-25 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-55`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/grammar/type_system.py`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**:

SDoc markup shall provide "type safety" for all fields.

NOTE: "Type safety" means that each field has a type and a corresponding set of
validation checks.

## Markdown markup

**Type**: SECTION \
**MID**: 8e175c1aff9c4bc1b20b032d6811e853

### Markdown support

**MID**: 1e1685d8be084a6c98729daae5637860 \
**UID**: SDOC-SRS-202 \
**Status**: Active

**Statement**: StrictDoc shall support Markdown markup.

**Rationale**: Markdown is the most popular markup language among programmers. Compared to the
StrictDoc native SDoc markup, Markdown is much more familiar to developers,
which lowers the entry barrier for writing formal requirements with StrictDoc or
other tools. It is also used extensively by AI tools.

### Markdown as the default markup

**MID**: 0a95844e4269458394a6bb6fe9869d89 \
**UID**: SDOC-SRS-1217 \
**Status**: Active
**Relations**:
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/processor.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/sdoc/constants.py`

**Statement**: StrictDoc shall read the text fields of a document as Markdown unless the
document declares the HTML markup, and shall refuse the RST and Text markups
with an error that names the migration tool.

**Rationale**: One markup keeps the rendering, the editor and the exports consistent. A
document that still declares a removed markup must fail loudly instead of
rendering its text wrongly.

### HTML elements for what Markdown lacks

**MID**: 8bcd4472afb743faab9212cdaac83aca \
**UID**: SDOC-SRS-1218 \
**Status**: Active
**Relations**:
- **Type**: `File` \
  **Path**: `strictdoc/backend/markdown/markdown_to_html_fragment_writer.py`
- **Type**: `File` \
  **Path**: `strictdoc/backend/docx/export/markdown_to_paragraphs.py`

**Statement**: StrictDoc shall render the HTML elements that stand for the constructs that
Markdown does not have (admonitions, definition lists, tables with spans,
subscripts, superscripts and numbered equations) in a Markdown field, and
shall export them to HTML, PDF and DOCX.

**Rationale**: Documents migrated from RST use these constructs. HTML keeps them readable in
the source and in every export.

### Sanitization of the HTML of a Markdown field

**MID**: 3e95bb7953ac44c29a196ae26b814959 \
**UID**: SDOC-SRS-1219 \
**Status**: Active
**Relations**:
- **Type**: `File` \
  **Path**: `strictdoc/backend/markdown/html_sanitizer.py`

**Statement**: StrictDoc shall keep only the allow-listed HTML elements, attributes, URL
schemes and styles when it renders the raw HTML of a Markdown field.

**Rationale**: A requirements document is shared and rendered by the web server. Raw HTML
must not run scripts or load active content.

## Roles

**Type**: SECTION \
**MID**: 82e080990a474baab1d8859b3d2108d7 \
**UID**: SECTION-SRS-Roles

### Five ordered roles

**MID**: 571dd72a3e984c7299486163c3e6e19f \
**UID**: SDOC-SRS-1261 \
**Status**: Active

**Statement**: StrictDoc shall order the roles reader, reviewer, author, publisher and
administrator from the lowest to the highest, and shall let each role do what
the roles below it do.

**Rationale**: A team gives each person the role that fits the work. Ordered roles let one
rule name the lowest role that an action needs.

**Comment**: Tests: `test_role_service.py::test_001`; `42_roles::test_001`.

### Role on a project from the Keycloak groups

**MID**: 4964f025961f44bd84332627a497e8e0 \
**UID**: SDOC-SRS-1262 \
**Status**: Active

**Statement**: StrictDoc shall give a user, on a project, the highest role among the groups
`/strictdoc/<project path>/readers`, `reviewers`, `authors`, `publishers` and
`admins` that the user belongs to, and shall ignore every other group except
the one of SDOC-SRS-1263. The project path is compared without regard to case
and to the slashes at its ends.

**Rationale**: One directory of groups gives the roles of the web server and of the desktop
application. A group of another form gives nothing, so a stray group grants no
access.

**Comment**: Tests: `test_role_service.py::test_002`, `test_003`, `test_006`,
`test_007`.

### Platform administrator

**MID**: 8d2c1a62c46944cf90e8df32976c2aa9 \
**UID**: SDOC-SRS-1263 \
**Status**: Active

**Statement**: StrictDoc shall give the administrator role on every project to a user who
belongs to the group `/strictdoc/_platform/admins`.

**Rationale**: The administrators of the platform run all the projects. They do not need to
join the groups of each one.

**Comment**: Tests: `test_role_service.py::test_002`, `test_005`.

### Projects of a user

**MID**: 0946051cd0e249c282dde63c3145a268 \
**UID**: SDOC-SRS-1264 \
**Status**: Active

**Statement**: StrictDoc shall list for a user only the projects on which the groups of
that user give a role.

**Rationale**: The list of the projects of a user follows the groups and nothing else, so
that Keycloak is the one place where access is decided.

**Comment**: Tests: `test_role_service.py::test_004`.

### Comments on a document

**MID**: 88d313f44af64cf6b43923c3cf4130a6 \
**UID**: SDOC-SRS-1265 \
**Status**: Active

**Statement**: StrictDoc shall let a user named in the REVIEWERS metadata of a document
comment on that document, even when the role of the user on the project is
reader.

**Rationale**: A person may comment on one document without holding the reviewer role on
the whole project. A name in a document gives no access to the project.

**Comment**: Tests: `test_role_service.py::test_008` to `test_011`.

### Publication needs the publisher role or the ownership

**MID**: d312dc09955e4596ace20375e96e944a \
**UID**: SDOC-SRS-1266 \
**Status**: Active

**Statement**: StrictDoc's web server shall let a publisher, an administrator
and an author whom the `OWNERS` metadata of the document names publish a version
of that document, and shall refuse the publication of a version to any other
user (see SDOC-SRS-1340).

**Rationale**: A published version fixes a state of the documents for everybody.
It has a role of its own between author and administrator. The owner of a
document may publish that document without the role on the whole project.

**Comment**: Tests: `42_roles::test_004`, `test_013`;
`test_role_service.py::test_012`.

### Roles of the projects of a registry

**MID**: b7edf3ef768e44a9bb297efa96c014a5 \
**UID**: SDOC-SRS-1267 \
**Status**: Active

**Statement**: StrictDoc's web server with several projects shall give a user, on each
project of the registry, the role that the groups in the header
`X-Forwarded-Groups` give for the path of that project, and shall refuse a
registry in which two projects have the same group path. The path of a project
is its `project_path`, or its slug.

**Rationale**: Two projects that share a group path would share their roles. The refusal
stops a registry that would give a user access to the wrong project.

**Comment**: Tests: `test_registry_roles.py::test_001` to `test_003`;
`test_role_service.py::test_015`; `41_identity::test_012`;
`test_dispatcher.py::test_007`; `projects/test_registry.py::test_015`,
`test_016`, `test_018` to `test_021`.

### Platform administrator of the web server

**MID**: bd77d013d87e462bb78791c1b81598f6 \
**UID**: SDOC-SRS-1268 \
**Status**: Active

**Statement**: StrictDoc's web server with several projects shall let the members of the
group `/strictdoc/_platform/admins` create projects and administer each
project.

**Rationale**: The creation of a project and the administration of all of them are one
duty. The platform group holds it.

**Comment**: Tests: `test_membership.py::test_001` to `test_003`;
`test_registry_roles.py::test_001`; `test_role_service.py::test_016`.

### Members of the project store give no role

**MID**: 4645b92d37ce4366bf09a0033ef681ab \
**UID**: SDOC-SRS-1269 \
**Status**: Active

**Statement**: StrictDoc's web server with several projects shall give no role to the
members that an older `projects.json` holds, shall leave them in the file, and
shall offer no way to write members.

**Rationale**: The groups of Keycloak are the only source of roles. A second list of members
would disagree with them.

**Comment**: Tests: `test_membership.py::test_004`, `test_008`, `test_014`;
`test_store_and_reviewers.py::test_001`.

### Read-only list of the members

**MID**: c1807af86aa14cda8ceba949d567d5d8 \
**UID**: SDOC-SRS-1270 \
**Status**: Active

**Statement**: StrictDoc's web server with several projects shall show the administrator of
a project a read-only page with the members of each role group of the project
and of the platform administrators, read from Keycloak. The page shall say when
a group does not exist, when Keycloak does not answer and when the server has
no access to Keycloak.

**Rationale**: The administrator sees who holds each role without a second place to edit.
The groups are managed in Keycloak.

**Comment**: Tests: `test_membership.py::test_005`, `test_010` to `test_012`;
`test_directory.py::test_001` to `test_006`; `test_role_service.py::test_014`;
`test_french.py::test_002`.

### Reviewers of a document are members

**MID**: 840873235c7a45deb2eb934d452618d1 \
**UID**: SDOC-SRS-1271 \
**Status**: Active

**Statement**: While Keycloak answers, StrictDoc's web server with several projects shall
refuse a name in the REVIEWERS metadata of a document when that user belongs to
no role group of the project and is not a platform administrator.

**Rationale**: A name that no group knows could never comment. The refusal shows the
mistake when the name is typed.

**Comment**: Tests: `test_membership.py::test_006`, `test_015`.

### Archived project

**MID**: 28665bdd2b004fd28cbf3e5c1f36ea79 \
**UID**: SDOC-SRS-1272 \
**Status**: Active

**Statement**: StrictDoc's web server with several projects shall give every user who has a
role on an archived project the reader role there, platform administrators
included.

**Rationale**: An archived project is closed. Nobody changes it, whatever their role.

**Comment**: Tests: `projects/test_registry.py::test_013`;
`test_role_service.py::test_015`.

### Roles option of a registry project

**MID**: 52f6b96b16784973b0e130646d7bd95b \
**UID**: SDOC-SRS-1273 \
**Status**: Active

**Statement**: StrictDoc's web server with several projects shall ignore the option `roles`
of a project of the registry and shall print a warning that names the
option.

**Rationale**: The roles of a project come from its groups. The warning tells the
administrator that the option has no effect.

**Comment**: Tests: `projects/test_registry.py::test_008`, `test_014`,
`test_017`; `test_registry_roles.py::test_001`.

### Roles option of a server with one project

**MID**: cf6b10258e5747ab8e1644aed303caf1 \
**UID**: SDOC-SRS-1274 \
**Status**: Active

**Statement**: StrictDoc's web server with one project shall give a user the highest role
of its option `roles` that one of the groups of the user gives, comparing the
names of the groups exactly.

**Rationale**: A server with one project has no project path. It keeps the flat group names
of its own configuration.

**Comment**: Tests: `test_role_service.py::test_017`; `42_roles` and
`43_audit_and_gating` (unchanged).

## Desktop application

**Type**: SECTION \
**MID**: 1f67ad607292411786ab6f57302a7c1b \
**UID**: SECTION-SRS-Desktop-application

### Desktop command

**MID**: e9774c344e6e4ffcb20ef9d05225be17 \
**UID**: SDOC-SRS-1220 \
**Status**: Active

**Statement**: StrictDoc shall provide the `strictdoc desktop` command, which starts the web
server of a project on the address 127.0.0.1 only, on a free port, shows it in a
window of the application, and stops the server when the user closes the window.

**Rationale**: A user opens a project from a window, like a word processor, without a
browser or a terminal. A server that listens on the loopback address only is not
reachable from the network, and no server is left running after the window is
closed.

### Session token of the desktop server

**MID**: 2552519420d349ac87c46d2605f8dabc \
**UID**: SDOC-SRS-1221 \
**Status**: Active

**Statement**: StrictDoc shall refuse with the HTTP status 403 every request to the desktop
server that does not carry a valid session cookie, and shall set that cookie
with the HttpOnly and SameSite=Strict attributes in answer to a single-use
bootstrap code. The server shall also refuse a WebSocket connection that comes
from another origin.

**Rationale**: Any local process or web page can send requests to a port on 127.0.0.1. The
session cookie restricts the server to the window that started it, and the
single-use code keeps the cookie out of the command line and the logs once the
window is open. A web page open in a browser of the computer must not be able to
open a WebSocket to the server.

### Host header check of the desktop server

**MID**: 1bc79a7105704c4abd8cd4514acd515d \
**UID**: SDOC-SRS-1222 \
**Status**: Active

**Statement**: StrictDoc shall refuse every request to the desktop server whose Host header
is neither `127.0.0.1:<port>` nor `localhost:<port>`, where `<port>` is the port
of the server.

**Rationale**: A DNS rebinding attack makes a hostile web page reach a local server under
the name of the attacker. Checking the Host header rejects such requests even
when the browser sends the cookie.

### Application settings file

**MID**: 9d93cf0b13e946e7bb900b97be7d966f \
**UID**: SDOC-SRS-1223 \
**Status**: Active

**Statement**: StrictDoc shall store the settings of the desktop application in a JSON file
in the configuration folder of the user, and shall write that file atomically.

**Rationale**: The settings belong to the user and not to a project. An atomic write
leaves the previous settings intact when the application stops during the
write.

### Secrets in the system keyring

**MID**: 07598bea13be4080a4a220c05a1a1389 \
**UID**: SDOC-SRS-1224 \
**Status**: Active

**Statement**: StrictDoc shall store the secrets of the desktop application, such as access
tokens, in the keyring of the operating system and never in the settings file.

**Rationale**: A settings file is readable by other tools and is easily copied or committed
by mistake. The system keyring protects a secret with the session of the user.

### Output and cache in the user cache folder

**MID**: 6e314a22bc6f425483af45c52c583271 \
**UID**: SDOC-SRS-1225 \
**Status**: Active

**Statement**: StrictDoc shall write the HTML output and the cache of a project opened by the
desktop application in the cache folder of the user, in one sub-folder per
project.

**Rationale**: The project folder stays free of generated files, and two projects never
share the same output or cache.

### Project catalog interface

**MID**: 019b824b1eb34238a4597363b3a00f18 \
**UID**: SDOC-SRS-1226 \
**Status**: Active

**Statement**: StrictDoc shall list the projects that the user can open through a generic
`ProjectCatalog` interface, and shall select the provider of that list by its
name in the settings of the desktop application.

**Rationale**: The source of the project list can change without a change to the screens
that show it. A name in the settings lets an installation pick its provider.

### GitLab project catalog

**MID**: 481f4a97de63460e87562bdfb5c838e4 \
**UID**: SDOC-SRS-1227 \
**Status**: Active

**Statement**: StrictDoc shall provide a project catalog that lists the GitLab projects of
the configured root group and of all its sub-groups on which the user has the
Reporter access level or a higher one.

**Rationale**: The projects of a team are spread over sub-groups. A user sees the projects
that GitLab lets them read, and no others.

### Role from the Keycloak groups

**MID**: 6bb2cedfae694f3298aa860f8834a55a \
**UID**: SDOC-SRS-1228 \
**Status**: Active

**Statement**: StrictDoc shall give the user, on a project of the GitLab catalog, the role
of the Keycloak groups `/strictdoc/<project path>/readers`, `reviewers`,
`authors`, `publishers` and `admins`. The project path is the GitLab path of
the project under `gitlab_projects_root`. The access level of the user in
GitLab gives no role.

**Rationale**: The web server and the desktop application read their roles from one
directory of groups. GitLab only decides which projects the user can read.

**Comment**: Tests: `test_oidc_keycloak.py::test_015`, `test_017`;
`test_project_roles.py::test_003`; end-to-end `16_keycloak_roles::test_001`.

### Empty start screen with the project catalog

**MID**: a067a7460fbd41b98441f641e22850b5 \
**UID**: SDOC-SRS-1229 \
**Status**: Active

**Statement**: StrictDoc shall start the desktop application on a screen with no open
project when the user has not yet opened a project, and shall show on that
screen the project catalog as a tree, with a search by project name.

**Rationale**: A new user has no project to open yet. The tree follows the organization of
the groups, and the search finds a project without browsing the tree.

### Choice of a folder for a project

**MID**: ab5bb59f5a7f48c9a43f0ed52b320651 \
**UID**: SDOC-SRS-1230 \
**Status**: Active

**Statement**: StrictDoc shall ask the user for a folder when the user opens a project for
the first time, shall clone the project into that folder when it is empty, shall
use the folder as is when it already contains the repository of the project, and
shall refuse any other folder with a message.

**Rationale**: The user chooses where the working copy lives. Cloning into a folder that
holds other files, or reusing the copy of another project, would mix or lose
data.

### Project and folder association

**MID**: 50e51af02fa84082b0bd37b4d3b6cdec \
**UID**: SDOC-SRS-1231 \
**Status**: Active

**Statement**: StrictDoc shall keep in the settings of the desktop application the folder
chosen for each project, and shall open a project with a known folder without
asking the user again.

**Rationale**: The choice of a folder is made once per project. The next launch goes
straight to the documents.

### Servers of the recent projects kept running

**MID**: d6b838d004ce4399a7f16fa47f91b460 \
**UID**: SDOC-SRS-1232 \
**Status**: Active

**Statement**: StrictDoc shall keep running the servers of the most recently opened
projects, in a number that the user can set in the settings of the desktop
application, shall stop the oldest one when that number is exceeded, and shall
show a project whose server is running in less than 0.5 second.

**Rationale**: A user moves often between a few projects. A server that is still running
makes the return to a project immediate, and the limit bounds the memory used.

### Background update of a project

**MID**: dc16964a4c134674aff06974d8a7fd42 \
**UID**: SDOC-SRS-1233 \
**Status**: Active

**Statement**: StrictDoc shall update the working copy of a project from its remote in the
background when the user opens the project, without delaying the display of the
project, and without showing an error to the user when the remote is not
reachable.

**Rationale**: The user sees the documents at once and gets the changes of the others as
soon as they arrive. A failed update, for example with no network, is only
written to the log: the user keeps working on the local copy.

**Comment**: Tests: `test_project_servers.py::test_014`, `test_015`; end-to-end
`03_switch_projects::test_004`.

### Sign-in through GitLab OAuth in the application window

**MID**: 78dc36e9fbf341f29598d400ddc8bf94 \
**UID**: SDOC-SRS-1234 \
**Status**: Active

**Statement**: StrictDoc shall sign the user in with the OAuth authorization code flow of GitLab,
with PKCE and a `state` value, shall receive the callback on the loopback
address of the computer, and shall show the sign-in page in the window of the
desktop application and not in the browser of the system. When the user signs
out, StrictDoc shall delete the cookies of the application window and revoke the
token of the user.

**Rationale**: PKCE and `state` protect the code against interception and forgery. The user
sees only the sign-in page of the identity provider, in the application. After
the sign-out, neither the window nor a copy of the token can open a session
again.

### Tokens in the keyring and renewal

**MID**: ec6e9681ccd7432fadb9d577ec344c46 \
**UID**: SDOC-SRS-1235 \
**Status**: Active

**Statement**: StrictDoc shall keep the access and refresh tokens of the user in the keyring of
the operating system, shall renew the access token before it expires, and shall
send the user back to the sign-in page when the renewal fails.

**Rationale**: The user stays signed in without a new login at each launch. A refused renewal
means that the access is gone, and the user has to sign in again.

### Desktop authentication mode

**MID**: d121afc34a0d43a888c8fcf0dd2b5355 \
**UID**: SDOC-SRS-1236 \
**Status**: Active

**Statement**: StrictDoc shall provide an authentication mode named `desktop` in which the user
of the project server is the GitLab user who signed in to the desktop
application.

**Rationale**: The server of a project knows who edits without a second account or a second
password.

### Role read again at each opening

**MID**: f1bf392233ca4740ab49c65b520f99bd \
**UID**: SDOC-SRS-1237 \
**Status**: Active

**Statement**: StrictDoc shall read the role of the user on a project again each time the
user opens the project. When GitLab or Keycloak cannot be reached, StrictDoc
shall open a project that is already on the computer with the role of the last
catalog read for the same user.

**Rationale**: A group can change while the application runs. Reading the role at each
opening keeps the rights of the user in line with Keycloak, and a project on
the computer stays usable offline.

**Comment**: Tests: `test_project_roles.py::test_006`, `test_007`;
`test_catalog_offline.py::test_004` to `test_010`;
`test_oidc_keycloak.py::test_018`, `test_026` to `test_028`; end-to-end
`06_roles`, `15_offline_catalog::test_001`, `test_002`.

### Author of the commits

**MID**: bd4adca7fef04edfbf17d96b484aaf5d \
**UID**: SDOC-SRS-1238 \
**Status**: Active

**Statement**: StrictDoc shall record the signed-in GitLab user as the author of the commits made
by the desktop application, and shall not use a default author.

**Rationale**: The history of a project shows who made each change. A default author would
hide it.

### Token passed to Git through the environment

**MID**: fb8a1dd1b6e84861be1732200b1ce652 \
**UID**: SDOC-SRS-1239 \
**Status**: Active

**Statement**: StrictDoc shall pass the GitLab access token to Git through the environment of
the Git process, and shall never write the token in a file, in the Git
configuration or in a remote address.

**Rationale**: A token written in a file or in a remote address is easy to copy and to leak. The
environment of one process lives only as long as that process.

### GitLab catalog after sign-in

**MID**: f8fccae9906b419a9be3d7516e0ec134 \
**UID**: SDOC-SRS-1240 \
**Status**: Active

**Statement**: StrictDoc shall use the GitLab project catalog as soon as the user is signed in,
with the access token of that user.

**Rationale**: The projects listed are those that GitLab lets this user read, with no separate
configuration of the catalog.

### Git with the token of the signed-in user only

**MID**: 1e964d01e44644798acaf89f043a7ec1 \
**UID**: SDOC-SRS-1241 \
**Status**: Active

**Statement**: StrictDoc shall give the token of the signed-in user to Git, in the desktop
application, only for the origin (scheme, host and port) of the GitLab session
of that user, and shall let no other credential helper supply or store a
credential for these Git commands.

**Rationale**: The token of the user must not reach another host, and a credential helper of
the computer must not take its place or store it.

### Transparent saving and sending

**MID**: 92238e725dcd4efb82869659c7b4263f \
**UID**: SDOC-SRS-1242 \
**Status**: Active

**Statement**: StrictDoc shall record each saved change of a document in the desktop
application as a commit and shall send that commit to the remote at once,
without making the user wait for the sending.

**Rationale**: The user saves as in a word processor. The sharing of the change happens in the
background.

### Queue of the commits not sent

**MID**: e0539a8fcdac4b06accf86bb9920de71 \
**UID**: SDOC-SRS-1243 \
**Status**: Active

**Statement**: StrictDoc shall keep each commit that was not sent until it is sent, including
after the application stops, shall try again when the network returns, and shall
send it only under the user who made it.

**Rationale**: Working offline must not lose a change. A commit sent under another user would
give a wrong author and wrong rights.

### Indicator of the changes not sent

**MID**: 2558ebaa8ec9437c82055d72e06744a2 \
**UID**: SDOC-SRS-1244 \
**Status**: Active

**Statement**: StrictDoc shall show a discreet indicator of the changes not sent, and shall
tell apart a wait for the network, a refusal of the server and a failure of the
saving.

**Rationale**: The user sees that a change is not shared yet and knows whether to wait, to ask
for an access or to call for help.

### Periodic synchronization

**MID**: 0ca55bd40e4e4c0c8c9a83848a97f184 \
**UID**: SDOC-SRS-1245 \
**Status**: Active

**Statement**: StrictDoc shall synchronize a project with its remote when the user opens it and
then every N minutes, with 5 minutes as the default value of N and with N set by
the user, and shall suspend the synchronization while a merge waits for the
user.

**Rationale**: The user receives the changes of the others without asking for them. A merge in
progress must not be disturbed by a new update.

### Updates and typing in progress

**MID**: 05020f7165bc4b87a9055b5f6064bf59 \
**UID**: SDOC-SRS-1246 \
**Status**: Active

**Statement**: StrictDoc shall apply an update of the working copy to the open documents in a
way that neither loses the text that the user is typing nor overwrites the
update with the old text of the screen.

**Rationale**: The server writes a whole document from memory. A careless update would erase
the typing of the user or the change of the others.

### Conflict and merge window

**MID**: af9af88902c34264a1e865ac80d30dc4 \
**UID**: SDOC-SRS-1247 \
**Status**: Active

**Statement**: StrictDoc shall open the merge window when a synchronization finds a conflict,
and shall send the resolution once the user has validated it. When the conflict
concerns a file that is not a document, StrictDoc shall keep the local version
of the file, and shall keep the version of the colleague on the computer,
outside of any commit.

**Rationale**: A conflict needs the choice of the user. The resolution is shared like any other
change. Only documents can be merged. For any other file, the user keeps the
local version and the other version is not lost.

### No Git vocabulary in the application

**MID**: 6f71e73dc71c4f8eb0867cc792dd4ca5 \
**UID**: SDOC-SRS-1248 \
**Status**: Active

**Statement**: StrictDoc shall not show Git vocabulary, such as commit, push, pull, branch or
rebase, nor the name GitLab, in the interface of the desktop application, and
shall offer only the comparison of the published versions (SDOC-SRS-1251),
without any Git revision.

**Rationale**: The users of the application are authors, not developers. The labels use the
vocabulary of their work. The comparison they need is between the versions
that they published, not between Git revisions.

### Publication of a version

**MID**: ffa1100a5f0e4fd1b24ea4dcd0bfb7a0 \
**UID**: SDOC-SRS-1249 \
**Status**: Active

**Statement**: StrictDoc shall provide a "Publish a version" action that creates the next
edition of one document (SDOC-SRS-1333) and sends it to the remote. The action
shall be reserved to the publisher role and the roles above it, and to an author
for a document whose `OWNERS` metadata names the author (see SDOC-SRS-1266 and
SDOC-SRS-1335).

**Rationale**: A published version marks a state of one document that the team
agrees on. The publisher, the administrator and the owner of the document
decide it.

**Comment**: Tests: `42_roles::test_013`; `test_permissions.py::test_003`,
`test_005`; `test_publish.py::test_014`, `test_023`; `53_git_config::test_012`.

### Rights on the merge in the desktop application

**MID**: 22f8e397af5e48e1a5b1f9a8e0c88c98 \
**UID**: SDOC-SRS-1250 \
**Status**: Active

**Statement**: StrictDoc shall let, in the desktop application, a user with the author role
or a higher one update, resolve and abandon a merge, shall let a reader receive
the updates, shall send nothing of a reader except the comments that the
reader may write (see SDOC-SRS-1280), and shall keep the rules of the web
server unchanged.

**Rationale**: A user who edits a document must not stay blocked by a conflict on it. A
reader only follows the work of the others.

**Comment**: Tests: `test_sync.py::test_002`, `test_017`;
`test_role_service.py::test_013`; `test_permissions.py::test_001`, `test_002`,
`test_004`.

### Comparison of the published versions

**MID**: 00b83db096a84cee9e7aa7b11259e5d0 \
**UID**: SDOC-SRS-1251 \
**Status**: Active

**Statement**: StrictDoc shall provide, in the desktop application, a comparison page that
compares two published versions, or a published version and the current state
of the project, which includes the changes not yet sent. The versions are the
editions of the documents and the old project versions (see SDOC-SRS-1344). By
default, the page
shows the last published version on the left and the current state on the
right. When the project has no published version, the page says so and invites
the user to publish one. Any other value passed in the address receives a
message in the vocabulary of the users. The web server and the static export
shall stay unchanged.

**Rationale**: An author wants to see what changed since the last published version, including
the work in progress. The page must not expose Git revisions, so it accepts
only the versions that the user knows.

**Comment**: Tests: `test_comparison.py::test_037`, `test_038`; end-to-end
`14_comparison::test_001`, `test_003`.

### Settings screen

**MID**: 0390e85fedfd45e7aac7e272729c4975 \
**UID**: SDOC-SRS-1252 \
**Status**: Active

**Statement**: StrictDoc shall provide a settings screen of the desktop application, always
accessible, with the language of the application and the interval of the
synchronization, and shall not make the language depend on the open project.

**Rationale**: The language belongs to the user, not to the project. Opening a project must not
change the language of the home page.

### Several AI servers

**MID**: a102d20c3d0a4fda91b125b7a283ed02 \
**UID**: SDOC-SRS-1253 \
**Status**: Active

**Statement**: StrictDoc shall let the user declare several AI servers, internal or external,
shall keep the key of each one in the keyring of the operating system, and shall
apply any change without restarting the application.

**Rationale**: A team may use a server of the company and a server of a provider at the same
time. A key written in a file is easy to leak.

### AI buttons only with a complete server

**MID**: bedc6d0386d54e10bf9b072c891d03e1 \
**UID**: SDOC-SRS-1254 \
**Status**: Active

**Statement**: StrictDoc shall show the AI buttons in the desktop application only when at
least one AI server is complete, that is a URL and a key for an external server,
and a URL for an internal server, whose key is optional.

**Rationale**: A button that cannot work only confuses the user.

### Policy of the external AI servers

**MID**: dcf92cb4abf54291adca7ca4c33e5390 \
**UID**: SDOC-SRS-1255 \
**Status**: Active

**Statement**: StrictDoc shall read the policy of the external AI servers from a file deployed
with the application, which the user cannot change, and shall use no external
server when that file is missing or invalid.

**Rationale**: The company decides what leaves its network. A missing policy must not let any
external server through. The Python configuration of a project is trusted code,
and this policy does not constrain it.

### Linux package

**MID**: fe207b355c9f4419abd63c85ac6d3958 \
**UID**: SDOC-SRS-1256 \
**Status**: Active

**Statement**: StrictDoc shall provide a `.deb` package that installs the desktop application
with its menu entry, that declares its system dependencies, and whose removal
deletes everything the package installed.

**Rationale**: The user installs the application with the usual tools of the system. A
removal that leaves files behind makes later installations unreliable.

### Windows installer

**MID**: 17a29fd2bac446dea948f96eeaaaed82 \
**UID**: SDOC-SRS-1257 \
**Status**: Active

**Statement**: StrictDoc shall provide a Windows installer for one user, which includes an
embedded Git (MinGit), and shall provide a signing step that stays off while
Windows is used for tests only.

**Rationale**: The installer needs no administrator rights and no Git on the computer. The
signing step is ready for the day Windows is delivered.

### PDF without a browser of the computer

**MID**: 944da7c1bcb64709b5c48f03356f2b1f \
**UID**: SDOC-SRS-1258 \
**Status**: Active

**Statement**: StrictDoc shall export the PDF of the desktop application with the headless
Chrome and the chromedriver of the package, without any download at run time,
and shall check at build time the SHA-256 sum of each embedded file.

**Rationale**: The PDF export works offline and does not depend on the browser of the user.
A wrong sum stops the build, so a modified file cannot be shipped.

### Version and updates

**MID**: 0df341d8299741468957bff52a3a3933 \
**UID**: SDOC-SRS-1259 \
**Status**: Active

**Statement**: StrictDoc shall show its version in the settings screen of the desktop
application, and shall not check for updates over the network.

**Rationale**: The user and the support know which version runs. The deployment tools of the
company deliver the updates, so the application makes no request for them.

### Sign-in to Keycloak

**MID**: 905ad69679074beeb7b1555917cfca39 \
**UID**: SDOC-SRS-1275 \
**Status**: Active

**Statement**: When the user signs in to GitLab, the desktop application shall go on to sign
the user in to Keycloak, as a public client with the authorization code flow,
PKCE S256 and a `state` value, and a callback on a free port of `127.0.0.1`.
The application shall show no page of Keycloak when a Keycloak session exists,
shall show the sign-in page once when it does not, and shall refuse a token
that another realm or another application issued.

**Rationale**: The roles of the user come from Keycloak. The realm and the client come from
the settings file, and the application says when they are missing.

**Comment**: Tests: `test_oidc_keycloak.py::test_001` to `test_005`, `test_007`,
`test_011`, `test_012`, `test_020`; end-to-end `16_keycloak_roles::test_001`,
`test_002`.

### Keycloak tokens

**MID**: 25dd2c2469074ca1909819f144eccd09 \
**UID**: SDOC-SRS-1276 \
**Status**: Active

**Statement**: The desktop application shall keep the Keycloak tokens in the keyring of the
system under the entry `keycloak/<host>`, shall renew them before they end,
and shall revoke and delete them at sign-out. It shall write no token in the
settings file or in the catalog cache.

**Rationale**: A token is a secret. The keyring is the one place where the application
keeps one.

**Comment**: Tests: `test_oidc_keycloak.py::test_008` to `test_010`, `test_021`,
`test_022`.

### Catalog filtered by the groups

**MID**: 16d77e864c074592bb9ef0930c84e483 \
**UID**: SDOC-SRS-1277 \
**Status**: Active

**Statement**: The desktop application shall list a project in the catalog only when GitLab
lists it for the user and the groups of the user give a role on it
(SDOC-SRS-1262, SDOC-SRS-1263). The path of the project is its GitLab path
under the root group, compared without regard to case.

**Rationale**: GitLab says which projects the user can read. Keycloak says which ones the
user works in.

**Comment**: Tests: `test_oidc_keycloak.py::test_014`, `test_016`;
`test_gitlab_catalog.py::test_012`; end-to-end `16_keycloak_roles::test_003`.

### Same account in GitLab and Keycloak

**MID**: 99a1ebd79364421e93407866dd1cefd5 \
**UID**: SDOC-SRS-1278 \
**Status**: Active

**Statement**: The desktop application shall list no project, and shall revoke the Keycloak
tokens it received, when the Keycloak account is not the one of the GitLab
session. The accounts are the same when the user names are the same, or when
the addresses are the same and Keycloak verified the one of its account.

**Rationale**: The roles belong to a person. A Keycloak account of another person would give
the roles of that person on the projects of this one.

**Comment**: Tests: `test_oidc_keycloak.py::test_006`, `test_019`, `test_024`,
`test_025`.

### Keycloak out of reach

**MID**: fca7a2ea48ff460d88f3e94e564c3406 \
**UID**: SDOC-SRS-1279 \
**Status**: Active

**Statement**: While the Keycloak token must be renewed and Keycloak cannot be reached, the desktop application shall use the last
catalog read for the same user, with its roles. When Keycloak refuses the
session, the application shall ask the user to sign in again, to Keycloak only
when GitLab is still signed in. The application shall not read a catalog cache
whose roles came from the access level of GitLab.

**Rationale**: A project that is on the computer must open without the network. An old cache
holds roles of another origin and cannot be trusted.

**Comment**: Tests: `test_oidc_keycloak.py::test_010`, `test_013`, `test_018`,
`test_023`, `test_026` to `test_028`; `test_gitlab_catalog.py::test_010`,
`test_011`; `test_catalog_offline.py` (unchanged).

### Rules of the sharing actions

**MID**: c9ff632f4d7e41d9a3159d50f9918425 \
**UID**: SDOC-SRS-1280 \
**Status**: Active

**Statement**: The desktop application shall take the rules of its sharing actions from the
role service of StrictDoc: the update, the commit and the sending for every
role, the resolution of a merge for the author role and above, and the
publication of a version of a document for the publisher role and above, or for
the author role when the document names the author as owner. What a role below
author may commit is limited by SDOC-SRS-1281.

**Rationale**: One table gives the lowest role of each action, so the web server and the
desktop application cannot disagree.

**Comment**: Tests: `test_role_service.py::test_013`;
`test_permissions.py::test_001` to `test_004`; `test_sync.py::test_002`,
`test_003`.

### Commits of a user who only comments

**MID**: f0ade6ce261f4d47b2b5370048c376a1 \
**UID**: SDOC-SRS-1281 \
**Status**: Active

**Statement**: Before each commit of the desktop application for a user whose role is below
author, StrictDoc shall accept only a change that adds, changes or removes
comments of that user in a `.sdoc` or Markdown document. StrictDoc shall refuse
a change to text outside the comments, a comment of another user, a new,
deleted or moved file, a file that is not a text document, a comment that does
not end, and a MID that changes or repeats.

**Rationale**: A reviewer may comment and nothing else. The check reads the structure of the
document before and after, not the lines.

**Comment**: Tests: `test_comment_guard.py::test_001` to `test_008`,
`test_003b`, `test_006b`, `test_011` to `test_015`;
`test_comment_guard_commit.py::test_001`, `test_002`, `test_006` to `test_010`.

### Refused change stays on the disk

**MID**: 682c1398bcc54c459a7bd124a5d0103e \
**UID**: SDOC-SRS-1282 \
**Status**: Active

**Statement**: When it refuses a change, the desktop application shall commit nothing, shall
keep the file on the disk, and shall say in the status box of the project why
it refused, with the name of the file, in the language of the application and
without a word of Git. The reason shall go away when a later change is
accepted.

**Rationale**: The user must know what to do next. Losing the work would be worse than a
refusal.

**Comment**: Tests: `test_comment_guard.py::test_010`;
`test_comment_guard_commit.py::test_002`, `test_005`, `test_011`;
`test_project_status.py::test_008`, `test_015`.

### Threshold of the guard

**MID**: 3e3586420f1a49c28577050c7705660c \
**UID**: SDOC-SRS-1283 \
**Status**: Active

**Statement**: The desktop application shall apply the comment-only rule to the roles below
the one that the edit action of the role service requires, which is author,
and shall not limit author, publisher and administrator. The routes whose
changes the application commits shall need that same role.

**Rationale**: The limit of a commenting user is the limit of editing. One threshold avoids
a role that edits in the page and cannot commit.

**Comment**: Tests: `test_comment_guard.py::test_009`;
`test_comment_guard_commit.py::test_003`; `test_role_service.py::test_013`;
`test_project_gate.py::test_028`, `test_029`, `test_031`.

### Folder given to a commit

**MID**: ed527612bcc14538ad9c509641f47939 \
**UID**: SDOC-SRS-1284 \
**Status**: Active

**Statement**: When a commit names a folder, the desktop application shall check each file
in it, and shall count a repository inside the folder that is not a registered
submodule as a new file.

**Rationale**: A folder must not hide a file that the rule would refuse. A repository inside
a project is not a document.

**Comment**: Tests: `test_comment_guard_commit.py::test_004`, `test_004b`.

### Header of a comment of a person

**MID**: eb802adb5091437bb853f899983fe55d \
**UID**: SDOC-SRS-1285 \
**Status**: Active

**Statement**: The desktop application shall accept in a comment of a user whose role is
below author only the header fields that it writes for the comment of a
person, and shall refuse a field of an AI draft that the user adds or
changes.

**Rationale**: A person must not give a comment the mark of an AI draft. The mark changes
how the comment is treated.

**Comment**: Tests: `test_comment_guard.py::test_016` to `test_019`.

### Comments of a reviewer are sent

**MID**: e1a686e8065943c9bb138da4d17ec2e0 \
**UID**: SDOC-SRS-1286 \
**Status**: Active

**Statement**: The desktop application shall send to the server, without any
action of the
user, the comments that a user with the reviewer role saves, and the merge
commit that keeps them, so that they reach the clone of another user at the next
update.

**Rationale**: A comment that stays on one computer helps nobody. The commit
guard already
limits what leaves.

**Comment**: Tests: `test_send_queue.py::test_015`; `test_sync.py::test_011`;
end-to-end `17_shared_comments::test_001`.

### Reader named in REVIEWERS

**MID**: 0bcd7fdc637643ebb7eb3d22cec0a047 \
**UID**: SDOC-SRS-1287 \
**Status**: Active

**Statement**: StrictDoc shall let a user whose project role is reader add,
change and delete
comments on a document that names the user in `REVIEWERS`, in the page and by
the route, shall limit the commits of that user like those of a reviewer, and
shall send them. StrictDoc shall refuse any comment of a reader on another
document with status 403, in the web server and in the desktop application, and
a user name in `REVIEWERS` without a project role shall give no right.

**Rationale**: The list of reviewers of a document is a right that the author
gave. The project
role stays the floor.

**Comment**: Tests: `44_comments::test_004`, `test_013`;
`test_comment_guard_commit.py::test_012`, `test_013`;
`test_membership.py::test_007`; `test_role_service.py::test_011`; end-to-end
`17_shared_comments::test_002`, `test_003`.

### Sending a commit that the server does not have

**MID**: bce50646c48c440a8756e16f664705f4 \
**UID**: SDOC-SRS-1288 \
**Status**: Active

**Statement**: The desktop application shall send a commit that the server does
not have only
when it is from the address of the signed-in user, whether the application made
it or not, and a commit from another address shall block the whole sending.

**Rationale**: The server must not receive a commit under another name. The
guard sees only the
commits of the application, which is a known limit.

**Comment**: Tests: `test_send_queue.py::test_006`, `test_007`.

### Merge of the comments of a node

**MID**: 3ea93ba9590649ca8c35ee63628301e4 \
**UID**: SDOC-SRS-1289 \
**Status**: Active

**Statement**: StrictDoc shall merge the review comments of a node by their
identifier, in
`.sdoc` and in Markdown documents, in the web server and in the desktop
application, so that a change to the comments of a node makes no conflict with a
change to its text or with the comments of the other side.

**Rationale**: Two people who review the same document must not block each
other.

**Comment**: Tests: `test_merge_comments.py::test_001`, `test_002`, `test_004`,
`test_010`, `test_012`, `test_020`, `test_023` to `test_027`, `test_030`,
`test_031`, `test_049`; `test_sync_service.py::test_014`;
`test_sync.py::test_057`; end-to-end `17_shared_comments::test_004`, `test_005`.

### Comment changed on one side and deleted on the other

**MID**: f4fe0c41f6cf4bb8837f03262b9d43d2 \
**UID**: SDOC-SRS-1290 \
**Status**: Active

**Statement**: When a comment is changed or resolved on one side and deleted on
the other, the
merge shall keep the comment with its change. When both sides change the same
comment, the merge shall take it field by field and the server shall win on a
field that both sides changed. A comment without a header shall stay text.

**Rationale**: Losing a review remark without a word is worse than keeping one
that somebody
deleted.

**Comment**: Tests: `test_merge_comments.py::test_003`, `test_013` to
`test_015`, `test_018`.

### Node deleted on one side and commented on the other

**MID**: f7d45e46dbaf478e9ff41bc67db9def4 \
**UID**: SDOC-SRS-1291 \
**Status**: Active

**Statement**: When one side only deletes a node and the other side only
comments it, the merge
shall keep the node deleted. When the node moved to another document, or when
the side that deleted it also added or renamed a node, the merge shall report a
conflict instead. A node with neither MID nor UID that moved to another document
and changed there is the accepted limit: it counts as a deletion.

**Rationale**: A deletion is a decision. A move is not one, but the merge sees
one file at a
time.

**Comment**: Tests: `test_merge_comments.py::test_016`, `test_032`, `test_035`,
`test_050`; `test_sync_service.py::test_016`, `test_020`.

### Order of the merged comments

**MID**: 05216d51b1924549b8cb11de8c7c8197 \
**UID**: SDOC-SRS-1292 \
**Status**: Active

**Statement**: The merge shall order the comments of a node as follows: the
comments of the
common base in their order, then the added ones by date and identifier. The
result shall not depend on which side is the local one, and the comments shall
keep their place in the node.

**Rationale**: The same merge on two computers must give the same file.

**Comment**: Tests: `test_merge_comments.py::test_010`, `test_011`, `test_019`,
`test_036`; end-to-end `17_shared_comments::test_005`.

### Merge for a reader or a reviewer

**MID**: 186aac12a6f040a3aa225002b98ed3e2 \
**UID**: SDOC-SRS-1293 \
**Status**: Active

**Statement**: In the desktop application, a user whose role is below author
shall never get a
merge window or a pending update for an overlap. Where both sides changed the
text of a node, the application shall take the text of the colleague with the
comments of both sides and shall send the merge. When the result does not read
back as a document, or when a comment would be lost, the application shall
abandon the merge and shall set the status of the project to `update_blocked`. A
real conflict on the text of the same node shall always open the merge window
for an author.

**Rationale**: A user who may not decide must not be asked to. A refused merge
is better than a
lost comment.

**Comment**: Tests: `test_sync.py::test_012`, `test_013`, `test_040`, `test_057`
to `test_073`; `test_merge_comments.py::test_017`, `test_021`, `test_022`,
`test_028`, `test_029`, `test_033`, `test_034`, `test_040` to `test_048`;
`test_sync_service.py::test_015`, `test_017` to `test_019`, `test_021` to
`test_024`; end-to-end `17_shared_comments::test_004`, `10_sync::test_001`.

### Open comments in the project tree

**MID**: 8a1cc520d9204384859c38d3332aa480 \
**UID**: SDOC-SRS-1294 \
**Status**: Active

**Statement**: StrictDoc shall show, in the project tree of the web server and
of the desktop
application, the number of open comments of each document that has some. A
comment is open when its status is `open` or when it has no header. A document
without open comments shall have no badge, and an included document shall count
its own nodes only.

**Rationale**: The reader sees where the review work is without opening each
document.

**Comment**: Tests: `test_open_comment_counts.py::test_001` to `test_003`;
`44_comments::test_014`, `test_020`; end-to-end
`navigation/project_tree_open_comments`.

### Count of open comments from the index

**MID**: 895db5b614b1478f835c8078fb4c7e50 \
**UID**: SDOC-SRS-1295 \
**Status**: Active

**Statement**: StrictDoc shall compute the number of open comments from the
index in memory,
without reading the files, and shall count a document again only when its object
or the stat of its file changed or when a route of the comments changed it.

**Rationale**: The tree is drawn on each page. It must stay cheap.

**Comment**: Tests: `test_open_comment_counts.py::test_004` to `test_008`;
`44_comments::test_017`, `test_018`, `test_021`.

### Count that follows the changes

**MID**: 15c29af3f57f4474bd05b7b2e0cc3af2 \
**UID**: SDOC-SRS-1296 \
**Status**: Active

**Statement**: StrictDoc shall update the number of open comments, without
reloading the page,
when a comment is added, resolved, reopened or deleted, and after a
synchronization it shall count the comments received.

**Rationale**: A stale number sends people to documents with nothing to do.

**Comment**: Tests: `44_comments::test_015`; `54_git_sync::test_009`; end-to-end
`navigation/project_tree_open_comments`.

### Count for every role

**MID**: bf48e4ad99eb404a8a70f34562cf439c \
**UID**: SDOC-SRS-1297 \
**Status**: Active

**Statement**: StrictDoc shall give the same number of open comments to every
role from reader
to administrator, with the route at the reader threshold. Without the `COMMENTS`
feature there shall be no route (status 412) and no badge.

**Rationale**: The number is not a secret. The feature switch keeps the other
projects
unchanged.

**Comment**: Tests: `44_comments::test_016`, `test_019`.

### Translated badge

**MID**: e2d3c3495d064730b8aecc8dc1bfff65 \
**UID**: SDOC-SRS-1298 \
**Status**: Active

**Statement**: StrictDoc shall translate the tooltip and the accessible name of
the badge of
open comments, with the plural.

**Rationale**: A badge that only one language reads fails the other users.

**Comment**: Tests: `test_open_comment_counts.py::test_009`;
`test_i18n.py::test_008`.

### Close a project from the home screen

**MID**: 44af483c69ed48788e463f4dfe57cf24 \
**UID**: SDOC-SRS-1299 \
**Status**: Active

**Statement**: For each project whose server runs, the home screen of the
desktop application
shall offer *Close*. Closing shall stop the server of the project, and the
application shall keep the folder, go on sending the changes that were not sent,
and ask for no folder when the project is opened again.

**Rationale**: Closing frees the resources of a project without losing work or
the folder.

**Comment**: Tests: `test_project_opening.py::test_017`,
`test_project_closing.py::test_007`, `test_008`; end-to-end
`18_project_folders::test_001`; `test_project_closing.py::test_007b`,
`test_007c`, `test_007d`, `test_007e`.

### Refusal of close, forget and change of folder

**MID**: 86f74c243e264cf39cfcbd19f93a6add \
**UID**: SDOC-SRS-1300 \
**Status**: Active

**Statement**: The application shall refuse to close a project, forget it or
change its folder,
with a message and without stopping or forgetting anything, while an editor is
open in the project and while a save or an update of the project does not end.
It shall also refuse to forget it or change its folder while the project is
being opened.

**Rationale**: Nothing typed, saved or merged may be lost by an action of the
home screen.

**Comment**: Tests: `test_project_closing.py::test_005`, `test_006`;
`test_project_opening.py::test_018`, `test_022`, `test_030`;
`test_project_closing.py::test_006b`; `test_project_opening.py::test_022b`.

### Forget a project

**MID**: cc5c727ea6d24129a5680ece6082ead5 \
**UID**: SDOC-SRS-1301 \
**Status**: Active

**Statement**: For each project whose folder the application keeps, the home
screen shall show
the folder and offer *Forget*. Before it forgets, the application shall show a
page that names the folder, the number of changes not sent and a pending choice
between two versions, and says that the folder stays. After confirmation, the
application shall stop the server of the project, no longer keep the folder, and
send nothing more from it. The folder and its content shall stay unchanged.

**Rationale**: The user must be able to let go of a project without losing
anything in its
folder.

**Comment**: Tests: `test_project_opening.py::test_016`, `test_019`, `test_020`,
`test_021`; `test_project_closing.py::test_001` to `test_004`;
`test_send_queue.py::test_035`; end-to-end `18_project_folders::test_002`;
`test_send_queue.py::test_036`, `test_036b`;
`test_project_servers.py::test_016`, `test_017`, `test_018`, `test_019`;
`test_project_closing.py::test_009`, `test_010`.

### Open again a forgotten project

**MID**: 925b316bacbd48aea8f845def17133b8 \
**UID**: SDOC-SRS-1302 \
**Status**: Active

**Statement**: When a forgotten project is opened again with the same folder,
the application
shall use that folder as it is, with its changes not sent.

**Rationale**: Forgetting must not destroy the work that was in the folder.

**Comment**: Tests: `test_project_opening.py::test_023`; end-to-end
`18_project_folders::test_002`.

### Change the folder of a project

**MID**: 49fe310bb39f4750a3fb7f6761f2159c \
**UID**: SDOC-SRS-1303 \
**Status**: Active

**Statement**: The application shall accept as the new folder of a project only
a folder that
holds a copy of that project: the `origin` remote shall designate the same
server and the same project path as the address of the catalog, whatever the
spelling (case of the host and of the path, final `.git`, default port). It
shall refuse, with the reason, a folder that does not exist, a file, an empty
folder, a folder that does not hold the project, the copy of another project
(with its address), a copy of this project from another address such as SSH
(with the expected address), an address that carries a user name or a password,
the current folder, and the folder of another project of the computer. The
opening of a project shall apply the same recognition.

**Rationale**: A folder that looks right but belongs to another project, or
comes from another
address, would send changes to the wrong place.

**Comment**: Tests: `test_workspace.py::test_027` to `test_032`;
`test_project_opening.py::test_025` to `test_028`; end-to-end
`18_project_folders::test_003`; `test_workspace.py::test_034`, `test_034b`.

### Effect of a change of folder

**MID**: 7028b19eda434783be288dfba6fc7763 \
**UID**: SDOC-SRS-1304 \
**Status**: Active

**Statement**: After a change of folder, the application shall stop the server
of the old
folder, open the project from the new folder, keep the new folder, and leave the
old folder as it is. Before the change, the page shall announce the changes not
sent and the pending choice of the old folder.

**Rationale**: The user must know what stays behind before leaving a folder.

**Comment**: Tests: `test_project_opening.py::test_024`, `test_029`; end-to-end
`18_project_folders::test_003`; `test_project_opening.py::test_029b`.

### Projects kept but not in the catalog

**MID**: 64c23c52abf044c28ad407fd58f5f6c2 \
**UID**: SDOC-SRS-1305 \
**Status**: Active

**Statement**: The home screen shall list apart the projects whose folder the
application keeps
and that the catalog read does not list, with their folder, *Close* when they
are open and *Forget*.

**Rationale**: A project whose rights were removed must stay reachable for
closing and
forgetting.

**Comment**: Tests: `test_home_app.py::test_011`, `test_012`;
`test_home_app.py::test_012b`.

### Translation of the folder actions

**MID**: fb824c230fab42fc9d3449b5b241bce0 \
**UID**: SDOC-SRS-1306 \
**Status**: Active

**Statement**: The screens and messages of closing, forgetting and changing the
folder shall be
translated into French.

**Rationale**: A screen that one language reads fails the other users.

**Comment**: Tests: `test_workspace.py::test_033`,
`test_project_opening.py::test_031`,
`test_home_app.py::test_013`.

### Project selector in the sidebar

**MID**: 1243d9fcbcd64ab09e902c8fecb5e155 \
**UID**: SDOC-SRS-1307 \
**Status**: Active

**Statement**: In the pages of a project of the desktop application, the sidebar
shall show a
project selector. It shall offer the projects of the catalog read (the last
known list when offline) whose folder the application keeps and exists, open or
not, with the project of the page selected. It shall not offer a project never
opened on this computer or one that the catalog does not list, and it shall be
hidden when its list is empty.

**Rationale**: Moving between the projects of a computer should not go through
the home screen.

**Comment**: Tests: `test_project_switch.py::test_001`, `test_002`, `test_009`,
`test_013`; end-to-end `19_project_picker::test_001`;
`test_project_switch.py::test_008`; end-to-end `19_project_picker::test_004`.

### Switch project without the home screen

**MID**: 9157abade8eb483c9805fc009ccee45c \
**UID**: SDOC-SRS-1308 \
**Status**: Active

**Statement**: Choosing a project in the selector shall show it in the window
without going
through the home screen. A project whose server runs shall appear at once, on
the port of its server. A kept project whose server is stopped shall be opened
from its folder, with the checks of the opening from the home screen (catalog
and role, folder present, copy of this project), then shown.

**Rationale**: The checks must not depend on the way the user reaches a project.

**Comment**: Tests: `test_project_switch.py::test_003`, `test_004`, `test_011`;
end-to-end `19_project_picker::test_001`, `test_002`;
`test_project_switch.py::test_016`.

### State of the project that is left

**MID**: 2c829bbbc11349b5a9a74ea316ce9f35 \
**UID**: SDOC-SRS-1309 \
**Status**: Active

**Statement**: The project that is left shall keep its server, except under the
rule of the
number of kept servers. Its changes not sent shall go on leaving, and a running
update or save shall end.

**Rationale**: Leaving a project must not interrupt what it is doing.

**Comment**: Tests: `test_project_switch.py::test_003`, `test_004`; end-to-end
`19_project_picker::test_001`; the sending of the changes is covered by the
existing `test_send_queue.py`, unchanged.

### Refusal of a switch

**MID**: 33817beeb08b45c093ea63ce8b534f1a \
**UID**: SDOC-SRS-1310 \
**Status**: Active

**Statement**: The switch shall be refused, with a message in the sidebar and
without leaving
the page, while an editor is open in the project of the page, and for a project
without access, without folder, whose folder is gone or no longer holds the
project, that is being opened, or whose opening fails or takes too long.

**Rationale**: A refused switch must leave the page and its input as they were.

**Comment**: Tests: `test_project_switch.py::test_005`, `test_006`, `test_007`,
`test_010`,
`test_012`; end-to-end `19_project_picker::test_003`.

### Translation of the selector

**MID**: 442f690e2df1444b94a44953e6341de3 \
**UID**: SDOC-SRS-1311 \
**Status**: Active

**Statement**: The project selector and its messages shall be translated into
French.

**Rationale**: A screen that one language reads fails the other users.

**Comment**: Tests: `test_project_switch.py::test_015`.

### Web server pages unchanged by the selector

**MID**: f5acfa028701471b994b2a3c857b929c \
**UID**: SDOC-SRS-1312 \
**Status**: Active

**Statement**: The pages of the web server, with or without several projects,
shall not change.

**Rationale**: The selector belongs to the desktop application only.

**Comment**: Tests: `test_project_switch.py::test_014`; `invoke test-unit-server
--focus
47_projects` and end-to-end `projects/page_of_another_project`, unchanged.

### Who creates a project

**MID**: b869e14f17844b25b1c1ffae830da925 \
**UID**: SDOC-SRS-1313 \
**Status**: Active

**Statement**: Only a user who is signed in to the server and to Keycloak under
the same
account, and whose Keycloak token lists exactly the group
`/strictdoc/_platform/admins`, shall see *Create a project* on the home screen.
Every screen and every action of the creation shall refuse any other user (403,
with a message), offline and with the simulated catalog too, without writing
anything or asking the server anything.

**Rationale**: Creating a project changes the server for everyone. It is for the
platform
administrators.

**Comment**: Tests: `test_project_creation.py::test_006`, `test_012`,
`test_013`, `test_027`; end-to-end `20_create_project::test_002`;
`test_project_creation.py::test_032`, `test_033`.

### Rules for the path, the title and the folder of a new project

**MID**: 60d5ef4c44c043989d65e48cfa109165 \
**UID**: SDOC-SRS-1314 \
**Status**: Active

**Statement**: The path of the project under the root shall have 1 to 5 names
separated by `/`,
each of 1 to 64 letters, digits, `-` or `_`, starting and ending with a letter
or a digit, none equal (in any case) to `readers`, `reviewers`, `authors`,
`publishers` or `admins`, and without the root at its head. The title shall have
1 to 120 characters with no control character. The local folder shall be absent
with an existing parent, or empty, and shall be neither inside nor around the
folder of another project of the computer. Each refusal shall give its reason.

**Rationale**: The path becomes the names of the Keycloak groups and of the
folders of the
server.

**Comment**: Tests: `test_project_creation.py::test_001` to `test_004`;
`test_project_creation.py::test_029`.

### Refusal of a creation by the server state

**MID**: 507a1aadfadc4fbfb43f47f825f1a3b7 \
**UID**: SDOC-SRS-1315 \
**Status**: Active

**Statement**: The creation shall be refused, without creating anything, when
the server
already has a project or a folder at that path (in any case), a project at a
parent path, or when the root cannot be read with the account. The application
shall never create a folder above the root.

**Rationale**: A creation must not take the place of an existing project or
leave the root.

**Comment**: Tests: `test_project_creation.py::test_008` to `test_011`,
`test_020`; end-to- end `20_create_project::test_003`;
`test_project_creation.py::test_034`.

### Keycloak groups of a new project

**MID**: c1675a7d16254b04afc69f3ecb1cd29d \
**UID**: SDOC-SRS-1316 \
**Status**: Active

**Statement**: Before the creation, and again at its end, the screen shall give
the exact list
of the five Keycloak groups of the project, in this order:
`/strictdoc/<path>/readers`, `reviewers`, `authors`, `publishers`, `admins`.

**Rationale**: The application creates no group. The administrator must know
which ones to
create.

**Comment**: Tests: `test_project_creation.py::test_005`, `test_014`,
`test_016`; end-to-end
`20_create_project::test_001`.

### One-time permission for the creation

**MID**: f2dbd917d78047239b4bfd4fe9aa255c \
**UID**: SDOC-SRS-1317 \
**Status**: Active

**Statement**: The creation shall ask the server for a permission of the scope
`api`, for this
use only, for the account of the session. The token received shall stay in
memory, serve only the calls of the creation, never be given to Git, be written
in no file, keyring, cache, page or log, and be revoked at the end, whether the
creation succeeded or not. A token of another account shall be refused.

**Rationale**: The sign-in holds `read_api` only. The wider permission must be
short and
narrow.

**Comment**: Tests: `test_oauth_gitlab.py::test_037`;
`test_project_creation.py::test_015`, `test_017`, `test_018`; end-to-end
`20_create_project::test_001`; `test_project_creation.py::test_028`, `test_035`,
`test_037`.

### Steps of a successful creation

**MID**: d076492f8ce84095b199e0a50cdf4cf6 \
**UID**: SDOC-SRS-1318 \
**Status**: Active

**Statement**: A successful creation shall write in the chosen folder the
skeleton of
`strictdoc new` with the title typed, save it as a first local commit on `main`,
create the project at the given path under the root (and the missing folders
under the root), send that first content, keep the folder, and have the catalog
read again, which lists the project. *Open the project* shall open it without
asking for a folder.

**Rationale**: The user gets a project that is ready to open, with nothing left
to do on the
server side.

**Comment**: Tests: `test_project_creation.py::test_007`, `test_016`,
`test_023`; end-to-end
`20_create_project::test_001`.

### Failure during a creation

**MID**: 774ee467eb3a4a978e7270e5a2543a0b \
**UID**: SDOC-SRS-1319 \
**Status**: Active

**Statement**: A step that fails before the project exists on the server shall
give the local
folder back its former state and say that nothing was created, naming the
folders of the server that were created and stay empty. After the creation of
the project, nothing shall be deleted: if the first send fails, the folder shall
be kept, the screen shall say so, and the send shall resume by itself as soon as
the server accepts it. A lost answer of the server shall be settled by reading
the project again, and an unknown state shall keep the folder and say so.

**Rationale**: A failure in the middle must neither lose work nor leave the user
guessing.

**Comment**: Tests: `test_project_creation.py::test_019` to `test_025`;
end-to-end `20_create_project::test_004`; `test_project_creation.py::test_023b`,
`test_023c`, `test_036`, `test_038`.

### Translation of the creation

**MID**: f622acc4c3c7462da85ab4b42b1fa405 \
**UID**: SDOC-SRS-1320 \
**Status**: Active

**Statement**: The screens and messages of the creation shall be translated into
French and
shall not name GitLab or the words of the version tool.

**Rationale**: The users of the desktop application work in StrictDoc, not in
GitLab.

**Comment**: Tests: `test_project_creation.py::test_026`; end-to-end
`20_create_project::test_001`; `11_wording` unchanged and passing;
`test_project_creation.py::test_030`, `test_031`.

### State before the updates

**MID**: cd5518174ce04a4ca3b3682f207f5f49 \
**UID**: SDOC-SRS-1321 \
**Status**: Active

**Statement**: Each update of the desktop application that changes the project
shall keep, in
the profile of the user and for that folder, the state of the project just
before it, with its date. The cases are a fast-forward, a merge made without a
question, a merge made for a reader or a reviewer, and a merge resolved by the
user. An update that brings nothing, waits for a choice, is put off, abandoned,
blocked, dropped, deferred or fails shall leave the kept state as it is. The
kept state shall be the one before the first update that the user has not looked
at yet: a new update shall not replace it while it waits, and a state that was
looked at shall be replaced by the next update.

**Rationale**: Two updates in a row must show both. A state that was looked at
must give way to
the next update.

**Comment**: Tests: `test_last_update.py::test_001`, `test_002`, `test_005`;
`test_sync.py::test_074` to `test_079`; `test_last_update.py::test_004`,
`test_006` to `test_009`; `test_sync.py::test_081` to `test_083`.

### Comparison with the state before the updates

**MID**: c1ca3a442a2d4de495902c3849679aac \
**UID**: SDOC-SRS-1322 \
**Status**: Active

**Statement**: The comparison of the desktop application shall accept `previous`
on the left.
It shall compare the state before the updates not yet looked at with the current
state (on the right by default) or with a published version. The label shall
give the date of the update, in the list and in the changelog. The page shall
mark the state as looked at when it shows a result against the current state,
and shall then open again the same way until the next update. The changes that
the user saved in the meantime shall be part of the comparison.

**Rationale**: The user wants to see what the colleagues changed since the last
visit.

**Comment**: Tests: `test_comparison.py::test_028`, `test_029`; end-to-end
`10_sync::test_006`, `test_007`; `test_comparison.py::test_034` to `test_036`.

### No state to compare

**MID**: 7226f96f020a4ff985d62b401daae233 \
**UID**: SDOC-SRS-1323 \
**Status**: Active

**Statement**: Without a kept state, or when the kept state is no longer in the
history of the
project, the page shall say so in a note (200, no result). That is not an error
of the user, and the list shall not offer the entry.

**Rationale**: A missing history is a normal case after a new clone.

**Comment**: Tests: `test_comparison.py::test_028`, `test_030`; end-to-end
`10_sync::test_006` (step 2).

### Only the kept state for `previous`

**MID**: 56c7182660fa4f8bb784c555cdf70fdb \
**UID**: SDOC-SRS-1324 \
**Status**: Active

**Statement**: `previous` shall read only the kept state. Any other value shall
get the
existing message (422): a commit identifier, a revision expression, `previous`
on the right. The identifier shall appear in no page.

**Rationale**: The page must not become a way to read any revision of the
project.

**Comment**: Tests: `test_comparison.py::test_028`, `test_031`, `test_032`;
`test_last_update.py::test_002`, `test_003`; end-to-end `10_sync::test_006`
(step 6).

### Where the user finds the comparison

**MID**: 7cbd737231ca4590a172f0b8d45ebb4c \
**UID**: SDOC-SRS-1325 \
**Status**: Active

**Statement**: The user shall find the screen by the button *Compare versions*,
visible in the
bar of the project of the desktop application. The user shall also find it by
the link *See what changed* of the window *Update the project*, after an update
that changed the project or after a merge that the user resolved.

**Rationale**: The update window is where the question "what changed?" comes up.

**Comment**: Tests: `test_sync.py::test_080`; end-to-end `10_sync::test_006`
(steps 1 and 4),
`test_007`.

### Translation of the comparison texts

**MID**: 4bbe6091170a4c68aa1ffb22d1e2f265 \
**UID**: SDOC-SRS-1326 \
**Status**: Active

**Statement**: The texts of the state before the updates shall be translated
into French and
shall contain no word of Git.

**Rationale**: A screen that one language reads fails the other users.

**Comment**: Tests: `tests/unit/strictdoc/features/i18n/test_i18n.py::test_008`
(complete
catalog), `test_comparison.py::test_033`, `test_sync.py::test_080`;
`BANNED_WORDS` of `10_sync::test_006`.

### Editions of a document

**MID**: 4a83489f7bd841ad81453474f70f2d21 \
**UID**: SDOC-SRS-1327 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: StrictDoc shall name an edition of a document `<UID of the
document>/<edition>` (for example `DOC/A1`) and shall follow, for each document
alone, the suite A1, A2, A, B1, and so on, without regard to the old project
tags or to the other documents.

**Rationale**: Each document has its own versions. A team publishes one document
without freezing the others.

**Comment**: Tests: `test_versioning_documents.py::test_05`, `test_06`,
`test_07`, `test_08`, `test_10`; `test_versioning_documents.py::test_12`

### Identifier of a document in the name of its editions

**MID**: 5a5658e737a040fbbdb239452c8b9d28 \
**UID**: SDOC-SRS-1328 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The prefix of the editions of a document shall be its UID, as it
is. A document without UID, with a UID that a Git tag cannot hold, or whose UID
clashes with an existing tag shall have no prefix, and StrictDoc shall tell the
reason.

**Rationale**: The UID is the only name of a document that does not change when
the document moves. A name that Git or the disk cannot keep would lose the
version.

**Comment**: Tests: `test_versioning_documents.py::test_01` to `test_04`,
`test_11`

### Old project tags

**MID**: 0661af2ca7df42c4a6fecc8f773becfb \
**UID**: SDOC-SRS-1329 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: StrictDoc shall neither change nor continue the old project tags
(`A1`, `A`), and the rules that read them shall give the same result as before.

**Rationale**: Projects already hold such tags. They stay readable and no new
one is created.

**Comment**: Tests: `test_versioning_documents.py::test_09`,
`test_versioning.py`, `test_version_tags.py` (unchanged),
`test_document_version_list.py::test_01`

### Versions screen of a document

**MID**: d2c06efb60524c88b4dde150acd75073 \
**UID**: SDOC-SRS-1330 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The versions screen of a document shall list its editions, the
latest first, then the old project tags under *Versions of the project (old)*.
It shall show each version and compare any two of them. It shall not list the
editions of another document.

**Rationale**: A reader finds the versions of the document in one place, and the
old tags do not disappear.

**Comment**: Tests: `test_document_version_list.py::test_02` to `test_04`,
`57_document_versions::test_009` to `test_013`;
`test_document_version_list.py::test_07`; `57_document_versions::test_014`

### Screens of a document without edition

**MID**: 1070240d06ca4699acb81c647bdd33d3 \
**UID**: SDOC-SRS-1331 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: As long as a document has no edition, the versions screens of the
document and the header of its pages shall be what they were before the
editions, character for character.

**Rationale**: A project that does not publish by document sees no change.

**Comment**: Tests: `57_document_versions::test_008`, `test_001` to `test_007`,
`test_document_version.py::test_01` to `test_04`, `test_06`

### Version of a document

**MID**: d29df2abb49b45fbab1a1aaa5288b5c5 \
**UID**: SDOC-SRS-1332 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The version of a document shall be its latest edition, else the
latest old project tag of its repository.

**Rationale**: One rule gives the version that the header, the PDF bars and the
comparison share.

**Comment**: Tests: `test_document_version.py::test_05` to `test_08`

### Publication of a version of a document in the desktop application

**MID**: f852fc4cb98b499fa72949896654a2bb \
**UID**: SDOC-SRS-1333 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The action *Publish a version* of the desktop application shall
create, for the document that the user chooses, the next edition
`<UID>/<edition>` according to the rules A1, A, B1 of that document, and shall
send it alone to the server. It shall never continue the old project tags.

**Rationale**: A version marks one document as it is now, for everybody.

**Comment**: Tests: `test_publish.py::test_001`, `test_002`, `test_003`,
`test_013`, `test_014`, `test_028`; end-to-end `21_publish_document::test_001`,
`11_wording`; `test_git_service.py::test_create_tag_refuses_an_existing_name`,
`test_push_tag_refuses_a_name_that_is_not_a_tag`,
`test_push_tag_sends_the_tag_not_a_reference_of_the_same_name`

### Documents that the desktop application does not publish

**MID**: ef7658d279f04db9b74765b7c2c35c9c \
**UID**: SDOC-SRS-1334 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The desktop application shall not publish a document without UID,
with a UID that a version cannot hold, with the UID of another document of the
project, or whose UID clashes with an existing version. The window shall say
why, on the row of the document.

**Rationale**: A refusal with a reason lets the user fix the document.

**Comment**: Tests: `test_publish.py::test_025`, `test_026`, `test_027`,
`test_029`; end-to-end `21_publish_document::test_001`;
`test_role_service.py::test_018`

### Who publishes a document in the desktop application

**MID**: b3edb4979c7e4af08994d8177060516d \
**UID**: SDOC-SRS-1335 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The server of the desktop application shall let a publisher and
an administrator of the project publish every document, and an author publish a
document whose `OWNERS` metadata names the author. It shall refuse any other
user without creating a version, and the window shall offer only the documents
that the user may publish.

**Rationale**: The owner of a document decides its versions. A reader and a
reviewer never publish.

**Comment**: Tests: `test_publish.py::test_014`, `test_023`, `test_024`,
`test_031`, `test_032`; `test_permissions.py::test_005`;
`test_sync.py::test_003`; `42_roles` (unchanged)

### Publication needs the server

**MID**: 893ed9938027488b9beac75fff831c2f \
**UID**: SDOC-SRS-1336 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: A publication shall ask the server. Offline, StrictDoc shall
create nothing. A version that cannot be sent shall be removed from the
computer. When two computers publish the same edition at the same time, one
shall win and the other user shall be told, without leaving a version behind.
Two documents shall be published at the same time without hindering each other.

**Rationale**: A version that only one computer has would mean nothing to the
others.

**Comment**: Tests: `test_publish.py::test_004` to `test_012`, `test_015`,
`test_030`

### Words of the publication

**MID**: 9b1ab6efe2d344a3bc024c3896ff0ac8 \
**UID**: SDOC-SRS-1337 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The texts of the publication shall be translated into French and
shall not name the tool that stores the versions.

**Rationale**: The users are authors, not developers (see SDOC-SRS-1248).

**Comment**: Tests: `test_publish.py::test_011`, `test_012`, `test_014`,
`test_015` (`BANNED_WORDS`); `test_i18n.py::test_008`; end-to-end `11_wording`

### Publication menu in the desktop application

**MID**: 1d3ca228e7e24536bd00dd149c783f18 \
**UID**: SDOC-SRS-1338 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The entry *Publish a version* of the menu of the project shall be
active for an author, a publisher and an administrator. A publisher shall be
able to move a document in the tree.

**Rationale**: An author may own documents, and the window then offers them.

**Comment**: Tests: end-to-end `21_publish_document::test_002`, `test_003`;
end-to-end `21_publish_document::test_001` (menu opened by an administrator),
`test_004`

### Version document on the web

**MID**: 3f1d639e574a4683ac7b2f7097ad0b1b \
**UID**: SDOC-SRS-1339 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: Where the project uses the GIT feature, the web server shall
create, for the document chosen with *Version document*, the tag
`<UID>/<edition>` (a draft, then a major edition, one suite for each document)
in the repository that holds the document, and shall send it when the option
`push_on_tag` is on.

**Rationale**: The web server and the desktop application publish the same
versions.

**Comment**: Tests: `53_git_config::test_011`, `test_005`, `test_014`,
`test_018`; `53_git_config::test_020`

### Who publishes a document on the web

**MID**: f9bf7b0a685d41859a0bde2950c6dd78 \
**UID**: SDOC-SRS-1340 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The web server shall let a publisher and an administrator publish
every document, and an author publish a document whose `OWNERS` metadata names
the author. It shall refuse any other user, without creating a tag.

**Rationale**: The rule is the one of SDOC-SRS-1335.

**Comment**: Tests: `53_git_config::test_012`, `test_010`; `42_roles::test_013`;
`test_publish.py::test_032`

### Refusals of the web publication

**MID**: fb911e823c2a4bb4857cb991fe60abe9 \
**UID**: SDOC-SRS-1341 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The web server shall refuse a document without UID, with an
invalid or duplicate UID, or whose UID clashes with an existing tag, with the
reason and without creating a tag.

**Rationale**: The reason tells the user what to change.

**Comment**: Tests: `53_git_config::test_016`, `test_013`;
`53_git_config::test_019`, `test_021`, `test_022`

### Tag of a whole repository

**MID**: f8e7a980a1564a61a83e248a79029ac6 \
**UID**: SDOC-SRS-1342 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: `POST /actions/git/tag` shall answer 410 with a message that says
where to publish, and shall create and send nothing. The page `/git` shall no
longer offer a tag of the repository.

**Rationale**: A version belongs to one document. A script that calls the old
route learns it at once.

**Comment**: Tests: `53_git_config::test_003`, `test_004`, `test_015`;
`test_commit_author.py::test_016`

### Old tags on the web

**MID**: 9525b6e95f2245e3af2ddbd84c6b152b \
**UID**: SDOC-SRS-1343 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The web server shall keep the old project tags readable (`/git`,
`/versions`) and comparable with the editions, and a publication shall not
continue them. The web of a repository without edition shall stay what it was,
except for the publication.

**Rationale**: Existing projects do not lose their history.

**Comment**: Tests: `53_git_config::test_017`; `57_document_versions::test_008`,
`test_009`, `test_011` (unchanged)

### Comparison by document in the desktop application

**MID**: f78796f9827641659760612c0e7991f2 \
**UID**: SDOC-SRS-1344 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The comparison page of the desktop application shall offer, for
each document of the project, its editions in a group named after the document
(title and UID), the latest first, then the old versions of the project under
*Versions of the project (old)*. The list of the left side shall add the state
before the updates, and the list of the right side the current state.

**Rationale**: An author compares the editions of the document that the author
works on.

**Comment**: Tests: `test_comparison.py::test_037`; end-to-end
`14_comparison::test_003`

### Default comparison with editions

**MID**: 82223f61345440bb86ee316eeb1e70e9 \
**UID**: SDOC-SRS-1345 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: Without a value, the comparison shall compare the latest edition
of the first document that has one with the current state. When no document has
an edition, the page and its lists shall stay what they were.

**Rationale**: The page answers the usual question at once.

**Comment**: Tests: `test_comparison.py::test_037`, `test_038`, `test_039`,
`test_002`, `test_006` (unchanged); end-to-end `14_comparison::test_001`,
`test_002` (unchanged)

### Compare an edition

**MID**: a74777c8533d418abaa20b50afe794d5 \
**UID**: SDOC-SRS-1346 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: StrictDoc shall compare an edition with another edition of the
same document, with an old version, with the state before the updates or with
the current state. It shall refuse two editions of two different documents with
a message. Any other value shall get the existing message, without the value.

**Rationale**: Two editions of two documents do not answer a question that an
author asks.

**Comment**: Tests: `test_comparison.py::test_039`, `test_040`, `test_007`,
`test_015` (unchanged)

### Versions read by the commit of their tag

**MID**: 7c5515baa7d7429698477e6de0e4bbcd \
**UID**: SDOC-SRS-1347 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: StrictDoc shall read a version (an edition or an old version)
only by the commit of the tag that has exactly its name. A branch or another
reference with a similar name shall never be read. The comparison shall create,
move and delete no reference.

**Rationale**: A name that looks like a tag must not stand for one. The old tags
stay read only.

**Comment**: Tests: `test_comparison.py::test_041`, `test_042`;
`57_document_versions::test_015` to `test_018`, `test_020`; end-to-end
`14_comparison::test_003`; `test_document_version_list.py::test_08`, `test_09`;
`test_git_service.py::test_write_files_at_commit_uses_a_complete_tree_as_it_is`,
`test_write_files_at_commit_writes_again_a_tree_cut_short`,
`test_write_files_at_commit_refuses_what_is_not_a_commit_name`,
`test_write_files_at_commit_gives_the_folder_of_a_sub_project`

### Cache of the version trees

**MID**: db9e2c86071e48bfbec785293cf71db5 \
**UID**: SDOC-SRS-1348 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The cache of the version trees of the desktop application shall
keep the trees of all the version tags, in both forms and for all the documents.

**Rationale**: A tag that the cache drops would be built again at each
comparison.

**Comment**: Tests: `test_comparison.py::test_043`, `test_025` (unchanged)

### Change bars of the PDF

**MID**: 5b7b0b078ad64ce6bbccf1772951b264 \
**UID**: SDOC-SRS-1349 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The change bars of the PDF shall compare the document with its
latest edition, else with the latest old project tag, read by the commit of the
tag that has exactly that name.

**Rationale**: The bars mark what changed since the last version of this
document.

**Comment**: Tests: `test_changes.py::test_007`, `test_008`, `test_009`,
`test_001` to `test_006` (unchanged)

### One rule for the version shown

**MID**: 41f64ac2239e4d8fb26d05965b9e275f \
**UID**: SDOC-SRS-1350 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The header of a document, its title and the change bars of the
PDF shall follow one rule, the version of SDOC-SRS-1332. The header of a
document without edition shall stay what it was.

**Rationale**: The three places must not name different versions.

**Comment**: Tests: `test_document_version.py::test_09`, `test_10`, `test_01` to
`test_08` (unchanged); `57_document_versions::test_019`, `test_008` (unchanged);
`test_document_version.py::test_11`

### Words of the comparison of editions

**MID**: ebe2472641bc4757ac5b1e66554e2665 \
**UID**: SDOC-SRS-1351 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: The texts added by the editions shall be translated into French,
the subjects of the editions shall be said in the words of the work, and no page
of the comparison shall show a word of Git.

**Rationale**: The users are authors, not developers.

**Comment**: Tests: `test_comparison.py::test_044`; end-to-end
`14_comparison::test_003` (`_assert_no_word_of_git`);
`test_comparison.py::test_045`

## Dependencies between projects

**Type**: SECTION \
**MID**: f7cf3099d21d105873edc5e3834f9f6e \
**UID**: SECTION-SRS-Dependencies

### Dependencies file of a project

**MID**: e94ebe6a7daae509174cdb5e86486540 \
**UID**: SDOC-SRS-1352 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: A project shall declare the documents of other projects that it
follows in the file `strictdoc_dependencies.json` at its root. The file shall
hold the format number 1 and a list of dependencies, each with an alias, a
project path, a document UID and an edition, all four required, and no other
key.

**Rationale**: The file and its history in Git say which edition of which
document the project answers.

**Comment**: Tests: `test_dependency_file.py::test_001`, `test_003`, `test_004`,
`test_022`

### Absent or invalid dependencies file

**MID**: a3f10ca0566b20ec01f2a299cf7e7659 \
**UID**: SDOC-SRS-1353 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: A project without the file shall have no dependency. It shall
refuse a relation to an `ALIAS:UID` that no node answers, as for any missing
UID. A project with an invalid file shall use no dependency, list all
the errors of the file, and open all the same.

**Rationale**: A Git conflict or a typing mistake must not lock the users out of
the project, and must not leave half a list. A project that never declared a
dependency keeps the check on a UID that does not exist.

**Comment**: Tests: `test_dependency_file.py::test_002`, `test_011`, `test_012`,
`test_021`; `test_external_documents.py::test_409_b`; integration
`dependencies/13`, `commands/manage/new/14`; `test_dependency_file.py::test_024`

### Rules of the values of a dependency

**MID**: c5ccd5ece536da957bb1c3ccfd39db3b \
**UID**: SDOC-SRS-1354 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The alias shall be 1 to 16 capital letters, digits or
underscores, and start with a letter. The project shall be a path of 1 to 5
names under the root of the projects, the document a UID that can start a tag,
and the edition an edition name of 16 characters at most. Two dependencies shall
not share an alias, nor a project and a document. A project shall not depend on
itself where its path is known.

**Rationale**: The alias is the prefix of the upstream UIDs, so it must be short
and unambiguous.

**Comment**: Tests: `test_dependency_file.py::test_005`, `test_006`, `test_007`,
`test_008`, `test_009`, `test_010`, `test_023`

### Safety of the dependencies file

**MID**: f01b9b346b1433d908e3700b94d29f64 \
**UID**: SDOC-SRS-1355 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The file shall be a regular file of 64 KiB at most with 100
dependencies at most, never a link or a folder. It shall hold no address: the
address of the upstream repository shall be built from the server of the
settings only, and the folders of the cache shall be named by a hash, never by a
value of the file.

**Rationale**: Whoever writes the file must not be able to send the token of a
user to another server, or to write outside the cache.

**Comment**: Tests: `test_dependency_file.py::test_003`, `test_013`, `test_014`;
`test_dependency_locations.py::test_101`, `test_102`, `test_103`, `test_104`;
`test_dependency_file.py::test_028`

### Stable rewriting of the dependencies file

**MID**: db3527d2c16111ce2ffbde2da6bb96d0 \
**UID**: SDOC-SRS-1356 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The application shall write the file with one line per
dependency, sorted by alias, and replace it all at once. Changing the edition of
a dependency shall change one line.

**Rationale**: Git shows the change of one dependency as one line, and a failed
write leaves the old file.

**Comment**: Tests: `test_dependency_file.py::test_015`, `test_016`, `test_017`,
`test_018`, `test_027`; `test_dependency_file.py::test_026`

### Upstream identifiers with an alias

**MID**: 2c19828aec44c87ff1e3b23c52e1fe7a \
**UID**: SDOC-SRS-1357 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-7`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The UIDs of an upstream document shall be written `ALIAS:UID` in
the project, for example `SYS:REQ-001`. Only an alias that the file declares
shall be recognized.

**Rationale**: A local UID and an upstream UID must never be mistaken for each
other.

**Comment**: Tests: `test_dependency_file.py::test_019`

### Messages of the dependencies in French

**MID**: a07a5433301716b41d69e180abf0a0dd \
**UID**: SDOC-SRS-1358 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The messages of the dependencies file, of the fetch of an edition
and of the loading of an upstream document shall be translated into French.

**Rationale**: The users are authors, not developers.

**Comment**: Tests: `test_dependency_file.py::test_020`;
`test_edition_fetch.py::test_217`; `test_external_documents.py::test_422`;
`test_i18n.py::test_008`; `test_dependency_file.py::test_025`

### Fetch of the followed edition

**MID**: a6716faa0ef104722632901675797587 \
**UID**: SDOC-SRS-1359 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`

**Statement**: The application shall fetch the followed edition of each
dependency, the tag `<UID>/<edition>` of the upstream project with exactly that
name, into a mirror of the cache of the project, and extract its tree, on the
desktop and on the web server.

**Rationale**: Git carries the editions; no other service is needed.

**Comment**: Tests: `test_edition_fetch.py::test_201`, `test_203`, `test_208`;
`test_desktop_fetch.py::test_301`, `test_305`; `test_edition_fetch.py::test_221`

### Names in the cache of the dependencies

**MID**: e45a45f8838662281b970bf330ddb3cc \
**UID**: SDOC-SRS-1360 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The mirrors and the editions shall be named by a SHA-256 hash,
never by a value of the dependencies file. The loading of a dependency shall
read a complete extraction only.

**Rationale**: A tree that was cut short must never be read as an edition.

**Comment**: Tests: `test_edition_fetch.py::test_202`, `test_219`

### Token of the fetch

**MID**: a67e712315fa0f99c92ff1389ce9cad3 \
**UID**: SDOC-SRS-1361 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The token of the user shall go to the configured server only,
through the environment of Git. It shall be in no output, log, configuration of
a mirror, message or file.

**Rationale**: The token gives the rights of the user on the GitLab.

**Comment**: Tests: `test_edition_fetch.py::test_208`, `test_209`, `test_210`;
`test_desktop_fetch.py::test_301`, `test_302`, `test_304`;
`test_desktop_fetch.py::test_307`

### Fetch without network or token

**MID**: 1aae66d7ba02f6d9dfafa9c8cc828b0e \
**UID**: SDOC-SRS-1362 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: Without a network, without a token or with a refused token, the
last extracted edition shall stay in use and a message shall say so.

**Rationale**: Work offline must go on from the last known state.

**Comment**: Tests: `test_edition_fetch.py::test_207`, `test_217`;
`test_desktop_fetch.py::test_303`

### Upstream project that is not found or not allowed

**MID**: 34aa29b5f5dd1cf9255119e7651a896b \
**UID**: SDOC-SRS-1363 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: An upstream project that the server certainly does not have, or
that the user may not read, shall give a clear message, and its mirror and its
editions shall be removed from the cache.

**Rationale**: What a user may no longer read is not kept.

**Comment**: Tests: `test_edition_fetch.py::test_205`, `test_206`

### Upstream tag that is absent

**MID**: 801208ee8299f29d870d2fa801a0547e \
**UID**: SDOC-SRS-1364 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: An upstream tag that does not exist shall give a clear message,
and nothing shall be kept for it.

**Rationale**: The edition is named by a typing mistake or was never published.

**Comment**: Tests: `test_edition_fetch.py::test_203`, `test_204`

### Simultaneous fetches

**MID**: 7ce1d9ee6a75d16692369e3209715a5a \
**UID**: SDOC-SRS-1365 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: Two fetches at the same time shall give one complete tree.

**Rationale**: The desktop and the server run several requests.

**Comment**: Tests: `test_edition_fetch.py::test_213`;
`test_edition_fetch.py::test_222` to `test_227`

### No code from the upstream project

**MID**: eff130a144931da4ca369c0b442a9c69 \
**UID**: SDOC-SRS-1366 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The fetch shall run no hook, no filter and no configuration that
comes from the upstream project or from the computer, and shall write no link of
the upstream project.

**Rationale**: An upstream repository is not trusted.

**Comment**: Tests: `test_edition_fetch.py::test_211`, `test_212`, `test_220`;
`test_desktop_fetch.py::test_306`, `test_308`; `test_edition_fetch.py::test_218`

### Bounded cache of the dependencies

**MID**: 69e7f665f45e56a581cf12caa24b9cb9 \
**UID**: SDOC-SRS-1367 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`

**Statement**: The cache shall hold one tag per dependency, at a depth of 1,
shall refuse an edition of more than 256 MiB or 20 000 files, and shall be
cleaned after each complete fetch of what the dependencies no longer name.

**Rationale**: The cache of a project must not grow without bound.

**Comment**: Tests: `test_edition_fetch.py::test_201`, `test_214`, `test_215`,
`test_216`

### Upstream edition read from the cache only

**MID**: 1382c545c0be267451ef24aa5b76bda0 \
**UID**: SDOC-SRS-1368 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The traceability index shall read the edition of a dependency
from the local cache only, without network and without writing in the
dependencies cache, with the default configuration and never the one of the
upstream project.

**Rationale**: Opening a project must be fast and must not run upstream code.

**Comment**: Tests: `test_external_documents.py::test_401`, `test_402`,
`test_403`, `test_404`, `test_420`

### Prefixed upstream identifiers

**MID**: a0be9d449a94779e50694f3d3e5e80a1 \
**UID**: SDOC-SRS-1369 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-89`

**Statement**: The UIDs, the anchors and the UID of an upstream document shall
be prefixed `ALIAS:`. A local UID that begins with a declared alias, or a local
folder `_dependencies`, shall stop the loading with a message, and the upstream
MIDs shall never collide with the ones of the project.

**Rationale**: The prefix keeps the identifiers of the project unique.

**Comment**: Tests: `test_external_documents.py::test_401`, `test_406`,
`test_414`, `test_415`, `test_418`; integration `dependencies/06`;
`test_external_documents.py::test_427`

### Relation to an upstream requirement

**MID**: af6a369dac3fbeadca4bfaef5cc7b2d1 \
**UID**: SDOC-SRS-1370 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-7`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: A `Parent` or `Child` relation to `ALIAS:UID` shall be resolved
to the node of the followed edition. The matrix, the page of the document, the
search and the page of the item shall link to the page of the frozen edition.

**Rationale**: Requirements trace to the documents of other projects.

**Comment**: Tests: `test_external_documents.py::test_405`, `test_419`;
`test_external_documents_server.py::test_454`, `test_455`, `test_456`;
integration `dependencies/01`, `08`;
`test_external_documents_server.py::test_464`

### Dependency that cannot be loaded

**MID**: 7d9b4a5d53cfcf3846eb25d0639560e6 \
**UID**: SDOC-SRS-1371 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: A dependency that is absent, a file that is invalid, an edition
that is not fetched, a document that is missing, doubled, unreadable or not
supported, or an unknown UID shall give a clear message, and the project shall
open. So shall a relation to an alias that an existing file does not declare.
The relation shall stay written as it is. Without a file of the dependencies,
a relation to an `ALIAS:UID` that no node answers shall stay an error, and so
shall a link in a text to an alias that is not declared.

**Rationale**: The project stays usable and nothing is lost. Removing a
dependency leaves relations to its alias, and they must not lock the project.

**Comment**: Tests: `test_external_documents.py::test_407`, `test_408`,
`test_409`, `test_409_b`, `test_410`, `test_411`, `test_412`, `test_413`,
`test_426`; integration `dependencies/02` to `05`, `13`;
`test_external_documents_server.py::test_468_a`, `test_468`, `test_468_b`,
`test_468_c`, `test_469`, `test_469_b`, `test_469_c`, `test_469_d`; integration
`dependencies/14`; `test_external_documents.py::test_405_b`, `test_423`,
`test_424`, `test_428`; `test_external_documents_server.py::test_458`,
`test_459`, `test_461`, `test_463`, `test_463_b`, `test_463_c`, `test_463_d`,
`test_463_e`, `test_463_f`, `test_463_g`, `test_463_h`, `test_465`; integration
`dependencies/09`, `10`, `11`

### Read-only upstream documents

**MID**: eb2650ed03ee0c04dcec3bcde3b98f7d \
**UID**: SDOC-SRS-1372 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The documents of the dependencies shall be read-only: no route of
editing, commenting, moving, publishing or writing shall reach them, on the web
and on the desktop, for an administrator too, and the project shall never write
them.

**Rationale**: An edition is frozen; it belongs to another project.

**Comment**: Tests: `test_external_documents_server.py::test_451`, `test_452`,
`test_453`, `test_457`, `test_460`; `test_external_documents.py::test_421`;
`test_external_documents.py::test_425`;
`test_external_documents_server.py::test_462`, `test_462_b`, `test_466`,
`test_466_a`, `test_466_b`, `test_467`

### Reading an edition is bounded

**MID**: 3b13751cb37a66b832fe32b65d708664 \
**UID**: SDOC-SRS-1373 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The reading of an edition shall follow no link, shall read no
file outside its tree, and shall stop at 20 000 files and at 16 MiB for a
document.

**Rationale**: An upstream tree is not trusted.

**Comment**: Tests: `test_external_documents.py::test_416`;
`test_external_documents.py::test_416_b` (ceiling of 20 000 files; the ceiling
of 16 MiB is in `test_416`)

### Commands that load the dependencies

**MID**: 95596dad22056d84bbd108c0bccb71d9 \
**UID**: SDOC-SRS-1374 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: Only the HTML export (`html`, `html2pdf`), the web server and the
desktop application shall load the dependencies. The other formats and commands
shall not load them and shall warn. They shall read the file of the
dependencies to tell the declared aliases: a link in a text to a declared alias
shall give a warning, and a link to any other alias shall stay an error.

**Rationale**: No other export writes a document of a dependency. The link of a
declared alias is a known case, not a typing mistake.

**Comment**: Tests: `test_external_documents.py::test_417`, `test_426_b`;
integration `dependencies/07`, `12`;
`test_external_documents_server.py::test_468_a`, `test_468`, `test_468_b`,
`test_468_c`, `test_469`, `test_469_b`, `test_469_c`, `test_469_d`; integration
`dependencies/14`; integration `dependencies/11`

### New major edition of a followed document

**MID**: 97400a57424f37a18323a519e71af9f1 \
**UID**: SDOC-SRS-1375 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`

**Statement**: The application shall look for a new major edition of each
followed document through the network, when the desktop synchronizes a project
and when the web server starts or synchronizes with `/git`. A draft shall not
give a notice. The index and the pages shall never open a connection.

**Rationale**: A project must learn that its upstream document moved on.

**Comment**: Tests: `test_edition_updates.py::test_601`, `test_602`, `test_603`,
`test_604`; `test_edition_switch_server.py::test_661`, `test_662`;
`test_edition_banner.py::test_627`; end-to-end
`22_dependency_edition::test_001`; `test_edition_switch_server.py::test_661_c`,
`test_662_b`, `test_662_c`, `test_662_d`; `test_sync_dependencies.py::test_671`,
`test_672`, `test_674` to `test_677`

### Proposed edition kept in the cache

**MID**: 2ad9b4739f778690100beb80c609d4a5 \
**UID**: SDOC-SRS-1376 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The proposed edition shall be fetched into the cache in advance
and kept by the cleaning while it is proposed. The proposals shall be written in
the file `edition_updates.json` of the dependencies cache, read again with
validation.

**Rationale**: The move to the new edition must need no network.

**Comment**: Tests: `test_edition_updates.py::test_603`, `test_607`, `test_608`,
`test_609`, `test_611`, `test_614`; `test_edition_updates.py::test_614_b`,
`test_617`, `test_618`

### Banner of a new edition

**MID**: fd303cdaedd1c78fe1c6e4f2f2c914bd \
**UID**: SDOC-SRS-1377 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`

**Statement**: A banner shall announce the proposed edition, the document, the
alias and the number of parent requirements that changed (or why they cannot be
counted), on every page of the project, for every role. The values shall be
escaped. The desktop texts shall have no word of Git.

**Rationale**: The reviewers see at once what moved upstream.

**Comment**: Tests: `test_edition_banner.py::test_621`, `test_622`, `test_624`,
`test_628`; end-to-end `22_dependency_edition::test_001`, `test_002`;
`test_edition_switch_server.py::test_663`

### Banner and invalid dependencies file

**MID**: d443953584e447b3728fca397115c066 \
**UID**: SDOC-SRS-1378 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: With an invalid dependencies file, the banner shall show its
errors, shall offer no move, and the move shall be refused without writing the
file.

**Rationale**: The entries of a file that cannot be read would be lost.

**Comment**: Tests: `test_edition_banner.py::test_625`;
`test_edition_switch_server.py::test_652`, `test_655`;
`test_edition_updates.py::test_610`

### Move to the next edition by a publisher

**MID**: 51eaad46b63c8a2006f566b593e8262f \
**UID**: SDOC-SRS-1379 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`

**Statement**: Only the publisher and the administrator of the project shall
move to the next edition. The other roles shall see the banner without the
button and shall be refused with status 403.

**Rationale**: The move changes the traceability of the project.

**Comment**: Tests: `test_edition_banner.py::test_626`;
`test_edition_switch_server.py::test_651`, `test_654`, `test_665`; end-to-end
`22_dependency_edition::test_002`; `test_edition_switch_server.py::test_654_b`,
`test_654_c`

### Effect of the move to a new edition

**MID**: 686d6a45cbdc8b1e00619d1c279a933f \
**UID**: SDOC-SRS-1380 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`

**Statement**: The move shall change the edition of the alias only, record the
reviewed state of the links of the dependency on the edition before, make one
commit of the files it wrote, and build the index again. The links whose parent
changed shall become suspect; the others shall not.

**Rationale**: The suspect links list what the move asks to review.

**Comment**: Tests: `test_edition_banner.py::test_623`;
`test_edition_switch_server.py::test_653`, `test_658`, `test_659`

### Move all or nothing

**MID**: 84430afd30381aad5d70d0dbe08bf57c \
**UID**: SDOC-SRS-1381 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The move shall be refused when the edition is no longer proposed,
when its tree is missing, when the reviewed state cannot be read, and while a
merge waits. A failed write or commit shall put the files back.

**Rationale**: The project must stay in a state that opens.

**Comment**: Tests: `test_edition_switch_server.py::test_656`, `test_657`,
`test_660`

### Commit of the move

**MID**: 0db4b9b5b4fc4b78287252ee32ae8b01 \
**UID**: SDOC-SRS-1382 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`

**Statement**: The commit of the move shall go through the queue of sending on
the desktop, and wait there while the computer is offline. On the web server it
shall stay local until the push of the page `/git`.

**Rationale**: The desktop sends its work as it can; the web user pushes by
hand.

**Comment**: Tests: `test_edition_switch_server.py::test_653`, `test_664`;
`test_edition_switch_server.py::test_654_d`

### Search for new editions without network

**MID**: 56937d4e854c202c593c0c961fd59417 \
**UID**: SDOC-SRS-1383 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: Offline or refused, the search shall keep the last known
proposal, remove nothing, try one connection per run, and show and keep no
token. Its messages shall be in French.

**Rationale**: Work offline must go on.

**Comment**: Tests: `test_edition_updates.py::test_605`, `test_606`, `test_612`,
`test_613`, `test_616`; `test_i18n.py::test_008`;
`test_sync_dependencies.py::test_673`

### Summary of the projects on the desktop home

**MID**: bd796aede7edb1dab6638087ad69da20 \
**UID**: SDOC-SRS-1384 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`

**Statement**: The home screen of the desktop application shall have a section
"Your projects on this computer" with a row for each project whose folder the
application keeps, open or closed: changes not sent, choice waiting, latest
edition, dependencies and open comments. A project that was forgotten, and a
project of the catalog never opened here, shall have no row.

**Rationale**: The author sees what needs attention without opening each
project.

**Comment**: Tests: `test_home_dashboard.py::test_020`, `test_021`, `test_024`;
`test_home_app.py::test_014`, `test_015`; end-to-end
`23_home_dashboard::test_001`; `test_home_dashboard.py::test_001` to `test_003`,
`test_005`, `test_009` to `test_011`, `test_014`, `test_016`, `test_017`,
`test_025`

### Summary read from the disk only

**MID**: c8fe0f5a065156f073b063c90e29fda5 \
**UID**: SDOC-SRS-1385 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: The summary shall be read on the disk and in memory only: no
project server shall start, no connection shall open, and the Python
configuration of a project shall not load. The home page shall appear first and
the summary after it.

**Rationale**: Opening the application must stay fast and quiet.

**Comment**: Tests: `test_home_dashboard.py::test_006`, `test_012`, `test_023`;
end-to-end `23_home_dashboard::test_001`; `test_project_opening.py::test_035`

### Value that cannot be read in the summary

**MID**: 297baff742248dcf4739a7413f56fdac \
**UID**: SDOC-SRS-1386 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: A value that is absent or cannot be read shall show "Unknown" in
its cell for that project only. The other cells and rows shall show, a folder
that is gone shall be said, and the summary shall never fail the home page.

**Rationale**: One broken project must not hide the others.

**Comment**: Tests: `test_home_dashboard.py::test_004`, `test_007`, `test_008`,
`test_015`, `test_018`, `test_019`, `test_021`, `test_022`; end-to-end
`23_home_dashboard::test_003`; `test_home_dashboard.py::test_026`, `test_026_b`,
`test_027`, `test_028`, `test_028_b`, `test_029`; `test_home_app.py::test_018`

### Cells of the summary open the project

**MID**: 29b3e39c0be89bc48a629317ca49aa8f \
**UID**: SDOC-SRS-1387 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: Each cell that holds a value shall open the project: the comments
at `/comments`, the latest edition at the comparison (`/diff`), the other cells
at the home of the project. The page shall come from a closed list, and any
other value shall open the home. Every role shall see every cell; the pages of
the project keep the rights.

**Rationale**: The summary is a way in, not a second set of rights.

**Comment**: Tests: `test_session_token.py::test_019`, `test_020`, `test_021`;
`test_project_opening.py::test_011`, `test_012`, `test_013`;
`test_home_app.py::test_016`; end-to-end `23_home_dashboard::test_002`;
`test_project_opening.py::test_032` to `test_034`, `test_036`

### Words of the summary

**MID**: 8870c3138a058925ed78891ab0bb72c2 \
**UID**: SDOC-SRS-1388 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: The texts of the summary shall exist in English and in French and
shall have no word of the forbidden list of the desktop application.

**Rationale**: The users are authors, not developers.

**Comment**: Tests: `test_home_app.py::test_017`; end-to-end
`23_home_dashboard::test_004`; end-to-end `11_wording`; `test_i18n.py::test_008`

### Summary read again only when it changed

**MID**: 5c3ffeef756100fcb444fd2659392a2b \
**UID**: SDOC-SRS-1389 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: A project shall be read again only when its files or its tags
changed: the count of the comments shall be kept per file (date and size), and
the latest edition per state of the tags.

**Rationale**: The summary of a large project must stay cheap.

**Comment**: Tests: `test_home_dashboard.py::test_006`, `test_012`, `test_013`,
`test_024`; `test_home_dashboard.py::test_030`

### Screen of the dependencies for the administrator

**MID**: 1690a5da1cee42f41388fb80f49d5ca5 \
**UID**: SDOC-SRS-1390 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: The screen of the dependencies (`/dependencies`, on the web and
on the desktop) shall be reserved to the administrator of the project: the table
of the routes and a check in each route. A forged POST from another role shall
be refused and write nothing.

**Rationale**: The file belongs to the project, and a change moves its
traceability.

**Comment**: Tests: `test_dependency_screen_server.py::test_741`, `test_750`;
end-to-end `24_dependency_screen::test_002`;
`test_dependency_screen_server.py::test_742`

### Choice of the upstream project

**MID**: e1db06f11b04133e2e718232b726c189 \
**UID**: SDOC-SRS-1391 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The upstream project shall be chosen in the catalog on the
desktop and typed as a path on the web, never as an address. The path shall
follow the rules of the file, shall not be the project itself, and on the
desktop shall be one of the list.

**Rationale**: The address comes from the settings; nothing typed can point
elsewhere.

**Comment**: Tests: `test_dependency_editor.py::test_705`;
`test_upstream_source.py::test_721`, `test_722`, `test_723`, `test_724`,
`test_725`; `test_dependency_screen_server.py::test_753`

### Editions offered for a dependency

**MID**: b4384dfbd90c38c194d3ee999d4b7c02 \
**UID**: SDOC-SRS-1392 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The editions offered shall be the exact tags `<UID>/<edition>` of
the upstream project, sorted, drafts included. Without network, without access
or without edition, the screen shall give a message and write nothing.

**Rationale**: The administrator may follow a draft on purpose.

**Comment**: Tests: `test_dependency_editor.py::test_701`, `test_702`,
`test_714`; `test_dependency_screen_server.py::test_745`, `test_752`

### Alias of a new dependency

**MID**: 823518b9f2c00794031e4f340b4146c8 \
**UID**: SDOC-SRS-1393 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The screen shall propose an alias, which the administrator may
change. The alias shall follow the rules of the file, shall be unique, and shall
never be the prefix of a local UID.

**Rationale**: A local UID must not change meaning.

**Comment**: Tests: `test_dependency_editor.py::test_703`, `test_705`,
`test_706`; `test_dependency_screen_server.py::test_755`

### Adding a dependency

**MID**: 017768229947c3d22507456786a2c59e \
**UID**: SDOC-SRS-1394 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`

**Statement**: Adding a dependency shall fetch the edition, find it in the
cache, write the file, build the index (which loads the upstream document) and
make one commit with the reviewed state, sent through the queue of the desktop.

**Rationale**: One action leaves the project in a state that opens and is saved.

**Comment**: Tests: `test_dependency_editor.py::test_704`, `test_707`,
`test_717`; `test_dependency_screen_server.py::test_746`, `test_751`; end-to-end
`24_dependency_screen::test_001`; end-to-end
`screens/dependencies/add_and_remove`

### Removing a dependency

**MID**: 1607652a0ec3491fb1ec4c2a9e351cc8 \
**UID**: SDOC-SRS-1395 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The removal shall first list the local relations to `ALIAS:UID`
that become unavailable. It shall be refused while a link `[LINK: ALIAS:...]` of
a text points to the alias. It shall change no document, make one commit and
clean the cache.

**Rationale**: A link in a text that names an absent alias stops the project
from opening.

**Comment**: Tests: `test_dependency_editor.py::test_709`, `test_710`,
`test_716`; `test_dependency_screen_server.py::test_747`; end-to-end
`24_dependency_screen::test_001`

### Following another edition

**MID**: bb42144f04508f321965b4a12a34ad2a \
**UID**: SDOC-SRS-1396 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`

**Statement**: The followed edition shall change to any published edition,
backwards too. The reviewed state of the links shall be kept and the links that
changed shall become suspect, in one commit.

**Rationale**: The administrator may go back after a mistake.

**Comment**: Tests: `test_dependency_editor.py::test_711`, `test_717`;
`test_dependency_screen_server.py::test_748`

### Refusals of the screen

**MID**: 0d67542fde2e9a30e55c22c10dd6840a \
**UID**: SDOC-SRS-1397 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: With an invalid file or a merge that waits, the screen shall show
the errors and write nothing. With a page that is out of date, or two
administrators at once, it shall refuse without writing. When a write, the
rebuilding of the index or the commit fails, it shall put everything back.

**Rationale**: The project must stay in a state that opens.

**Comment**: Tests: `test_dependency_editor.py::test_708`, `test_712`,
`test_713`, `test_718`; `test_dependency_screen_server.py::test_743`,
`test_744`, `test_749`; `test_dependency_editor.py::test_718_b`, `test_719`;
`test_dependency_screen_server.py::test_754`

### Token and words of the screen

**MID**: 19e699cd96f6ccec8d11bf63eec4a6e5 \
**UID**: SDOC-SRS-1398 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The screen shall never show or log the token. Its texts shall be
translated into French and have no word of Git.

**Rationale**: The users are authors, not developers.

**Comment**: Tests: `test_dependency_editor.py::test_702`, `test_715`;
`test_dependency_screen_server.py::test_745`, `test_751`;
`test_upstream_source.py::test_723`; end-to-end
`24_dependency_screen::test_001`; `test_i18n.py::test_008`

## Knowledge base in the desktop application

**Type**: SECTION \
**MID**: 95b4d7c20d094bc3904ac985a7c50b9f

### Settings of the knowledge base

**MID**: c22aa88733d843c39f5241c54270cb7d \
**UID**: SDOC-SRS-1399 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: The desktop application shall read `kb_url` and `kb_mission` in
the settings file, shall write them back unchanged at each save of the settings,
and shall offer no field to change them.

**Rationale**: The deployment writes both, as it writes `gitlab_url`; a save of
the settings screen must not erase them.

**Comment**: Tests: `test_settings.py::test_013`

### Conditions of the knowledge base

**MID**: 9d4ccde3490c4f009167ef990df786ad \
**UID**: SDOC-SRS-1400 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: The knowledge base of an open project shall be set only when
`kb_url` is valid, `kb_mission` is given, Keycloak is used and a Keycloak
session of the Keycloak of the settings exists. Otherwise the project shall
have no knowledge base, the assistant shall work without it and no request
shall go to the base.

**Rationale**: A base without a person to name would answer for nobody.

**Comment**: Tests: `test_ai_settings.py::test_050`, `test_051`, `test_052`,
`test_062`; end-to-end `25_knowledge_base::test_002`;
`test_ai_settings.py::test_056`

### Token of the user on each call

**MID**: 659483c5fa6c468f910096d40ab84f75 \
**UID**: SDOC-SRS-1401 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: Each request to the base shall carry the Keycloak access token of
the signed-in user as a bearer, asked for at the time of the call and kept
nowhere in the client. No token request of a service account and no secret of
the environment shall be needed on the desktop.

**Rationale**: The token is renewed by the application; a copy would outlive the
session.

**Comment**: Tests: `test_client.py::test_009`, `test_010`;
`test_ai_settings.py::test_054`, `test_057`; end-to-end
`25_knowledge_base::test_001`; `test_config.py::test_008`;
`test_client.py::test_016`

### No token, no request

**MID**: c36d5cdc118d43788a9f0bec853ff6e7 \
**UID**: SDOC-SRS-1402 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: When no usable token exists at the time of the call (signed out,
or an expired token that cannot be renewed), no request shall go to the base and
the user shall read a message that asks to sign in again.

When the session ends during a command, the command shall end with the same
kind of message and not with a server error.

**Rationale**: The user must know what to do.

**Comment**: Tests: `test_client.py::test_011`; `test_ai_settings.py::test_052`,
`test_060`

### Refusal of the token by the base

**MID**: 35f534c31d59423e8d1257aa9f92ddc5 \
**UID**: SDOC-SRS-1403 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: When the base answers HTTP 401 or 403, the user shall read a
message that says the base refused the sign-in and asks to sign in again,
without a new attempt. The service account of the web server shall keep its
plain message.

**Rationale**: A second attempt with the same token would give the same answer.

**Comment**: Tests: `test_client.py::test_012`, `test_012_c`, `test_012_d`;
end-to-end `25_knowledge_base::test_003`; `test_client.py::test_012_b`

### Base that cannot be reached

**MID**: 721d18380c564e71ad9b77d3eecd2d4b \
**UID**: SDOC-SRS-1404 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: When the base cannot be reached, the message shall say so without
the token; `/ask`, `/req` and `/verify` shall go on without the base, with a
note, and `/kb` shall answer with a readable error.

**Rationale**: The assistant is useful without the base.

**Comment**: Tests: `test_client.py::test_013`; `test_agent_loop.py::test_008`;
`test_assist_kb.py::test_006`

### Address that is safe for the token

**MID**: ceeb5c31033848718a89d46e40a5b475 \
**UID**: SDOC-SRS-1405 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The token of a user shall go only to an https address, or to an
http address on the loopback of the machine. Any other address shall leave the
project without a knowledge base. The client shall follow no redirection, and in
clear shall use no proxy.

**Rationale**: A token in clear on the network, or sent to a proxy or to another
host, can be read.

**Comment**: Tests: `test_config.py::test_009`; `test_ai_settings.py::test_053`;
`test_client.py::test_015`, `test_015_b`

### No token in files, messages or pages

**MID**: d7126208c9994f0189b8eb9cf4135d30 \
**UID**: SDOC-SRS-1406 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The token shall appear in no file (settings, audit log), no error
message, no representation of the configuration and no page.

**Rationale**: A secret that is written is a secret that leaks.

**Comment**: Tests: `test_config.py::test_010`; `test_client.py::test_014`;
end-to-end `25_knowledge_base::test_001`, `test_003`

### Sign-in and sign-out reach the open projects

**MID**: f2ff0586b0f24c82ae04b299436573b9 \
**UID**: SDOC-SRS-1407 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: A sign-in to Keycloak shall give the knowledge base to the open
projects, and the end of the session shall take it away, without a restart. A
change of the settings shall reach the open projects: they shall make a new
client of the base and forget the missions kept. An error while the AI settings
are read shall not break the sign-in, the renewal or the restore of the
session. Two applications of the settings at the same time shall end with the
latest settings.

**Rationale**: The base follows the session of the user and the settings.

**Comment**: Tests: `test_ai_settings.py::test_055`, `test_058`, `test_059`,
`test_061`, `test_063`; `test_ai_settings.py::test_064`, `test_065`

### Sources of a citation

**MID**: 1f028a876e6242e99c58ba5b19390923 \
**UID**: SDOC-SRS-1408 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: With a base that can be reached, `/kb <question>` on the desktop
shall answer with the source of each cited passage: the reference of the
document, the edition and the section.

**Rationale**: A citation without its source cannot be checked.

**Comment**: Tests: end-to-end `25_knowledge_base::test_001`

### Refusal of a write from a page of another project

**MID**: 61e5039ee4984a08af4dbf96b714736c \
**UID**: SDOC-SRS-1409 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: StrictDoc's web server with several projects shall refuse a write
that comes from a page of another project than the current one, with the status
409 and a message in the language of the server, and shall change nothing. The
project of the page is named in the header `X-Sdoc-Project` or in the parameter
`sdoc_project` of a form. A write that names no project, a read and the portal
shall not be checked.

**Rationale**: The cookie that names the current project is shared by every tab
of the browser. Without the check, a page of one project that stays open could
write into another project.

**Comment**: Tests: `47_projects/test_page_of_another_project.py::test_001` to
`test_005`, `test_007`, `test_008`.

### Each page names its project

**MID**: eb3a9f5bb12642cbae30d52b5f83bb4c \
**UID**: SDOC-SRS-1410 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: StrictDoc's web server with several projects shall put the
project of the page in each page of a project, so that the page sends it back
with its writes. The pages of the portal shall name no project.

**Rationale**: The refusal of SDOC-SRS-1409 needs the project of the page that
sends the write.

**Comment**: Tests: `47_projects/test_page_of_another_project.py::test_006`.

### Catalog read at most once in five minutes

**MID**: b5bcc4dd53a64aec872ebb31da5e4946 \
**UID**: SDOC-SRS-1411 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`

**Statement**: The desktop application shall read the catalog of the projects
from GitLab at most once in five minutes. A fresh list of the signed-in user
shall answer the home screen. The button "Refresh", a new session and a new
launch shall make the next reading ask the server again, and a sign-out shall
delete the list.

**Rationale**: The home screen opens often. A list that is kept for a short time
spares the server and the user a wait, and a change that the user asks for is
not hidden by it.

**Comment**: Tests: `test_catalog_offline.py::test_001` to `test_003`,
`test_013`; `test_catalog_cache.py::test_003`, `test_004`,
`test_006`.

### Content of the kept catalog

**MID**: 77a4f82e98d24fd185a24259ee4b9388 \
**UID**: SDOC-SRS-1412 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The desktop application shall keep the last catalog in one file
`catalog.json` of the cache folder of the user. The file shall hold the
projects, the role of each, the name and the commit address of the user and the
date, and no token. A file that is damaged, of another version or with an
unknown role shall count as no catalog. A reading that began before a sign-out
shall not write the file, and one that began before a refresh shall not make
the list fresh again.

**Rationale**: The file is on the disk of the user and serves the opening
without network (SDOC-SRS-1237). It must hold no secret, and an old reading must
not bring back a list that the user has just dropped.

**Comment**: Tests: `test_catalog_cache.py::test_001`, `test_002`, `test_005`,
`test_006`; `test_catalog_offline.py::test_011`, `test_012`.

### Submodules brought with the project

**MID**: e75e81c20d4b4c42b13ce0156c3aedff \
**UID**: SDOC-SRS-1413 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`

**Statement**: The desktop application shall bring the submodules of a project,
at every level, with the clone and with each update of the project, to the
commit that the project names. A project without submodules shall cost no Git
command, and the update shall wait while a page of the project has an editor
open.

**Rationale**: A project that holds documents in submodules is incomplete
without them, and a part must not change under a user who is typing.

**Comment**: Tests: `test_workspace_submodules.py::test_001`, `test_002`,
`test_007`, `test_008`, `test_009`, `test_010`, `test_011`, `test_025`.

### Submodule on another server

**MID**: f52609f47d694cd9997c8076ec8c0a57 \
**UID**: SDOC-SRS-1414 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The desktop application shall leave out a submodule whose address
leads to another server than the project, relative addresses included, before
anything is taken from the network. It shall give a warning that names the part
and the two servers, and shall send the token of the session to the server of
the project only. The same refusal shall apply to a submodule that the user adds
from the Git screen and to the update from the Git screen.

**Rationale**: The token of the user opens the server of the project. A
submodule must not take it to a server that the project does not name.

**Comment**: Tests: `test_workspace_submodules.py::test_003`, `test_005`,
`test_006`; `test_git_access.py::test_039`, `test_040`.

### Submodule that cannot be brought

**MID**: af9d020e80ac48b59366ce45abbef544 \
**UID**: SDOC-SRS-1415 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The desktop application shall leave out a submodule that cannot
be brought (a server that does not answer, a private part), and a submodule that
holds a commit that exists only on this computer, with a warning in the language
of the application. Such a part shall never cancel a clone, replace the result
of an update or stop the other parts. The download of a part shall not hold the
gate of the project and shall stop after a delay, and a name of a part that
leads outside the Git folder of the project shall leave the other repositories
alone.

**Rationale**: The documents of the project must stay usable when one part
fails, and local work must not be lost.

**Comment**: Tests: `test_workspace_submodules.py::test_004`, `test_012`,
`test_013`, `test_014`, `test_015`, `test_016`, `test_018`, `test_019`,
`test_020`, `test_021`, `test_022`, `test_023`, `test_024`, `test_027`,
`test_028`, `test_029`.

### Address of SSH of the same server

**MID**: 40bb1006e748400b990e81f02cf14940 \
**UID**: SDOC-SRS-1416 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-33`

**Statement**: The desktop application shall bring over HTTPS, with the token of
the session, a submodule whose address is an address of SSH on the same host as
the project.

**Rationale**: The application sends no key and asks nothing of the user. The
same host gives the same server, so the token is the one that serves the
project.

**Comment**: Tests: `test_git_access.py::test_038`.

## Graph database

**Type**: SECTION \
**MID**: 34b4abc6bb4649de9e56af31c229b0d1 \
**UID**: SECTION-SRS-Graph-database

### Traceability index

**MID**: 2c8d7940a23c443f81a7eb373340894e \
**UID**: SDOC-SRS-28 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-7`

**Statement**: StrictDoc shall maintain a complete Traceability Index of all documentation- and
requirements-related information available in a project tree.

### Uniqueness UID in tree

**MID**: 272b8933276d4cd48a78fcfa11899573 \
**UID**: SDOC-SRS-29 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-89`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: For each requirement node, the Traceability Index shall ensure its uniqueness
throughout the node's lifecycle.

**Rationale**: The requirement ensures that the Traceability Index takes of care of validating
the uniqueness of all nodes in a document/requirements graph.

### Detect links cycles

**MID**: 8330d61fd5b1438fa90f127f88903a0d \
**UID**: SDOC-SRS-30 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-47`
- **Type**: `File` \
  **Path**: `strictdoc/core/tree_cycle_detector.py`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-94`

**Statement**: The Traceability Index shall detect cycles between requirements.

### Link document nodes

**MID**: 07a1e7bef11d4fcca86cd31ee5245d8d \
**UID**: SDOC-SRS-32 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-47`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-14`

**Statement**: The Traceability Index shall recognize and maintain the relations between all
documents of a project tree.

**Rationale**:

The relations between all documents are a summary of all relations between these
documents' requirements. This information is useful for:

1) Structural analysis of a requirements/documents graph.
2) Incremental regeneration of only those documents whose content was modified.

### Automatic resolution of reverse relations

**MID**: 2dad5f293bc442eaa98859c4b5eac0d5 \
**UID**: SDOC-SRS-102 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-71`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-48`

**Statement**:

The StrictDoc's graph database shall maintain the requirement relations and
their reverse relations as follows:

- For a Parent relation, the database shall calculate the reverse Child
  relation.
- For a Child relation, the database shall calculate the reverse Parent
  relation.

**Rationale**: The calculation of the reverse relations allows the user interface code to get
and display both requirement's parent and child relations.

**Comment**:

Example: If a child requirement REQ-002 has a parent requirement REQ-001, the
graph database first reads the link `REQ-002 -Parent> REQ-001`, then it
creates a corresponding `REQ-001 -Child> REQ-002` on the go. Both relations
can be queried as follows, in pseudocode:

```
get_parent_requirements(REQ-002) == [REQ-001]
get_children_requirements(REQ-001) == [REQ-002]
```

## Documentation tree

**Type**: SECTION \
**MID**: 4dce611287954289b1c2a6a15c413611

### Finding documents recursively

**MID**: 50b2d5d6eb1140f0a2b980203468a5f7 \
**UID**: SDOC-SRS-115 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-34`
- **Type**: `Parent` \
  **ID**: `DO178-3`

**Statement**: StrictDoc shall discover SDoc documents recursively based on a specified input
path.

**Rationale**: Recursive search allows working with documents located in multiple folders,
potentially spanning over several Git repositories.

## Web/HTML frontend

**Type**: SECTION \
**MID**: fcbf717009ce4cb2a8def7eb7b377654 \
**UID**: SECTION-SRS-Web-HTML-frontend

### General export requirements

**Type**: SECTION \
**MID**: a3603184d571449792f5cd752c978686 \
**UID**: SECTION-SRS-General-export-requirements-2

#### Export to static HTML website

**MID**: 37f17fdd57ff47e9b7f4147adaeabde1 \
**UID**: SDOC-SRS-49 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-30`
- **Type**: `File` \
  **Path**: `strictdoc/export/html/html_generator.py`

**Statement**: StrictDoc shall support generating requirements documentation into static HTML.

#### Web interface

**MID**: 37399be2a8ac46889e3437209f9dffa9 \
**UID**: SDOC-SRS-50 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-31`
- **Type**: `Parent` \
  **ID**: `DO178-6`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-79`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`
- **Type**: `File` \
  **Path**: `strictdoc/server/app.py`
- **Type**: `File` \
  **Path**: `strictdoc/server/routers/main_router.py`

**Statement**: StrictDoc shall provide a web interface.

#### Multi-user editing of documents

**MID**: f97dc050ddab4a08bf1689200118faaa \
**UID**: SDOC-SRS-123 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `DO178-17`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-81`

**Statement**: StrictDoc shall support concurrent use and editing of a single StrictDoc web
server instance by multiple users.

#### Preserve generated file names

**MID**: 8811f0ef33de4365bc66a602a8c184f6 \
**UID**: SDOC-SRS-48 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`

**Statement**: For all export operations, StrictDoc shall maintain the original filenames of
the documents when producing output files.

**Rationale**: Name preservation helps to visually identify which input file an output file
corresponds to.

### Screen: Project tree

**Type**: SECTION \
**MID**: b99ebebdadb94fec968785429cef9002 \
**UID**: SECTION-SRS-Screen-Project-tree

#### View project tree

**MID**: 100fa410f4b443e69c48738899cfb5bd \
**UID**: SDOC-SRS-53 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: StrictDoc's "Project tree" screen shall provide browsing of a documentation
project tree.

**Rationale**: This screen is the main tool for visualizing the project tree structure.

#### Create document

**MID**: eb04abcfd64146f3b7be509afd1693f9 \
**UID**: SDOC-SRS-107 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-3`

**Statement**: StrictDoc's Project Tree screen shall allow creating documents.

#### Delete document

**MID**: de7cda1156e043d7999933a2df630a30 \
**UID**: SDOC-SRS-108 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-3`

**Statement**: StrictDoc's Project Tree screen shall allow deleting documents.

### Navigation

**Type**: SECTION \
**MID**: 9051dac14e9c4080ad433c5c102126b2 \
**UID**: SECTION-SRS-Navigation

#### Sidebar groups

**MID**: f37c01700de3410793f418281988d388 \
**UID**: SDOC-SRS-1208 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: StrictDoc's sidebar shall group the links to the screens of a project by
purpose: analysis, review, versions and administration. A group without
links shall not be shown.

**Rationale**: A flat list of screens grows with every feature. Groups let a user find a
screen by what it is for, and keep the administration apart from the daily
work.

#### Location of a document

**MID**: a409ac97218d40dba56e61d83ed73e3d \
**UID**: SDOC-SRS-1209 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: On every screen of a document, StrictDoc shall show the title of the project
and the folders that hold the document, from the root of the document tree.

**Rationale**: Two documents can have the same title in different folders. The location
tells the user which one is open.

#### Version of a document

**MID**: ad80d79c75f04a64a60ce1ea2472b13f \
**UID**: SDOC-SRS-1210 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`

**Statement**: When the GIT feature is activated, StrictDoc shall show on every screen of a
document the version of the document (SDOC-SRS-1332): its latest edition,
else the latest old project tag of the Git repository that holds the document,
or that the document has no version.

**Rationale**: A reader must know whether the text on the screen is a released version or
work in progress. A document that has its own editions shows its own, not the
tag of the whole repository.

**Comment**: Tests: `test_document_version.py::test_05`, `test_06`;
`57_document_versions::test_019`.

#### Screens in the frame of the project

**MID**: 6e19316108704fb6aaf551eec43c15f9 \
**UID**: SDOC-SRS-1211 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: StrictDoc's web server shall show every screen of a project with the
sidebar and the page header of the project, and the sidebar shall link to
every screen that the project activates.

**Rationale**: A screen without the sidebar leaves the user with no way back and no sign
of the project they are in. A screen that no link reaches is only found by
those who know its address.

#### Actions that the role does not allow

**MID**: ac0078efef484878a1934a0c019263d7 \
**UID**: SDOC-SRS-1212 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`

**Statement**: StrictDoc's web server shall show an action that the role of the user does
not allow as disabled, with the role that the action needs, and shall do
nothing when the user activates it. A screen that the role does not allow
shall say why and link back to the project, in the frame of the project.

**Rationale**: A hidden action tells the user nothing: they do not know that it exists,
nor whom to ask. A disabled action with its reason does.

#### Page of an item

**MID**: ca1b47d75302400aa97519c744abad60 \
**UID**: SDOC-SRS-1213 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: StrictDoc's web server shall show one page per item, with its content, its
links grouped by relation role, its comments and its history in Git, and a
link back to the item in its document. A tab that the project cannot fill
shall be disabled and say why.

**Rationale**: A reader who follows a UID wants to see the item with its links and its
history, without scrolling through the whole document.

#### Simple search

**MID**: dea380e50aed4dee98e3746d215b3e3b \
**UID**: SDOC-SRS-1214 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-95`

**Statement**: When a user searches for a text that is exactly the UID of an item, the web
server shall open the page of that item. The search screen shall offer the kind
of the item, its status and its links as choices, and shall search with the
query that these choices make, together with the text if there is one.

**Rationale**: Most searches look for one known item or for the items of one kind and
status. The query language does that, but a user who does not know it should
not need it.

#### Versions of a document

**MID**: ce411ac26a194ae790c096e03ea3b26c \
**UID**: SDOC-SRS-1215 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: Where the project uses the GIT feature, the web server shall list
the versions of a document with their date (its editions, then the old project
tags, see SDOC-SRS-1330), show the items of the document as they were at a tag
without changing any file, and compare two tags by listing the items that were
added, removed or changed between them.

**Rationale**: A reviewer who receives version B of a document needs to know what changed
since version A, and to read version A again.

**Comment**: Tests: `57_document_versions::test_001` to `test_011`.

#### Layout on a narrow screen

**MID**: 87f09186a8464886b41df190cb8bce04 \
**UID**: SDOC-SRS-1216 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-91`

**Statement**: While the width of the screen is 768 pixels or less, StrictDoc's web server
shall show the content of a screen alone, with a button that switches to the
sidebar and back. The screens that open in the frame of the project, and the
project home, shall not scroll sideways.

**Rationale**: A reviewer who opens an item from a phone has no room for a sidebar next to
the text.

### Screen: Document (DOC)

**Type**: SECTION \
**MID**: 185cfc2d1ed4429ebaf0689f70a8cb0a \
**UID**: SECTION-SRS-Screen-Document-DOC

#### Format-specific document handling

**MID**: 93e6f08c949a48fa98cf86288492d8fd \
**UID**: SDOC-SRS-201 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-3`

**Statement**:

StrictDoc's Document screen shall arrange all CRUD operations according to the
input document format.

Example: If an SDoc document is read from a Markdown file using a dedicated
reader, it shall be written back using a Markdown writer.

#### Read document

**MID**: 9c962637ef7f45b6af6c83964b0a06d9 \
**UID**: SDOC-SRS-54 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-3`

**Statement**: StrictDoc's Document screen shall allow reading documents.

#### Create node

**MID**: 201187122be14ea48d69106d396c6790 \
**UID**: SDOC-SRS-106 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-3`

**Statement**: StrictDoc's Document screen shall allow creating document nodes.

#### Clone node from existing node

**MID**: 9b291b5df5914f13b23fb8c367be0a24 \
**UID**: SDOC-SRS-161 \
**Status**: Active

**Statement**: StrictDoc shall support cloning regular, non-composite document nodes from
existing nodes.

**Rationale**: Simplifies the creation of similar nodes.

#### Update node

**MID**: 13968ae160744e10ba8979eaee2f4f54 \
**UID**: SDOC-SRS-55 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-4`

**Statement**: StrictDoc's Document screen shall allow update document content.

#### Delete node

**MID**: 0ec87f08626a4839b5951d98fef9e0e1 \
**UID**: SDOC-SRS-162 \
**Status**: Active

**Statement**: StrictDoc's Document screen shall support the deletion of document nodes.

#### Create node relation

**MID**: b805e36294764e8f8cb5a88ab8fa0467 \
**UID**: SDOC-SRS-159 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-7`

**Statement**: StrictDoc's Document screen shall creating updating node relations.

#### Update node relation

**MID**: f32c091454c94bc5bd2091e2c4f38582 \
**UID**: SDOC-SRS-158 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-7`

**Statement**: StrictDoc's Document screen shall allow updating node relations.

#### Move requirement / section nodes within document

**MID**: edc02a3a97704007b70b93102c76b278 \
**UID**: SDOC-SRS-92 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-5`

**Statement**: StrictDoc's Document screen shall provide a capability to move the nodes within
a document.

**Rationale**: Moving the nodes within a document is a convenience feature that speeds up the
requirements editing process significantly.

#### Move requirement / section nodes between documents

**MID**: 7a06d1433e4c4b0eaf55ede14507eac9 \
**UID**: SDOC-SRS-94 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-70`

**Statement**: StrictDoc's Document screen shall provide a capability to move the nodes between
documents.

**Rationale**: Moving the nodes within a document is a convenience feature that speeds up the
requirements editing process significantly.

#### Edit Document grammar

**MID**: 197e00dd3b1d42309250c89de23ea51b \
**UID**: SDOC-SRS-56 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-62`

**Statement**: StrictDoc's screen shall allow editing a document's grammar.

**Rationale**: Editing document grammar allows a user to customize the requirements fields.

#### Edit Document options

**MID**: 2706ac7ccb8148edb7b200a1b78c25d6 \
**UID**: SDOC-SRS-57 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-93`

**Statement**: StrictDoc's Document screen shall provide controls for configuring the
document-specific options.

#### Auto-generate requirements UIDs

**MID**: d64f7a0f6ba54672a62634304c54e2d4 \
**UID**: SDOC-SRS-96 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-6`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`
- **Type**: `File` \
  **Path**: `strictdoc/core/analyzers/document_uid_analyzer.py`
- **Type**: `File` \
  **Path**: `strictdoc/commands/manage_autouid_command.py`

**Statement**: StrictDoc's Document screen shall provide controls for automatic generation of
requirements UIDs.

#### Auto-completion for requirements UIDs

**MID**: 956371b6a7824d0b91caa5603faeeae2 \
**UID**: SDOC-SRS-120 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-6`
- **Type**: `Parent` \
  **ID**: `DO178-14`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`

**Statement**: StrictDoc's Document screen shall provide controls for automatic completion of
requirements UIDs.

**Comment**: The automatic completion can be especially useful when a user has to fill in a
parent relation UID.

#### Buttons to copy text to buffer

**MID**: 738b63b7f55b43eb99f5600bd65f5ba7 \
**UID**: SDOC-SRS-59 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-80`
- **Type**: `File` \
  **Path**: `strictdoc/export/html/_static/copy_to_clipboard.js`

**Statement**: StrictDoc shall provide a "copy text to buffer" button for all requirement's
text fields.

#### Page view with the pages of the PDF

**MID**: 4f946ef7f1194dc08bce102104677eed \
**UID**: SDOC-SRS-1260 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SRS-51`

**Statement**: StrictDoc shall lay out the page view of the document screen with the
page measures of the PDF export: paper size, margins, header and footer bands,
text width, font sizes and line heights, title page, table of contents and a page
break before each top-level section.

**Rationale**: An author sees while editing how many pages the exported PDF has and
where its pages break.

**Comment**: Tests: end-to-end `screens/document/page_view_pdf_page_count` (page
counts of the view and of the PDF on the two reference documents),
`screens/document/page_view` (unchanged).

### Screen: Table (TBL)

**Type**: SECTION \
**MID**: 2b5d74dafd6d43f4bab4c05ed4da6f0d \
**UID**: SECTION-SRS-Screen-Table-TBL

#### View TBL screen

**MID**: e12b4c5b4f13444d99279ab445df5bcc \
**UID**: SDOC-SRS-62 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-73`
- **Type**: `File` \
  **Path**: `strictdoc/export/html/generators/document_table.py`

**Statement**: StrictDoc's Table screen shall allow reading documents in a table-like manner.

### Screen: Traceability (TR)

**Type**: SECTION \
**MID**: 3c589969eb6a41c19b1dd246dabadbc8 \
**UID**: SECTION-SRS-Screen-Traceability-TR

#### View TR screen

**MID**: 35d4c1dd30814c2a80918a90081a88b7 \
**UID**: SDOC-SRS-65 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-28`

**Statement**:

StrictDoc shall provide a single document-level traceability screen.

NOTE: This screen helps to read a document like a normal document while the
traceability to this document's parent and child elements is visible at the same
time.

### Screen: HTML2PDF

**Type**: SECTION \
**MID**: 181dfbcbbfac41e18f7fb09af0df8f4e

#### Export to HTML content to PDF (HTML2PDF)

**MID**: f2fd90ad8a2946e7b085233a9c7a8a75 \
**UID**: SDOC-SRS-51 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `DO178-5`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-96`

**Statement**: StrictDoc shall allow exporting documents and entire documentation trees to PDF.

**Rationale**: As required by the parent requirement, PDF is one of the most common
documentation formats.

#### Cross-linking PDF documents from same project tree

**MID**: 50eabada50be47a1938e55fc10814972 \
**UID**: SDOC-SRS-203 \
**Status**: Active

**Statement**: When exporting multiple HTML documents from a same project tree into PDF,
StrictDoc shall preserve all cross-document linking in the output PDF documents.

**Rationale**: This enables navigation between PDF documents within the same project tree,
which can be useful for simplifying the review and tracing work performed by
readers.

#### Custom PDF export template

**MID**: 6cfcb21b3f1949f49d13af6b00d3d37a \
**UID**: SDOC-SRS-160 \
**Status**: Active

**Statement**: StrictDoc shall support the customization of the PDF export template.

### Screen: Project statistics

**Type**: SECTION \
**MID**: ddf15b3113a54107979752ec192e2ded

#### Display project statistics

**MID**: 19f7c2d35237423e950584a4a7aa95a7 \
**UID**: SDOC-SRS-97 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-49`
- **Type**: `Parent` \
  **ID**: `DO178-12`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-29`

**Statement**:

StrictDoc shall provide a Project Statistics screen that displays the following
project information:

- Project title
- Date of generation
- Git revision
- Total documents
- Total requirements
- Requirements status breakdown
- Total number of TBD/TBC found in documents.

**Rationale**: TBD

#### Support for user-provided custom statistics generators

**MID**: 7968fb7612f64504b5a430ccbffe80f1 \
**UID**: SDOC-SRS-154 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-49`

**Statement**: StrictDoc shall support customization of the project statistics screen, enabling
users to define and display their own project-specific statistics.

**Rationale**: Projects often have unique traceability and reporting requirements, and
supporting custom statistics allows StrictDoc to display metrics that are most
relevant to each project's context.

### Screen: Traceability matrix

**Type**: SECTION \
**MID**: 14ad600308434e6baaeef02d3e90b720

#### Traceability matrix

**MID**: 167f6fe66d7247a6bf628ed6c1949275 \
**UID**: SDOC-SRS-112 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-28`
- **Type**: `Parent` \
  **ID**: `DO178-10`
- **Type**: `Parent` \
  **ID**: `DO178-12`

**Statement**: StrictDoc shall provide a traceability matrix screen.

### Screen: Project tree diff

**Type**: SECTION \
**MID**: 544f8ffed8604e63a269a3f953681163

#### Project tree diff

**MID**: aef80cc1a3144564bf23bf3c2a1cfd7f \
**UID**: SDOC-SRS-111 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-75`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-74`
- **Type**: `Parent` \
  **ID**: `DO178-15`

**Statement**: StrictDoc shall provide a project tree diff screen.

### Content search

**Type**: SECTION \
**MID**: 8380fb39beb04d1c9370733bcfafbc01

#### Content search

**MID**: 3e85dd6bf05a4cecb8e070fd81aa333a \
**UID**: SDOC-SRS-155 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-95`

**Statement**: StrictDoc shall provide searching documentation content with queries via a
search bar.

**Rationale**: As per the parent requirement, a search bar with query support enables users to
interactively find specific content without navigating the entire documentation
tree.

## Export/import formats

**Type**: SECTION \
**MID**: 1acdd6ddf9d24dbaa320230402152226 \
**UID**: SECTION-SRS-Export-import-formats

### ReqIF

**Type**: SECTION \
**MID**: a906dfb776334b8985f778f0fe1b79e4 \
**UID**: SECTION-SRS-ReqIF

#### Export/import from/to ReqIF

**MID**: 2bf94015818e4770b2b1947b5fdbb969 \
**UID**: SDOC-SRS-72 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-58`

**Statement**: StrictDoc shall support exporting/importing requirements content from/to ReqIF
format.

#### Standalone ReqIF layer

**MID**: bb52b698d7a544aca420d606e4e51356 \
**UID**: SDOC-SRS-73 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-90`

**Statement**: StrictDoc shall maintain the core ReqIF implementation as a separate software
component.

**Rationale**: ReqIF is a well-defined standard which exists independently of StrictDoc's
development. It is reasonable to maintain the ReqIF codebase as a separate
software component to allow independent development and easier maintainability.

### Excel and CSV

**Type**: SECTION \
**MID**: 0ffda51372b641f6ba460bf5ac8b3627 \
**UID**: SECTION-SRS-Excel

#### Export to Excel

**MID**: f7b587f66dda402dbd58768e2740742f \
**UID**: SDOC-SRS-74 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-60`
- **Type**: `File` \
  **Path**: `strictdoc/backend/excel/export/excel_generator.py`
- **Type**: `File` \
  **Path**: `tests/integration/features/excel/export/20_excel_export_multiple_docs/test.itest`

**Statement**: StrictDoc shall allow exporting SDoc documents to Excel, one Excel sheet per
document.

#### Import from Excel

**MID**: 97b587f66dda402dbd58768e2740742f \
**UID**: SDOC-SRS-152 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-60`
- **Type**: `File` \
  **Path**: `strictdoc/backend/excel/export/excel_generator.py`
- **Type**: `File` \
  **Path**: `tests/integration/features/excel/export/20_excel_export_multiple_docs/test.itest`

**Statement**: StrictDoc shall allow importing Excel documents to SDoc documents, one Excel
sheet per document.

#### Selected fields export

**MID**: 5aa75848972249d5bec8a40812b99d86 \
**UID**: SDOC-SRS-134 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-60`
- **Type**: `File` \
  **Path**: `tests/integration/features/excel/export/03_custom_fields_to_export/test.itest`

**Statement**: StrictDoc Excel export shall allow exporting SDoc documents to Excel with only
selected fields.

## Command-line interface

**Type**: SECTION \
**MID**: 53cfa6296eec45479544e6c5165d7fb9 \
**UID**: SECTION-SRS-Command-line-interface

### General CLI requirements

**Type**: SECTION \
**MID**: 63373c3875404f1c820add84ea057c73

#### Command-line interface

**MID**: 598647eed3a446fe93e2c54b197f830e \
**UID**: SDOC-SRS-103 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-32`
- **Type**: `File` \
  **Path**: `strictdoc/cli/main.py`
- **Type**: `File` \
  **Path**: `strictdoc/cli/cli_arg_parser.py`

**Statement**: StrictDoc shall provide a command-line interface.

### Command: Manage

**Type**: SECTION \
**MID**: 7c6a0efe76b84dcd842ef371796e787e \
**UID**: SECTION-SRS-Command-Manage

#### Command: Auto UID

**Type**: SECTION \
**MID**: bea76afe9bf241eaaf5984b54e00ff76 \
**UID**: SECTION-SRS-Command-Auto-UID

##### Auto-generate requirements UIDs

**MID**: 7daa1310876a421f8e39f8ac25b99c1d \
**UID**: SDOC-SRS-85 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-6`

**Statement**: StrictDoc shall allow automatic generation of requirements UIDs.

## Python API

**Type**: SECTION \
**MID**: a0ed7cdd06ec4f0ab6d3ba56cced8c7e

### StrictDoc Python API

**MID**: a20c5b6a021f4dd5a5a5dda2880c1b87 \
**UID**: SDOC-SRS-125 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-79`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-86`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-87`

**Statement**:

StrictDoc shall provide a Python API for its core functions:

- Reading SDoc files
- Creating traceability graph
- Generating HTML exports
- Converting SDoc to other formats.

## Web server

**Type**: SECTION \
**MID**: 590121ded2074757aa1720b4d8013426

### Web server

**MID**: 409f462f1f4645c8ad24980727a72521 \
**UID**: SDOC-SRS-126 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-83`

**Statement**: StrictDoc shall provide a web server.

**Rationale**: A web server is a precondition for StrictDoc's web interface. A web server can
be available to a single user on their local machine or it can be deployed to a
network and be made accessible by several computers.

## User experience

**Type**: SECTION \
**MID**: 44eb09d0e5b542d5984d234167e6f337

### StrictDoc identification

**MID**: 2bfb3703b218411b87864733bffb59cf \
**UID**: SDOC-SRS-163 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-97`

**Statement**: StrictDoc shall provide 'about' and 'version' commands that display the
project's title, current version, license, and links to the project's web pages.

### Strict mode by default

**Type**: SECTION \
**MID**: 821c01118a9643a188a4ecc5b0cec6a5 \
**UID**: SECTION-SSRS-Strict-mode-by-default

#### Warnings are errors

**MID**: c4e9dce647654deeab8471d04573f8cb \
**UID**: SDOC-SRS-6 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: StrictDoc's default mode of operation shall treat all warnings as errors.

**Rationale**: When warnings are treated as errors, the user becomes aware of potential issues
as soon as they appear.

## Configurability

**Type**: SECTION \
**MID**: 40e7bd8aabdf4cb889e9d7b01b8729e6 \
**UID**: SECTION-SRS-Configurability

### Python configuration file

**MID**: 8777318f4a5b481596ac1f43e73b24c9 \
**UID**: SDOC-SRS-205 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-92`

**Statement**: StrictDoc shall allow configuration of projects settings using a Python file.

### Feature toggles

**MID**: a6e70c0619204a26b135d1e5fca45dd7 \
**UID**: SDOC-SRS-39 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-92`

**Statement**: StrictDoc shall allow a user to select a subset of StrictDoc's available
features by listing them in the Python configuration file.

### 'Host' parameter

**MID**: a8a17295d3e24601891c7d19d5ca67d9 \
**UID**: SDOC-SRS-119 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `DO178-8`

**Statement**: StrictDoc shall support configuring a host/port on which the StrictDoc web
server is run.

## Performance

**Type**: SECTION \
**MID**: bb14fb2c46f34cf1a82b417b57e95853 \
**UID**: SECTION-SSRS-Performance

### Process-based parallelization

**MID**: acd97ca6b9d2451da53168917d96705e \
**UID**: SDOC-SRS-1 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-14`

**Statement**: StrictDoc shall support process-based parallelization for time-critical tasks.

**Rationale**: Process-based parallelization can provide a good speed-up when several large
documents have to be generated.

### Caching of parsed SDoc documents

**MID**: 54602f6d120548c8bbd70d1d25113d53 \
**UID**: SDOC-SRS-95 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-14`

**Statement**: StrictDoc shall implement caching of parsed SDoc documents.

### Incremental generation of documents

**MID**: 6fec2f8c0baa4ddba95bee05ad03a785 \
**UID**: SDOC-SRS-2 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-14`

**Statement**:

StrictDoc shall support incremental generation of documents.

NOTE: "Incremental" means that only the modified documents are regenerated when
StrictDoc is run repeatedly against the same project tree.

### On-demand loading of HTML pages

**MID**: d0c4828ed8434613aae844481bbef1ca \
**UID**: SDOC-SRS-4 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-14`

**Statement**: StrictDoc's web interface shall generate the HTML content only when it is
directly requested by a user.

**Rationale**: Generating a whole documentation tree for a user project can be time consuming.
The on-demand loading ensures the "do less work" approach when it comes to
rendering the HTML pages.

### Precompiled Jinja templates

**MID**: 4e014d3291ce460c993a0ff334eff4a7 \
**UID**: SDOC-SRS-5 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-13`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-14`
- **Type**: `File` \
  **Path**: `strictdoc/export/html/html_templates.py`

**Statement**: StrictDoc shall support a precompilation of HTML templates.

**Rationale**: The StrictDoc-exported HTML content visible to a user is assembled from numerous
small HTML fragments. Precompiling the HTML templates from which the content
gets rendered improves the performance of the HTML rendering.

## Development process requirements

**Type**: SECTION \
**MID**: de3a4de44f474784bf233ea7610eac6c \
**UID**: SECTION-SRS-Quality-requirements

### General process

**Type**: SECTION \
**MID**: cbee3d3e8a9d440abaa58387c342602c

#### Priority handling of critical issues in StrictDoc

**MID**: 27319e3866b8423099774d8770950acd \
**UID**: SDOC-SRS-133 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: All critical issues reported in relation to StrictDoc shall be addressed with
utmost priority.

**Rationale**: Prioritizing major issues ensures StrictDoc remains stable and reliable,
preventing serious problems that could compromise its performance and integrity.

### Requirements engineering

**Type**: SECTION \
**MID**: 47cec130eb3d4583825355f2635e7011 \
**UID**: SECTION-SRS-Requirements-engineering

#### Requirements-based development

**MID**: d0ab977bbb494cbf818c92a1cab1bef0 \
**UID**: SDOC-SRS-128 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-76`

**Statement**: StrictDoc's development shall be requirements-based.

#### Self-hosted requirements

**MID**: b3fff332c2e342ec9dd372ebd49cb64d \
**UID**: SDOC-SRS-91 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-50`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: StrictDoc's requirements shall be written using StrictDoc.

### Implementation requirements

**Type**: SECTION \
**MID**: dfbaabc0529f4cc987358ae0563910e9 \
**UID**: SECTION-SRS-Implementation-requirements

#### Programming languages

**Type**: SECTION \
**MID**: 5eb734a4b8944531aa75f0b71ef22d52 \
**UID**: SECTION-SRS-Programming-languages

##### Python language

**MID**: 4053ea6c8f6c4c29b89fea0e39912861 \
**UID**: SDOC-SRS-8 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-69`

**Statement**: StrictDoc shall be written in Python.

**Rationale**: Python has an excellent package ecosystem. It is a widely used language. It is
most often the next language for C/C++ programming community when it comes to
the tools development and scripting tasks.

#### Cross-platform availability

**Type**: SECTION \
**MID**: 131af6457a9f43299306e6dc9fce65a7 \
**UID**: SECTION-SRS-Cross-platform-availability

##### Linux

**MID**: ceee07bdc9bd42fc9a4d0e9b4bfc312f \
**UID**: SDOC-SRS-9 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-67`

**Statement**: StrictDoc shall support the Linux operating systems.

##### macOS

**MID**: f8c7586e1b324480ac0bd153e068350d \
**UID**: SDOC-SRS-10 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-67`

**Statement**: StrictDoc shall support the macOS operating system.

##### Windows

**MID**: 6af3dbb1e05244579622d3d2a26b5413 \
**UID**: SDOC-SRS-11 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-67`

**Statement**: StrictDoc shall support the Windows operating system.

### Implementation constraints

**Type**: SECTION \
**MID**: 852396c217184ba98a0d26b92f36fd04 \
**UID**: SECTION-SRS-Implementation-constraints

#### Use of open source components

**MID**: 83d5c896004948b48c3597d58267dafa \
**UID**: SDOC-SRS-89 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `DO178-7`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-39`
- **Type**: `File` \
  **Path**: `pyproject.toml`

**Statement**: StrictDoc shall be built using only open source software components.

**Rationale**: No commercial/proprietary dependency chain ensures that StrictDoc remain free
and open for everyone.

#### No heavy UI frameworks

**MID**: b22bf982e73246a79a5ba4ae653d21e5 \
**UID**: SDOC-SRS-14 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-90`

**Statement**:

StrictDoc shall avoid using large and demanding UI frameworks.

NOTE: An example of frameworks that require a very specific architecture: React
JS, AngularJS.

#### No use of NPM

**MID**: 309e4108c1fa47e99d4331af642f3b81 \
**UID**: SDOC-SRS-15 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-90`

**Statement**: StrictDoc shall avoid extending its infrastructure with anything based on
NPM-ecosystem.

**Rationale**: StrictDoc already deals with the Python/Pip/Pypi ecosystem. The amount of
necessary maintenance is already quite high. NPM is known for splitting its
projects into very small parts, which increases the complexity of maintaining
all dependencies.

#### No use of JavaScript replacement languages (e.g., Typescript)

**MID**: b9cacb97a045418385c7f870b23ac063 \
**UID**: SDOC-SRS-16 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-90`

**Statement**: StrictDoc shall avoid using JavaScript-based programming languages.

**Rationale**: The development team does not have specific experience with any of the JS
alternatives. Staying with a general subset of JavaScript is a safer choice.

#### Monolithic application with no microservices

**MID**: 70f05a744a0546909dc5b69de88ad41f \
**UID**: SDOC-SRS-87 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-82`

**Statement**: StrictDoc shall avoid using microservices and microservice-based architectures.

**Rationale**: The project is too small to scale to a multi-service architecture.

**Comment**: This requirement could be re-considered only if a significant technical pressure
would require the use of microservices.

#### No reliance on containerization

**MID**: 7d68821750a54cb5833b608cfc278f47 \
**UID**: SDOC-SRS-88 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-82`

**Statement**: StrictDoc shall avoid using containers and containerization technologies.

**Rationale**: Containers are significant extra layer of complexity. They are hard to debug.

**Comment**: This constraint does not block a StrictDoc user from wrapping StrictDoc into
their containers.

### Coding constraints

**Type**: SECTION \
**MID**: e4e5b9934e074cdb9567fa197db20a4a \
**UID**: SECTION-SRS-Coding-constraints

#### Use of asserts

**MID**: 61d96cd1d03e40c48187ee67ac0b65f6 \
**UID**: SDOC-SRS-40 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**:

StrictDoc's development shall ensure a use of assertions throughout the project
codebase.

NOTE: At a minimum, the function input parameters must be checked for validity.

#### Use of type annotations in Python code

**MID**: 72b5b0c925cf4ef49749b7e466675df1 \
**UID**: SDOC-SRS-41 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: StrictDoc's development shall ensure a use of type annotations throughout the
project's Python codebase.

### Linting

**Type**: SECTION \
**MID**: 61e87567580045378d970b327d218cac \
**UID**: SECTION-SRS-Linting

#### Compliance with Python community practices (PEP8 etc)

**MID**: 6c0163c56ade49faa353ec06cbd676cd \
**UID**: SDOC-SRS-42 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-90`

**Statement**: StrictDoc's development shall ensure that the project's codebase is compliant
with the Python community's modern practices.

### Static analysis

**Type**: SECTION \
**MID**: 3029f97a1276499dbbd5d7c71691908e \
**UID**: SECTION-SRS-Static-analysis

#### Static type checking

**MID**: 2cc9b494ca6248058b6bf63b6e2c1cfa \
**UID**: SDOC-SRS-43 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`
- **Type**: `File` \
  **Path**: `tasks.py`

**Statement**: StrictDoc's development shall include a continuous type checking of StrictDoc's
codebase.

### Testing

**Type**: SECTION \
**MID**: 3aba8ca86d404ba9a063ce125489f35b \
**UID**: SECTION-SRS-Testing

#### Unit testing

**MID**: 2731c64ab32146eeb4b8167df4a34540 \
**UID**: SDOC-SRS-44 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-77`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: StrictDoc's development shall provide unit testing of its codebase.

#### CLI interface black-box integration testing

**MID**: 70ef3986cfc4437bbb10288d3b55958c \
**UID**: SDOC-SRS-45 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-77`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: StrictDoc's development shall provide complete black-box integration testing of
its command-line interface.

#### Web end-to-end testing

**MID**: a42c65f1a53b4c9bb50bc2a1ecb855cb \
**UID**: SDOC-SRS-46 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-77`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**: StrictDoc's development shall provide complete end-to-end testing of the web
interface.

#### At least one integration or end-to-end test

**MID**: c90f35ab9a7f4c29a418557151878b9f \
**UID**: SDOC-SRS-47 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-77`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-78`

**Statement**:

Every update to the StrictDoc codebase shall be complemented with a
corresponding provision of at least one test as follows:

- For web interface: at least one end-to-end test.
- For command-line interface: at least one black-box integration test.
- For internal Python functions: at least one unit test.

NOTE: This requirement implies that no modifications to StrictDoc's
functionality can be merged unless accompanied by at least one test.

**Rationale**: This requirement ensures that every new feature or a chance in the codebase is
covered/stressed by at least one test, according to the change type.

## Code hosting and distribution

**Type**: SECTION \
**MID**: 83bdb9731e78431cb48d584d279443b4

### Code hosting

**Type**: SECTION \
**MID**: dbd186fae9624fd6af8aeb55edfaa43b \
**UID**: SECTION-SRS-Code-hosting

#### GitHub

**MID**: b112c60bc2f34114ab1f3361a1a10a00 \
**UID**: SDOC-SRS-12 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-38`
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-82`

**Statement**: StrictDoc's source code shall be hosted on GitHub.

### StrictDoc license

**MID**: bd949cbbe07c4cb29492ea0c8e5c1eec \
**UID**: SDOC-SRS-118 \
**Status**: Active
**Relations**:
- **Type**: `Parent` \
  **ID**: `SDOC-SSS-40`
- **Type**: `File` \
  **Path**: `LICENSE`
- **Type**: `File` \
  **Path**: `NOTICE`

**Statement**: All StrictDoc software shall be licensed under the Apache 2 license.
