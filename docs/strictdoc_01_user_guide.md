# User Guide

**Grammar**: strictdoc_01_user_guide.gra.md \
**UID**: SDOC_UG \
**Version**: Git commit: @GIT_VERSION, Git branch: @GIT_BRANCH \
**Date**: @GIT_COMMIT_DATETIME \
**Enable MID**: True \
**View style**: Inline \
**Node in TOC**: True

## Introduction

**Type**: SECTION \
**MID**: 75a595ff028741d0bf9067bba8fb787a

**Type**: TEXT \
**MID**: 27023bf63c414fd998437961c77a0e2e

StrictDoc is software for technical documentation and requirements management.

Summary of StrictDoc features:

- The documentation files are stored as human-readable text files.
- StrictDoc supports two input document formats: SDoc (\*.sdoc) and
  Markdown (\*.md, see [LINK: SECTION-UG-Markdown-support]).
- StrictDoc reads these files and builds an in-memory representation of a
  document tree.
- From this in-memory representation, StrictDoc can generate the documentation
  into a number of formats including HTML, Markdown, ReqIF, PDF, JSON, Excel.
- StrictDoc has a web-based user interface which allows viewing and editing
  the documents and requirements. The changes are written back to .sdoc files
  and Markdown files.
- The focus of the tool is modeling requirements and specifications documents.
  Such documents consist of multiple statements like "system X shall do Y"
  called requirements.
- The requirements can be linked together to form the relationships, such as
  "parent-child". From these connections, many useful features, such as
  [Requirements Traceability](https://en.wikipedia.org/wiki/Requirements_traceability)
  and Documentation Coverage, can be derived.
- Document grammar and custom fields support. The StrictDoc's grammar can be
  extended to support arbitrary special fields, such as "PRIORITY", "OWNER",
  or even more specialized fields, such as
  "Automotive Safety Integrity Level (ASIL)" or "Verification method".
  See [LINK: SECTION-UG-DOCUMENT-GRAMMAR].
- Good performance of the [textX](https://github.com/textX/textX)
  parser and parallelized incremental generation of documents: generation of
  document trees with up to 2000–3000 requirements into HTML pages stays within
  a few seconds. From the second run, only changed documents are regenerated.
  Further performance tuning should be possible.

See also a summary of StrictDoc's existing limitations: [LINK: SDOC_UG_LIMIT].

### Contact the developers

**Type**: SECTION \
**MID**: bcd0cf7c13cf4cf2ab176455aedc0c90 \
**UID**: SDOC_UG_CONTACT

**Type**: TEXT \
**MID**: 3ae6491057674be1abf057b7e0d9bf21

Join the StrictDoc mailing list on groups.io: <https://groups.io/g/strictdoc>.
As of Q1 2025, this is the primary channel for general discussions and
announcements about StrictDoc, uniting three previously separate communities:
email, GitHub, and Discord.

For more interactive discussions, join us in Discord. Here is the invitation
link: <https://discord.gg/4BAAME9MmG>.

The developers can be also contacted via email: Stanislav Pankevich
<s.pankevich@gmail.com> and Maryna Balioura
<mettta@gmail.com>.

See also [LINK: SDOC_FAQ] for common topics and [LINK: SDOC_TROUBLESHOOTING] for
troubleshooting the most common issues.

#### StrictDoc office hours

**Type**: SECTION \
**MID**: 8e4ede8cdc70402b91a59026d31a7020

**Type**: TEXT \
**MID**: c46def916b6f4df692c95f47414feebb

The StrictDoc team hosts a weekly 1-hour office hours meeting.

StrictDoc Office Hours provide an open space for users and contributors to
connect with the core team. Spontaneous participation is highly encouraged –
feel free to join at any time with questions, ideas, or feedback. By default,
these slots are used for StrictDoc development unless a specific topic is agreed
upon in advance.

The goal is to balance core development priorities with community-driven input.
While the team follows a focused roadmap, these sessions create space for
discussing feature requests, improvements, and other topics that matter most to
users – especially active contributors. Agenda updates will be posted in the
calendar when applicable.

Here is a
[public Google calendar](https://calendar.google.com/calendar/embed?src=9e52bdb79398efa1c138c5938a54d48918b2858a9564f7326477879ec27c34b3%40group.calendar.google.com&ctz=Europe%2FBerlin)
to subscribe to.

When adding the calendar, it's recommended to enable notifications for new and
updated events. This ensures you'll be informed if an event's agenda is updated
with announcements or if the event is canceled.

## Examples

**Type**: SECTION \
**MID**: e0a00ca3085f444187050ce9576aa31b

### Hello World

**Type**: SECTION \
**MID**: 2122186075e8455181178b01331101fa \
**UID**: SDOC_UG_HELLO_WORLD

**Type**: TEXT \
**MID**: ffbdb80fb21d48adbaeffb782d7994a2

"Hello World" example of the SDoc text language:

```strictdoc
[DOCUMENT]
TITLE: High-Level Requirements
PREFIX: HLR-

[REQUIREMENT]
UID: HLR-1
TITLE: Initial high-level requirement
STATEMENT: >>>
The system shall provide a hello world application.
 <<<
```

---

Open a command-line terminal program supported on your system.

Once you have `strictdoc` installed (see [LINK: SDOC_UG_GETTING_STARTED]
below), use the `strictdoc new` command to generate a hello world project
skeleton.

```text
cd <a parent folder of your choice>
```

Run StrictDoc as follows:

```text
strictdoc new hello_world
```

The expected output:

```text
╔════════════════════════════════════════════════════════════╗
║            StrictDoc project skeleton created              ║
╚════════════════════════════════════════════════════════════╝

Location: hello_world

Next steps:

1. Change into the project directory

  cd hello_world

2. Export static HTML documentation

  strictdoc export .

3. Start the web server

  strictdoc server .

Total execution time ........................................ 0.01s
```

### StrictDoc Examples repository

**Type**: SECTION \
**MID**: 83369fc77d584407b530b179a449479b

**Type**: TEXT \
**MID**: d6bde8e4055b42138d216b48692c8f26

The
[strictdoc-examples](https://github.com/strictdoc-project/strictdoc-examples)
repository contains a collection of basic examples. Visit the repository and
read its README for details.

### StrictDoc Templates repository

**Type**: SECTION \
**MID**: 0a736f05ab154b2599988b63201d4f10

**Type**: TEXT \
**MID**: 47c2088447d7452ba28962ee220ba63a

The
[strictdoc-templates](https://github.com/strictdoc-project/strictdoc-templates)
repository contains a growing collection of templates from the industry
standards like DO-178C (aviation) and ECSS-E-ST-40C (space).

### Other examples

**Type**: SECTION \
**MID**: 2b2e39c48cc740e5b8452d76881f667d

**Type**: TEXT \
**MID**: 2eaa8bfe5a354fcbb704ea7fd94f3a0a

For a more comprehensive example, check the source file of this documentation
which is written using StrictDoc:
[strictdoc_01_user_guide.sdoc](https://github.com/strictdoc-project/strictdoc/blob/main/docs/strictdoc_01_user_guide.sdoc).

- [StrictDoc HTML export (this website)](https://strictdoc.readthedocs.io/en/latest/)

## Installing StrictDoc

**Type**: SECTION \
**MID**: 821b818006a14ed7aeb025d9ac8fe8b6 \
**UID**: SDOC_UG_GETTING_STARTED

### Requirements

**Type**: SECTION \
**MID**: 4e9f094a7b2949edb23c817c5e2276e4

**Type**: TEXT \
**MID**: e7e4c2982d8e49deaa9b7413a09a4efa

- Python 3.10+
- macOS, Linux or Windows
- Command-line terminal program

Depending on an operating system, a terminal program can be, for example:

- `Terminal` or `iTerm2` on macOS
- `Gnome Terminal` or `konsole` on Linux
- `Terminal` or `PowerShell` on Windows.

A terminal program is required to input all the commands outlined in this user
guide.

### Installing StrictDoc as a Pip package (recommended way)

**Type**: SECTION \
**MID**: 914da2bf10364a6fbd9fc7f48b96c6e5

**Type**: TEXT \
**MID**: 872a60c673854cfd909787f2379d88c7

```text
pip install strictdoc
```

### Installing "nightly" StrictDoc as a Pip package

**Type**: SECTION \
**MID**: b3e2c50e2d7e46acbce7ea0c646776ca

**Type**: TEXT \
**MID**: 867f22a2767a434586d1ee4f7ee161fb

Sometimes, it takes a while before the latest features and fixes reach the
stable Pip release. In that case, installing a Pip package from the Git
repository directly is possible:

```text
pip install -U --pre git+https://github.com/strictdoc-project/strictdoc.git@main
```

### Installing StrictDoc into a Docker container

**Type**: SECTION \
**MID**: 9e95ac9422f44aae92c0615176153815

**Type**: TEXT \
**MID**: 32e04944c2a14ead93248ff1ea37a68d

StrictDoc can be installed with a dedicated Docker image.

To build the image:

```text
docker build . \
    --build-arg STRICTDOC_SOURCE=pypi \
    -t strictdoc:latest
```

The `STRICTDOC_SOURCE` argument is optional (default value is `pypi`) and
can be used to specify which Git revision the container shall check out when
installing StrictDoc with `pip install`. Possible values: a branch name, e.g.,
`main`, or a commit hash.

To run the container:

```text
docker run \
    --name strictdoc \
    --rm \
    -e HOST_UID=$(id -u) \
    -e HOST_GID=$(id -g) \
    -v "$(pwd):/data" \
    -i -t \
    strictdoc:latest \
    /bin/bash -c "strictdoc export --formats=html"
```

**`docker run` options breakdown**

<table>
<thead>
<tr><th><strong>Option</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td><code>--rm</code></td><td>Remove container when it is exited.</td></tr>
<tr><td><code>HOST_UID</code> and <code>HOST_GID</code></td><td>These environment variables are used to tell the container that it should create a <code>strictdoc</code> user that has these values. This enables the content generated by the container to be visible outside the container under the permissions of the host user.</td></tr>
<tr><td><code>-v "&lt;folder on host&gt;:/data"</code></td><td>Normally the folder on the host should be the folder with the StrictDoc documentation. The <code>/data</code> folder must always be specified without change because that's where the Docker container is designed to operate.</td></tr>
<tr><td><code>/bin/bash -c "..."</code></td><td>This command shall typically be <code>strictdoc export</code> but it can also be skipped in which case the <code>docker run</code> will enter the container with SSH.</td></tr>
</tbody>
</table>

If entering the container manually, the `strictdoc` command can be run as
follows:

```text
bash-5.1# strictdoc export .
bash-5.1# exit
```

The documentation shall be generated to `./output/html` which is accessible
both on the host and inside the container.

### Installing StrictDoc as a Snap package (not maintained)

**Type**: SECTION \
**MID**: e441594df15841d38f717194b722f3de

**Type**: TEXT \
**MID**: 2adfe1bc6be542c3885ca4ea80b8d6e1

This way of installing StrictDoc is not maintained anymore. If you want to
use it, refer to the instructions located in `developer/snap/README.md`.

### Installing StrictDoc with Nix

**Type**: SECTION \
**MID**: 4af1193170a7416d81a799344dfc8ed6

**Type**: TEXT \
**MID**: 2045b5e37fc34a83b7457c43d816bf2c

StrictDoc is
[packaged in nixpkgs](https://search.nixos.org/packages?query=strictdoc) as
`strictdoc`.

You can try it without installing with `nix-shell`:

```text
nix-shell -p strictdoc
```

or `nix run`:

```text
nix run nixpkgs#strictdoc
```

Or you can add it to your system's packages with:

```nix
environment.systemPackages = [
    pkgs.strictdoc
];
```

## Running StrictDoc

**Type**: SECTION \
**MID**: 6cc72bf1a2a94999954e148a6bef374c

### Static HTML export

**Type**: SECTION \
**MID**: 1685e4d63d9746b784b4a55f17b0de30 \
**UID**: SECTION-UG-Static-HTML-export

**Type**: TEXT \
**MID**: c092847abfa04295b63f943c951f24c8

The easiest way to see the static HTML export feature in action is to run the
[LINK: SDOC_UG_HELLO_WORLD] example.

The `export` command is the main producer of documentation. The native export
format of StrictDoc is HTML. The `export` command supports a number of
parameters, including the option for selecting export formats (HTML, Markdown,
Excel, etc.). The options can be explored with the `--help` command.

```text
strictdoc export --help
```

### Web server

**Type**: SECTION \
**MID**: 1a059d3ae7da45f8b53f3d74f3580980 \
**UID**: SECTION-UG-Web-server

**Type**: TEXT \
**MID**: 1fc9f6f4f84d47439bf6aa3404227ca4

StrictDoc supports a web-based user interface. The StrictDoc web server is
launched via the `server` command which accepts a path to a documentation tree
as a parameter.

```text
strictdoc server .
```

The `server` command accepts a number of options. To explore the options, run:

```text
strictdoc server --help
```

StrictDoc uses `127.0.0.1` as a default host and `5111` as a default port.
When running within Docker, the host argument `--host` can be specified, for
example, `--host 0.0.0.0` or a more specific host or IP address. The host and
port can be also configured in the Python config file, see
[LINK: SECTION-UG-Host-and-port].

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The implementation of the web interface is work-in-progress.
See [LINK: SDOC_UG_LIMIT_WEB] for an overview of the existing limitations.

</div>

#### Live reload (--watch)

**Type**: SECTION \
**MID**: 3556cc0790954c0dadab5da0c80cdfcc

**Type**: TEXT \
**MID**: f48a8731afa84849af3c06f302d24c98

The `--watch` option enables automatic detection of file changes and live
reload of all connected browsers:

```text
strictdoc server --watch .
```

When `--watch` is active, StrictDoc monitors the input document files for
changes. If a file is modified by an external tool (such as a text editor or a
version control operation), StrictDoc rebuilds the documentation tree and sends
a reload signal to all connected browser tabs.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Live reload is triggered only by external changes to the watched files. Edits
made through the StrictDoc web interface itself do not trigger a reload, since
the server already handles those changes internally.

</div>

### Security considerations

**Type**: SECTION \
**MID**: 9f7fcbdd8e564af8986349deb09745a5 \
**UID**: SECTION-UG-Security-considerations

**Type**: TEXT \
**MID**: 4fa89608f70e4a84a0e4b2930da28bbe

<div class="sdoc-admonition sdoc-warning" role="note">
<p class="sdoc-admonition-title">Warning</p>

**TL;DR**: StrictDoc's web server is not yet hardened against unsafe use. Making
StrictDoc safe for deployment in public networks is an ongoing effort.

Using StrictDoc's command-line and web interfaces should be more secure if the
web server is not deployed on a public network.

</div>

Due to current constraints (refer to [LINK: SDOC_UG_LIMIT_WEB]), StrictDoc
requires running a server through a command line interface in one window or OS
process, and separately committing changes to documents using Git in another
window or OS process. Deploying StrictDoc as a shared web server is impractical,
as it still requires manual commits to SDoc files via the server's command line
using Git. The future development plan for StrictDoc aims to enable its use as a
standalone server application, which includes resolving the following
security-related issues.

What makes StrictDoc's web server unsafe:

- The web interface is not fully hardened against unsafe inputs, such as
  malformed strings or files. The web server does not perform comprehensive
  sanity checks on the size and validity of inputs across all its HTTP
  endpoints.
- StrictDoc uses the [pickle](https://docs.python.org/3/library/pickle.html)
  module to cache SDoc files, significantly improving performance. However, the
  pickle module is not secure. The pickled files are currently stored in the
  /tmp folder, which poses risks under certain circumstances.
- The security-related properties of the textX/Arpeggio parser are not
  understood yet. We have opened a request to track this upstream:
  [textX -  Security considerations (#422)](https://github.com/textX/textX/discussions/422).
- Several uses of regular expressions may be unsafe, some of which have been
  identified by GitHub's CodeQL analyzer.
- The security aspects of StrictDoc's dependencies have not yet been analyzed.

Known security-related issues are tracked on GitHub, under the
["Security" label](https://github.com/strictdoc-project/strictdoc/issues?q=is%3Aissue+is%3Aopen+security+label%3ASecurity).
As StrictDoc becomes usable without command-line access, all known issues will
need to be addressed or acknowledged as known limitations.

We are committed to continuously enhancing the functionality and security of
StrictDoc and welcome user feedback and contributions in this area.

## IDE support

**Type**: SECTION \
**MID**: 6d489d82b2e24bfeb2919be24262468f \
**UID**: SDOC_UG_IDE_SUPPORT

**Type**: TEXT \
**MID**: aad57726976f4882982458de90d168c7

StrictDoc language markup (SDoc) can be activated in all IDEs that support the
TextMate grammars. When the StrictDoc grammar is integrated into an IDE, the
SDoc syntax becomes highlighted just as any other syntax like Markdown,
Python, etc.

The TextMate grammars can be defined in either JSON or PLIST formats.
The [Sublime Text's Syntax](https://www.sublimetext.com/docs/syntax.html) is
similar to the TextMate grammar but has more capabilities and is no longer
backward-compatible with both TextMate's JSON and PLIST grammars.

The following IDEs are known to work:

- Microsoft Visual Studio Code (TextMate JSON)
- JetBrains's PyCharm and WebStorm (TextMate JSON). The other
  [JetBrains IDEs](https://www.jetbrains.com/products/) are expected to work
  too.
- Eclipse (TextMate JSON)
- Sublime Text (Sublime Syntax)
- Neovim (Tree-sitter grammar)

Due to the incompatibilities between these formats, the markup files are
provided in separate repositories:

- [strictdoc-project/strictdoc.tmLanguage](https://github.com/strictdoc-project/strictdoc.tmLanguage)
  – TextMate grammar files for StrictDoc (JSON).
- [strictdoc-project/strictdoc.tmbundle](https://github.com/strictdoc-project/strictdoc.tmbundle)
  – TextMate grammar files for StrictDoc (PLIST).
- [strictdoc-project/strictdoc.sublime-syntax](https://github.com/strictdoc-project/strictdoc.sublime-syntax)
  – StrictDoc markup syntax highlighting in Sublime Text.
- [manueldiagostino/tree-sitter-strictdoc](https://github.com/manueldiagostino/tree-sitter-strictdoc)
  – StrictDoc Tree‑sitter parser for Neovim.

The instructions for installing the StrictDoc markup can be found in all
repositories.

For any other IDE, when possible, it is recommended to use the TextMate JSON
format, unless a given IDE is known to only support the TextMate bundle format
(`.tmbundle`). The exception is Sublime Text which has its own format.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The TextMate grammar and the Sublime Syntax for StrictDoc only provides syntax
highlighting. More advanced features like autocompletion and deep validation of
requirements can be only achieved with a dedicated Language Server Protocol
(LSP) implementation for StrictDoc. The StrictDoc LSP is on StrictDoc's
long-term roadmap, see
[Enhancement: Language Protocol Server for SDoc text language #577](https://github.com/strictdoc-project/strictdoc/issues/577).

</div>

## SDoc syntax

**Type**: SECTION \
**MID**: 24fb3436fa8c4b36929183eaac269376 \
**UID**: SECTION-UG-SDoc-syntax

**Type**: TEXT \
**MID**: 556a4f61a4884f3088a743a0717f397f

StrictDoc defines a special syntax for writing specifications documents. This
syntax is called SDoc and it's grammar is encoded with the
[textX](https://github.com/textX/textX)
tool.

The grammar is defined using textX language for defining grammars and is located
in a grammar file:
[grammar.py](https://github.com/strictdoc-project/strictdoc/blob/main/strictdoc/backend/sdoc/grammar/grammar.py).

This is how a minimal possible SDoc document looks like:

```strictdoc
[DOCUMENT]
TITLE: StrictDoc
```

This documentation is written using StrictDoc. Here is the source file:
[strictdoc_01_user_guide.sdoc](https://github.com/strictdoc-project/strictdoc/blob/main/docs/strictdoc_01_user_guide.sdoc).

### Document structure

**Type**: SECTION \
**MID**: 43c9624d3c97433a97f8e8f39e2dd784

**Type**: TEXT \
**MID**: 5419c0c9bfcc4922ac5aa79ddb333188

An SDoc document consists of a `[DOCUMENT]` declaration followed by a sequence
of **leaf nodes** or **composite nodes**.

A **leaf node** cannot contain any child nodes. It is simply a node with text
fields. The default leaf nodes are defined as `[TEXT]` or `[REQUIREMENT]`.
Any other `[...]` custom leaf node can be registered by a user in a document
grammar as described below in [LINK: SECTION-UG-DOCUMENT-GRAMMAR].

Example of a leaf node:

```strictdoc
[REQUIREMENT]
STATEMENT: StrictDoc shall be based on a document model.
```

A **composite node** can contain other composite or leaf nodes. The default
composite node is `[[SECTION]]` which models a section/chapter in a document.
Any other `[[...]]` composite node can be registered by a user in a document
grammar.

Example of a composite node:

```strictdoc
[[SECTION]]
TITLE: Document model

[REQUIREMENT]
STATEMENT: StrictDoc shall be based on a document model.

[[/SECTION]]
```

The document elements are described further below in
[LINK: SECTION-UG-DOCUMENT-ELEMENTS].

### Document elements

**Type**: SECTION \
**MID**: b4ceeb12bdf1448cb97b7974d4980189 \
**UID**: SECTION-UG-DOCUMENT-ELEMENTS

**Type**: TEXT \
**MID**: 952dd638d61c45ab950f271d53e56b2f

The SDoc model and syntax provide a set of default elements, along with the
option for users to create custom nodes.

The default leaf nodes are `[TEXT]` and `[REQUIREMENT]`, while the default
composite node is `[[SECTION]]`. These default nodes are described below.

To create a custom node, users must declare it in a document grammar.
Instructions for creating grammars are provided in
[LINK: SECTION-UG-DOCUMENT-GRAMMAR].

#### DOCUMENT

**Type**: SECTION \
**MID**: db088d5977934056a851a24988e9266c \
**UID**: SECTION-UG-Document

**Type**: TEXT \
**MID**: 4b5c6f6fd70e44be8e5be10a38427e77

The `[DOCUMENT]` element must always be present in an SDoc document. It is a
root of an SDoc document graph.

```strictdoc
[DOCUMENT]
TITLE: StrictDoc
```

The following `DOCUMENT` fields are allowed:

**SDoc grammar `DOCUMENT` fields**

<table>
<thead>
<tr><th><strong>Field</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td><code>TITLE</code></td><td>Title of the document (mandatory)</td></tr>
<tr><td><code>UID</code></td><td>Unique identifier of the document</td></tr>
<tr><td><code>VERSION</code></td><td>Current version of the document. Special @-macros GIT_VERSION and GIT_BRANCH can be used to get the document version from Git automatically. Example: <code>VERSION: @GIT_VERSION (Git branch: @GIT_BRANCH)</code>.</td></tr>
<tr><td><code>DATE</code></td><td>Publication date of the document. Special @-macros GIT_COMMIT_DATE and GIT_COMMIT_DATETIME can be used to get the document date from Git. Example: <code>DATE: @GIT_COMMIT_DATETIME</code>.</td></tr>
<tr><td><code>CLASSIFICATION</code></td><td>Security classification of the document, e.g. Public, Internal, Restricted, Confidential</td></tr>
<tr><td><code>PREFIX (formerly REQ_PREFIX)</code></td><td>Requirement prefix that should be used for automatic generation of UIDs. See [LINK: SECTION-UG-Automatic-assignment-of-requirements-UID]. This field used to be called <code>REQ_PREFIX</code> but it was deprecated since 2025-Q2. The <code>REQ_PREFIX</code> alias will be removed from the codebase in 2025-Q3.</td></tr>
<tr><td><code>ROOT</code></td><td>Defines whether a document is a root object in a traceability graph. A root document is assumed to not have any parent requirements. The project statistics calculation will skip all root document's requirements when calculating the metric <code>Non-root-level requirements not connected to any parent requirement</code>.</td></tr>
<tr><td><code>OPTIONS</code></td><td>Document configuration options</td></tr>
</tbody>
</table>

The `DOCUMENT` declaration must always have a `TITLE` field. The other
fields are optional. The `OPTIONS` field can be used for specifying
the document configuration options.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The sequence of the fields is defined by the document's Grammar, i.e. should not
be changed.

</div>

##### Document configuration options

**Type**: SECTION \
**MID**: c75dc4ddd0c349e489817076877394a7 \
**UID**: DOCUMENT_FIELD_OPTIONS

**Type**: TEXT \
**MID**: 45f3cb9a3da54852a83670af72a4d21b

The `OPTIONS` field may have the following attribute fields:

**SDoc grammar `DOCUMENT`-`OPTIONS` fields**

<table>
<thead>
<tr><th><strong>Field</strong></th><th><strong>Attribute values</strong></th></tr>
</thead>
<tbody>
<tr><td><code>ENABLE_MID</code></td><td><code>False</code> (default), <code>True</code></td></tr>
<tr><td><code>MARKUP</code></td><td><code>Markdown</code> (default), <code>HTML</code></td></tr>
<tr><td><code>AUTO_LEVELS</code></td><td><code>On</code> (default), <code>Off</code></td></tr>
<tr><td><code>VIEW_STYLE</code></td><td><code>Inline</code> (default), <code>Table</code>, <code>Zebra</code></td></tr>
<tr><td><code>NODE_IN_TOC</code></td><td><code>True</code> (default), <code>False</code></td></tr>
</tbody>
</table>

###### ENABLE_MID

**Type**: SECTION \
**MID**: 0f566e0d07bf4194adabc4fba2fdf919

**Type**: TEXT \
**MID**: 196b9e9d857548bebecc698903a593de

See [LINK: SECTION-UG-Machine-identifiers-MID].

###### MARKUP

**Type**: SECTION \
**MID**: 8cef59608d3942c88dc554f5531e2d8a

**Type**: TEXT \
**MID**: 19f65eabcd1c4f28a0091133979b5b6e

The `MARKUP` option controls which markup renderer will be used.
The available options are: `Markdown` and `HTML`. Default is
`Markdown`: the option can be left out, and `MARKUP: Markdown` changes nothing.
`MARKUP: RST` and `MARKUP: Text` are no longer supported: see
[LINK: SECTION-UG-Migrate-RST-to-Markdown].

The fields of a document with `MARKUP: HTML` are HTML, and they go through the
same allow-list as the raw HTML of a Markdown field (see
[LINK: SECTION-UG-Markdown-HTML-elements]): the elements and attributes that
draw a document are kept, and a script, an event attribute or a `javascript:`
link is shown as text or dropped. `[LINK: ...]` and `[ANCHOR: ...]` work as in
Markdown.

###### AUTO_LEVELS

**Type**: SECTION \
**MID**: 48c614864015426b8cb98d423201ad43

**Type**: TEXT \
**MID**: 915b35a9193348108e60968f9b60c1d0

The `AUTO_LEVELS` option controls StrictDoc's system of automatic numbering
of the section levels.
The available options are: `On` /  `Off`. Default is `On`.

In case of `On`, the `[SECTION].LEVEL` fields must be absent or may only
contain `None` to exclude that section from StrictDoc's automatic section
numbering. See also [LINK: UG_NODE_WITHOUT_A_LEVEL].

In case of `Off`, all `[SECTION].LEVEL` fields must be populated.

###### VIEW_STYLE

**Type**: SECTION \
**MID**: 8cde71c0f4d448c2a8939f9a81af7ac7 \
**UID**: SECTION-UG-VIEW_STYLE

**Type**: TEXT \
**MID**: 538a721c42824ad6b94a2f54780887ea

The `VIEW_STYLE` option controls whether requirement's elements are
displayed inline or as table blocks. The available options are:

- `Narrative`
- `Inline`
- `Table`
- `Zebra`
- `Plain`

The default style is Narrative. This style displays meta information and prints
node fields without surrounding tables, making it most suitable for documents
where nodes contain descriptive content (i.e., paragraphs of text).

The Inline, Table, and Zebra styles are all variations of a table-based format
designed for requirement-like nodes.

The Plain style is the simplest option, showing only the content of the node
fields without any meta information.

```strictdoc
[DOCUMENT]
TITLE: Hello world
OPTIONS:
  VIEW_STYLE: Narrative
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The `VIEW_STYLE` option can be also specified individually for each grammar
element, see [LINK: SECTION-UG-VIEW_STYLE-2].

</div>

###### NODE_IN_TOC

**Type**: SECTION \
**MID**: bdf01de0fc414b70a6a07118396b23b0

**Type**: TEXT \
**MID**: e9e7522f3a094f5ea809f7bae93384d7

The `NODE_IN_TOC` option controls whether requirement's title appear
in the table of contents (TOC). The available options are: `True` / `False`.
Default is `True`.

```strictdoc
[DOCUMENT]
TITLE: Hello world
OPTIONS:
  NODE_IN_TOC: True
```

##### Additional Metadata

**Type**: SECTION \
**MID**: 726b6a1a2f854e82a7670cb8480b887e

**Type**: TEXT \
**MID**: f86d45b7ad1a48ec919b43a695ca9126

StrictDoc allows additional metadata to be added in the `[DOCUMENT]` element.
The `METADATA:` field accepts any number of entries, each consisting of a
key-value pair on a separate line. Keys must begin with a letter and end with a
colon, but are not otherwise constrained.

```strictdoc
[DOCUMENT]
TITLE: Hello world
OPTIONS:
  NODE_IN_TOC: True
METADATA:
  AUTHOR: John Doe
  APPROVED_BY: Jane Smith
```

The additional metadata is also included on the front page of the exported PDF.
This is useful for displaying document-specific information, such as the
author's name or project identifiers.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The front page can be further customised using the `html2pdf_template` directive
in `strictdoc_config.py`. See
[LINK: SECTION-UG-Path-to-custom-HTML2PDF-template].

</div>

#### Leaf nodes

**Type**: SECTION \
**MID**: 93085eee6a214a0a85aa94472f0a0a6c \
**UID**: SECTION-UG-Leaf-nodes

##### TEXT

**Type**: SECTION \
**MID**: 23cbc84e92294aa0aeb0bb279d914480

**Type**: TEXT \
**MID**: 4474709783b74b1ca31fa754c712344e

A text node is the most basic document node which is used for normal document
text. The `[TEXT]` is one of the default leaf elements declared in StrictDoc's
default grammar. See [LINK: SECTION-UG-DOCUMENT-GRAMMAR].

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[TEXT]
STATEMENT: >>>
StrictDoc is software for technical documentation.
 <<<
```

According to the [LINK: SECTION-UG-Strict-rule-2], arbitrary content cannot be
written outside of StrictDoc's grammar structure. The `[TEXT]` node is
therefore a designated grammar element for writing arbitrary text content,
unless the other nodes, such as `REQUIREMENT`, are used instead.

<div class="sdoc-admonition sdoc-warning" role="note">
<p class="sdoc-admonition-title">Warning</p>

If your project still uses older `[FREETEXT]` tags, consider migrating to the
new `[TEXT]` syntax. The rationale behind FREETEXT-TEXT change and the migration
path are described in [LINK: SECTION-UG-FREETEXT-TEXT].

</div>

##### REQUIREMENT

**Type**: SECTION \
**MID**: 6426b56116ba428fbba395c79dc2eacc

**Type**: TEXT \
**MID**: f221cd0c72f846b385ec2f0a9ddd15d5

The `REQUIREMENT` is used for creating requirements, for example technical
requirements or project requirements.

Similar to `TEXT`, the `REQUIREMENT` is a default leaf element declared in
StrictDoc's default grammar, see [LINK: SECTION-UG-DOCUMENT-GRAMMAR].

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[REQUIREMENT]
TITLE: Requirements management
STATEMENT: StrictDoc shall enable requirements management.
```

The following `REQUIREMENT` fields are supported by default:

**SDoc grammar `REQUIREMENT` fields**

<table>
<thead>
<tr><th><strong>Field</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td><code>UID</code></td><td>Unique identifier of the requirement</td></tr>
<tr><td><code>LEVEL</code></td><td>Define section/requirement Level numbering</td></tr>
<tr><td><code>STATUS</code></td><td>Status of the requirement, e.g. <code>Draft</code>, <code>Active</code>, <code>Deleted</code></td></tr>
<tr><td><code>TAGS</code></td><td>Tags of the requirement (comma separated AlphaNum words)</td></tr>
<tr><td><code>TITLE</code></td><td>Title of the requirement</td></tr>
<tr><td><code>STATEMENT</code></td><td>The statement of the requirement. The field can be single-line or multiline.</td></tr>
<tr><td><code>RATIONALE</code></td><td>The rationale of the requirement. The field can be single-line or multiline.</td></tr>
<tr><td><code>COMMENT</code></td><td>Comments to the rationale. The field can be single-line or multiline. Note: Multiple comment fields are possible.</td></tr>
<tr><td><code>RELATIONS</code></td><td>List of requirement relations.</td></tr>
</tbody>
</table>

Currently, all `[REQUIREMENT]`'s fields are optional but at
least either the `STATEMENT` field or the `TITLE` field must be present.

#### Composite nodes

**Type**: SECTION \
**MID**: a1ad4861e5bc442baf38383b29c901a1 \
**UID**: UG_COMPOSITE_NODE

**Type**: TEXT \
**MID**: ce69fe89236a4bcfa104a640def4b64a

A composite node is similar to a regular leaf node, but it can also nest other
nodes.

This element can be useful in lower-level specification documents where a given
section must describe a single feature, and the description requires one or more
levels of nesting. In such cases, it may be natural to use a composite node that
is tightly connected to several related sub-nodes.

The `[[SECTION]]` element is a reserved composite node in StrictDoc's default
grammar, used to represent nested document sections or chapters. Users can also
define custom composite nodes by registering them in the document grammar as
follows:

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: COMPOSITE_REQUIREMENT
  PROPERTIES:
    IS_COMPOSITE: True
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: False
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True

[[COMPOSITE_REQUIREMENT]]
STATEMENT: Statement

[REQUIREMENT]
STATEMENT: Substatement #1

[REQUIREMENT]
STATEMENT: Substatement #2

[REQUIREMENT]
STATEMENT: Substatement #3

[[/COMPOSITE_REQUIREMENT]]
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Composite requirements should not be used in every document. In most cases, a
simple combination of nested `[[SECTION]]` and `[[REQUIREMENT]]` elements is
sufficient. See also [LINK: UG_PORTABILITY_CONSIDERATIONS].

</div>

##### SECTION

**Type**: SECTION \
**MID**: c8c15acf52a24c99922bdae6711f5120 \
**UID**: ELEMENT_SECTION

**Type**: TEXT \
**MID**: 14e5fea31b1c41bf8c743f18e51053e0

<div class="sdoc-admonition sdoc-warning" role="note">
<p class="sdoc-admonition-title">Warning</p>

As of 2025 Q2, StrictDoc is switching to a new `[[SECTION]]` syntax for
declaring sections (previously `[SECTION]`). If you are an existing user, please
follow the migration guide [LINK: SECTION-UG-NODE-MIGRATION].

</div>

The `[[SECTION]]` element can used for creating document chapters and grouping
requirements into logical groups. It is equivalent to the use of `#`, `##`,
`###`, etc., in Markdown.

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[[SECTION]]
TITLE: High-level requirements

[REQUIREMENT]
UID: HIGH-001
STATEMENT: ...

[[/SECTION]]

[[SECTION]]
TITLE: Implementation requirements

[REQUIREMENT]
UID: IMPL-001
STATEMENT: ...

[[/SECTION]]
```

###### Nesting sections

**Type**: SECTION \
**MID**: 9a571c9363ee4dc4a3cdc56abd2c57a7

**Type**: TEXT \
**MID**: fa700a9b975f493ba7ec2fd0a7b44bbe

Sections can be nested within each other.

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[[SECTION]]
TITLE: Chapter

[[SECTION]]
TITLE: Subchapter

[REQUIREMENT]
STATEMENT: ...

[[/SECTION]]

[[/SECTION]]
```

StrictDoc creates section numbers automatically. In the example above, the
sections will have their titles numbered accordingly: `1 Chapter` and
`1.1 Subchapter`.

###### Section grammar definition

**Type**: SECTION \
**MID**: 0f52cfb294af480e806f0434d0a07757

**Type**: TEXT \
**MID**: 7f2967ea1a41426ba15c0bdde2664920

The `[[SECTION]]` element is registered by default in StrictDoc's grammar, but
users can override this declaration by defining it manually in the grammar
specification. See [LINK: SECTION-UG-DOCUMENT-GRAMMAR].

Default `[[SECTION]]` grammar is equivalent to the following manual
definition:

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: SECTION
  PROPERTIES:
    IS_COMPOSITE: True
    PREFIX: None
    VIEW_STYLE: Narrative
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: False
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: LEVEL
    TYPE: String
    REQUIRED: True
  - TITLE: PREFIX
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
```

A user can add any custom field to the grammar declaration. However, the default
set of fields typically covers most use cases.

#### Reserved fields

**Type**: SECTION \
**MID**: 324938c23b864864b4e8ff6a67b589a5

**Type**: TEXT \
**MID**: 4d69fa95bd974d859973dbb34679a7c4

While it is possible to declare a grammar with completely custom fields, there
is a fixed set of reserved fields that StrictDoc uses for the presentation of
the table of contents and the document structure:

**Reserved fields in SDoc's grammar**

<table>
<thead>
<tr><th><strong>Reserved field</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td>MID</td><td>Requirement's machine identifier.</td></tr>
<tr><td>UID</td><td>Requirement's UID.</td></tr>
<tr><td>LEVEL</td><td>Controls whether a node gets an automatic number in TOC or not. See [LINK: UG_NODE_WITHOUT_A_LEVEL].</td></tr>
<tr><td>STATUS</td><td>Currently, only has an effect on the Project Statistics screen which shows the Requirement Status breakdown statistics.</td></tr>
<tr><td>TITLE</td><td>Requirement's title. StrictDoc relies on this field to create document structure and table of contents.</td></tr>
<tr><td>STATEMENT</td><td>Requirement's statement. StrictDoc presents this field as a long text block.</td></tr>
<tr><td>COMMENT</td><td>One or more comments to a requirement.</td></tr>
<tr><td>RATIONALE</td><td>The rationale for a requirement. Visually presented in the same way as a comment.</td></tr>
<tr><td>RELATIONS (previously REFS)</td><td>StrictDoc relies on this field to link requirements together and build traceability information. This field must be declared after all other fields of a node.<br>Note: The <code>REFS</code> field is deprecated and replaced with <code>RELATIONS</code>.</td></tr>
</tbody>
</table>

##### MID – Machine identifier

**Type**: SECTION \
**MID**: 79b128720cd74a548d291e223b61c4bc \
**UID**: SECTION-UG-Machine-identifiers-MID

**Type**: TEXT \
**MID**: 7fe2832d60014259a8d67a09f1db102a

StrictDoc supports the automatic generation of machine identifiers (MIDs). This
optional feature can be enabled individually for each document through the
document-level `ENABLE_MID` config option. If the MIDs are enabled, the
document must also provide an explicit grammar for its nodes (see
[LINK: SECTION-UG-DOCUMENT-GRAMMAR]) because the default grammar does not
include the MID identifier for its default TEXT and REQUIREMENT elements. All
grammar elements must include the MID field.

```strictdoc
[DOCUMENT]
TITLE: Hello World!
OPTIONS:
  ENABLE_MID: True

[GRAMMAR]
ELEMENTS:
- TAG: TEXT
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: True
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
```

When the `ENABLE_MID` option is enabled, StrictDoc automatically generates MID
fields whenever the document is written back to the file system.

With the web server, MIDs are generated automatically when a document, section,
or requirement is saved.

With the command-line interface, the generation of `MID` can be initiated with
a `export` command. Executing `strictdoc export --formats sdoc` on a
document with `ENABLE_MID: True` results in all nodes having auto-generated
MIDs.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

StrictDoc provides the ENABLE_MID option on a per-document basis because this
allows for the integration of MID-enabled documents alongside third-party
documents where the MID feature may not be necessary or possible.

</div>

**Markdown documents**

For Markdown documents, the `ENABLE_MID` behavior is activated automatically —
no document-level option is required. Instead, the presence of a `MID` field
in a custom grammar element is the activation signal.

When a `.gra.md` grammar file declares a `MID` field for an element type,
the Markdown writer automatically inserts a machine identifier for every node of
that type that does not already have one. On the next read, the persisted value
is treated as permanent.

Example grammar with MID declared:

```markdown
# StrictDoc Markdown Grammar

## Element: REQUIREMENT

### Field: MID

**Type**: String
**Required**: False

### Field: UID

**Type**: String
**Required**: False

### Field: STATEMENT

**Type**: String
**Required**: False
```

With this grammar attached (`**Grammar**: requirements.gra.md`), any
`REQUIREMENT` node that does not yet have a `**MID**` field will receive one
on the first write-back.

###### Unique vs machine identifiers (MID vs UID)

**Type**: SECTION \
**MID**: 4afebe421fe341b8b609b1c24f47b708

**Type**: TEXT \
**MID**: a5a3d62d90f646aa8fac43795aa8fcbb

Machine identifiers (MIDs) differ from and do not replace unique identifiers
(UIDs). A requirement, section, or document node may have both `MID` and
`UID` fields defined. For example:

```strictdoc
[REQUIREMENT]
MID: 06ab121d3c0f4d8c94652323b8f735c6
UID: SDOC-SSS-70
STATUS: Active
TITLE: Move nodes between documents
STATEMENT: >>>
The Requirements Tool shall allow moving nodes (sections, requirements) between documents.
 <<<
```

Advantages of using machine identifiers:

1. Machine identifiers provide a robust means of identifying documents,
   sections, requirements, or custom nodes. An MID can uniquely identify a given
   node, independent of other fields like UID or TITLE.
2. MIDs increase the portability of requirements data. Even when UID naming
   conventions change or nodes are relocated, the MID continues to uniquely
   identify the original node.
3. The unique identification of nodes via MIDs allows precise tracking of
   changes using StrictDoc's Diff/Changelog functionality. It allows the
   algorithm to accurately match requirements, sections, or document nodes, even
   if they are moved, renamed, or undergo metadata changes.

For larger projects, particularly those with extended maintenance cycles, we
strongly recommend activating machine identifiers early in the project
lifecycle. This proactive approach ensures robust tracking and management of
documentation throughout the project's duration.

##### UID

**Type**: SECTION \
**MID**: 6a7c6a10b0fc4db7a5b32abedc3bb31c

**Type**: TEXT \
**MID**: 2c3b050a2cd0444fb8948bb6adcb7085

Unique identifier of the requirement.

StrictDoc does not impose any limitations on the format of a UID. Examples of
typical conventions for naming UIDs:

- `REQ-001`, `SCA-001` (scalability), `PERF-001` (performance), etc.
- `cES1008`, `cTBL6000.1` (example from NASA cFS requirements)
- Requirements without a number, e.g. `SDOC-HIGH-DATA-MODEL` (StrictDoc)
- `SAVOIR.OBC.PM.80` (SAVOIR guidelines)

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[REQUIREMENT]
UID: SDOC-HIGH-DATA-MODEL
STATEMENT: StrictDoc shall be based on a data model.
```

<div class="sdoc-admonition" role="note">
<p class="sdoc-admonition-title">Observation</p>

Some documents do not use unique identifiers which makes it impossible to trace
their requirements to each other. Within StrictDoc's framework, it is assumed
that a good requirements document has all of its requirements uniquely
identifiable, however, the `UID` field is optional to accommodate for documents
without connections between requirements.

</div>

##### LEVEL

**Type**: SECTION \
**MID**: f01eced244e842e28c0729d8458ac935 \
**UID**: UG_NODE_WITHOUT_A_LEVEL

**Type**: TEXT \
**MID**: 094425a33e8941d9a0016b4ed714c664

A section can have no level attached to it. To enable this behavior, the field
`LEVEL` has to be set to `None`.

```strictdoc
[DOCUMENT]
TITLE: Hello world doc

[[SECTION]]
TITLE: Section 1

[[/SECTION]]

[[SECTION]]
LEVEL: None
TITLE: Out-of-band Section

[[/SECTION]]

[[SECTION]]
TITLE: Section 2

[[/SECTION]]
```

The section with no level will be skipped by StrictDoc's system of automatic
numbering of the section levels (1, 1.1, 1.2, 2, ...).

The behavior of the `LEVEL: None` option is recursive. If a parent section
has its `LEVEL` set to `None`, all its subsections' and requirements' levels
are set to `LEVEL: None` by StrictDoc automatically.

##### STATUS

**Type**: SECTION \
**MID**: 05c39a0bc4d9482ca4199c84b1981948

##### TAGS

**Type**: SECTION \
**MID**: 448aa949724e4361a5b2f317c40c7492

**Type**: TEXT \
**MID**: d7c2d72f849b413cb312d44813d25d5a

Allows to add tags to a `[REQUIREMENT]`. Tags are a comma separated list of
single words. Only Alphanumeric tags (a-z, A-Z, 0-9 and underscore) are
supported.

##### TITLE

**Type**: SECTION \
**MID**: 62480ac9dbdf4e4fb5c533abefa19997

**Type**: TEXT \
**MID**: f5f9008f417e40aa8acd9da18ccd89d1

The title of the requirement.
Every requirement should have its `TITLE` field specified.

<div class="sdoc-admonition" role="note">
<p class="sdoc-admonition-title">Observation</p>

Many real-world documents have requirements with statements and titles but some
documents only use statements without title in which case their `UID` becomes
their `TITLE` and vice versa.

Example:

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[REQUIREMENT]
UID: REQ-001
STATEMENT: StrictDoc shall enable requirements management.
```

</div>

##### STATEMENT

**Type**: SECTION \
**MID**: fb3b2d0bbf4c43abaa09b29b106346d4

**Type**: TEXT \
**MID**: cea069906c2e4329bea0d97744984ba8

The statement of the requirement. The field can be single-line or multiline.
Every requirement shall have its `STATEMENT` field specified.

##### RATIONALE

**Type**: SECTION \
**MID**: bf35d37584b34aabb5bf3b2e144beecb

**Type**: TEXT \
**MID**: 7e63bdbce418401da8eb5aa607fd8fc2

A requirement should have a `RATIONALE` field that explains/justifies why
the requirement exists. Like comments, the rationale field can be single-line
or multiline.

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[REQUIREMENT]
UID: REQ-001
STATEMENT: StrictDoc shall enable requirements management.
COMMENT: Clarify the meaning or give additional information here.
RATIONALE: The presence of the REQ-001 is justified.
```

##### COMMENT

**Type**: SECTION \
**MID**: 165b33aa61474a1db0ca0bd1f1279ba4

**Type**: TEXT \
**MID**: 3928acde165b4505943154199ecd739a

A requirement can have one or more comments explaining the requirement. The
comments can be single-line or multiline.

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[REQUIREMENT]
UID: REQ-001
STATEMENT: StrictDoc shall enable requirements management.
COMMENT: Clarify the meaning or give additional information here.
COMMENT: >>>
This is a multiline comment.

The content is split via \n\n.

Each line is rendered as a separate paragraph.
 <<<
```

##### RELATIONS

**Type**: SECTION \
**MID**: f10fd08172054423be7c00fcd16e61e9 \
**UID**: SDOC_UG_REQUIREMENT_RELATIONS

**Type**: TEXT \
**MID**: c0c9c15d57e742ed80f12b8895f01de0

The `RELATIONS` field is used to connect requirements to each other:

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[REQUIREMENT]
UID: REQ-001
STATEMENT: StrictDoc shall enable requirements management.

[REQUIREMENT]
UID: REQ-002
TITLE: Requirement #2's title
STATEMENT: Requirement #2 statement
RELATIONS:
- TYPE: Parent
  VALUE: REQ-001
- TYPE: File
  VALUE: /full/path/file.py
```

The supported relation types are: `Parent`, `Child`, and `File`. To be
used in a requirement, the relations must be first registered in the document
grammar. The default grammar defines `Parent` and `File` relation. See
[LINK: SDOC_UG_GRAMMAR_RELATIONS] for more details.

The `RELATIONS` must be the last field of a requirement. For `TYPE: Parent`
and `TYPE: Child` relations, the `VALUE` attribute contains a parent/child's
requirement `UID`. A requirement may reference multiple parent or child
requirements by adding multiple `TYPE`/`VALUE` items. Defining circular
references e.g. `Req-A` ⇒ `Req-B` ⇒ `Reg-C` ⇒ `Req-A` results in
validation errors and must be avoided.

The `TYPE: File`-`VALUE` attribute contains a filename referencing the
implementation of (parts of) this requirement. A requirement may add multiple
file references requirements by adding multiple `TYPE: File`-`VALUE` items.
StrictDoc reads the `File` relations and keeps them when it rewrites a
document, but it does not resolve or display them.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

In most requirements projects, only the Parent relations should be used,
possibly with roles. The Child relation should be used only in specific cases.
See [LINK: SDOC_UG_GRAMMAR_RELATIONS_PARENT_VS_CHILD] for more details.

</div>

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

In the near future, adding information about external references (e.g. company
policy documents, technical specifications, regulatory requirements, etc.) is
planned.

</div>

<div class="sdoc-admonition sdoc-warning" role="note">
<p class="sdoc-admonition-title">Warning</p>

By design, StrictDoc will only show parent or child links if both requirements
connected with a reference have `UID` defined.

</div>

###### Relation roles

**Type**: SECTION \
**MID**: c357b57be45a4871a6dfb877483de702

**Type**: TEXT \
**MID**: a54f41576b2d40df92041862bef13600

A requirement relation can be specialized with a role. The role must be
registered in the document grammar, see [LINK: SDOC_UG_GRAMMAR_RELATIONS].

```strictdoc
[DOCUMENT]
TITLE: Example

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent
    ROLE: Refines

[REQUIREMENT]
UID: REQ-2
TITLE: Requirement title
STATEMENT: >>>
Requirement statement.
 <<<
RELATIONS:
- TYPE: Parent
  VALUE: REQ-1
  ROLE: Refines
```

In this example REQ-1 is the parent of REQ-2 and REQ-2 refines REQ-1.

The reverse name of a role, if needed, is configured in the grammar with
`REVERSE_ROLE`. It is not repeated in individual requirement relations. See
[LINK: SECTION-UG-Relation-roles] for the grammar syntax.

#### Single vs multiline fields

**Type**: SECTION \
**MID**: b25de974c19746be8eff551919e6d6e1 \
**UID**: SECTION-UG-Single-vs-multiline-fields

**Type**: TEXT \
**MID**: affdbd758a2b44c2af9f3d61fe4414c2

For each node field, StrictDoc supports both single-line and multiline fields.

Example:

```strictdoc
[NODE]
TITLE: Single-line field
STATEMENT: >>>
Multiline field.
 <<<
```

The following summarizes the current StrictDoc convention for using single-line
vs. multiline fields:

In the default and most common use case, single-line fields are used for
meta-information such as `MID`, `UID`, `TITLE`, `TAGS`, etc. Multiline
fields are used for the actual document or requirement content such as
`STATEMENT`, `RATIONALE`, `COMMENT`, and similar fields.

Single-line fields are parsed as plain text, not as Markdown. To render Markdown
or to have `[LINK: ...]` recognized as HTML, the field must be multiline.

By convention, each node contains one primary multiline field: `STATEMENT`,
`CONTENT` or `DESCRIPTION`. All fields before the primary multiline field
should be single-line fields that store meta-information, and all fields after
the primary multiline field should typically be multiline content.

A fallback to this rule applies when a node does not have a content field, in
which case the `TITLE` field serves as a boundary between single-line and
multiline fields. If a node has neither a content field nor a `TITLE` field,
all fields are treated as multiline.

There is an ongoing discussion on GitHub about formalizing the single-line and
multiline convention in the SDoc format:
<https://github.com/strictdoc-project/strictdoc/discussions/2221>. User feedback
is welcome.

#### DOCUMENT_FROM_FILE – Composing documents from other documents

**Type**: SECTION \
**MID**: 57df0956302f4c728f6b35606320b660 \
**UID**: UG_COMPOSABLE_DOCUMENTS

**Type**: TEXT \
**MID**: 6ed881a7cb8949cab3d1a1836846b716

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The composable documents is an early feature with only 50%+ of the
implementation complete. See
[Epic: UI: Composable documents](https://github.com/strictdoc-project/strictdoc/issues/1698)
for an overview of the aspects that are still missing.

</div>

StrictDoc `.sdoc` files can be built-up from including other documents where a
document can be included to no more than one including document.

The `[DOCUMENT_FROM_FILE]` element can be used anywhere body elements can be
used (e.g. `[SECTION]`, `[REQUIREMENT]`, `[TEXT]` etc.) and will evaluate
by inserting its contents from the file referenced by its `FILE:` property
where it was used in the parent document. The files included must be proper SDoc
documents and have a usual `.sdoc` extension.

Here is an example pair of files similar to examples above. First the
`.sdoc` file has a `[DOCUMENT_FROM_FILE]` that references the latter file.

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[DOCUMENT_FROM_FILE]
FILE: include.sdoc

[TEXT]
STATEMENT: >>>
This text is in the main document.
 <<<
```

Then the referenced file, `include.sdoc`:

```strictdoc
[DOCUMENT]
TITLE: Section ABC

[TEXT]
STATEMENT: >>>
This text is in the included document.
 <<<
```

Which will resolve to the following document after inclusion:

```strictdoc
[DOCUMENT]
TITLE: StrictDoc

[[SECTION]]
TITLE: Section ABC

[TEXT]
STATEMENT: >>>
This text is in the included document.
 <<<

[TEXT]
STATEMENT: >>>
This text is in the main document.
 <<<
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The Composable Documents feature belongs to the list of features that may be
less portable when it comes to interfacing with other tools. See
[LINK: UG_PORTABILITY_CONSIDERATIONS].

</div>

### Document grammar

**Type**: SECTION \
**MID**: 0d29071c7f924ecdb11fc32da4ecc5e3 \
**UID**: SECTION-UG-DOCUMENT-GRAMMAR

**Type**: TEXT \
**MID**: 4c2244d6affb4653844f730e1de88266

<div class="sdoc-admonition" role="note">
<p class="sdoc-admonition-title">Observation</p>

Different industries have their own types of requirements documents with
specialized meta information. Examples: `ASIL` in the automotive industry or
`HERITAGE` field in some of the requirements documents by NASA.

For anything beyond a small project, it's best to define a document grammar
early. The default implicit document grammar works for quick tests, but real
projects often need extra fields or custom node types. Starting with your own
grammar saves time later. The instructions for defining a document grammar
follow below.

</div>

StrictDoc allows declaration of document grammars with custom fields that are
specific to a particular document.

First, such fields have to be registered on a document level using the
`[GRAMMAR]` field. The following example defines a grammar with three
elements: `SECTION`, `TEXT`, and `REQUIREMENT`, where the REQUIREMENT
element includes several custom fields, such as the `VERIFICATION` field.

```strictdoc
[DOCUMENT]
TITLE: How to declare a document grammar

[GRAMMAR]
ELEMENTS:
- TAG: SECTION
  PROPERTIES:
    IS_COMPOSITE: True
    PREFIX: None
    VIEW_STYLE: Narrative
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: False
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: LEVEL
    TYPE: String
    REQUIRED: True
  - TITLE: PREFIX
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
- TAG: TEXT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: VERIFICATION
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  - TITLE: COMMENT
    TYPE: String
    REQUIRED: True
```

This declaration configures the parser to recognize the declared fields as
defined by a user. Declaring a special field as `REQUIRED: True` makes this
field mandatory for each and every requirement in the document.

When the fields are registered on the document level, it becomes possible to
declare them as the `[REQUIREMENT]` special fields:

```strictdoc
[REQUIREMENT]
UID: ABC-123
VERIFICATION: Test
STATEMENT: System A shall do B.
COMMENT: Test comment.
```

Each grammar element must have exactly one content field named `STATEMENT`,
`DESCRIPTION` or `CONTENT`. The content field plays a key role in the HTML
user interface as well as other export formats.

All fields before the content field are considered meta information. Meta
information fields are assumed to be single-line. The content field and all
following fields accept single-line and multiline strings. See
[LINK: SECTION-UG-Single-vs-multiline-fields] for more details.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The order of fields in each document node must match the order of their
declaration in the grammar.

</div>

#### Supported field types

**Type**: SECTION \
**MID**: 269600f411374fce975c3d7110ae74b6

**Type**: TEXT \
**MID**: a437c871dc3d46dba80460d5c8c22cf6

The supported field types are:

**SDoc grammar field types**

<table>
<thead>
<tr><th><strong>Field type</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td><code>String</code></td><td>Simple String</td></tr>
<tr><td><code>SingleChoice</code></td><td>Enum-like behavior, one choice is possible. Must be single-line and thus has to be defined before the content field.</td></tr>
<tr><td><code>MultipleChoice</code></td><td>comma-separated words with fixed options. Must be single-line and thus has to be defined before the content field.</td></tr>
<tr><td><code>Tag</code></td><td>comma-separated list of tags/key words. Only Alphanumeric tags (a-z, A-Z, 0-9 and underscore) are supported.</td></tr>
</tbody>
</table>

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The **field type** also influences how the field is presented in the web editor
UI. A `SingleChoice` field enables an auto-completion function, which is useful
in cases where the same values are entered repeatedly (such as requirement
owners, test case types, or status fields).

</div>

Example:

```strictdoc
[DOCUMENT]
TITLE: How to declare a grammar with different field types

[GRAMMAR]
ELEMENTS:
- TAG: TEXT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: ASIL
    TYPE: SingleChoice(A, B, C, D)
    REQUIRED: True
  - TITLE: VERIFICATION
    TYPE: MultipleChoice(Review, Analysis, Inspection, Test)
    REQUIRED: True
  - TITLE: UNIT
    TYPE: Tag
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  - TITLE: COMMENT
    TYPE: String
    REQUIRED: True
    REQUIRED: True
  RELATIONS:
  - Type: Parent
  - Type: File

[TEXT]
STATEMENT: >>>
This document is an example of a simple SDoc custom grammar.
 <<<

[REQUIREMENT]
UID: ABC-123
ASIL: A
VERIFICATION: Review, Test
UNIT: OBC, RTU
TITLE: Function B
STATEMENT: System A shall do B.
COMMENT: Test comment.
RELATIONS:
- TYPE: Parent
  VALUE: REQ-001
- TYPE: File
  VALUE: /full/path/file.py
```

#### Grammar element properties

**Type**: SECTION \
**MID**: 3b9af7a4f6444664aa9e76343b477236

##### IS_COMPOSITE

**Type**: SECTION \
**MID**: e1e5bda619f549188d8d7ae158aeaa44

**Type**: TEXT \
**MID**: 5396d4571b4c4204b093a44980a489ed

The `IS_COMPOSITE` property controls whether a document node will be treated
as a leaf node, e.g., `[NODE]`, or a composite node, e.g., `[[NODE]]`.

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: NODE
  PROPERTIES:
    IS_COMPOSITE: False
  FIELDS:
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
- TAG: COMPOSITE_NODE
  PROPERTIES:
    IS_COMPOSITE: True
  FIELDS:
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True

[NODE]
TITLE: Leaf node

[[COMPOSITE_NODE]]
TITLE: Composite node

[[/COMPOSITE_NODE]]
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

See [LINK: SECTION-UG-Leaf-nodes] and [LINK: UG_COMPOSITE_NODE] for a general
description of leaf vs composite nodes.

</div>

##### PREFIX

**Type**: SECTION \
**MID**: f2c8342dd6f5432c95ef6f80cf5e87ba

**Type**: TEXT \
**MID**: 19d4dcbf0cd24f84996bcddb778e348c

The `PREFIX` property declared for a grammar element determines the prefix
that will be automatically added to a UID when creating a new requirement via
the StrictDoc web interface or the manage auto-uuid command.

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  PROPERTIES:
    PREFIX: REQ-
  FIELDS:
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
```

See [LINK: SECTION-UG-Automatic-assignment-of-requirements-UID].

##### VIEW_STYLE

**Type**: SECTION \
**MID**: 61df1b83c27e43909ad5640cf0d78962 \
**UID**: SECTION-UG-VIEW_STYLE-2

**Type**: TEXT \
**MID**: 4678706b4c864f459d1b478cd703fcc1

The `VIEW_STYLE` property controls which template should be used for rendering
a given node.

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  PROPERTIES:
    VIEW_STYLE: Narrative
  FIELDS:
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
```

If `VIEW_STYLE` is not specified at the grammar element level, StrictDoc will
look up the view style from the `VIEW_STYLE` document-level declaration, see
[LINK: SECTION-UG-VIEW_STYLE].

#### Relations

**Type**: SECTION \
**MID**: 04828fd96e2e42f3810af276d06859c1 \
**UID**: SDOC_UG_GRAMMAR_RELATIONS

**Type**: TEXT \
**MID**: 012b0350547a48fc9ab3fbd6d9b5d502

The custom grammar configuration includes the optional `RELATION:` section
which specifies the relations a given document supports.

```strictdoc
[DOCUMENT]
TITLE: Test Doc

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent

[REQUIREMENT]
STATEMENT: >>>
This is a statement.
 <<<
RELATIONS:
- TYPE: Parent
  VALUE: ID-001
```

The supported relation types are `Parent`, `Child`, `File`. The
Parent/Child relations are valid between requirements, the File relation
connects a requirement with a file. StrictDoc reads the File relations and
keeps them when it rewrites a document, but it does not resolve or display
them.

The default grammar relations, when a custom grammar is not specified, are
`Parent` and `File`.

##### Relation roles

**Type**: SECTION \
**MID**: 16ce47f32874421986a5a843c5aeb2bf \
**UID**: SECTION-UG-Relation-roles

**Type**: TEXT \
**MID**: 01b8aa59963b42518d98c4e6b5e3259b

StrictDoc's custom grammar support the configuration of relation roles. The
Parent and Child relations can be further specialized with roles, such as
Refines, Implements, Verifies, etc.

```strictdoc
[DOCUMENT]
TITLE: Test Doc

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent
    ROLE: Refines
```

With this grammar, StrictDoc will only allow creating requirements that have
Parent relations with the `ROLE: Refines` specified. Any other relations will
trigger validation errors.

Optionally, a role can define a reverse display name using `REVERSE_ROLE`:

```strictdoc
[DOCUMENT]
TITLE: Test Doc

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent
    ROLE: Refines
    REVERSE_ROLE: Refined by

[REQUIREMENT]
UID: REQ-1
TITLE: Parent requirement

[REQUIREMENT]
UID: REQ-2
TITLE: Child requirement
RELATIONS:
- TYPE: Parent
  VALUE: REQ-1
  ROLE: Refines
```

In this example, `REQ-2` has a Parent relation to `REQ-1` with `ROLE: Refines`.
When the relation is displayed from `REQ-2` to `REQ-1`, StrictDoc shows
`Refines`. When the same relation is displayed from `REQ-1` back to `REQ-2`,
StrictDoc shows `Refined by`.

The `REVERSE_ROLE` field is only defined in the grammar. Individual
requirement relations still specify only the canonical `ROLE`. The
`REVERSE_ROLE` field cannot be used without `ROLE`. If `REVERSE_ROLE` is
omitted, StrictDoc displays `ROLE` in both directions.

##### Parent vs Child relations

**Type**: SECTION \
**MID**: ed4e4d30b3eb46ca976295aa27ede9e3 \
**UID**: SDOC_UG_GRAMMAR_RELATIONS_PARENT_VS_CHILD

**Type**: TEXT \
**MID**: b119e614781044eab641e20eaec872e5

**TL;DR** If there is no compelling reason to use the Child relations, avoid
using them.

Most of the technical requirements documents can be modeled with just a Parent
relation type. A typical traceability graph for a requirements project is
typically child-to-parent, where the higher-level parent requirements are
referred to as "Parents" by their child requirements.

For example, in one (parent) document:

```strictdoc
[REQUIREMENT]
UID: PARENT-1
TITLE: Parent requirement
STATEMENT: >>>
...
 <<<
```

Somewhere in another child document:

```strictdoc
[REQUIREMENT]
UID: CHILD-1
TITLE: Child requirement
STATEMENT: >>>
...
 <<<
RELATIONS:
- TYPE: Parent
  VALUE: PARENT-001
```

In some very special cases, it may be desired to also use the Child relations.
For example, creating a so-called Compliance Matrix between a standard and a
project requirement can use the Child relation to connect both the upper-level
standard requirement with a project-level technical requirement:

```strictdoc
[DOCUMENT]
TITLE: Standard X Compliance Matrix

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: COMPLIANCE
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent
  - TYPE: Child

[REQUIREMENT]
COMPLIANCE: Compliant.
TITLE: STANDARD-001
STATEMENT: >>>
This is a compliance statement regarding the Standard X's STANDARD-001 requirement...
 <<<
RELATIONS:
- TYPE: Parent
  VALUE: STANDARD-001
- TYPE: Child
  VALUE: PROJECT-001
```

With such a setup, StrictDoc generates the correct traceability graph that will
link together the requirements of the PROJECT with the requirements of the
STANDARD through the requirements of the compliance matrix.

Another example can be adapting the requirements of the Off-the-Shelf (OTS)
project to the higher-level requirements of the user project. An intermediate
requirements document can be created that connects the parent requirements of
the user project with the immutable child requirements of the OTS project. This
intermediate document can link the user requirement with the Parent and the OTS
project with a Child link.

Both examples above involve an activity called "tailoring" in which an
intermediate document (the Compliance Matrix) serves as an interface between two
layers of documents. Tailoring means that a user may implement only a subset of
a standard and explicitly specify which requirements are implemented, which are
not, and where deviations from the standard occur.

#### IMPORT_FROM_FILE – Importing grammar from file

**Type**: SECTION \
**MID**: cd7d9c9b0efe443895d1b6eb44a3799b

**Type**: TEXT \
**MID**: df106206da0e446e87021fbf711fdb65

A document grammar can be described in a separate file with an extension
`.sgra` and imported to a document. This feature may be useful when multiple
documents need to share the same grammar.

Example:

```strictdoc
[DOCUMENT]
TITLE: Document 1

[GRAMMAR]
IMPORT_FROM_FILE: grammar.sgra

[REQUIREMENT]
TITLE: Requirement title
STATEMENT: >>>
Requirement statement.
 <<<
```

A grammar file has an extension `grammar.sgra` and contains a usual grammar
declaration which starts with a `[GRAMMAR]` tag.

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
```

When a `[GRAMMAR]` is declared with an `IMPORT_FROM_FILE` line, the grammar
from the grammar file becomes the document grammar as if it was declared
directly in the document.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Editing of the grammars defined in `.sgra` files can be only done with a text
editor, it is not implemented yet in the editable web interface.

</div>

##### Grammar aliases

**Type**: SECTION \
**MID**: 00d5670e058d43b1b293da87e22c3a26

**Type**: TEXT \
**MID**: eba1c3f3a9364f1c8785c30c6fa5f3cc

To support sharing a grammar across multiple documents, possibly located in
different directories, a grammar alias can be used as follows:

```strictdoc
[DOCUMENT]
TITLE: Hello world

[GRAMMAR]
IMPORT_FROM_FILE: @my_grammar
```

The grammar alias itself must be registered in the project config:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation",
        project_features=[
            # Intentionally nothing.
        ],
        grammars={
            "@my_grammar": "grammar.sgra",
        },
    )
    return config
```

The grammar path must be specified relative to the directory containing the
project configuration file.

### Links

**Type**: SECTION \
**MID**: d4292ad751ca407b8147e7204a934c4e \
**UID**: SDOC_UG_LINKS_AND_ANCHORS

**Type**: TEXT \
**MID**: 6ce1010a003146ec9e3e8d77ee89a082

StrictDoc supports creating inline links to document sections, anchors,
requirements and custom grammar elements.

#### Links

**Type**: SECTION \
**MID**: ac7ccc30e5bf489cb4929302c8ec21cf

**Type**: TEXT \
**MID**: 8b07c82f462348a58c3ab81be4db753d

Elements that have a UID can be referenced from any node’s multiline field using
a `[LINK: <UID>]` tag.

Example:

The following link references a section: [LINK: SDOC_UG_LINKS_AND_ANCHORS].

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Adding a LINK tag only works when it is placed in multiline fields written with
`>>>...<<<`. Single-line fields do not support Markdown syntax or tags such as
`[LINK:...]`. See also: [LINK: SECTION-UG-Single-vs-multiline-fields].

</div>

#### Anchors

**Type**: SECTION \
**MID**: a1d9bb6b7df84b5eb6bf355542a5288a

**Type**: TEXT \
**MID**: 294d6a0e96424dc8a93d6502c43e8501

The `[ANCHOR: <anchor uid>, <optional anchor title>]` tag creates an anchor
that can be referenced from other pages using `[LINK <Anchor UID>]`.

The optional title can be an unquoted string, but must be enclosed in double
quotes if it contains special characters.

Example:

This is a link to anchor: [LINK: ANCHOR-EXAMPLE].

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

`ANCHOR` is a block-level tag. It has to be placed in the beginning of a line
with a newline break after the tag.

</div>

##### Anchor example

**Type**: SECTION \
**MID**: 26b105a45eda470497148a7903ca731b

**Type**: TEXT \
**MID**: ba71ef8f24b342178b28e87b7609b8d7

This section contains an anchor named `Anchor ABC`.

[ANCHOR: ANCHOR-EXAMPLE, Anchor ABC]

### Syntax rules

**Type**: SECTION \
**MID**: ec9dcd4ad28a4852bc47723e667006df

#### Strict rule #1: One empty line between all nodes

**Type**: SECTION \
**MID**: 926894ac8efc4e99943741691b3d4efe \
**UID**: SECTION-UG-Strict-rule-1

**Type**: TEXT \
**MID**: 2ebd1f2d3c8746a383d71232756c3bd3

StrictDoc's grammar requires each node, such as `[REQUIREMENT]`,
`[[SECTION]]`, etc., to be separated with exactly one empty line from the
nodes surrounding it. This rule is valid for all nodes. Absence of an empty line
or presence of more than one empty line between two nodes will result in an SDoc
parsing error.

#### Strict rule #2: No content is allowed outside of SDoc grammar

**Type**: SECTION \
**MID**: 1e465597f02842de92852be3a57f84cb \
**UID**: SECTION-UG-Strict-rule-2

**Type**: TEXT \
**MID**: 686eb01cf7db44c4bd1edd72ccb02ed0

StrictDoc's grammar does not allow any content to be written outside the SDoc
grammatical constructs.

It is assumed that the critical content shall always be
written in form of leaf nodes and composite nodes, such as
`[REQUIREMENT]` and `[[SECTION]]`.

Non-critical content shall be specified using the `[TEXT]` leaf nodes.

#### Strict rule #3: No empty strings

**Type**: SECTION \
**MID**: c741dd299b044fc9b72510256d48589e \
**UID**: SECTION-UG-Strict-rule-3

**Type**: TEXT \
**MID**: c01ab5711463497498c91a968179d63c

StrictDoc's grammar does not allow empty strings. This rule is applicable to
both single-line and multiline strings and both section fields and requirement
fields. A field is either missing or is a non-empty string.

The following patterns are all invalid for single-line fields:

```strictdoc
[[SECTION]]
TITLE:

[[SECTION]]
TITLE: (any number of space characters after colons)

[REQUIREMENT]
STATEMENT:

[REQUIREMENT]
STATEMENT: (any number of space characters after colons)
```

The following patterns are all invalid for multiline fields:

```strictdoc
[REQUIREMENT]
COMMENT: >>>
 <<<

[REQUIREMENT]
COMMENT: >>>
(any number of space characters)
 <<<
```

If you need to provide a placeholder for a field that you know has to be filled
out soon, add a "TBD" (to be done, by our team) or a "TBC" (to be confirmed with
a customer or a supplier) string.

The Project Statistics screen provides metrics for counting the number of TBDs
(To Be Determined) and TBCs (To Be Confirmed) in a document, assisting in
evaluating the document's maturity. This is a common practice in the regulared
industries. See [LINK: SECTION-UG-Project-statistics-screen] for more details.

## Markup

**Type**: SECTION \
**MID**: 31eb939aa5684f74b86be93ea7f14f7b

**Type**: TEXT \
**MID**: a3d675f38a1341548722239e994e55e1

Markdown (CommonMark with pipe tables) is the markup of StrictDoc. It can be
written inside all text blocks, such as `STATEMENT`, `COMMENT`, `RATIONALE`,
etc. What Markdown has not got is written as HTML: see
[LINK: SECTION-UG-Markdown-HTML-elements]. A document can declare `MARKUP: HTML`
to write its fields as HTML. The RST markup is no longer supported: see
[LINK: SECTION-UG-Migrate-RST-to-Markdown].

### Images

**Type**: SECTION \
**MID**: 64d48546374e4bfd881733b0174fbebe

**Type**: TEXT \
**MID**: e87ffdf6195c481cb39bc3d1ec29eca6

To insert an image into a document, create a folder named `_assets` alongside
your document and then place the image file into it.

This is the example of how images are included with Markdown:

```strictdoc
[TEXT]
STATEMENT: >>>
![Sandbox demo](_assets/sandbox1.svg)
 <<<
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

When editing a requirement or text block in the Web UI, you can **drag and
drop** image files into a multiline field or **paste** an image from the
clipboard. StrictDoc uploads the files to the document's `_assets`
directory and inserts references using the configured document markup.

</div>

### Mathjax support

**Type**: SECTION \
**MID**: 83066d011cef4e8694aac5fbe90a357e

**Type**: TEXT \
**MID**: abdf406fe10847929dd7cb12a030456f

StrictDoc includes the [MathJax](https://www.mathjax.org/) Javascript library
in all document templates by default. No configuration is required to use
MathJax.

Examples of using MathJax:

```strictdoc
[TEXT]
STATEMENT: >>>
The following formula $a^2 + b^2 = c^2$ is rendered inline with the text.

A block formula is written between two lines of $$, and `\tag{1}` numbers it:

$$
\mathbf{\underline{k}}_{\text{a}} =
\mathbf{\underline{i}}_{\text{a}} \times
\mathbf{\underline{j}}_{\text{a}} \tag{1}
$$
 <<<
```

See [LINK: SDOC_UG_CONFIG_FEATURES] for the description of other features.

## Export formats

**Type**: SECTION \
**MID**: 3e761d05262f44d29f48476c89ce3ca2

### HTML documentation tree by StrictDoc

**Type**: SECTION \
**MID**: 110260c57dbb47da87662686bc73d6e7

**Type**: TEXT \
**MID**: a6bfffddf89045a1a7ecf55c9681fe14

This is a default export option supported by StrictDoc.

The following command creates an HTML export:

```text
strictdoc export docs/ --formats=html --output-dir output-html
```

<div class="sdoc-admonition" role="note">
<p class="sdoc-admonition-title">Example</p>

This documentation is exported by StrictDoc to HTML:
[StrictDoc HTML export](https://strictdoc.readthedocs.io)

</div>

The options `--formats=html` and `--output-dir output-html` can be skipped
because HTML export is a default export option and the default output folder is
`output`.

StrictDoc does not detect .sdoc files in the output folder. This is based on the
assumption that StrictDoc should not read anything in the output folder, which
is intended for transient output artifacts.

#### Inbound Links

**Type**: SECTION \
**MID**: dcc6a2bc11424cf2b114b25a7f65530d \
**UID**: SECTION-UG-Inbound-Links

**Type**: TEXT \
**MID**: 742831d32ca54791b53c1dbbbd070b55

To enable integration of StrictDoc with external tools such as bug trackers,
project management systems, or wikis, StrictDoc supports stable inbound links to
any node that has a `UID`.

To create a stable link, click the "Copy Stable Link" button located in the
top-left corner of a requirement or section block:

<img src="_assets/Feature_Copy_Stable_Link.png" alt="copy a stable link" width="400" />

The stable links have the form of a URL pointing to the project's main index
page, followed by the UID (or MID) as an anchor. For example:

`http://your-strictdoc-site/#SDOC_UG_HELLO_WORLD`

`http://your-strictdoc-site/#742831d32ca54791b53c1dbbbd070b55`

When such a link is opened, StrictDoc automatically resolves the UID (or MID)
and forwards the user to the appropriate page and position within the project.
This allows requirements to be moved between sections or files without breaking
external references.

### JSON

**Type**: SECTION \
**MID**: e33a21323e2b48d692ed85cc56fd06e6

**Type**: TEXT \
**MID**: 4d956edcd00846a98f59778dd7de9257

The following command creates a JSON export:

```text
strictdoc export YourDoc.sdoc --formats=json --output-dir output/
```

The structure of the exported JSON mostly mirrors the structure of the
underlying SDoc objects that represent the project tree, documents, sections,
requirements, and other nodes.

When the exported documents are included to other documents using the
[LINK: UG_COMPOSABLE_DOCUMENTS] feature, the JSON export does not include the
included documents but only the including documents with the included content.
This can be changed by adding the `--included-documents` option.

## Manage project tree

**Type**: SECTION \
**MID**: 40050f96b9a64f57bbb0ad01f4d37264

### Automatic assignment of requirements UID

**Type**: SECTION \
**MID**: 7f4b56d2a1104f539489bf7ddcdb1469 \
**UID**: SECTION-UG-Automatic-assignment-of-requirements-UID

**Type**: TEXT \
**MID**: ed367ed0bc284d4d9318bf6c844c3e3e

To assign requirement UIDs automatically:

```text
strictdoc manage auto-uid <path-to-project-tree>
```

The command goes over all requirements in the project tree and assigns missing
UIDs automatically. The project tree is mutated in-place.

By default, the assignment happens based on the requirement mask `REQ-`, so
the requirements will get the UIDs of `REQ-001`, `REQ-002`, ...

If a document-level or a section-level requirement mask is provided, the UIDs
will be generated based on that mask.

A document-level requirement mask:

```strictdoc
[DOCUMENT]
TITLE: Hello world doc
PREFIX: MYDOC-
```

A section-level requirement mask:

```strictdoc
[[SECTION]]
TITLE: Section 2.
PREFIX: LEVEL2-REQ-
```

### Creating a new node

**Type**: SECTION \
**MID**: b881ce79cf9546aa9019237072b0f1c0

**Type**: TEXT \
**MID**: fb2d94f9dbc144d6b545286c3ab08c9d

To create a new node in a document:

```text
strictdoc manage new <path-to-project-tree>
```

The command adds a new node at the end of the target document. The node receives
a unique MID and the next available UID for its document. Required fields (as
defined by the document grammar) are set to `TBD`; non-required fields are
left empty.

StrictDoc reads all documents in the project tree before creating the node so
that the generated UID does not collide with UIDs in any other document.

**Selecting the target document**

When the project tree contains more than one document, use `--document-path`
to specify which document to add the node to:

```text
strictdoc manage new <path-to-project-tree> --document-path <path-to-document>
```

**Selecting the parent node**

Use `--parent-uid-or-mid` to add the new node inside an existing document or
composite (section) node:

```text
strictdoc manage new <path-to-project-tree> --parent-uid-or-mid <uid-or-mid>
```

Both options can be combined. When both are given, StrictDoc validates that the
specified parent node is actually present in the specified document.

**Selecting the node type**

Use `--node-type` to specify which grammar element type the new node should
use:

```text
strictdoc manage new <path-to-project-tree> --node-type <TYPE>
```

The value must match a grammar element tag defined in the document (for example
`REQUIREMENT`, `FEATURE`, or any custom type). If the type does not exist in
the grammar, the command exits with an error listing the available types.

When `--node-type` is omitted, `manage new` applies the following default:

- If the document has no explicit grammar, or its grammar includes a
  `REQUIREMENT` element, the node type defaults to `REQUIREMENT`.
- If the document has a custom grammar with no `REQUIREMENT` element, the
  command exits with an error and asks the user to specify `--node-type`.

## Format project tree

**Type**: SECTION \
**MID**: b7298d44826e4a5d8f5a7d056bf90ec1

**Type**: TEXT \
**MID**: a93595f44d65475db1d25661db43ce7f

The `strictdoc format` command reads all SDoc and Markdown documents in the
project tree and writes them back formatted according to the project's
`document_line_width` configuration option.

```text
strictdoc format <path-to-project-tree>
```

The command performs in-place formatting: all documents are rewritten at their
original paths.

The `document_line_width` option must be configured in the project config to
have an effect. If it is not set, the command still rewrites all documents but
without applying any line-width changes (a normalizing round-trip).

**Configuring the line width**

To enable automatic line-width formatting, set `document_line_width` in the
project config:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        document_line_width=80,
    )
    return config
```

The minimum acceptable value is `80`. When set, the SDoc and Markdown writers
wrap long text paragraphs to the configured width. Structured content such as
bullet lists, numbered lists, indented code blocks, and Markdown fenced code
blocks are left unchanged.

**Integration with the web interface**

When `document_line_width` is configured, the web server also applies the
line-width limit when saving node edits back to the file system.

## ReqIF support

**Type**: SECTION \
**MID**: 31411ccbe80144868da8961ea2dd38bc \
**UID**: SECTION-UG-ReqIF-support

**Type**: TEXT \
**MID**: b510d9337e604bfda366f2ec605f4c88

StrictDoc has an initial support of exporting to and importing from the ReqIF
format.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

It is not possible to implement a single export/import procedure that works well
for all ReqIF XML files produced by various requirements management tools. The
export/import workflow is therefore tool-specific. See
[LINK: SECTION-REQIF-DETAILS] for more details.

</div>

Supported formats:

- StrictDoc's "native" export/import between SDoc and ReqIF

Planned formats:

- The format recommended by the
  [ReqIF Implementation Guide](https://www.ps-ent-2023.de/fileadmin/prod-download/PSI_ImplementationGuide_ReqIF_V1-7.pdf)
  that attempts to harmonize the developments of ReqIF by requirements
  management tools.

### Import flow (ReqIF -> SDoc)

**Type**: SECTION \
**MID**: 81f3e7ff2e584f789e0076d0ab560d45

**Type**: TEXT \
**MID**: 079ed6d7ec3f4040b59efce7ccd37267

```text
strictdoc convert input.reqif output.sdoc
```

The command does the following:

1. The ReqIF is parsed from XML file to ReqIF in-memory model using the `reqif`
   library.
2. The ReqIF in-memory model is converted to SDoc in-memory model. In this case,
   `sdoc` indicates that the native ReqIF-to-SDoc conversion procedure must be
   used.
3. The SDoc in-memory model is written to an .sdoc file.

### Export flow (SDoc -> ReqIF)

**Type**: SECTION \
**MID**: 7d1678af20a84f5d8263061f36332773

**Type**: TEXT \
**MID**: 94641cac6b9748bfa2de8648ff197584

```text
strictdoc export --formats=reqif-sdoc %S/input.sdoc
```

The command does the following:

1. The SDoc file is parsed to an SDoc in-memory model.
2. The SDoc in-memory model is converted to a ReqIF in-memory model using the
   native SDoc-to-ReqIF conversion procedure as indicated by the `reqif-sdoc`
   argument.
3. The ReqIF in-memory model is unparsed a to ReqIF XML file using `reqif`
   library.

### ReqIF options

**Type**: SECTION \
**MID**: c87ecf181d564e44ad1981558bf2cab0 \
**UID**: SECTION-UG-ReqIF-options

**Type**: TEXT \
**MID**: 57dd1fb10ba64e2f8e0b75baf772b634

The following options are available for ReqIF export/import commands.

`--reqif-multiline-is-xhtml` This option makes StrictDoc to export all
multiline fields as XHTML attributes, not as STRING (the default behavior). This
is useful for interfacing with tools, such as Polarion, which assume XHTML as
the primary format for writing multiline text.

`--reqif-import-markup={Markdown,HTML}` This option makes StrictDoc import ReqIF
to SDoc documents, setting their `MARKUP` option to the markup value provided.
The default value is Markdown which is the default markup of StrictDoc. When
working with other ReqIF tools, very often this option can be set to HTML. It is
likely that with this option, the previous option `--reqif-multiline-is-xhtml`
should be enabled as well.

`--reqif-enable-mid` This option requires the machine identifiers option to be
enabled (see [LINK: SECTION-UG-Machine-identifiers-MID]) and allows all nodes
machine identifiers (MID) exported as ReqIF IDENTIFIERs. This option can be
useful when the MID/IDENTIFIER stability of document, section, and requirement
nodes is critical when doing iterative export/import roundtrips.

All options can be also specified in a project's Python config file as follows:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        reqif_multiline_is_xhtml=True,
        reqif_import_markup="HTML",
        reqif_enable_mid=True,
    )
    return config
```

### ReqIF implementation details

**Type**: SECTION \
**MID**: 95643ee2edb84ad8b86f9cf2bb74aaae \
**UID**: SECTION-REQIF-DETAILS

**Type**: TEXT \
**MID**: edd5c3bf902e48deaee3248d12087a75

The ReqIF is a [standard](https://www.omg.org/spec/ReqIF) which is
maintained by Object Management Group (OMG). One important feature of the
ReqIF standard is that it requires a fixed XML structure but still leaves
certain details open to the implementation by the ReqIF and requirements
management tools developers. Specifically, each tool may use it own field
names and structure to represent requirements and sections/chapters.

In order to accommodate for the differences between ReqIF files produced by
various tools, the ReqIF processing is split into two layers:

1\) Parsing ReqIF from `.reqif` XML files into ReqIF in-memory tree of Python
objects as well as unparsing the ReqIF in-memory tree back to ReqIF XML files is
extracted to a separate library:
[strictdoc-project/reqif](https://github.com/strictdoc-project/reqif).

2\) Converting between in-memory trees of SDoc and ReqIF. This layer is part of
StrictDoc.

For further overview of the ReqIF format and the `reqif` library's
implementation details, refer to
[strictdoc-project/reqif](https://github.com/strictdoc-project/reqif)'s
documentation.

## Excel support

**Type**: SECTION \
**MID**: 5ad8e72bdcfb4ac1b942468af9180657

**Type**: TEXT \
**MID**: 65c1657a8fb04179960fca4ece265b18

StrictDoc provides a support for Excel XLS/XLSX on input and Excel XLSX on
output.

On input, the headers of sheet1 are used to put together a custom grammar and
the requirements are imported one row per requirement. A best effort is made by
the importer to recognize names of headers and map these to strictdoc
requirement fields.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

A roundtrip "SDoc -> Excel -> SDoc" is not yet supported.

</div>

### Import flow (Excel XLS/XLSX -> SDoc)

**Type**: SECTION \
**MID**: 4a34ea5da82b4e469cf5a87178f69536

**Type**: TEXT \
**MID**: b01355b5a6d54409a0c7a684376a5278

```text
strictdoc convert input.xls output.sdoc --input-format=excel
```

The command does the following:

1. The Excel file is parsed to SDoc in-memory model using the `xlrd`
   library for XLS or the `openpyxl` library for XLSX files.
2. The SDoc in-memory model is written to an .sdoc file.

### Export flow (SDoc -> Excel XLSX)

**Type**: SECTION \
**MID**: 1cbdef9ee67b4392a3bdb64276e90e36

**Type**: TEXT \
**MID**: 14161a9fa81d427f8a5a21367359339e

```text
strictdoc export --formats=excel --output-dir=Output input.sdoc
```

The command does the following:

1. The SDoc file is parsed to an SDoc in-memory model.
2. The SDoc in-memory model is converted to an Excel XLSX file using
   the `XlsWriter` library.

For exporting only selected fields:

```text
strictdoc export --formats=excel --fields=UID,STATUS --output-dir=Output input.sdoc
```

For exporting a folder with multiple SDoc files, specify a path to a folder or
`.` for a current directory:

```text
strictdoc export --formats=excel .
```

If the `output-dir` option is not provided, the `output/` folder is the
default value.

## Word support

**Type**: SECTION \
**MID**: 74566d4a3b7d4ff39b4030d402e0e7e1 \
**UID**: SECTION-UG-Word-support

**Type**: TEXT \
**MID**: f71716de7bd64e2fbb29907c02321db1

StrictDoc imports requirements from Word (`.docx`) files.

The command `strictdoc convert` reads the document and writes an SDoc file.
Headings become sections. Requirement tables become requirements. Other
paragraphs and tables become text.

StrictDoc also exports an SDoc project to Word.

### Import flow (Word -> SDoc)

**Type**: SECTION \
**MID**: d504f21bd41e4953a146473efcd609ef

**Type**: TEXT \
**MID**: f9c415d4986b4f1a8b527022c99e4e0a

```text
strictdoc convert input.docx output/ --docx-profile profile.py
```

The input format is detected from the `.docx` extension. The output file is
`output/input.sdoc`.

The command also prints a report: the number of requirements, sections, free
paragraphs and other tables, plus the problems found:

- Duplicate or invalid UIDs. The requirement is imported without a UID.
- Links to requirement IDs that do not exist in the document.

Options:

`--docx-profile` Path to the profile file. Without it, the generic profile is
used: headings become sections, everything else becomes text.

`--docx-tracked-changes` `accept` (default) keeps insertions and drops
deletions. `reject` does the opposite.

`--docx-dry-run` Prints the report and writes nothing.

`--docx-overwrite` Replaces an existing SDoc file instead of merging into it.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Pass absolute paths to the profile file.

</div>

### Re-import into an existing file

**Type**: SECTION \
**MID**: 6e637a3e09ee45e58056b3077e7acede

**Type**: TEXT \
**MID**: 21fbd377f2e14df1acd26a9e8749de5e

If the output directory already has an SDoc file with the same name, StrictDoc
merges the Word document into it. Running the same import twice changes
nothing.

Requirements are matched by UID. The Word document owns:

- the structure: sections and text,
- the fields named in the profile, including TITLE and STATEMENT,
- the Parent relations that come from `relation_fields`.

The importer keeps what people added to the SDoc file:

- extra fields of type `String` that the profile does not name,
- File relations.

A requirement that is in the SDoc file but no longer in the Word document is
not deleted. It moves to a section titled "Not in the Word document". It leaves
that section if it comes back.

The report lists the added and changed requirements, with the names of the
changed fields, and the requirements that left the Word document. Use
`--docx-dry-run` to see the report without writing. Use `--docx-overwrite`
to replace the file instead of merging.

### Profile

**Type**: SECTION \
**MID**: df991c3fe0da4c18a0c49e7cb9f59589

**Type**: TEXT \
**MID**: 365a9a930125460d9dd90120265416aa

Every organization lays out its Word requirements differently. A profile
describes the layout. It is a Python file that defines `create_profile()`.

```python
from strictdoc.backend.docx.docx_profile import (
    DocxProfile,
    DocxRequirementTable,
)


def create_profile() -> DocxProfile:
    return DocxProfile(
        heading_styles={"Heading1": 1, "Heading2": 2},
        requirement_table=DocxRequirementTable(
            id_style="ReqId",
            title_style="ReqTitle",
            meta_rows={"Version:": "VERSION", "Linked Req:": "LINKED_REQ"},
            text_style="ReqText",
            note_label="Note",
            relation_fields=["LINKED_REQ"],
        ),
    )
```

`DocxProfile` fields:

- `heading_styles`: paragraph style to section depth.
- `requirement_table`: the layout of one requirement, or `None` if the
  document has no requirement tables.
- `free_text`: `"text"` keeps paragraphs outside requirements as text
  nodes. `"drop"` counts them in the report and skips them.
- `document_title`: the title of the SDoc document. Default: the file name.
- `markup`: `"Markdown"`, the only value. The import writes the text of the
  nodes as Markdown, and the SDoc document gets `MARKUP: Markdown`, which the web
  interface edits with the WYSIWYG editor. The option stays so that a profile
  written before the RST markup was removed loads; any other value stops with an
  error.
- `ignored_style_prefixes`: paragraph styles to skip. Default: tables of
  contents and tables of figures.
- `note_style` and `warning_style`: the Word styles of the paragraphs of an
  admonition of a Markdown field (see [LINK: SECTION-UG-Markdown-HTML-elements]).
  A `note`, `hint`, `tip` or `important` block uses `note_style`;
  an `attention`, `caution`, `danger`, `error` or `warning` block
  uses `warning_style`. Default: `"Note"` and `"Warning"`, which the
  minimal template defines. A template without such a style shows the
  paragraphs as normal text, so name here the styles that your template has
  (for example `"Avertissement"`). In the table of a requirement, the
  paragraphs keep the look of the cell.

`DocxRequirementTable` describes one requirement, written as a table:

- The first paragraph of the first row has the style `id_style`. Its text is
  the UID.
- The paragraph of style `title_style` is the title.
- A row of two cells whose first cell is a key of `meta_rows` sets the field
  named by the value.
- A row of one cell that starts with `note_label` is the note. The label is
  removed.
- Any other row of one cell is the statement.
- A name in a `relation_fields` value that is the UID of another requirement
  becomes a Parent relation.

The importer writes a document grammar with the fields UID, the `meta_rows`
fields, TITLE, STATEMENT and the note field, plus Parent and File relations.

### Export flow (SDoc -> Word)

**Type**: SECTION \
**MID**: 3fd016bfdeed484ba0c26584780a35d1

**Type**: TEXT \
**MID**: bccc5b871cd04ed383db98395c0647d3

```text
strictdoc export . --formats=docx --output-dir output
```

StrictDoc writes one `.docx` file per document, in `output/docx/`.

The export uses the same profile as the import. Name it in the project
configuration. The path is relative to the project root:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        docx_profile="docs/word_profile.py",
    )
```

Importing the exported file with the same profile gives back the same SDoc
file.

#### Template

**Type**: SECTION \
**MID**: e81f53c5f8d24b46822c95a580bc0d8e

**Type**: TEXT \
**MID**: 351f66bbb1b142018e15e65e6f795525

The `template` field of the profile names a `.docx` file. A relative path
is resolved against the profile file.

```python
DocxProfile(
    requirement_table=DocxRequirementTable(...),
    template="template.docx",
)
```

The template supplies:

- the styles, numbering, headers, footers and page setup,
- the front matter: everything before the first heading that follows the table
  of contents, such as the cover page,
- the look of a requirement: the first table of the template whose first
  paragraph has the style `id_style`.

StrictDoc replaces the rest of the template body with the exported content.
Tables of contents in the front matter are marked for update, and Word asks to
update them when it opens the file.

Without a template, StrictDoc builds a minimal one from the profile.

Content with no place in Word is not exported: extra fields that the profile
does not name, and File relations. A Word table is written for every
requirement. Tables of contents have no page numbers until Word updates them.

### Update flow (SDoc -> existing Word document with tracked changes)

**Type**: SECTION \
**MID**: 73d5be0e8fae46488d9bda5cb7469e32

**Type**: TEXT \
**MID**: 7b7a6f0dadc247f684a97fbe1733a964

When a Word document is already under review, a fresh export would throw away
its history. The update flow instead compares the SDoc model with the existing
document and writes the differences as Word tracked changes.

Set `docx_base` in `strictdoc_config.py` to the existing document, as a
path to a file or to a folder that holds it:

```python
def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        docx_profile="profile.py",
        docx_base="requirements.docx",
    )
```

Then export as usual:

```text
strictdoc export --formats=docx .
```

Requirements are matched by UID. StrictDoc then:

- inserts a new requirement as a tracked table, after the requirement that
  precedes it in the model;
- marks the table of a requirement that is no longer in the model as deleted;
- changes only the cells whose text differs, as tracked deletions and
  insertions;
- keeps every other part of the package as it was: styles, headers, footers,
  numbering and the existing revisions.

An unchanged model leaves the document identical. Rejecting all changes in
Word gives back the base document. Accepting all gives the model.

The revision author is set by `revision_author` in the profile and defaults
to `StrictDoc`. After the update, StrictDoc prints the added, changed and
deleted UIDs. Tables of contents are marked for refresh when Word opens the
file.

### Word in the web interface

**Type**: SECTION \
**MID**: d984233c5792456390dd230ce4aeb6f1

**Type**: TEXT \
**MID**: 6216ecb1419546a2854fb3a63fb4e68f

The web interface (`strictdoc server`) has two dialogs for Word. Activate
them with the `DOCX` project feature:

```python
def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        project_features=["DOCX"],
        docx_profile="profile.py",
    )
```

Without the feature, the dialogs do not appear and their addresses answer
with HTTP status 412.

Both dialogs are in the menu of the project tree: right-click the project name
at the top of the tree in the left bar.

**Import from Word.** Choose a `.docx` file, say how its tracked changes are
read, and choose between merging into the existing SDoc file by UID (default)
and replacing it. **Preview** shows the same report as the command line and
writes nothing, names the profile in use and warns when no requirement is
found. **Import** writes `<file name>.sdoc` in the first input folder and
refreshes the tree. A file with no requirement is refused unless the box
"Import even if no requirement is found" is ticked: with the generic profile
(no `docx_profile`) that is always the case, because only a profile can say
which tables are requirements.

**Export to Word.** Choose a document. With no Word file, **Download** builds a
new one from the profile template. With a Word file, the differences are
written into it as tracked changes, and the download is named
`<document>_updated.docx`. **Preview** lists the requirements that would be
added, changed and deleted.

The profile is always the one set by `docx_profile` in the configuration
(the generic profile when there is none). The interface does not accept an
uploaded profile, because a profile is Python code. An upload must be a Word
package of at most 50 MB. The Word file is kept in a temporary folder for the
duration of the request only.

Only the SDoc file with the name of the uploaded Word file, in the top input
folder, is merged. A document in a subfolder is not found and a new file is
written beside it.

### Formatting and tracked changes

**Type**: SECTION \
**MID**: 940b69be61e84c368220601248cc5846

**Type**: TEXT \
**MID**: 925aebad4064473691fd37ee57561877

Bold, italic and monospace runs become Markdown `**bold**`, `*italic*` and
`` `monospace` ``. A Word list item becomes a Markdown list item.

Characters that Markdown treats as markup (`*`, backquote, backslash and a
trailing underscore) are escaped.

Nested tables are flattened. Images and footnotes are not imported. Word
comments are (see *Review comments*).

**Markdown.** With `markup="Markdown"` the same runs become `**bold**`,
`*italic*` and a backquoted `code`, a list item becomes `- item` (a
paragraph that starts with a number keeps it as `1. item`), a table outside a
requirement becomes a pipe table (its first row is the header), and the
characters that Markdown reads as markup are escaped.

For a document with `MARKUP: Markdown` the export writes: paragraphs, headings
(a bold paragraph), bold, italic and monospace runs, bullet and numbered lists
(the marker is written as text), code blocks (one monospace paragraph per
line), links (the text and the address) and pipe tables. A table that stands on
its own is a Word table; inside a requirement it is written as one paragraph per
row, like a nested table is read.

An image whose file is a PNG, a JPEG or a GIF is embedded in the Word file as a
picture, 96 pixels per inch and at most 14 cm wide. Its path is relative to the
folder of the SDoc document, like in the browser. Any other image (WebP, AVIF,
a web address, a file that is missing) is written as the text
`[image: file name]`. In an update, a new image is a tracked insertion.

An SVG file is embedded twice: as the SVG itself, which Word 2016 and later
(Microsoft 365) show as a vector drawing, and as a PNG at twice the display
size, which every other reader shows. The display size comes from `width` and
`height` (`px`, `pt`, `mm`, `cm`, `in`) or from the `viewBox`. The
PNG draws text with the fonts of the server (Liberation fonts in the container
image), so it can differ from the vector in Word.

An SVG is cleaned before it is stored and again before it is used: only
drawing elements are kept; scripts, event attributes, `foreignObject`,
animations, links to other files or addresses and style rules that load
something are removed. A file with a DTD or entities, an invalid file, or a
file that is too large or nested too deeply is refused with HTTP status 400 at
upload and stays text in the Word export. The server sends every SVG file
with a policy that forbids script and any loading (`Content-Security-Policy`
and `X-Content-Type-Options: nosniff`).

Reading a Word file back gives `[image: file name]` for the pictures that
StrictDoc wrote, and ignores the other pictures: images are not imported from
Word. When a Word file is updated, the Markdown text is compared with the Word
text in this form, so a table or an image does not show up as a change on every
update.

## User identity behind a login proxy (experimental)

**Type**: SECTION \
**MID**: 680da32c60004f4583a3bfe4d384e4d3 \
**UID**: SECTION-UG-User-identity

**Type**: TEXT \
**MID**: c1358344679f4e1ba9fabc27d673f119

The web server has no login of its own. It can run behind a login proxy such as
oauth2-proxy and read the name of the user from the headers that the proxy adds
to every request.

```python
def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        auth_mode="proxy",
        trusted_proxies=["10.89.1.0/24"],
    )
```

`auth_mode` is `"none"` (default: nobody is identified, every request is
anonymous) or `"proxy"`. With `"proxy"`, the server serves a request only if
it comes from one of the `trusted_proxies` networks and carries the identity
headers; anything else is refused with HTTP status 401, including the static
files, and a WebSocket connection is closed. `"proxy"` without
`trusted_proxies` is a configuration error.

The server reads `X-Forwarded-Preferred-Username` (the name),
`X-Forwarded-User` (the identifier), `X-Forwarded-Email` and
`X-Forwarded-Groups` (groups separated by commas; the entries that start with
`role:` are Keycloak roles and are dropped). It never reads the
`X-Auth-Request-*` headers, which the proxy does not replace when a client
sends them. The page `/whoami` shows what the server knows about the caller.
*Log out*, at the bottom of the sidebar, opens `/oauth2/sign_out` of the
proxy; to also end the session of the login server, give oauth2-proxy its
logout address (`--backend-logout-url`).

A deployment can set `STRICTDOC_AUTH_MODE` and `STRICTDOC_TRUSTED_PROXIES`
(networks separated by commas) in the environment. They win over the
configuration file, so that a project file cannot weaken a deployment.

Make the server reachable only through the proxy (a private network), and have
the front web server remove the identity headers that clients send.

**Roles.** With `auth_mode="proxy"` the server maps the groups of the user to
one of five roles, given in `roles`:

```python
roles = (
    {
        "administrator": ["strictdoc-admins"],
        "publisher": ["strictdoc-publishers"],
        "author": ["strictdoc-authors"],
        "reviewer": ["strictdoc-reviewers"],
        "reader": ["strictdoc-readers"],
    },
)
```

A role includes the ones below it. A reader reads. A reviewer also adds
comments. An author also edits documents, imports and exports Word files and
resolves comments. A publisher also publishes the versions of every document;
an author publishes the documents whose `OWNERS` metadata names the author (see
*Versioning a document*). An administrator also reads the audit log
(`/audit`). A group belongs to one role
only, and a user in no group is refused. `"proxy"` without `roles` is a
configuration error. The environment variable `STRICTDOC_ROLES` (a JSON object)
wins over the configuration file.

The table `roles` applies to a server with one project. A server with several
projects reads the roles from the groups of each project (see the next
section). The server compares the group names exactly as the header carries
them. When the mapper of the proxy sends the full path of the groups, the names
in `roles` start with `/`.

The server decides for every request: each route has a required role, a route
without one is refused, and a refused request answers HTTP status 403. The
page shows the buttons a user cannot use as disabled, with the role they need,
but this is only a convenience. Changes and refused attempts are written to
`audit.jsonl` in the output folder (`audit_dir` or `STRICTDOC_AUDIT_DIR` to move
it).

## Folders and Markdown in the web interface

**Type**: SECTION \
**MID**: 35e29a4768024c9b9d2f39d0c80c2f47 \
**UID**: SECTION-UG-Folders-and-Markdown

**Type**: TEXT \
**MID**: fea8831f0b034ed8acac27297f5e3296

**Folders.** The menu of the project (right-click its name in the tree of the
left bar) has *Add folder* (authors and administrators). The menu of a folder
has *Add subfolder here* and *Add document here*, which fill in the path of the
folder. Right-click a document for *Rename document* (authors and
administrators): it changes the file name (`.sdoc` is added when missing), not
the title. Right-click a folder for *Rename folder* (authors and administrators)
and *Delete folder* (administrators, for an empty folder only). Drag a document
or a folder onto another folder, or onto the project name for the top level, to
move it (authors and administrators). A move is refused, with the reason under
the project name, when the target has the same name or when it would put a
folder in itself. A move or a rename rewrites the relative paths of the
`[DOCUMENT_FROM_FILE]` includes and the `IMPORT_FROM_FILE` grammar imports that
it changes, in the moved documents and in the others. With several input
folders, each one is a top-level folder of the tree and a document can move from
one to another; the input folders themselves cannot be renamed, moved or
deleted. Type the path of the folder, with `/` between the levels to create
several levels at once (`specifications/system`); the form lists the folders
that exist. The folder is created in the input folder of the project (with
several, the first level of the path is the name of one of them) and appears in
the tree at once, even while it is empty: a folder that the interface creates
holds a marker file, `.sdoc-folder`, and the tree shows the folders that have
one (a folder without a document and without the marker stays hidden, as
before). To put a document in a folder, use *Add document* and give its path
(`specifications/system/interface.sdoc`). A name has letters, digits, `_`, `-`
and `.`, up to 8 levels; `_assets`, `output` and `word` are reserved. There is
no rename or delete for folders yet: do it on disk.

**Page view.** The document view is a wide column (up to 1280 px). The *Normal*,
*1 page* and *2 pages* buttons next to the view menu show the document on A4
sheets, one or two side by side, to see how long a page is while editing. The
sheets have the measures of the PDF export: its margins, its header and footer
bands, and the width and size of its text. The first sheet is the title page,
the table of contents follows. A top-level section starts a sheet, and so does a
node of a type that the option `html2pdf_forced_page_break_nodes` names. A node
that does not fit at the bottom of a sheet is cut into its parts (its title, the
label of a field, its paragraphs, the rows of a table), and only a part that
does not fit starts the next sheet. A paragraph of four lines or more is cut
between two lines, with two lines at least on each sheet. A title or a label is
not left alone at the bottom of a sheet, and a part taller than a page makes its
sheet taller. The sheets are scaled down when the window is too narrow for them.
The number of sheets is the number of pages of the PDF, except for blocks taller
than a page and for images, which can still differ. The choice is kept in the
browser.

**Versioning a document.** The right-click menu of a document has *Version
document* (authors and above, with the `GIT` feature). A form shows the title
and the UID of the document, its latest version, and the next draft (A1, A2...)
and the next major edition (A, B...). A major edition is offered once the
document has a draft. The version applies to this document only. It is the Git
tag `<UID>/<edition>`, for example `DOC/A1` and then `DOC/A`, made in the
repository that holds the document (the submodule, for a document of a
submodule). Each document has its own suite, which starts at A1 whatever the
other documents and the old tags are. The pending changes are committed first,
and the tag is pushed when `push_on_tag` is on.

A publisher and an administrator publish every document. An author publishes a
document whose `OWNERS` metadata names the author (see *Owners of a document*
below); for any other document the form says so, and a request that is sent
anyway gets 403 and creates no tag. A document that has no UID is not
published, and neither is a document whose UID has a character other than
letters without accents, digits, dots, dashes and underscores, or does not
begin with a letter or a digit, or is the UID of another document of the
project, or is too close to an existing tag. The form gives the reason and no
tag is created.

The old tags of the whole repository (`A1`, `A`) are not continued. A script
that sends `POST /actions/git/tag` gets the status 410 with a message that
says to use *Version document*, and nothing is created or sent (see the
section on the deployment of scripts in *Git configuration management*).

**Reading the versions of a document.** The header of each screen of a document
shows its version: its latest edition (`A1` for `DOC/A1`), else the latest old
tag of the repository. The version links to the screen `/versions/<MID>`,
which lists the editions of the document, the latest first, then the old tags
under *Versions of the project (old)*. The editions of another document are
not listed. A version opens the items of the document as they were then, in
read only: nothing is checked out. Two versions, of either kind, can be
compared item by item. Only a tag with exactly the name of the version is read:
a branch or another reference with a similar name is not.

**Owners of a document.** The metadata `OWNERS: ann, bob` of a document names
the users (separated by commas, semicolons or spaces, capitals ignored) who own
it. An author who is named there publishes the versions of that document, as a
publisher would. The role of the author on the other documents is unchanged.
Write the metadata in the file, in the block `METADATA:` of the document.

**GitLab repositories.** When the server has a GitLab token (the environment
variable named by `token_env`, `GITLAB_TOKEN` by default; in the ISIS deployment
it comes from OpenBao), a project that an administrator creates in the portal
gets a Git repository, the project of the same name in the GitLab group
`group_path` (`documentation/projects` by default), the remote `origin` and a
first push. A project that already has a remote on that GitLab gets its project
created when it is first pushed (a version tag, or the push of the configuration
management page). The token is given to git through a credential helper, for the
host of the remote only. Without a token the project works without a remote.

**Synchronization.** *Synchronize* and *Configuration management* (menu of the
project) open as modal windows over the application, in the design of the other
modals (`developer/design/DESIGN.md`); the conflict view is a large modal.
*Synchronize* (administrators, with the `GIT` feature and a remote `origin`)
pulls what the server has, then pushes the commits and the tags. The changes
that are not committed are saved in a commit first. When the server is only
ahead, the branch is moved forward; when both sides have commits, the server
branch is merged into the project and the merge is committed. A document that
both sides changed is merged again node by node (a section, a requirement, a
text): what only one side changed is taken, and a node that both sides changed
differently is a conflict. The conflicts open the conflict view, with two pages:
the server on the left, the local project on the right, the nodes that differ in
a frame (red for a conflict, blue for what was merged for you). For each
conflict, *Keep the server*, *Keep the local*, *Keep both* or *Edit the result*
(the text of the .sdoc file); *n* and *p* go to the next and the previous
conflict. *Finish this document* writes it, and when every document is solved
the merge is committed and pushed. *Abandon the merge* goes back to the state
before. While a merge waits, the project cannot be changed (HTTP 423). Keeping
both sides of a node that both changed is refused (its MID and UID would be
twice in the document). Only documents are merged here: a conflict in another
file (an asset, the configuration) abandons the merge, and Git solves it. The
server side of the node order is not compared: a moved node follows the local
order.

**PDF export.** The PDF has no node type labels, no separator lines and no
comments. When the project has the `GIT` feature and the document has a
version (its latest edition, else the latest old project tag of the
repository), a red bar on the left marks the nodes (sections, requirements,
text) that are new or modified since that version; the comments do not count
as a change. The table of contents has no bar. *Export to PDF without revision
marks* (menu of the document, and the actions menu of the document screen)
leaves the bars out; the address `/export_html2pdf/<mid>?revision_marks=false`
does the same.

**Markdown.** A document that the web interface creates is in Markdown (`MARKUP:
Markdown`), so its fields are edited with the visual editor. So is a document
that the Word import writes when the project has no `docx_profile` (the generic
profile). Documents that already exist in RST must be converted first: see
[LINK: SECTION-UG-Migrate-RST-to-Markdown].

## Review comments (experimental)

**Type**: SECTION \
**MID**: e9d82b27343e4aa3b7204bca58d2d295 \
**UID**: SECTION-UG-Review-comments

**Type**: TEXT \
**MID**: cc4a91d9005641b28ef53a5b15926d0d

A `COMMENT` of a requirement can carry an author, a date and a state (open
or resolved). Activate the screens with the `COMMENTS` project feature:

```python
def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        project_features=["COMMENTS"],
    )
```

The node controls (the toolbox that appears when the mouse is over a requirement
or a paragraph) get a **Comment** button, and the comments stand in the **margin
to the right** of the node, like in Word. Select some words first and press
Comment: the words are highlighted and a thin line joins them to the comment
(the selection is stored in the header of the comment, `anchor` and `anchor_n`,
the number of the occurrence of the words in the node). Without a selection the
comment is about the whole node. Comments never overlap; on a narrow window
(under 1100 pixels) they go below the node. The node must have a `COMMENT` field
in its grammar, for a paragraph (`TEXT`) as well as for a requirement. The table
of contents is on the left of the document view.

Each node shows its comments with the author, the date and the
state. A reviewer adds a comment. The author of a comment, or an author or
administrator, edits or deletes it. An author or administrator resolves and
reopens it. The author and the date are set by the server from the identity of
the user, never by the browser. The page `/comments` lists the comments of
the project and can show the open ones only. Without the feature, the
addresses answer with HTTP status 412.

**Open comments in the project tree.** In the project tree, a document that has
open comments shows their number in a badge. An open comment is one with
`status=open` or one without a header. A document without open comments has no
badge, and an included document counts only its own items. The number comes
from the documents in memory, without reading the files. It changes without
reloading the page when a comment is added, resolved, reopened or deleted, and
after an update it counts the comments received. Every role sees the same
number. The tooltip and the accessible name of the badge are translated, with
the plural. Without the `COMMENTS` feature there is no badge.

**Storage.** There is no grammar change. The first line of the `COMMENT`
value is a header that renders as nothing:

```text
<!-- sdoc-comment id=c7f3a9 author=jane date=2026-10-10T12:00:00Z status=open -->
```

The header is an HTML comment. A
comment without a header is a legacy comment: it is shown without author and
date, as open, and it gets a header when someone edits it.

**Word.** The export writes the comments as native Word comments, anchored on
the requirement, with author, date and initials. They show in the review pane.
The `comments` option of the profile chooses which ones: `"open"`
(default), `"all"` (resolved ones are marked as done) or `"none"`.
When a Word file is updated, the comments it already has are kept and the
missing ones are added. When a Word file is imported, its comments become
`COMMENT` fields with `source=word` and the state of the Word comment. A
comment that went to Word and comes back is recognised by its author, its date
to the minute and its text, so it is not duplicated.

## Document hierarchy and input documents (experimental)

**Type**: SECTION \
**MID**: 4378a1236db5498881a56dbfb8631ea9 \
**UID**: SECTION-UG-Document-hierarchy

**Type**: TEXT \
**MID**: 9743611862264259adf41d3efb934677

A project is a chain of documents: the customer specification and the interface
documents come in from outside (input documents), system and software
requirements answer them, design and tests answer those. This feature adds the
levels of the chain, read-only input documents, suspect links and a screen of
coverage.

**Kind of a document.** A document declares its kind in its `METADATA`:

```text
[DOCUMENT]
TITLE: Customer specification
METADATA:
  KIND: input
  ISSUER: Customer
  REFERENCE: SPEC-1
  REVISION: B
```

**Levels.** The project lists the levels and the levels that a node may point
its `Parent` relations to:

```python
from strictdoc.features.hierarchy.levels import Level


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        document_hierarchy=[
            Level("input", label="Applicable documents"),
            Level("system", label="System requirements", parents=["input"]),
            Level("software", parents=["system", "input"]),
        ],
        relation_policy="enforce",
    )
```

`relation_policy` is `"off"` (default), `"warn"` or `"enforce"`. With
`"enforce"`, saving a relation to a node in a level that is not allowed gives an
error in the form. A document without a kind is not constrained. A cycle, an
unknown parent level or a duplicate level is a configuration error.

**Input documents.** A document of kind `input` is read-only in the interface:
the edit, delete, move and add controls disappear and every route that changes
it answers HTTP status 403 ("Import a new revision to change it"). Review
comments are still possible. With `input_documents_editable=True` an
administrator may edit it. The usual way to change an input document is to
import a new revision from Word.

**Suspect links.** With `suspect_links=True`, the file `trace_baseline.json`
at the project root records, for each link between a child and a parent, the
SHA-1 of the parent as it was reviewed (`suspect_fields`: `TITLE` and
`STATEMENT` by default). The file has one sorted line per link. When a parent
changes, its children are suspect: they show a badge, and the page
`/suspect_links` lists them by parent. An author clears a link after review
(the baseline takes the parent as it is now). A link created in the interface
gets its entry at once. An administrator creates the baseline from the current
state on the same page; nothing is checked before it exists.

**Applicable documents.** `applicable_documents={"DA1": "inputs/pus-standard"}`
gives each input document a short name (a path in the project, or a document
UID). When a Word table has a column such as `Linked Req`, named in the profile
by `relation_fields`, the import reads its references, for example `[DA1]
§5.14.1 ; [DA2] REQ-106005, REQ-0280`. A reference to a requirement (its UID, or
its short form when the UID is longer) or to a numbered section that has a UID
becomes a `Parent` relation; what cannot be resolved stays in the text and is
listed in the report. The action `POST /actions/hierarchy/resolve_references`
(administrator; send `apply=true` to write) does the same for requirements that
are already in the project.

With `applicable_documents_table=True` in the Word profile, a fresh export
starts with the list of the applicable documents (short name, title,
reference, issuer, revision, date).

**Hierarchy screen.** `/hierarchy` shows, for each level, the documents, the
nodes, the nodes that have a parent in an allowed level, the orphans and the
nodes that nobody answers, with links.

## Several projects in one server (experimental)

**Type**: SECTION \
**MID**: 3399dcc1853d41469fc9ecfd110d3e48 \
**UID**: SECTION-UG-Several-projects

**Type**: TEXT \
**MID**: 2b805fe46bc34a748049aa52a007d0d0

One server process can serve several projects. Each project has its own
documents, configuration, Word profile, roles, output folder and audit log;
nothing of one project shows in another.

A registry file, a Python file like `strictdoc_config.py`, lists them:

```python
from strictdoc.features.projects.registry import ProjectSpec


def create_projects():
    return [
        ProjectSpec(
            slug="revalto",
            title="Revalto flight software",
            path="/data/revalto",
            # Optional: the path of the Keycloak groups. Default: the slug.
            project_path="revalto",
        ),
    ]
```

Start the server with:

```text
strictdoc server --projects projects.py --root-host strictdoc.example.org --data-root /data
```

All the projects share one address, `strictdoc.example.org`. The page
`/_projects` lists the projects that the user may open, with the user's role
in each. Opening a project, from that list or from the project picker at the top
of the sidebar, makes it the current project of the browser (a cookie); the same
addresses then show that project, so the links of its pages are unchanged. With
no current project, the server shows the list. Every request still checks the
role of the user in the current project. The cookie is shared by all the tabs of
the browser: a link followed in any tab shows the project chosen last. A save
made from a page of another project is refused with the message "This page
belongs to another project; reload it.", and nothing is changed. Reload the page
to work in the current project. The draft pages of the AI assistant are an
exception: they do not carry the project of the page, so the server does not
check what they send. The server does not check reads. Another host name gets a
bare "Not found". `/healthz` answers "ok" on every host.

A slug has 1 to 32 lower case letters, digits or `-`. Each project folder must
exist, be inside `--data-root` when it is given (links that leave it are
refused) and be used by one project only. The `STRICTDOC_ROLES` variable of a
one-project deployment does not apply to a project of the registry.
`STRICTDOC_AUDIT_DIR` names the folder that holds one audit folder per project.
`archived=True` makes the project read-only for everybody. The login proxy
(`auth_mode`) is the same for all the projects. Projects are added by editing
the registry and restarting the server, or created by a platform administrator
from the portal (see below).

**Roles from the groups.** The role of a user in a project comes from the
Keycloak groups of that project:

```text
/strictdoc/<project path>/readers
/strictdoc/<project path>/reviewers
/strictdoc/<project path>/authors
/strictdoc/<project path>/publishers
/strictdoc/<project path>/admins
```

`<project path>` is the `project_path` of the project, or its slug. A user in
several groups has the highest role. The server reads the groups in the header
`X-Forwarded-Groups` of the login proxy, so the proxy must send the full path of
each group: in Keycloak, the mapper `groups` of the client of the web server has
the full group path on. The roles are reader (reads), reviewer (also comments on
every document), author (also writes, creates documents, names their
reviewers and publishes the documents that name the author as owner),
publisher (also publishes the versions of every document) and administrator
(also administers the project). Two projects cannot have the same group
path: the
server refuses the registry. The option `roles` of a project of the registry is
ignored, and the server prints a warning that names it. `archived=True` makes
the project read-only for everybody who has a role in it, platform
administrators included.

**Projects created in the portal.** The group `/strictdoc/_platform/admins`
makes a platform administrator. A platform administrator administers every
project, sees a *New project* form on the `/_projects` page (*Projects* in the
sidebar) and creates projects. A project gets a name (the slug) and a title; its
folder is created under `--data-root` with a `strictdoc.toml` (tables,
traceability, search, Word import and export, and the `COMMENTS` feature), it is
served at once, with no restart, and it becomes the current project of the
creator. Its group path is its slug: create its groups in Keycloak so that other
people get a role. `projects.json`, next to the registry file, keeps the
projects created this way. It may still hold the members of an older version.
They give no role: the server leaves them in the file and prints a warning at
startup.

**Members.** The administrator of a project opens its **Members** page
(*Members* in the sidebar, the button of its row on the `/_projects` page, or
`/members`). The page is read-only. It shows the members of each group of the
project and of the platform administrators, read in Keycloak. Add or remove a
member in Keycloak. The server reads the groups with a service account of its
own, the client `strictdoc-directory`. The deployment gives its address and
secret through the variables `STRICTDOC_KEYCLOAK_URL` and
`STRICTDOC_KEYCLOAK_CLIENT_SECRET`, and optionally `STRICTDOC_KEYCLOAK_REALM`
(`infra` by default), `STRICTDOC_KEYCLOAK_CLIENT_ID` (`strictdoc-directory` by
default) and `STRICTDOC_KEYCLOAK_CA` (a certificate file). The page says so when
a group does not exist in Keycloak, when Keycloak does not answer and when the
server has no access to Keycloak.

**Reviewers of a document.** With the `COMMENTS` feature, the form that creates
a document has a *Reviewers* field: the user names, separated by commas. While
Keycloak answers, each name must belong to a group of the project or to the
platform administrators. The names are stored in the
metadata of the document (`REVIEWERS: ann, bob`). A reviewer may comment on that
document even if the project role is reader. A user with the reviewer role or a
higher one may comment on all the documents. An author changes the reviewers
later with the person icon in the document header. The server refuses a comment
from anybody else.

**Moving a deployment that uses flat groups.** An older deployment gave the
roles of a project from flat groups, such as `revalto-readers`, and kept the
members in the portal. To move it:

1. In Keycloak, create the groups of each project (`/strictdoc/revalto/readers`
   to `/strictdoc/revalto/admins`) and the group
   `/strictdoc/_platform/admins`.
2. Copy the members of the flat groups into them.
3. Set the mapper `groups` of the client of the web server to the full group
   path, at the same time as you deploy the new code. The old code with full
   paths, or the new code with short names, gives a role to nobody.
4. Ask the users to sign out (`/oauth2/sign_out`), or wait for the proxy to
   refresh its cookie: the cookie keeps the old groups until then.

All the projects share one process: a long operation in one slows the others,
and a crash stops all. The memory cost of one more project is small (see the
plan).

## Configuration management with Git and GitLab (experimental)

**Type**: SECTION \
**MID**: 78c431e0fefb4bb992cc0c728db97d39 \
**UID**: SECTION-UG-Git-configuration-management

**Type**: TEXT \
**MID**: eaec321eca98486195cbb90605463423

StrictDoc can commit every saved change and number the versions of a document
with Git tags. One document (or a few related ones) is one Git repository. A
project is a repository that holds the document repositories as submodules, so
the same document can be shared by several projects.

Activate the `GIT` project feature in `strictdoc_config.py` and run StrictDoc on
the project repository (or on a document repository alone):

```py
from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.git_config.config import GitConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_features=["GIT"],
        git=GitConfig(
            gitlab_url="https://gitlab.example.com",
            token_env="GITLAB_TOKEN",
        ),
    )
```

The token of the GitLab instance is never written in the configuration:
`token_env` is the name of an environment variable. If the instance uses a
certificate that your machine does not know, set `ca_bundle` to the path of
the certificate file; the verification is not switched off.

**Author.** Every commit and tag has the same author, set by `author_name`
and `author_email` of `GitConfig` (by default Laurent Carcagno), whoever is
signed in.

**Commits.** Each save writes one commit in the repository that owns the file,
with a message such as `feat(doc): update requirement [REQ-042]`. Only the saved
files are committed, never the other changes of the working tree. When the
document is a submodule, the commit is made in the document repository first,
then the project repository commits the new pointer (`chore(submodule): update
<name> to <sha>`). Images and other files uploaded to a document (the `_assets`
folder) are committed in the same repository, with the next save, or with the
button "Commit now" of the page `/git`. When a node is deleted, its asset
folders (and those of its children) are deleted too; the deletion is part of the
next commit, so the files stay in the history. With `use_lfs=True`, StrictDoc
adds the Git LFS rule for `_assets` to `.gitattributes`; the GitLab project must
have LFS enabled.

**Versions.** A version is the Git tag `<UID>/<edition>` of one document, in
the repository that holds it. `DOC/A1`, `DOC/A2`, ... are drafts, `DOC/A` is
the major edition that freezes the document and its assets, `DOC/B1` starts
the next one. After `Z` come `ZA`, `ZB`, ... `ZZ`, then `ZZA`. The UID of the
document is the prefix, as it is: the case counts, and the document needs a
UID. The action *Version document* of the web interface creates the next
draft or the next major edition (see *Versioning a document*), and the page
`/git` only points to it. Creating a tag first commits the waiting assets,
then pushes the commits and the tag when `push_on_tag` is on. A tag name that
already exists on the server for another commit is refused.

Before the editions, a version was a tag of the whole repository (`A1`, `A`,
`B1`). These old tags stay in the repository. StrictDoc reads them (the
screens of the versions, the comparison and the change bars of the PDF) and
never creates, moves or deletes one. A document without edition uses them as
its version, and its screens stay as they were.

**Scripts.** A script that created a tag with `POST /actions/git/tag` gets the
status 410 and a message, and nothing is created or sent. It must send
`POST /actions/git/version_document` with the fields `for_mid` (the MID of the
document) and `kind` (`draft` or `major`) instead. The route needs the role
author, and refuses with 403 any user who may not publish that document (see
*Versioning a document*). Where the web server runs behind the login proxy, the
script sends the same headers as any other request.

**Push.** Saves are never pushed one by one. The button "Push" fetches the
server first. If the server is ahead, StrictDoc fast-forwards; if both sides
have new commits, it stops and tells you, and you resolve it with Git. It never
merges and never forces a push. In a project, the submodules are pushed before
the project repository, so the project never points to a commit that the server
does not have.

Creating a repository on GitLab (with its groups), adding a submodule and
initialising the submodules of a fresh clone are actions of the page `/git`
for the administrator role. A submodule address must use `https` or `ssh`.

## Dependencies on other projects (experimental)

**Type**: SECTION \
**MID**: 5c1e0a7d93b84f2da6e41b07c28f9d35 \
**UID**: SECTION-UG-Dependencies

**Type**: TEXT \
**MID**: 0b6f4e2a8d1c47e39a5d7c13f8e20b64

A project can answer the requirements of a document that another project
owns: the platform requirements of a satellite answer the system specification,
which a different team writes. The project follows one edition of that
document. An edition is the Git tag `<UID>/<edition>` of the document (see
*Configuration management with Git and GitLab*), so what you trace to does not
change under you. When the other project publishes a new edition, you choose
when to move to it.

**The file.** The project declares its dependencies in
`strictdoc_dependencies.json`, at its root, next to `trace_baseline.json`:

```json
{
  "version": 1,
  "dependencies": [
    {
      "alias": "SYS",
      "project": "Satellites/ISIS-SYS",
      "document": "SYS-SPEC",
      "edition": "B"
    }
  ]
}
```

Each dependency has four keys, and no other key is accepted:

- `alias`: 1 to 16 capital letters, digits or underscores, starting with a
  letter. It prefixes the identifiers of the upstream document in this project.
- `project`: the path of the upstream project under the root of the projects
  (1 to 5 names separated by `/`), as GitLab shows it. It is never an address.
- `document`: the UID of the upstream document.
- `edition`: the edition that the project follows, for example `A`, `B` or the
  draft `B1`. The tag is `<document>/<edition>`.

The application writes the file, one line per dependency sorted by alias, so a
change of edition is a one-line change in Git. You can also edit it by hand.
Two dependencies cannot share an alias, nor a project and a document, and a
project cannot depend on itself. The file is 64 KiB at most, with 100
dependencies at most, and holds no address and no token. Without the file, the
project has no dependency. With an invalid file (a typing mistake, a Git
conflict), the project opens and uses no dependency, and the banner and the
screen of the dependencies list every error.

**Links to the upstream document.** Write an upstream identifier as
`ALIAS:UID`, in a relation or in a link of a text:

```text
[REQUIREMENT]
UID: PLT-010
STATEMENT: The platform shall provide 28 V to the payload.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001
```

In a text, a link is written `[LINK: SYS:REQ-001]`. The traceability matrix,
the page of a document, the search and the page of an item link to the frozen
edition. A local UID that begins with a declared alias and a colon, or a local
folder named `_dependencies`, stops the loading of the dependencies with a
message.

The upstream document opens under `/_dependencies/<alias>/`, as it was in the
followed edition. It is not in the tree of the project. It is read-only for
everyone, an administrator included: the edit, comment, move and publish
controls are gone, and every route that writes answers 403. The project never
writes it. Markdown documents are read like `.sdoc` documents. An upstream
document that includes other files or has a grammar of its own project is not
loaded. If something is missing (the edition is not fetched yet, the document or
the UID is not in the edition), the project opens, a message says what is
missing, and the relation stays written as it is. The same goes for a relation
to an alias that the file of the dependencies does not declare, as long as the
file exists: removing a dependency leaves such relations behind, and they stay
written. In a project without a file of the dependencies, a relation to an
`ALIAS:UID` that no node answers is an error, like any relation to a
missing UID. A link in a text to an alias that is not declared
is an error that stops the project from opening, with or without the file.
Only the HTML export (also for PDF), the web server and the desktop
application load the dependencies. The other commands do not load them and
warn, but they read the file to tell which aliases are declared, so a link to
a declared alias gives a warning and the other links stay errors.

**ReqIF export and saving a document.** The ReqIF export of a project does not
write the documents of the dependencies, because they are not part of the
project. A relation to a node that is not in the exported documents is left out
of the file, and the other relations are written: this holds for a node of a
dependency and, in the export of one document, for a node of another document.
The export of one upstream document alone is allowed: it only reads it. Saving
the settings of a document that holds a `[LINK: ALIAS:UID]` to a dependency that
is not loaded works too: the link stays written in the text, and no link is
made until the edition is loaded.

**Fetching the editions.** The application fetches the followed edition into a
cache of the project: only the tag `<document>/<edition>`, with no history.
Nothing from the upstream project runs. The fetch is made when the project
opens, at each synchronization, and when you ask for it on the screen of the
dependencies. Opening a page never uses the network: the project reads the
cache. Offline, or without a valid token, the last fetched edition stays in
use. An edition of more than 256 MiB or 20 000 files is refused. On the web
server the fetch needs the `git` option (the server and the token variable). It
runs when the server starts and at each synchronization of the page `/git`. See
*Deploying the desktop application* for the cache and the token.

**New edition.** After each synchronization, the application asks the upstream
project for its editions. On the web server it does so when the server starts
and after each synchronization of the page `/git`. When it finds a new major
edition of the followed document (`B` after `A`, not the draft `B1`), it fetches
it and shows a banner on every page of the project, for every role:

```text
New edition C of SYS-SPEC (dependency SYS): 3 parent requirements changed.
```

The number is that of the upstream requirements that your relations point to
and that differ in the new edition. A publisher or an administrator has the
button *Move to edition C*; the other roles read the banner only. The move
changes one line of the file and, when the project uses suspect links, first
records the reviewed state of the links of the dependency in
`trace_baseline.json` with the edition before. Both files go in one commit.
The links whose parent changed are then suspect: review them on the page
`/suspect_links`. Without `suspect_links=True` the banner says that the links
will not be marked. The move is all or nothing, and it is refused if the
edition is no longer offered, while an update waits for your choices, and with
an invalid file. On the desktop the commit is sent as any other (offline, it
waits); on the web server it stays local until the push of the page `/git`.
Offline, the banner keeps the last edition found. On the web server, the search
at the start of the server and the one after a synchronization do not wait for
each other. Each one writes the list of the new editions under the lock of the
cache, and the last one to write wins. Nothing is lost, because the list is only
a cache: the next search sets it right.

**Screen of the dependencies.** The administrator of the project opens it from
the menu of the project root in the tree, *Dependencies* (`/dependencies`). It
lists the aliases, projects, documents and editions, and the state of each:
*Loaded*, or what is missing.

- *Add a dependency.* On the desktop, choose the project in the list (the
  projects that you may read, without this one). On the web server, type its
  path under the root of the projects, for example `Satellites/Platform`. Give
  the UID of the document. The alias is proposed from the UID (the part before
  the first `-`, `_` or `.`, in capitals); you may change it. *Look for the
  editions* lists the editions of that document, drafts included. Choose one:
  the application fetches it and asks you to confirm. Then it writes the file,
  loads the upstream document and makes one commit.
- *Change the edition.* Any published edition, going back too. The reviewed
  state of the links is kept, and the links that changed become suspect.
- *Remove the dependency.* A first page lists the relations of this project to
  `ALIAS:UID` that become unavailable. The removal is refused while a link
  `[LINK: ALIAS:...]` of a text points to the alias: remove those links first.
  A node that keeps `Parent: ALIAS:UID` cannot be saved until you remove the
  relation or the dependency comes back. No document changes, and the cache is
  cleaned.

Each change is one commit, all or nothing: it is refused with an invalid file,
while an update waits, with a page that is out of date or when two
administrators work at once, and a failed write puts everything back. The
other roles get a 403.

**Summary on the desktop home.** The home screen of the desktop application
has the section *Your projects on this computer*, with a row for each project
whose folder the application keeps, open or closed: the changes not sent, the
choice that waits between two versions, the latest edition, the new editions
of the dependencies, and the open comments. The page appears first and the
summary comes after. It reads the disk only: no project starts and the network
is not used. A value that cannot be read shows *Unknown* in its cell, for that
project only. A cell that holds a value opens the project: the comments open
`/comments`, the latest edition opens the comparison, the others the home of
the project, where the banner offers the new edition.

## Drafting requirements with a language model (experimental)

**Type**: SECTION \
**MID**: 830c77e219e24ca897c9ffdd842608a6 \
**UID**: SECTION-UG-LLM-assistant

**Type**: TEXT \
**MID**: c0c675c672d74051a30cc8f0e7f6bf03

An author can ask a language model for a first draft of requirements: restate
a customer paragraph as "shall" requirements, split it into atomic ones, propose
a verification method. The model proposes; the author reads, edits and accepts;
nothing is saved before that decision.

Activate the `LLM` project feature and declare the providers:

```python
from strictdoc.features.llm.config import Anthropic, LLMConfig, OpenAICompatible


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My project",
        project_features=["LLM"],
        llm=LLMConfig(
            default="local",
            providers={
                "local": OpenAICompatible(
                    base_url="http://llm.internal:11434/v1",
                    model="qwen2.5:3b",
                    is_local=True,
                ),
                "claude": Anthropic(
                    model="claude-sonnet-5-5", api_key_env="ANTHROPIC_API_KEY"
                ),
            },
            allow_cloud=False,
            cloud_blocked_classifications=["Restricted"],
            verification_methods=["T", "A", "R", "I"],
            verification_field="VERIFIED_BY",
        ),
    )
```

`OpenAICompatible` speaks the chat-completions protocol (Ollama through its
`/v1` address, OpenAI, many gateways); `Anthropic` speaks the Messages API. A
key is never written in the configuration: `api_key_env` is the NAME of an
environment variable. The address of a provider comes only from this
configuration, never from a request.

**Using it.** A node of the document view has an "AI" button (authors only; the
page `/llm/draft?reference_mid=...`). The author gives an instruction, picks a
template (free, or one of the EARS patterns: ubiquitous, event-driven,
state-driven, unwanted behaviour, optional feature), and ticks the context to
send: the current node, its parent requirements, sections or nodes of input
documents (a UID, or `[DA1] §5.14.1`), and a few neighbouring requirements for
style. The server builds the prompt from exactly that choice. The proposals
appear as editable cards (title, statement, rationale, verification method,
links to the UIDs of the context). **Create** writes the ticked cards through
the normal creation code, so every validation of the form applies. Each node
gets `STATUS: Draft` (when the grammar has it) and a comment `source=llm` with
the provider, the model, the prompt version and the person who accepted it. The
page `/llm/drafts` lists the nodes written by a model that nobody has made
Active.

**What leaves the network.** A local model keeps the data on the network. Cloud
providers are closed unless the project sets `allow_cloud=True`. Even then:

- a context that holds a node of a document whose `CLASSIFICATION` is in
  `cloud_blocked_classifications` is refused for a cloud provider (the server
  refuses, whatever the browser sends);
- each use shows the text that will be sent and waits for a click;
- `cloud_token_budget_per_month` (tokens counted from the audit log) closes the
  cloud providers when it is used up;
- `rate_limit_per_minute` limits each user.

Every call writes one line to `llm_audit.jsonl` (next to the audit log): user,
role, provider, model, whether it was local, the SHA-256 of the prompt, the
sizes, the UIDs that were sent, the latency, the token counts, the outcome. The
text of the prompt is kept only with `audit_store_prompts=True`.

**Limits.** The text of documents can contain sentences that look like
instructions. The prompt tells the model to treat it as data, the model has no
tool and no network access, its answer is validated against a schema (a
verification method of the project, only UIDs that were in the context), and it
is only a proposal that a person reads. A draft can still look right and be
wrong, for instance a wrong number: read it. The quality depends on the model;
`python -m strictdoc.features.llm.golden` runs a set of 20 cases (10 French, 10
English) with rule checks against a model of your choice and prints a report.

## The assistant bar in the Markdown editor (experimental)

**Type**: SECTION \
**MID**: 9930271ceb0e44b098c644c172abcc10 \
**UID**: SECTION-UG-Assistant-bar

**Type**: TEXT \
**MID**: 5197dfa26f024df48ba660cd2f3303c7

With the `LLM` feature and the `llm` option (see above), every Markdown editor
of a form has a **bar** above it: a ✦ icon and a field (the commands of a field;
the document has its own bar, see below). Type `/` for the commands, `@` to
mention something, `Enter` to run, `Ctrl+/` to put the cursor in the bar, `Up`
for the previous inputs. Text with no command is a question (`/ask`). The bar is
hidden for readers.

Every answer is a **proposal**. The result shows a message, the findings, and
cards with a tick box; a rewrite is shown as a difference (deleted words in red,
new ones in green). Only **Apply selected** changes something. A replacement
goes into the editor (`Ctrl+Z` undoes it) and is saved with the form. Comments
and new requirements are saved by the server at once; the form that is open
would send the old comments and the old revision, so the bar asks you to save or
discard your changes first, then reloads the page.

<table>
<thead>
<tr><th>Command</th><th>What it does</th><th>Role</th></tr>
</thead>
<tbody>
<tr><td><code>/rewrite [clearer|concise|formal|ears] [notes]</code></td><td>rewrites the text, or the selection</td><td>author</td></tr>
<tr><td><code>/ears</code></td><td>rewrites in the EARS form that fits</td><td>author</td></tr>
<tr><td><code>/verify [focus]</code></td><td>checks syntax, clarity and quality; changes nothing</td><td>reviewer</td></tr>
<tr><td><code>/comment [focus]</code></td><td>writes the remarks of a reviewer; the ones you tick become comments</td><td>reviewer</td></tr>
<tr><td><code>/translate &lt;language&gt;</code></td><td>translates the text, keeping UIDs, units and terms</td><td>author</td></tr>
<tr><td><code>/req &lt;request&gt; [@...]</code></td><td>writes new requirements (as Draft) from your request and the mentions</td><td>author</td></tr>
<tr><td><code>/split</code></td><td>splits a compound requirement; the first part stays, the others are added after it as Draft</td><td>author</td></tr>
<tr><td><code>/fix [notes]</code></td><td>rewrites the text to solve the points of the last <code>/verify</code> (or of the checks)</td><td>author</td></tr>
<tr><td><code>/test</code></td><td>proposes a verification method and acceptance cases (the cases can become a comment)</td><td>reviewer</td></tr>
<tr><td><code>/trace @REQ-1 @DA1 ...</code></td><td>proposes parents among the mentioned requirements and sections; ticked ones are added</td><td>author</td></tr>
<tr><td><code>/retranslate &lt;language&gt;</code></td><td>translates and translates back, and lists the differences of meaning</td><td>reviewer</td></tr>
<tr><td><code>/explain</code></td><td>explains the text in plain words</td><td>reader</td></tr>
<tr><td><code>/ask &lt;question&gt; [@...]</code></td><td>answers about the text and the mentions</td><td>reader</td></tr>
<tr><td><code>/kb &lt;question&gt;</code></td><td>searches the knowledge base of the mission, with no model; the answer is exact citations</td><td>reviewer</td></tr>
<tr><td><code>/cite &lt;ID&gt;</code></td><td>inserts a requirement of the knowledge base word for word, with its source (<code>kb://</code> link)</td><td>author</td></tr>
<tr><td><code>/kbcheck</code></td><td>(document bar) compares the quotes written by <code>/cite</code> with the base: requirement gone, newer edition, text changed; no model</td><td>reviewer</td></tr>
<tr><td><code>/help</code></td><td>lists the commands</td><td>reader</td></tr>
</tbody>
</table>

"Reviewer" means an author or administrator, a project reviewer, or a reviewer
that the document names. `/verify` always starts with checks that need no model
(the verb of obligation, vague words, unresolved TBD, several obligations in one
statement), so it is useful with a weak model or none. Its findings carry a rule
id: `R-SHALL`, `R-ATOMIC`, `R-AMBIG`, `R-VERIFIABLE`, `R-ACTOR`, `R-DESIGN`,
`R-TERM`, `R-TBD`, `R-COMPLETE`, `R-NEG`, `R-LANG`, `R-RELEVANT`.

**The bar of the document.** With the feature on, the top of a document view has
a bar of its own, for the commands that read or write many requirements. They
run as **jobs** in the background (a local model needs minutes): the bar shows
the progress and the proposals found so far, you can cancel, and you tick what
you keep when the job is done. One job per person at a time. The commands are
`/write`, `/review`, `/trace`, `/translate`, `/glossary`, `/gap`, `/summarize`,
`/consistency` and `/ask`.

<table>
<thead>
<tr><th>Command</th><th>What it does</th><th>Role</th></tr>
</thead>
<tbody>
<tr><td><code>/write &lt;what to write&gt; @sources</code></td><td>plans the topics, then writes the requirements of each one from the sources you mention (reference, applicable or quality documents: say so in the sentence); they are added at the end of the document as Draft. For example <code>/write software requirements based on @function_specification and @icd1 as reference documents and @quality_doc1 as applicable document</code></td><td>author</td></tr>
<tr><td><code>/review [focus]</code></td><td>reads every requirement and proposes comments to tick</td><td>reviewer</td></tr>
<tr><td><code>/trace @DA1 @icd1</code></td><td>proposes parents, among the mentioned documents, for the requirements that have none</td><td>author</td></tr>
<tr><td><code>/translate &lt;language&gt; [path]</code></td><td>translates the whole document into a <strong>new</strong> document (<code>document_FR.sdoc</code> by default, or the path you give). Every UID gets the suffix of the language (<code>REQ-12</code> becomes <code>REQ-12-FR</code>, <code>-EN</code>, <code>-DE</code>...), the links and anchors inside the document follow, references to other documents stay, comments are not copied, new MIDs are written and the metadata get <code>LANGUAGE</code> and <code>TRANSLATION_OF</code>. The language is a code (<code>fr</code>, <code>en</code>...) or a name (<code>French</code>, <code>allemand</code>). Applying checks the path and that no UID exists already</td><td>author</td></tr>
<tr><td><code>/glossary</code></td><td>extracts the terms and their definitions (with the UID where they are used); one tick inserts the list as a paragraph at the end of the document</td><td>author</td></tr>
<tr><td><code>/gap [@DA1 ...]</code> (or <code>/gaps</code>)</td><td>lists what is not covered, with no model: with mentions, the nodes of those documents or sections that no requirement derives from; without, the requirements of this document that have no parent</td><td>reader</td></tr>
<tr><td><code>/summarize [@section]</code></td><td>summarises the document or the mentioned sections</td><td>reader</td></tr>
<tr><td><code>/consistency [@documents]</code></td><td>lists contradictions, duplicates and term clashes</td><td>reviewer</td></tr>
<tr><td><code>/ask &lt;question&gt; [@mentions]</code></td><td>answers about the document and the mentions</td><td>reader</td></tr>
</tbody>
</table>

The requirements are sent in batches, so that each answer stays small; at most
60 requirements or remarks come out of one job. A translated document keeps the
structure of the source; a node whose batch the model answered badly stays in
the source language (the result says how many).

**Comments from the bar** are comments of the person who ticked them: they carry
no mark of the assistant. What was sent to a model, by whom, is in the audit log
of the assistant.

**Mentions.** `@REQ-12` (a requirement), `@icd1` (a document, by file name or
title), `@DA1 §5.14.1` (a section of an input document), `@selection` (the
selected words, added automatically), `@this`, `@parents`, `@children`,
`@neighbours`, `@doc`, `@section:<title>`. The server resolves them itself. A
document that is too big goes in as its outline only; the bar says so. The text
of a document is data between `BEGIN`/`END` lines, as for the draft page.

**Quality.** `python -m strictdoc.features.llm.assist.golden --base-url
http://127.0.0.1:11434/v1 --model <model>` runs 15 cases (French and English:
rewrite, verify, comment, translate, fix, split) with rule checks (numbers and
identifiers kept, the verb of obligation of the language, no vague word, the
planted defect found with a quote that is in the text) and prints a report. On
the GPU of the ISIS computer (16 GB, `OLLAMA_CONTEXT_LENGTH=16384`):
`gpt-oss:20b` 14 of 15, `devstral-small-2` 12 of 15, `qwen2.5:3b` 10 to 11 of 15
(it leaves vague words in a rewrite, writes "must" for "shall" and sometimes
answers in the wrong language). A reasoning model spends tokens thinking: an
answer may use up to 4000.

**Providers and data.** The bar uses the providers of the `llm` option and the
same policy as the draft page: a cloud provider must be opened by the project,
shows exactly what will be sent and waits for your click, and a classified
document never goes to one. When there are several providers a list appears in
the bar. The JSON that the browser and the server exchange (a request, a result
with typed operations `replace_text`, `insert_node`, `add_comment`) is described
in `strictdoc/features/llm/assist/envelope.py`.

**Knowledge base.** A project can link the assistant to a knowledge base of its
mission (interface control documents, system specifications, requirements of the
customer) with the option `kb` of `llm`:

```
llm=LLMConfig(
    ...,
    kb=KBConfig(
        url="http://kb.internal",
        token_url="https://keycloak.example/realms/main/protocol/openid-connect/token",
        mission="isis",
        commands=["ask", "req", "verify"],   # the default
    ),
)
```

The server reads the base with the Keycloak service account `strictdoc-kb` (its
secret is in the variable `KB_CLIENT_SECRET`) and tells the base which person it
acts for: the base answers only for the missions that the person and the account
share, and both names are in its audit log. For the commands of `commands`, a
model that runs on this network chooses which tools of the base to call (search,
read a requirement, read a section, an interface...), at most `max_steps`
rounds; what the tools return goes into the prompt as data between `BEGIN
KB-DATA` and `END KB-DATA` lines, cut to `max_tool_chars`, and the answer shows
its sources under "Base: \<mission>". A model that does not support tools gets a
plain search with the question. A cloud provider never runs the loop: it
receives the result of one search, listed in the confirmation, only if the
mission names the model in `allowed_models` and its classification is not
blocked. Only tools that read can be named in `tools`. Every call to the base is
in the audit log of the assistant (tool, mission, a hash of the arguments, size,
and the `request_id` of the base). `/kb`, `/cite` and `/kbcheck` need no model;
`/kb` also works in the document bar.

## Project statistics screen

**Type**: SECTION \
**MID**: 241afbf6b7af40189eec8054d0d0201c \
**UID**: SECTION-UG-Project-statistics-screen

**Type**: TEXT \
**MID**: 2fefc893de83432fa852886cc3a05fea

The project statistics screen displays useful information about a documentation
project as well as some requirements-based statistics.

To activate the project statistics screen, add/edit the `strictdoc_config.py`
config file in the root of your repository with documentation content.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="My project",
        project_features=["PROJECT_STATISTICS_SCREEN"],
    )
    return config
```

This feature is not enabled by default because it has not undergone sufficient
testing by users. The particular aspect requiring extensive testing is related
to StrictDoc's interaction with Git to retrieve git commit information. There
remain certain unexamined edge cases and portability concerns, e.g., testing on
Windows, testing projects that have no Git version control, calling StrictDoc
outside of a project's root folder.

### User-provided custom statistics generator (experimental)

**Type**: SECTION \
**MID**: aa84a8c59a904c9dbb1052b1bff169bf

**Type**: TEXT \
**MID**: 7cf15de69efc46a5abe6b6fc786e4b71

StrictDoc allows users to write their own custom statistics generators.

To connect a custom generator, add it to the `strictdoc_config.py`
configuration file as follows:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation",
        statistics_generator="custom_statistics.CustomStatisticsGenerator",
    )
    return config
```

The path specified by the config variable must be a valid path to a Python file,
and the last component must reference an existing statistics generator class.
StrictDoc automatically adds the document input path to its Python search paths,
so the specified path must be discoverable relative to the location where the
SDoc documents are read.

A statistics generator is a class that iterates over the traceability index,
collects and calculates relevant statistics about the traceability graph, and
stores the results as a list of `Metric` and `MetricSection` objects.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

StrictDoc’s built-in statistics generator is a good example of how to implement
a custom one. See
[SDocStatisticsGenerator](https://github.com/strictdoc-project/strictdoc/blob/6f57747e6a1b5b3cb29c0047f9df5959da64ebb1/docs/sdoc_project_statistics.py).

</div>

## Mermaid diagramming and charting tool

**Type**: SECTION \
**MID**: 61b3fa2fc31140ae95ae1a651cb18355

**Type**: TEXT \
**MID**: 6a4e4467a5c0451ea8291fd94309d525

The Mermaid tool allows to create diagrams inside of StrictDoc/Markdown markup
as follows:

````strictdoc
[TEXT]
STATEMENT: >>>
```mermaid
graph TD
A[Enter Chart Definition] --> B(Preview)
B --> C{decide}
C --> D[Keep]
C --> E[Edit Definition]
E --> B
D --> F[Save Image and Code]
F --> B
```
 <<<
````

Example:

<pre class="mermaid">
graph TD
A[Enter Chart Definition] --> B(Preview)
B --> C{decide}
C --> D[Keep]
C --> E[Edit Definition]
E --> B
D --> F[Save Image and Code]
F --> B
</pre>

Mermaid is enabled by default. No configuration is required to use Mermaid
diagrams.

## PlantUML diagramming tool

**Type**: SECTION \
**MID**: 241e0e27e1c74262a97a9aaaefda6064

**Type**: TEXT \
**MID**: 6bd707bcbc2b4e77b65a8d7d02607daa

PlantUML diagrams can be created inside of StrictDoc/Markdown markup as follows:

````strictdoc
[TEXT]
STATEMENT: >>>
```plantuml
@startuml
Alice -> Bob: Hello
@enduml
```
 <<<
````

Example:

<pre class="plantuml">
@startuml
Alice -> Bob: Hello
@enduml
</pre>

Markdown documents can use a fenced code block tagged `plantuml` instead:

````markdown
```plantuml
@startuml
Alice -> Bob: Hello
@enduml
```
````

Like Mermaid, PlantUML diagrams are rendered entirely in the browser using a
vendored copy of the PlantUML engine: diagram source never leaves the
machine viewing the document. PlantUML is enabled by default. No
configuration is required to use PlantUML diagrams.

## Desktop application (experimental)

**Type**: SECTION \
**MID**: 76f0fd08f5624f649c6e75a3c6c1772e \
**UID**: SECTION-UG-Desktop-application

**Type**: TEXT \
**MID**: da61123b387c4bd6a3a4f2813216389c

The desktop application puts StrictDoc in a window of its own, to write
documents and share them with a team, the way a word processor does. The
projects are kept on a GitLab server, but the user never works in GitLab: they
sign in, choose a project, edit and save. The application is experimental. It is
built for Linux (a `.deb` package). A per-user installer for Windows exists and
is still being tried.

**Install.** Install the package with Apt, which also installs Git and the
system libraries it needs:

```text
sudo apt install ./strictdoc-desktop_<version>_amd64.deb
```

The menu entry is called StrictDoc. The same window opens with
`strictdoc-desktop`, and `strictdoc-desktop --version` prints the version. The
package carries a headless Chrome and its driver for the PDF export, so the
application downloads nothing while it runs. It does not look for new versions:
updates come from the deployment tools of your organization, and the settings
screen shows the installed version.

**Sign in.** The first window is empty, with a *Sign in* button. It opens the
sign-in page of your organization (Keycloak) in the application window; GitLab
shows no page of its own. The application then signs you in to Keycloak a
second time, to read your roles. You see no second page when your Keycloak
session exists, which the first sign-in has just opened. Without a session, the
Keycloak page comes once. Once you are in, the home screen lists your projects.
The tokens of GitLab and of Keycloak go to the keyring of the system and are
renewed without asking you. The Keycloak token holds as long as you use the
application at least once every 30 days (the default of the realm). After that,
or when Keycloak refuses the token, *Sign in* asks Keycloak only, with its page
if the Keycloak session has ended. The Keycloak account must be the one of
GitLab: the same user name, or the same address when Keycloak verified it.
Otherwise the application refuses the sign-in and lists no project. If the home
screen says that the sign-in settings are incomplete, your administrator has not
given the address of the GitLab server, the address of the Keycloak realm or the
identifier of an OAuth application yet (see the deployment section below). When
the server cannot be reached and your access token has ended, the screen says
that you are offline and the application tries again by itself.

**Choose a project.** The home screen is a catalog of the projects that you may
open, each with your role (reader, reviewer, author, publisher or
administrator). A search field filters it by name. A project shows only when
GitLab lists it for you and your Keycloak groups give you a role on it. A
platform administrator has a role on every project that GitLab lists. The
application keeps the catalog on your computer for 5 minutes: within that time
the home screen shows the kept list and does not ask GitLab again. The *Refresh*
button reads the catalog again at once. A new sign-in and the next launch of the
application do the same, and signing out deletes the kept list. The first time
you open a project, the application asks for a folder: an empty folder receives
a copy of the project with its submodules, and a folder that already holds a
copy is used as it is. A submodule that is on another server than the project is
refused before anything is downloaded for it. The copy of the project stays and
the other submodules come. A submodule that cannot be downloaded does not cancel
the copy either. The next update tries again. An SSH address of the same server
as the project (`git@host:path` or `ssh://host/path`) is brought over HTTPS with
your token. When the application copies the project, it does not show the
warnings about a refused or failed submodule: the first *Update the project*
shows them. The message of a refusal names the submodule: "A part of the
project, <path>, is on another server (<server>) than the project (<project
server>): the application cannot bring it. Ask the administrator of the project
to put it on the same server." The message of a failure reads: "A part of the
project, <path>, could not be brought for now. The application tries again at
the next update." The application remembers the folder. The first opening of a
project shows a waiting screen while the project loads. The three projects
opened last stay running, so that going back to one of them is immediate
(`kept_servers` in the settings file).

Opening a project reads the catalog again: GitLab lists the projects, and the
groups come from your Keycloak token, which the application renews before it
ends. When GitLab cannot be reached, or when the token must be renewed and
Keycloak cannot be reached, a project that is already on your computer still
opens, with the role that the last list gave. The home
screen then shows that list with its date:
"The server cannot be reached: this list dates from <date>. Only the projects
already on this computer can be opened." A project that was never copied does
not open and the screen says so. The list is used only for the user who read
it. The list of an older version of the application is not read: the first
launch after an update needs a reading online before it can work offline. Your
commits wait on your computer, as described below.

**Close, forget, change the folder.** Next to each project whose folder the
application keeps, the home screen shows that folder and three buttons.
*Close* stops the server of the project when it runs. The application still
keeps the folder, the changes that were not sent go on leaving, and opening the
project again asks for no folder. *Forget* opens a page first. It names the
folder, says how many changes of that folder are not sent yet and whether a
choice between your version and a colleague's waits there, and says that the
folder stays. After you confirm, the application stops the server of the
project, no longer keeps the folder and sends nothing more from it. The folder
and its content are not touched, so the changes that were not sent are still in
it. If you open the project again with the same folder, the application uses it
as it is, with those changes, and they leave. *Change folder* gives the project
another folder, to use a copy that already exists, for example one made by
another tool. The page announces the unsent changes and the waiting choice of
the current folder. The application stops the server of the old folder, opens
the project from the new one and keeps the new folder. The old folder stays as
it is. The new folder must hold a copy of this very project, from the same
server and with the same project path. The case of the host name and of the
path, a final `.git` and the default port of the scheme do not matter. The
application refuses, and says why: a folder that does not exist, a file, an
empty folder, a folder that holds no copy, the copy of another project (the
message gives its address), a copy of this project that comes from another
address, an SSH address for example (the message gives the expected one), a copy
whose address carries a user name or a password (the message does not show the
address), the current folder, and the folder of another project of this
computer. Opening a project from a folder applies
the same checks. The three actions are refused, with a message and without
stopping or forgetting anything, while an editor is open in the project and
while a save or an update of the project does not end. One gap is known and not
closed: an editor that you open in the same project in the few milliseconds
between the last check and the stop of the server is not seen, and the server
stops under it. It takes closing the project from the home screen at the very
moment when you open an editor in it. *Forget* and *Change
folder* are also refused while the project is still opening. A project that
the application keeps a folder for, and that the catalog no longer lists (your
rights were removed, for example), shows in a separate list of the home screen,
"Projects of this computer that the catalog does not list", with its folder,
*Close* when it is open, and *Forget*.

**Switch project.** In the pages of a project, the sidebar has a *Project*
selector. It offers the projects of the catalog (the last known list when you
are offline) that the application keeps a folder for, whose folder still exists,
open or not, with the project of the page selected. A project that was never
opened on this computer, or that the catalog does not list, is not offered, and
the selector is hidden when nothing is offered. Choosing a project shows it in
the window without going through the home screen. A project whose server runs
appears at once. A project that is closed is opened from its folder, with the
checks of the home screen: the catalog and your role, the folder, and the copy
of this project. The project you leave keeps its server, apart from the limit
of three kept servers, and its unsent changes still leave. A save or an update
that is running ends. The change is refused, with a message in the sidebar and
without leaving the page, while an editor is open in the project of the page. It
is refused too for a project that you have no access to, that has no folder,
whose folder is gone or no longer holds that project, that is still opening, or
that fails to open or takes too long. The pages of the web server are not
changed.

**Create a project.** A platform administrator (the Keycloak group
`/strictdoc/_platform/admins`) sees a *Create a project* button on the home
screen. It shows only when you are signed in to the server and to Keycloak under
the same account, and the check is made again at each step. Nobody creates
offline. The form asks for three things.

- The path of the project under the root of the catalog
  (`gitlab_projects_root`),
  without the root itself: 1 to 5 names separated by `/`, each of 1 to 64
  letters,
  digits, `-` or `_`, starting and ending with a letter or a digit. A name is
  never `readers`, `reviewers`, `authors`, `publishers` or `admins`, in any
  case.
- A title of 1 to 120 characters, with no control character.
- A folder on this computer: a folder that does not exist yet and whose parent
  exists, or an empty folder. It must not be inside the folder of another
  project of this computer, nor contain it.

The application refuses, and says why, when the server already has a project or
a folder at that path (in any case), a project at a parent path, or when your
account cannot read the root. A refusal creates nothing on the server, and the
application never creates a folder above the root. Before it creates anything,
the screen lists the five Keycloak groups of the project, in this order:
`/strictdoc/<path>/readers`, `reviewers`, `authors`, `publishers` and `admins`.
The application creates no group: you create them, with their parent groups,
and add the members. Until then only the platform administrators see the
project. The same list comes back at the end.

When you confirm, the server asks you to allow the creation once. The permission
has the scope `api` and is for this creation only. The application keeps the
token in memory, uses it only for the calls of the creation, never gives it to
Git, writes it in no file, keyring, cache, page or log, and revokes it at the
end, whether the creation succeeded or not. A token that belongs to another
account is refused. Then the application writes in the folder the skeleton of
`strictdoc new` with your title, saves it as a first local commit on `main`,
creates the project on the server (and the missing folders under the root),
sends that first content, keeps the folder and reads the catalog again, which
lists the project. *Open the project* then opens it without asking for a folder.

If a step fails before the project exists on the server, the application puts
the local folder back as it was and says that nothing was created. It names the
folders of the server that it created and that stay empty: it cannot delete
them, as that needs the Owner role. Once the project exists, nothing is
removed. If the first send fails, the application keeps the folder, the screen
says so, and the send goes on by itself as soon as the server accepts it. If the
answer of the server is lost, the application reads the project again to know
where it stands; if it still cannot tell, it keeps the folder and says so. The
screens and messages of the creation are translated into French and
never name GitLab or Git.

**Edit and save.** Editing works as in the web version of StrictDoc. Each save
makes a Git commit under the name of your GitLab account and sends it to the
server at once. Offline, the commits wait on your computer and leave when the
network comes back. The application retries after a wait that grows up to one
minute, and at once when you save again. Closing the application loses nothing:
at the next launch it reads the state of every project folder again and sends
what is missing. While something waits, a box at the bottom right of the window
says "Changes not sent" and tells why. A reader or a reviewer sends only
their comments, as described under *Roles*.

**Update and merge.** The application looks for the changes of your colleagues
every 5 minutes (see the settings) and when you choose *Update the project* in
the menu of the project. If you and a colleague changed the same document, a
merge window asks which version to keep. The update waits while a page has an
editor open. *Later* closes the merge window, and the button *Choose now* of
the box at the bottom right opens it again. The update also brings the
submodules of the project, at every level, to the commits that the project
names. For a file that is not a document, your version stays and the version
of your colleague is saved next to it, on your computer only: no commit takes
it.

The merge keeps the review comments of both sides (see *Review comments*), in
`.sdoc` and in Markdown documents. A comment that you or a colleague added,
changed or resolved never makes a conflict with a change to the text of the
same item or with the comments of the other side. A comment that one side
changed or resolved and the other side deleted stays, with its change. If both
sides changed the same comment, the merge takes it field by field and the
server wins on a field that both changed.

A reader or a reviewer never sees the merge window. Where both sides changed
the text of an item, the merge takes the text of the colleague and keeps the
comments of both sides, then the update goes on. Your own formatting of that
text is lost in the file and stays in the Git history. When a comment would be
lost, or when the result does not read back as a document, the update is
blocked and the box at the bottom right says that an update is on hold. An
author gets the merge window for a real conflict, where both sides changed the
text of the same item.

Three limits are decided. An item that a colleague only deleted stays deleted,
and the comments that you added to it go with it; they stay in the Git
history. If the colleague also added or renamed an item in the document, a
person decides. An
item with neither a MID nor a UID that was changed and moved to another
document counts as a deletion for the same reason: the merge compares one file
and cannot tell the move from a deletion. An item with a MID, a UID or the same
text in the other document stays a conflict.

A fourth case is known and not corrected. When Git combines the two files by
itself, with no question, a comment can end up under another item than the one
it was written on. For example, a colleague deletes the item `R-2` and changes
the text of `R-1` nearby, and you comment `R-2`: your comment arrives under
`R-1`. Nothing is lost, the comment is in the file. After an update that
touched a document you commented, read your comments again.

**Publish a version.** An author, a publisher or an administrator can choose
*Publish a version* in the menu of the project. The window lists the documents
that you may publish: every document for a publisher and an administrator, and
the documents whose `OWNERS` metadata names you for an author. For each one it
shows the latest version, the next draft (A1, A2, ...) and the next major
version (A, B, ...). Choose a document and the kind, then *Publish*. A version
marks that document as it is now, for everybody. It is the Git tag
`<UID>/<edition>` on the server, for example `DOC/A1`, then `DOC/A`. Each
document has its own suite, and the old tags of the whole project (`A1`, `A`)
are not continued.

A document that has no UID cannot be published, nor can a document whose UID
a tag cannot hold (only letters without accents, digits, dots, dashes and
underscores, starting with a letter or a digit), a document whose UID is the
UID of another document, or a document whose UID is too close to an existing
tag. The row of the document says why, and the other rows stay available. The
application publishes only when you are online, no merge is waiting, and
nothing waits to be sent. It creates nothing offline. If the version cannot
reach the server, it is removed from your computer and the window says so. If
a colleague publishes the same edition of the document at the same moment, one
of you wins and the other is told to update the project and publish again.

**Compare versions.** The *Compare versions* button in the bar of the project
opens the comparison of the published versions. The page compares two versions,
or one version and the current state, which is the project as you see it now,
with the changes that you saved and that are not sent yet. The two lists group
the editions by document, under the title and the UID of the document, the
latest first. The old versions of the project (`A1`, `A`) come last, under
*Versions of the project (old)*. Two editions of the same document can be
compared, as can an edition and an old version or the current state. Two
editions of two different documents cannot: the page says so. By default, the
right side is the current state and the left side is the latest edition of
the first document that has one. When no document has an edition, the left
side is the last old version, as before, and the page shows the result at
once. Two lists change either side, and the page
has two tabs: the differences of each document, and the changelog. The page
does not take Git revisions. If no version is published yet, it says so and asks
you to publish one. Any other choice gets a short message.

**Since you last looked.** Each update that changes the project keeps the state
of the project just before it, with the date, in your profile and for that
folder. The cases are a fast-forward, a merge that needs no question, a merge
done for a reader or a reviewer, and a merge that you resolved. An update that
brings nothing, waits for a choice, is put off, abandoned, blocked or fails
keeps what was kept. The state kept is the one before the first update that you
have not looked at yet: two updates in a row without a visit show both in one
comparison. The entry *Since you last looked (date)* of the left list compares
that state with the current state, or with a published version on the right. It
shows in the lists and in the changelog. The page marks the state as looked at
when it shows a result against the current state, and then opens again the same
way until the next update, which keeps a new state. The changes that you saved
in the meantime are in that comparison too. You also reach it with the link *See
what changed* in the window *Update the project*, after an update that changed
the project or after a merge that you resolved. When no state is kept, or when
the project no longer holds it (the folder was cloned again), the page says so
in a note and the list has no such entry. This is not an error. The left value
`previous` reads only that kept state: any other value, a commit identifier or a
Git expression, or `previous` on the right, gets the same short message as
before, and the identifier of the commit is in no page.

**Roles.** Your role on a project comes from the Keycloak groups of that
project. Your access level in GitLab gives no role. Your administrator creates
the groups (see the deployment section below). If you are in several groups of
a project, you have the highest role. Each role includes the ones before it:

- A reader reads the project, receives the updates and may choose *Update the
  project*. A reader comments only on a document that names them in
  `REVIEWERS`, and then is limited like a reviewer. On the other documents a
  reader does not comment, in the application as on the web (the server answers
  403), and sends nothing.
- A reviewer also comments. The application commits the comments of a reviewer
  and sends them to the server at once, like the changes of an author. Your
  colleagues receive them at their next update.
- An author also edits documents, sends the changes and settles merges.
- An author also publishes the versions of the documents whose `OWNERS`
  metadata names the author, with *Publish a version* in the menu of the
  project.
- A publisher also publishes the versions of every document, and moves the
  dependencies of the project to a new edition.
- An administrator also edits the configuration and the grammar of a document,
  deletes documents and manages the dependencies of the project.

Before each commit of a reviewer, the application checks that the change only
adds, changes or removes the comments of that reviewer. Otherwise it commits
nothing and leaves the file on the disk. The box at the bottom right says why,
with the name of the file. It starts with "Your last change was not saved: your
role lets you change only your own comments." The reason goes away when a later
change is accepted.

**Settings.** The settings screen has a language (English, French, or the
default: the variable `STRICTDOC_LANGUAGE`, else English), the minutes between
two updates (a whole number from 1 to 120, 5 by default) and the list of AI
servers. For each AI server you give a name, a protocol (compatible with OpenAI,
which Ollama, vLLM, STRATA and Mistral speak, or Anthropic), an address, a model
and whether its data stay in the company. The key goes to the keyring and is
never shown again; changing the address erases it. An internal server needs an
address, and its key is optional. An external server needs an https address and
a key; Anthropic and Mistral are always external. The AI buttons show only when
at least one server is complete. External servers also need the rules file of
your administrator: without it, the screen says that no external server is used.

**Knowledge base.** When your administrator has set it up, the assistant of
every open project can read the knowledge base of a mission: `/kb`, `/cite` and
`/kbcheck` work, and `/ask`, `/req` and `/verify` look in the base before they
answer. The base is on only when the settings file holds `kb_url` and
`kb_mission` (see *Deploying the desktop application*), the address is https (or
http on your own computer), Keycloak gives your roles and you are signed in to
the Keycloak of the settings file. A session from another Keycloak does not
turn the base on. Otherwise the project has no knowledge base: the assistant
works without it and `/kb` says "This project has no knowledge base." There
is no screen for the base, and the settings screen does not change it.

The base sees you, not the application: each request carries your Keycloak
token, asked for at the moment of the call and kept nowhere else, and the base
answers for the missions that your groups allow. No secret is needed on the
computer. Three messages tell you what happened:

- "Your sign-in has ended. Sign in again to use the knowledge base." You are
  signed out, or the token has expired and cannot be renewed. Nothing was sent
  to the base.
- "The knowledge base refused your sign-in (HTTP 401). Sign in again." (or 403).
  The base did not accept your token. The application does not try again by
  itself: sign in again, then repeat the command.
- "The base cannot be reached: ..." The command goes on without the base, with
  a note, except `/kb`, which shows the error.

If your session ends while a command runs, the command ends with "The knowledge
base is no longer available for this project. Sign in again to use it." and not
with a server error.

The sign-in and the sign-out apply to the projects that are open at once, with
no restart. Your token goes to the address of the base only: a redirection is
not followed, and an address in http outside your computer is not used.

A change of the settings (a new `kb_url`, a new mission) reaches the open
projects without closing them: the application makes a new client of the base
and forgets the mission it had kept. A failure while the application reads the
AI settings does not stop the Keycloak sign-in: the projects keep their last
configuration.

**Sign out.** *Sign out* on the home screen or in the settings revokes the
tokens at GitLab and at Keycloak, deletes them from the keyring and clears the
cookies of the window. The next sign-in asks for your Keycloak identifier again.
The servers of the projects stop, so the knowledge base stops with them: after
a new sign-in and the opening of the project, the base works again.

**PDF export.** The export to PDF is the one of StrictDoc. It uses the Chrome of
the package, not a browser of your computer.

**Limits.** The role that the application uses without the server is the one of
the last list read. A change of a Keycloak group reaches the application at the
first reading of the catalog after the renewal of the Keycloak token. The check
of the comments runs in the application: a commit made with Git directly is not
checked. Two known cases pass it. A lone carriage return (`\r`) in the text of a
comment of a `.sdoc` file can add a requirement. In a folder given to the commit
(the application gives none today), a repository whose name Git reads as a
pattern and a symbolic link in place of a document are not seen. The first save
of a document that the application never saved also commits the changes of form
that its writer makes. A change that the check refuses stays in the folder, and
the application has no button to undo it. Every submodule of a project must be
on the same server as the project. The update brings the submodules after the
files of the project. When a submodule is refused or cannot be downloaded, the
window of the update gives the result of the project ("The project was updated."
or "The project is up to date.") and then the warning of that submodule, one
sentence as above. The files of the project are never reported as a failure
because of a submodule. The download of the submodules does not block the
project: each network command stops after 30 seconds, not the download as a
whole, and the next update tries again. A submodule commit that no branch and no
tag of the server holds is taken for work done on your computer: the update
leaves that submodule as it is and says "The part of the project, <path>, has
changes that are only on this computer. The update leaves them as they are and
does not bring this part. Ask the administrator of the project what to do with
them." The Git screen follows the same rules when you update the submodules
there, and refuses to add a submodule whose address is on another server.

**Where the data are.** On Linux, by default:

```text
~/.config/StrictDoc/settings.json   settings (no secret)
~/.cache/StrictDoc/catalog.json      last list of the projects, with the roles
~/.cache/StrictDoc/                  generated pages and index, per project
                                     (and last_update.json, the state before
                                     the updates, per project folder)
~/.local/share/StrictDoc/webview     profile of the window
~/.local/share/StrictDoc/git         Git configuration of the application
~/.local/share/StrictDoc/ai_audit    journal of the AI requests
```

The copies of the projects are in the folders that you chose. The keyring holds
the service `strictdoc-desktop`, with one entry `gitlab/<host>` and one entry
`keycloak/<host>` for the sign-ins (the host of `keycloak_url` for the second),
and one entry `ai/<server id>` for each AI key.

## Deploying the desktop application (experimental)

**Type**: SECTION \
**MID**: 9fc2d9af4bac40b5a3ff19cf71c388fb \
**UID**: SECTION-UG-Desktop-deployment

**Type**: TEXT \
**MID**: 077c01e4334a4c38a00fdb17e747307e

This section is for the administrators of GitLab, Keycloak and the workstations.
The application needs a GitLab server, an OAuth application on it, a Keycloak
client, a place for the packages, and optionally a rules file for external AI
servers.

**GitLab OAuth application.** Create one application in the Admin area of the
instance. A group application cannot be marked trusted, and GitLab shows the
authorization page for an application that is not. The application has these
properties:

- public: not confidential, so there is no client secret (the sign-in uses PKCE
  with the S256 method);
- trusted, so that GitLab shows no authorization page;
- scopes `openid read_user read_api read_repository write_repository api`. The
  sign-in asks for the first five only. The scope `api` is there for the
  creation of a project, the only feature that asks for it, once per creation
  (see below);
- redirect URI `http://127.0.0.1/__desktop/oauth/callback`.

At each launch the application listens on a free port of 127.0.0.1 and asks for
a redirect URI with that port. GitLab 19.5 accepts any port on this address, so
the registered URI has no port.

**Keycloak client.** The application reads the roles of the user in Keycloak.
Create one client in the realm that GitLab uses, with these properties:

- client ID `strictdoc-desktop`;
- public: there is no client secret;
- the standard flow only: no implicit flow, no direct access grant and no
  service account;
- PKCE with the S256 method required;
- redirect URI `http://127.0.0.1/*`;
- the scope `offline_access` allowed;
- a mapper `groups` of the type group membership, with the claim name `groups`
  and the full group path, added to the access token.

The application listens on a free port of 127.0.0.1 and asks for the redirect
URI `http://127.0.0.1:<port>/__desktop/oidc/callback`. Keycloak accepts any port
on this address (RFC 8252). The application reads the groups in the access
token. With `offline_access`, the session of the user lasts 30 days without use
by default (`offlineSessionIdleTimeout` of the realm).

**Groups.** For each project, create these groups in Keycloak:

```text
/strictdoc/<project path>/readers
/strictdoc/<project path>/reviewers
/strictdoc/<project path>/authors
/strictdoc/<project path>/publishers
/strictdoc/<project path>/admins
```

`<project path>` is the GitLab path of the project under `gitlab_projects_root`.
The application compares it without regard to case. A user in several groups of
a project has the highest role. The group `/strictdoc/_platform/admins` makes a
user administrator of every project. The application ignores the other groups of
the user. Except for a platform administrator, a user who is in no group of a
project does not see the project. The Keycloak account must be the one of
GitLab: the same user name, or the same address with `email_verified` set.

The application has no screen for the address of GitLab, the identifier of the
OAuth application, the address of the Keycloak realm and the identifier of the
Keycloak client. They are fields of the settings file of the user,
`~/.config/StrictDoc/settings.json` on Linux, and there is no machine-wide
default:

```json
{
  "gitlab_url": "<gitlab_url>",
  "oauth_client_id": "<application id>",
  "keycloak_url": "https://<host>/realms/<realm>",
  "keycloak_client_id": "strictdoc-desktop"
}
```

`keycloak_client_id` is `strictdoc-desktop` when the file does not give it.
Without `keycloak_url`, the home screen says that the sign-in settings are
incomplete. The application fills `keycloak_url` by itself for the test GitLab
only.

**Knowledge base.** To give the assistant a knowledge base, add two fields to
the same file. There is no screen for them, the settings screen writes them
back unchanged, and there is no machine-wide default:

```json
{
  "kb_url": "https://<host of the base>",
  "kb_mission": "<mission>"
}
```

- `kb_url` is the address of the MCP server of the base (the application adds
  `/mcp`). It must be https. Http is accepted only on the loopback of the
  computer (`127.0.0.1`, `localhost`, `::1`); any other address, even
  `http://kb.internal`, leaves the base off. The application never sends the
  token of the user in clear outside the computer, and follows no redirection.
- `kb_mission` is the mission that the assistant reads, the same for every
  project of the computer. Without it, the base stays off.
- The base is also off when Keycloak is not configured, or when the user is not
  signed in to the Keycloak named by `keycloak_url`.

The calls carry the Keycloak access token of the user (client
`strictdoc-desktop`), and no secret or service account is set up on the
computer. Make `kb-platform`, its relay and its MCP server, accept that token:
the issuer of the realm, the audience and the groups of the client
`strictdoc-desktop`. The base answers for the missions that the groups of the
user allow. The application still sends the headers `X-On-Behalf-Of` and
`X-On-Behalf-Of-Groups`, as the web server does.

**Proxy.** With an http address (the loopback), the application uses no proxy:
the token never goes to one, even when `http_proxy` is set. With https, it uses
the proxy of the system or of the environment, which relays an encrypted tunnel
and may be the only way out of the company. A proxy that inspects TLS and whose
certificate the computer trusts decrypts the traffic and sees the token, like
any other https traffic: do not route the base through one that you do not
trust. A change of `kb_url` reaches the projects that are already open.

The catalog lists the projects of one GitLab group, sub-groups included and
archived projects left out. The group is the field `gitlab_projects_root` of the
same file, `HERMES/DOCUMENTATION/PROJETS` by default. The catalog asks GitLab
with the token of the user, so it asks for the projects where the user has at
least the Reporter level. The application lists only those on which the groups
of the user give a role. It keeps the list for 5 minutes on
the workstation. The submodules of a project must be on the same GitLab server
as the project (`gitlab_url`): the application sends its token to that server
only.

**Creation of projects.** A platform administrator creates projects from the
home screen. Three things must be in place for it to work:

- the OAuth application allows the scope `api`, as listed above. The
  application asks for it at the confirmation of each creation, and nowhere
  else. It keeps that token in memory and revokes it at the end;
- the GitLab account of the administrator may create projects, and the
  sub-groups that the path needs, under the root `gitlab_projects_root`. The
  server decides, and the application shows its refusal as a refusal;
- the five groups of each new project are created by hand in Keycloak, because
  the application creates none. After a creation the screen lists them:
  `/strictdoc/<project path>/{readers,reviewers,authors,publishers,admins}`.
  Until they exist, only the platform administrators see the project.

One limit: if the application is stopped by force (the process is killed)
during a creation, it cannot revoke the token. The token then stays valid until
it expires, and the server sets that delay. A normal quit revokes it. The
application keeps no journal of a creation, so after a forced stop it does not
resume it.

**GitLab access level.** Give every user the Developer level on the projects,
so that they can push. The application applies the roles, and GitLab does not.
The check runs on the computer of the user: a user who works with `git` on the
command line goes around it.

**Protected branch.** The application sends every commit to the branch of the
project without force. If that branch is protected (usually `main`), allow the
Developers to push to it, and keep force push off. A refusal of GitLab is shown
to the user as a refusal.

**Keycloak.** Declare Keycloak as an OpenID Connect provider of GitLab. To make
the sign-in end on the Keycloak page only, set the automatic sign-in on this
provider. For a Linux package installation of GitLab, in `gitlab.rb`:

```ruby
gitlab_rails['omniauth_auto_sign_in_with_provider'] = 'openid_connect'
```

Let GitLab create the accounts at the first sign-in, and do not block them.
Without `omniauth_allow_single_sign_on`, a user who has no account cannot sign
in. When `omniauth_block_auto_created_users` is true, an administrator has to
unblock each new user.

```ruby
gitlab_rails['omniauth_allow_single_sign_on'] = ['openid_connect']
gitlab_rails['omniauth_block_auto_created_users'] = false
```

With the automatic sign-in on, the local accounts still sign in on
`<gitlab_url>/users/sign_in?auto_sign_in=false`.

**Rules for external AI servers.** The rules come from a file named
`ai_policy.json`, which the user cannot change. The application reads it in one
place only, `/etc/strictdoc/ai_policy.json` on Linux and
`%PROGRAMDATA%\StrictDoc\ai_policy.json` on Windows. It does not read a file in
the folder of the program: on Windows the installer of a user puts the program
in a folder that the user can write. On Windows, create the folder `StrictDoc`
of ProgramData yourself and give write access to the administrators only,
because a user who creates it first owns the rules. The file is a JSON object of
at most 64 KiB:

```json
{
  "version": 1,
  "cloud_blocked_classifications": ["Secret", "Restricted"],
  "cloud_token_budget_per_month": 200000
}
```

`version` is required and must be 1. The two other fields are optional (an empty
list and 0 by default). `cloud_blocked_classifications` is a list of at most 100
names, each non-empty and at most 100 characters long, and
`cloud_token_budget_per_month` is a whole number, 0 or more. A wrong type makes
the file invalid. The blocked classifications never go to an external server.
The budget is a number of tokens per month for the user, all projects together,
and 0 means no limit. The file is read nowhere else: not in the settings of the
user, not in a variable, not in a project. A file that is missing or invalid
means that no external server is used, and the settings screen says so. A
project can still run code on the workstation (see below), so the rules do not
hold against a malicious author.

**Versions and scripts.** A version is the Git tag `<UID>/<edition>` of one
document, pushed by the user who publishes it. Check three things on the
GitLab side. First, a rule that protects the tags for maintainers only refuses
the push of an author who owns a document (see *Owners of a document*): the
application then removes the version from the computer and tells the user that
it could not be sent. Open the rule to the roles that publish, for tag names
with a slash. Second, the old tags of the whole project (`A1`, `A`) stay in the
repository and are read, never changed. Third, a script, a CI job or a tool that
called `POST /actions/git/tag` now gets the status 410, and nothing is created.
Change it to call `POST /actions/git/version_document` with the fields
`for_mid` and `kind` (see *Configuration management with Git and GitLab*), and
give the account of the script a role that may publish the document. A script
that sends the old route without the role of publisher still gets 403, as
before.

**Dependencies between projects.** A project can follow documents of other
projects (see *Dependencies on other projects*). Four points concern the
administrators.

- *Root of the projects.* The address of an upstream project is
  `<server>/<root>/<project>.git`. The server and the root come from the
  settings, never from the file of a project. On the desktop the root is
  `gitlab_projects_root`. On the web server it is `group_path` of the `git`
  option, the group where the server creates the repositories of its projects.
  Give both the same value, so that a path such as `Satellites/Platform` in a
  file names the same project for both. A web server without the `git` option
  asks for nothing and keeps the last editions it has.
- *Cache.* The editions are kept in the folder `_cache/dependencies` of the
  output folder of the project. On the desktop the output folder is in the cache
  folder of the user, one per project; on the web server it is the output folder
  of the project, `<output root>/<slug>` on a server of several projects. The
  folder `mirrors` holds one repository per upstream project, with only the
  followed tags; `editions` holds the extracted trees; `hooks` is empty on
  purpose; `edition_updates.json` lists the new editions that the banner offers.
  The names are hashes. Deleting the folder `dependencies` is safe: the next
  fetch builds it again. Until then, and for good if the computer stays offline,
  the upstream documents show a message that the edition has not been fetched,
  and the relations stay written. After each fetch the application removes what
  no dependency names any more. When the server answers 403 or 404 for an
  upstream project (it does not exist, or the user may not read it), the mirror
  and the editions of that project are removed: what a user may not read is not
  kept. When the server cannot be reached, nothing is removed and the last copy
  serves.
- *Token.* The token goes through the environment of Git only. On the web server
  it is the variable named by `token_env` (`GITLAB_TOKEN` by default), read by a
  credential helper that answers for the host of `gitlab_url` and no other,
  redirections included. On the desktop it is the token of the signed-in user.
  It is in no file, no command line, no address, no log and no message. The
  account of the token needs the right to read every upstream project: with a
  refused token, or without one, nothing is fetched, a message says so and the
  last copy serves.
- *`trace_baseline.json`.* With `suspect_links=True`, the move to a new edition
  and the change of an edition write `trace_baseline.json` and
  `strictdoc_dependencies.json` and commit them together. Keep both files in the
  repository of the project, not ignored by Git, and let the branch accept the
  commit like any other save. If the baseline does not exist yet, the first move
  records every link as it is then, so that only later changes make links
  suspect.

**Packages.** The package installs and starts on Ubuntu 22.04, 24.04 and 26.04
and on Debian 12 and 13. The command builds the `.deb` in a Podman container
based on Ubuntu 22.04, the oldest of these systems, so that the libraries it
carries run on the newer ones. Its `Depends` line asks only for packages that
all five systems have. A library that a recent system renamed with the suffix
`t64` is listed under both names, the new one first. When you change the line,
check each entry with `apt-cache policy` on each of the five images.

Build it with:

```text
invoke release-desktop --output-dir /tmp/strictdoc-desktop-dist
```

`--image` changes the container image and `--cache-dir` keeps the downloads
between two builds. The file is named `strictdoc-desktop_<version>_amd64.deb`.
GitLab CI builds it too: the job `build-deb` of `.gitlab-ci.yml` runs on the
tags that start with `desktop-v` (for example `desktop-v0.30.2`) and keeps
`dist/*.deb` for 30 days. The package is large (435 MB for the first release
candidate), and GitLab refuses artifacts above 100 MB by default, so raise the
maximum artifact size of the instance. Every build checks the SHA-256 sums of
the downloaded Chrome and driver.

The version of the package is `strictdoc.__version__`, except on a tag, where
the build takes it from the tag: `desktop-v0.30.2` gives `0.30.2` and
`desktop-v0.30.2-rc1` gives `0.30.2~rc1`, which sorts before `0.30.2`. The build
stops with a message if the number of the tag differs from `__version__`, or if
the tag has another form.

The application never updates itself. Distribute each new package with the
deployment tools of your organization.

**Security.**

- A project carries a `strictdoc_config.py` that StrictDoc runs as Python.
  Whoever can write to a project can run code on the workstation of whoever
  opens it. Give the right to write only to authors you trust.
- The GitLab token is in the keyring of the system. Git receives it in the
  environment of its own process only, and it is written in no file, log or
  command line. The Keycloak token is in the keyring too.
- The application reads the groups in the Keycloak token without checking its
  signature. A user who changes the keyring changes their role on their
  own computer only.
- Each project is served on 127.0.0.1 only, behind a random session token kept
  in a cookie. The server also checks the Host and Origin headers.
- Connections to GitLab check the certificates of the operating system, so a
  certificate authority of your company works once the system trusts it.

## Known limits of the desktop application (experimental)

**Type**: SECTION \
**MID**: ff33f8b57b3343a193c1345c2ed4b9df \
**UID**: SECTION-UG-Desktop-known-limits

**Type**: TEXT \
**MID**: 965a842a34df458eafa578d30a3250f2

This section lists what the desktop application and the web server with several
projects do not do, and what nobody has checked yet. The other sections give
the details of the first part.

**What the application does not do.**

- The portal of the web server has no summary of the projects (changes not
  sent, latest edition, new editions, open comments). The summary exists only on
  the home screen of the desktop application.
- A change that the check of the comments refused stays in the folder, and the
  application has no button to undo it.
- In the window of a merge, a line that the application merged for you has no
  label of its own. Only the colour tells it from the others.
- When Git combines two files by itself, a comment can end up under another item
  than the one it was written on (see *Update and merge*).
- The check of the comments does not see a lone `\r` in a comment of a `.sdoc`
  file, a repository name that Git reads as a pattern, and a symbolic link in
  place of a document (see *Limits*). The check does not stop a user who works
  with `git` on the command line.
- Closing a project does not see an editor that opens in the same project in the
  few milliseconds before the server stops (see *Close, forget, change the
  folder*).
- The role without the server is the one of the last list read, and a change of
  a Keycloak group reaches the application at the first reading of the catalog
  after the renewal of the Keycloak token.
- On the web server, two searches for new editions that run at the same time
  do not wait for each other. The last one to write wins (see *Dependencies on
  other projects*).
- The view in pages can differ from the PDF for a block taller than a page and
  for an image.
- Just after a fresh clone, a project can stay a short while without a timer
  for the automatic update. The home screen and the "Update" button still
  update it, and nothing is lost.

**What nobody has checked yet.** The automatic tests use simulated servers.
These points still need a trial on the real deployment.

- *GitLab.* The OAuth application marked trusted, so that no authorization page
  shows; the push of a user with the Developer level to a protected branch; the
  push of the version tag of an author when the tags are protected; the creation
  of a project with the scope `api`, with its sub-groups; the rule that ties the
  GitLab account to the Keycloak account (the same user name, or the same
  address when Keycloak verified it).
- *Keycloak and the knowledge base.* Whether `kb-platform`, its relay and its
  MCP server accept the Keycloak token of the user (issuer, audience and groups
  of the client `strictdoc-desktop`) has not been tried against the real base.
- *Windows.* The per-user installer, the keyring of the system, the rules file
  in ProgramData and the native window have not been tried on a real
  workstation.
- *The package.* That no native tree-sitter library is left in the `.deb` has to
  be checked on the built package.
- *The pages of the view.* That the view in pages and the PDF give the same
  number of pages on the reference documents has to be checked on them.

## Configuration

**Type**: SECTION \
**MID**: 17a8adb92c8d4e7992e869355e73912d

**Type**: TEXT \
**MID**: 1b42e7a029f5452abbf1fe35411f8e3d

<div class="sdoc-admonition sdoc-warning" role="note">
<p class="sdoc-admonition-title">Warning</p>

StrictDoc is migrating from TOML to Python for its configuration files, see the
migration note: [LINK: SECTION-UG-MIGRATE-CONFIG-2025-Q4].

</div>

Once the new Python configuration syntax has been sufficiently tested, using
TOML will trigger deprecation warnings. The removal of TOML support is expected
to take place in 2026-Q1.

### Project-level configuration

**Type**: SECTION \
**MID**: 05f82bdf26f141738d2f511133633a2d \
**UID**: SDOC_UG_OPTIONS_PROJECT_LEVEL

**Type**: TEXT \
**MID**: 6449098df878484fbe8aed8a8b0e9a97

StrictDoc supports reading configuration from a Python config file. The file
must be called `strictdoc_config.py` and shall be stored in the same folder
which is provided as a path to the SDoc documents.

For example, `strictdoc export .` will make StrictDoc recognize the config
file, if it is stored under the current directory.

Some options have been removed from StrictDoc: `launcher_logo_path`,
`source_root_path`, `include_source_paths`, `exclude_source_paths`,
`test_report_root_dict` and `source_nodes`. A configuration file that still
sets one of them loads normally. StrictDoc ignores the option and prints this
warning on the standard error stream:

```
warning: config: the option '<name>' has been removed from StrictDoc and is ignored. Remove it from the project configuration.
```

#### Project title

**Type**: SECTION \
**MID**: 3671119d6a304d0b80c63f7e31faee88

**Type**: TEXT \
**MID**: 12501275599f4d7a954892e1a56778b9

This option specifies a project title.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation",
    )
    return config
```

#### Language of the interface

**Type**: SECTION \
**MID**: 2596ef3913284bcb9778fdfd46d5e331

**Type**: TEXT \
**MID**: 911780746e8646f9a1eebf3894104a6d

The `language` option sets the language of the web interface and of the
static HTML export: `"en"` (default) or `"fr"`. It changes the texts of
StrictDoc (menus, buttons, labels, messages), not the content of the documents.

```python
def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="Mon projet",
        language="fr",
    )
```

In `strictdoc.toml`, the key is `language = "fr"` in the `[project]`
table. The environment variable `STRICTDOC_LANGUAGE` wins over the project
file; a server with several projects uses it for all of them.

The pages already generated keep their language: after a change of the
language, remove the output folder (or the `output/` cache of the server)
so that the pages are generated again.

#### Path to assets

**Type**: SECTION \
**MID**: 22741629bf054d6784faf541393e90d0

**Type**: TEXT \
**MID**: 7d1102cda98c4ea18c6e646b73511097

By default, StrictDoc copies its CSS/JS and other asset files to a folder
`_static` in the HTML output directory.

Sometimes, it is desirable to change the folder name. For example, the GitHub
Pages static website engine expects the assets to be found in the `assets`
folder.

The `html_assets_strictdoc_dir` allows changing the assets folder name:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        dir_for_sdoc_assets="assets",
    )
    return config
```

#### Path to cache dir

**Type**: SECTION \
**MID**: 9fbabb0a6d0e46648f58ba7245776bd9 \
**UID**: SECTION-UG-Path-to-cache-dir

**Type**: TEXT \
**MID**: e94e9762cc0e4e1eafe57d0d9e03eb5b

StrictDoc uses caching when reading and writing artifacts. By default, all cache
files are stored in the output/`_cache` directory. If a custom output
directory is specified, the cache will be placed in the `_cache` subdirectory
within that output directory.

It is possible to override the default cache location using the `cache_dir`
option in the configuration file. For example, setting it to `./output/build`
will store cache files there.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        dir_for_sdoc_cache="./strictdoc_cache",
    )
    return config
```

One reserved value for this parameter is `$TMPDIR` which makes StrictDoc
generate temporary files in the OS temporary directory under `strictdoc_cache`
folder.

See [LINK: SECTION-DD-Caching-artifacts] for an overview of how caching works.

#### Document line width

**Type**: SECTION \
**MID**: 1ad7ea8831fa4a779d0e5837fb034222

**Type**: TEXT \
**MID**: 6f7162b49f78452ba7aa07930db4b568

The `document_line_width` option sets the maximum line width for document
content. When set, the SDoc and Markdown writers automatically wrap long text
paragraphs to the configured number of columns whenever a document is saved.

This affects both the `strictdoc format` command and the web server's save
operations. The minimum accepted value is `80`.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        document_line_width=80,
    )
    return config
```

Structured content is never wrapped: bullet lists, numbered lists, indented
blocks (code), and Markdown fenced code blocks are preserved as-is.

#### Path to custom HTML2PDF template

**Type**: SECTION \
**MID**: 499fa0144cbd48c687ba0d5f9f7cb846 \
**UID**: SECTION-UG-Path-to-custom-HTML2PDF-template

**Type**: TEXT \
**MID**: 225dc4d22c084a67ae049fca1098bc1a

StrictDoc uses an internal default template when exporting documents in PDF
format.

If the front page, header, or footer needs to be customised, it is possible to
provide a custom template with the `html2pdf_template` option.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        html2pdf_template="assets/template/index.jinja",
        project_features=[
            "HTML2PDF",
        ],
    )
    return config
```

When specified, the provided template will override the internal default
template. The path can be absolute or relative to the project root.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

An example template can be found
[here](https://github.com/strictdoc-project/strictdoc/tree/main/tests/end2end/screens/pdf/view_pdf_document_custom_template/html2pdf_template)

</div>

#### Path to custom favicon

**Type**: SECTION \
**MID**: 92780916709f45f297bc5287261ddbbd \
**UID**: SECTION-UG-Path-to-custom-favicon

**Type**: TEXT \
**MID**: 2e900240190f4d06b7abc2f0b33d4070

By default, StrictDoc uses its own favicon for the HTML export and the server.

A project can supply its own favicon file with the `favicon_path` option.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        favicon_path="your_folder/favicon.svg",
    )
    return config
```

The path must be relative to the project root and point to an existing file.
Any common favicon format is supported (`.svg`, `.ico`, `.png`, etc.).
`favicon_path` applies in every mode, including StrictDoc's own
development and test server, overriding the built-in favicon there too.

#### Path to custom CSS

**Type**: SECTION \
**MID**: 9e1d20127e414cd9aef3ba264bfe1330 \
**UID**: SECTION-UG-Path-to-custom-CSS

**Type**: TEXT \
**MID**: c2f61430b5f34551a2fe8476a21a7225

A project can supply its own stylesheet with the `custom_css_path` option, to
extend or override StrictDoc's default styles in the HTML export and on the
server.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        custom_css_path="your_folder/custom.css",
    )
    return config
```

The path must be relative to the project root and point to an existing file.
The referenced CSS file is applied on top of StrictDoc's own stylesheets, so
only the rules that need to be changed have to be specified.

#### Include/exclude document paths

**Type**: SECTION \
**MID**: 593a2abbdaa5470988103c70e87c4cfc

**Type**: TEXT \
**MID**: 27e5981c451d4ad4938ab622e3cf0be2

Use `include_doc_paths` and `exclude_doc_paths` paths to whitelist/blacklist
paths to SDoc documents.

In the following example, StrictDoc will look for all files in the input project
directory, except all documents in the `tests/` folder.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        include_doc_paths=["/docs/*.sdoc"],
        exclude_doc_paths=["/tests/**"],
    )
    return config
```

The behavior of wildcard symbols `*` and `**` is as follows:

- The `*` expands to any combination of symbols that represent a valid file
  name, excluding the forward and backward slashes, which limits this wildcard
  to only match a single directory.
- The `**` expands to any combination of valid file name symbols, possibly
  separated by any number of slashes.

**Examples of possible filter strings**

<table>
<thead>
<tr><th><strong>Example</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td><code>/docs/*</code> or <code>/docs/*.sdoc</code></td><td>Match all documents found in the root <code>docs/</code> folder but not in its subdirectories.</td></tr>
<tr><td><code>/docs/**</code></td><td>Match all documents found in the root <code>docs/</code> folder and all its subdirectories.</td></tr>
<tr><td><code>**docs/**</code></td><td>Match all documents found in paths that contain the <code>docs/</code> path component.</td></tr>
</tbody>
</table>

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

See [LINK: SECTION-UG-Finding-document-and-source-files] for a description of
performance considerations related to file discovery.

</div>

#### Selecting features

**Type**: SECTION \
**MID**: b355fc6730d14eb1892ac6a25e47bf59 \
**UID**: SDOC_UG_CONFIG_FEATURES

**Type**: TEXT \
**MID**: f43d8170c44b4d70ada2816fe71caf07

StrictDoc has optional features and features that are developed with a lower
priority.

The feature of exporting the SDoc documents to HTML document view is a core
feature and is always enabled. The option `features` allows selecting which
additional features should be activated or not.

The following is an example of the default configuration. The same features are
active/inactive when the option `features` is not specified.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation",
        project_features=[
            # Features that are enabled by default.
            "TABLE_SCREEN",
            "TRACEABILITY_SCREEN",
            "SEARCH",
            # These features are disabled by default.
            # "REQIF",
            # "HTML2PDF",
            # "PROJECT_STATISTICS_SCREEN",
            # "TRACEABILITY_MATRIX_SCREEN",
        ],
    )
    return config
```

See [LINK: SDOC_UG_EXPERIMENTAL_FEATURES] where the experimental features are
outlined.

Some features have been removed from StrictDoc: `DEEP_TRACEABILITY_SCREEN`,
`NESTOR`, `REQUIREMENT_TO_SOURCE_TRACEABILITY`, `SOURCE_FILE_LANGUAGE_PARSERS`
and `TREE_MAP_SCREEN`. A configuration file, Python or TOML, that still lists
one of them loads normally. StrictDoc ignores the feature and prints this
warning on the standard error stream:

```
warning: config: project_features: the feature '<NAME>' has been removed from StrictDoc and is ignored. Remove it from the project configuration.
```

A Python configuration that imports `SourceNodesEntry`,
`SourceFileTraceabilityInfo` or `strictdoc.features.tree_map` no longer loads.
Remove the import.

##### Enable all features

**Type**: SECTION \
**MID**: 39f7752d17c848e4ae9acd53eaf8048b

**Type**: TEXT \
**MID**: d33880e1740d4d0892852cc8c425f66f

To select all available features, stable and experimental, specify
`ALL_FEATURES`.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_features=["ALL_FEATURES"],
    )
    return config
```

The advantage of this option is that all feature toggles become activated, and
all extra screens and buttons are generated and visible.

The disadvantage is that StrictDoc spends more time rendering extra screens that
might not be needed by a particular user.

If `ALL_FEATURES` is present, all features are activated, regardless of any
other features that are also specified or not.

##### Disable all features

**Type**: SECTION \
**MID**: 35173b0d735a4d4f8c06256d1d4e1f89

**Type**: TEXT \
**MID**: 9cf2ac683b7a4e939286146ef00631c1

To disable all features, specify the `features` option but leave it empty:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_features=[
            # Nothing specified.
        ],
    )
    return config
```

#### Server configuration

**Type**: SECTION \
**MID**: fc0da01a4a114ddd888a90fd6a29e456

##### Host and port

**Type**: SECTION \
**MID**: c520cefdfe3e47ccb1a0ada95ee5c4f0 \
**UID**: SECTION-UG-Host-and-port

**Type**: TEXT \
**MID**: 9943131c688c400b99e2db9ec4854480

By default, StrictDoc runs the server on `127.0.0.1:5111`.

Use the `[server]` section to configure the host and port as follows.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title='Test project with a host "localhost" and a port 5000',
        server_host="localhost",
        server_port=5000,
    )
    return config
```

##### Chunked documents threshold

**Type**: SECTION \
**MID**: 6ebd68891d4a4d518093415cbd6f5f2e \
**UID**: SECTION-UG-Chunked-documents-threshold

**Type**: TEXT \
**MID**: ff77928f09094995acb61af071157431

When a document contains many nodes, the StrictDoc server can render the
document in lazily loaded chunks to speed up the initial page load. The
`lazy_document_loading_threshold` option controls the threshold number of nodes:
the chunked rendering is activated for documents that contain more than this
number of nodes. The default value is `200`. Setting the option to `0` disables
the chunked rendering completely. Threshold values below `100` also become the
chunk size: the documents are loaded in chunks of `min(threshold, 100)` nodes.

Set the `lazy_document_loading_threshold` option in `strictdoc_config.py`
to configure this option.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="Test project",
        lazy_document_loading_threshold=100,
    )
    return config
```

#### Custom node prefix

**Type**: SECTION \
**MID**: 5f4f551fe2061ca8933ae95bd07f547e

**Type**: TEXT \
**MID**: 8a2e2a2b3f5445f8a1f3d1f0b8a6d0e1

By default, a node's UID prefix is derived from the document grammar: either
the element's `PREFIX` property, or the document/section prefix a node is
nested under. A user can override this behavior for the whole project by
registering a custom Python function via `ProjectConfig`'s
`custom_node_prefix_function` argument.

The function is called whenever a new node's prefix needs to be determined:
by `strictdoc manage new`, by `strictdoc manage auto-uid`, and by the web
interface's "Add node" actions. It receives the node that a new sibling/child
is being created under (or, for `manage auto-uid`, the existing node that is
missing a UID), the node's grammar element, the containing document, the
traceability index, and the project config. The function must return either a
prefix string, or `None` to fall back to the default StrictDoc behavior
described above.

The function must be registered in the StrictDoc Python config file:

```python
from typing import Optional, Union

from strictdoc.api import (
    GrammarElement,
    ProjectConfig,
    SDocDocument,
    SDocNode,
    TraceabilityIndex,
)


def custom_node_prefix(
    node: Union[SDocNode, SDocDocument],
    grammar_element: GrammarElement,
    document: SDocDocument,
    traceability_index: TraceabilityIndex,
    project_config: ProjectConfig,
) -> Optional[str]:
    if document.reserved_uid == "MY_UID":
        return "MY_UID_PREFIX-"
    # Revert to the default behavior.
    return None


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My Project",
        custom_node_prefix_function=custom_node_prefix,
    )
```

#### Custom node UID

**Type**: SECTION \
**MID**: 2f9c4d6a1b3e4f5c9a7d8e6b0c1a2f3d

**Type**: TEXT \
**MID**: 7b6c5d4e3f2a1b0c9d8e7f6a5b4c3d2e

By default, a new node's full UID is the concatenation of its resolved
prefix (see "Custom node prefix" above) and the next available number:
`f"{prefix}{next_number}"`. A user can override this composition step for
the whole project by registering a custom Python function via
`ProjectConfig`'s `custom_node_uid_function` argument, for example to
zero-pad the number or use a different separator.

The function is called at the same points as `custom_node_prefix_function`:
by `strictdoc manage new`, by `strictdoc manage auto-uid`, and by the web
interface's "Add node" actions. It receives the already-resolved prefix and
next available number, together with the same node/grammar element/document/
traceability index/project config context. The function must return either a
UID string, or `None` to fall back to the default
`f"{prefix}{next_number}"` composition.

The function must be registered in the StrictDoc Python config file:

```python
from typing import Optional, Union

from strictdoc.api import (
    GrammarElement,
    ProjectConfig,
    SDocDocument,
    SDocNode,
    TraceabilityIndex,
)


def custom_node_uid(
    prefix: str,
    next_number: int,
    node: Union[SDocNode, SDocDocument],
    grammar_element: GrammarElement,
    document: SDocDocument,
    traceability_index: TraceabilityIndex,
    project_config: ProjectConfig,
) -> Optional[str]:
    if document.reserved_uid == "MY_UID":
        return f"{prefix}{next_number:04d}"
    # Revert to the default behavior.
    return None


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="My Project",
        custom_node_uid_function=custom_node_uid,
    )
```

### Command-line interface options

**Type**: SECTION \
**MID**: cc720b525adf46849f6117c18c97905e

#### Project title

**Type**: SECTION \
**MID**: d69f1fe42c754a34a5f360f47d4b4a5b

**Type**: TEXT \
**MID**: 81d8e1beb5904cb78dfde2712ff3f311

By default, StrictDoc generates a project tree with a project title
"Untitled Project". To specify the project title use the option
`--project-title`.

```text
strictdoc export --project-title "My Project" .
```

#### Parallelization

**Type**: SECTION \
**MID**: 6ea7b264c142461398e9c8711cfec8d3

**Type**: TEXT \
**MID**: f8ff07833ff942dfabdad2412350cd0c

To improve performance for the large document trees (1000+ requirements),
StrictDoc parallelizes reading and generation of the documents using
process-based parallelization: `multiprocessing.Pool` and
`multiprocessing.Queue`.

Parallelization improves performance but can also complicate understanding
behavior of the code if something goes wrong.

To disable parallelization use the `--no-parallelization` option:

```text
strictdoc export --no-parallelization docs/
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Currently, only the generation of HTML documents is parallelized, so this option
will only have effect on the HTML export. All other export options are run from
the main thread. Reading of the SDoc documents is parallelized for all export
options and is disabled with this option as well.

</div>

## Python API

**Type**: SECTION \
**MID**: 8030a2ceb5014b9881529ef39d3c1fb7

**Type**: TEXT \
**MID**: 4504bffd6ced4aa78848ee9e03fdd4b7

At present, StrictDoc lacks a documented public Python API. Nevertheless, users
can leverage StrictDoc's internal API to enhance existing functions or create
custom import, export, and analysis tools. The architecture of StrictDoc is
highly modular, so for each functional block there shall always be a dedicated
Python class with a public interface, see
[LINK: SECTION-DD-High-level-architecture].

One good example is the `SDWriter` class, which exercises the complete export
of the Python data objects to the SDoc format. Since, the SDoc format is the
primary data format of StrictDoc, the SDWriter is quite feature-rich in what it
does and covers.

The `strictdoc/backend/reqif` folder contains exporter/importer routines for
the ReqIF format. There, the core classes from the Python data model, e.g.
SDocNode, Section, Document, Grammar, etc. are created or read from and to the
ReqIF format.

The `ManageAutoUIDCommand` class features a good use of all APIs that one may
need to read/update/write back a SDoc document tree:

- The `TraceabilityIndex` is created from a project config. The traceability
  index is the main class for storing the whole traceability graph in Python
  objects. It has plenty of methods for reading and writing things from the
  graph.
- The `DocumentUIDAnalyzer` is an example of how the objects are manipulated
  in memory.
- And finally the final sequence writes the mutated traceability graph back to
  files using `SDWriter`.

The
[tests/integration/examples/python_api](https://github.com/strictdoc-project/strictdoc/tree/main/tests/integration/examples/python_api)
folder contains user-requested or community-contributed examples of scripts that
use the Python API.

For any custom Python API request, for example, a need to do a more advanced
data analysis on SDoc data, open a GitHub issue and your specific issue will be
handled.

## User plugins

**Type**: SECTION \
**MID**: 014eacb7e5fc4f82966a32ebedc5e69a

**Type**: TEXT \
**MID**: 1b399003cf974018ab5e35773b88922e

StrictDoc allows a user to register a Python plugin class which will have its
methods/hooks called while StrictDoc runs a given command.

The only hook supported at the moment is `traceability_index_build_finished`,
which is called right after StrictDoc has finished reading all input documents
and after it has finished calculating the entire traceability
index.

The plugin must be registered in the StrictDoc Python config file:

```python
import os
import sys

from strictdoc.api import ProjectConfig

sys.path.append(os.path.dirname(__file__))

from user_plugin import UserPlugin


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation", user_plugin=UserPlugin()
    )
    return config
```

The plugin class can be implemented as follows:

```python
from strictdoc.api import StrictDocPlugin, TraceabilityIndex


class UserPlugin(StrictDocPlugin):
    def traceability_index_build_finished(
        self, traceability: TraceabilityIndex
    ):
        pass
```

### Custom validations

**Type**: SECTION \
**MID**: a1738fcf350746388f6b2d51fbce7806

**Type**: TEXT \
**MID**: c2eb6745410d414eb883c565c603f0c7

The StrictDoc plugin feature can be used to implement custom validations
specific to a user project.

Example:

```python
from strictdoc.api import (
    SDocDocumentIterator,
    SDocNode,
    StrictDocPlugin,
    TraceabilityIndex,
)


class UserPlugin(StrictDocPlugin):
    def traceability_index_build_finished(
        self, traceability: TraceabilityIndex
    ):
        for document in traceability.document_tree.document_list:
            assert document.meta is not None

            document_iterator = SDocDocumentIterator(document)

            for node, _ in document_iterator.all_content(
                print_fragments=False,
            ):
                # Attach a validation issue to the entire node.
                traceability.validation_index.add_issue(
                    node,
                    issue="The whole node is really bad.",
                    field=None,
                    subject=f"Node: {node.reserved_title}",
                )
                # Attach a validation issue to a specific field of the node.
                traceability.validation_index.add_issue(
                    node,
                    issue="UID field is really bad.",
                    field="UID",
                    subject=f"Node: {node.reserved_title}",
                )
```

The nodes with validation issues attached will be displayed as follows:

<img src="_assets/StrictDoc_UserGuide_ValidationExample.png" alt="Validation example" width="100%" />

<div class="sdoc-admonition sdoc-warning" role="note">
<p class="sdoc-admonition-title">Warning</p>

This custom validations feature is not yet fully supported in the editable web
interface. If a user modifies a given node, its validations may not be updated
or re-evaluated correctly. See
<https://github.com/strictdoc-project/strictdoc/issues/1229> for more details.

</div>

## Performance considerations

**Type**: SECTION \
**MID**: 31d6e96f4688447d9c0934caa37956fb \
**UID**: SECTION-UG-Performance-considerations

### Finding document files

**Type**: SECTION \
**MID**: d6d7c073a4bd4793a8ef58247dceef5f \
**UID**: SECTION-UG-Finding-document-and-source-files

**Type**: TEXT \
**MID**: fbdd39974b224826a2b5c7fd8c0f44d1

When the number of document files grows, StrictDoc has to iterate
over the contents of the disk using the filters specified in the configuration
file.

When searching for information, StrictDoc considers filters such as
`include/exclude_doc_paths`, as well as the .gitignore file found in the root
project folder.

When the number of folders to search and the number of files grows to
thousands or more, StrictDoc has to perform many regular expression matches.
This can slow down the documentation generation process if the filters are not
optimized well enough.

Every rule specified in the search filters in the configuration file or in
.gitignore becomes a regular expression that StrictDoc has to evaluate for every
folder and file being iterated over. The following guidelines are therefore
relevant:

- The search filters used should be as precise as possible to help StrictDoc
  decide as quickly as possible whether it should whitelist or blacklist a given
  path.
- The search is performed using Python's `os.walk(<project root>, topdown=True)`. The search is therefore top-down, which allows exclude
  filters to be applied at the first point of contact with undesired folders. If
  an undesired folder is detected, the search does not descend into that folder
  and entirely skips its contents.
- If a folder to be included or excluded is a root-level folder, the search
  string should start with `/` to indicate that StrictDoc should apply this
  rule only to root-level folders, ignoring all other paths as it descends into
  subdirectories. Example: `/strictdoc/foo/` instead of `foo`.
- Similarly, if a folder to be excluded is not at the root level but is known to
  be a subdirectory of a specific root-level directory, it is better to specify
  the full path. For example, instead of `**/Output/`, it is better to specify
  `/tests/integration/**/Output/` to ensure that StrictDoc does not consider
  directories outside `tests/integration`.
- If a user project produces many cache artifacts using multiple tools, it is
  recommended to store them all in a single cache folder, for example
  `build/tool1_cache`, `build/tool2_cache`, etc., and configure StrictDoc to
  ignore only the `/build/` folder instead of several separate ones. This
  reduces the number of lookups StrictDoc has to perform during the search.
- When whitelisting paths, it is better to specify paths that are known to
  contain wildcards in specific locations. For example, use `docs/**.sdoc` and
  `spec/**.sdoc` instead of `*.sdoc`.

## Portability considerations

**Type**: SECTION \
**MID**: cb5115ac9a6d47a198ceac81c9d49b60 \
**UID**: UG_PORTABILITY_CONSIDERATIONS

**Type**: TEXT \
**MID**: e15260727be84ce394386a4f95c627ae

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

**TL;DR**: The following topic of portability becomes relevant if documentation
created with StrictDoc has to be exported to another tool and especially if the
other tool has to export the content back to StrictDoc. Writing custom
export/import generators may be needed to enable a full interoperability when
the less portable features are used.

</div>

The portability of documentation, particularly when it involves requirements,
shares similarities to the portability of programming languages. StrictDoc has
several features that are useful but they can also limit the interoperability of
the documentation/requirements when the content is exchanged with other tools.

The following is a list of features that are considered less portable when it
comes to interfacing with other tools through the existing export/import
interfaces:

- [LINK: UG_COMPOSABLE_DOCUMENTS].
  Composing documents from other documents is a useful feature but it may not be
  directly supported by other tools. When exporting to JSON or ReqIF, StrictDoc
  by default does not export included documents but only the including
  documents.
- [LINK: UG_COMPOSITE_NODE].
  A Composite Requirement is a useful concept which is natively supported by
  StrictDoc but it may be supported less by other tools.
- [LINK: UG_NODE_WITHOUT_A_LEVEL].
  Table of contents hierarchy where some nodes do not have TOC levels (or have
  custom TOC levels) can cause problems when exporting/importing documentation
  content if an interfacing tool does not support custom TOC nodes.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

It is easier to extend StrictDoc to produce a format supported by a given tool
than it is to make the other tool export a 100%-identical content back to
StrictDoc. If there is a need to interface with a tool X and something is
missing in StrictDoc, please reach out to the developers (see
[LINK: SDOC_UG_CONTACT]).

</div>

## Interoperability with other tools

**Type**: SECTION \
**MID**: d49d64a25f654d0c9b39023e87e5fa19

### Valispace

**Type**: SECTION \
**MID**: 1296f265cdd948d8a5c02fbfc1cc4065

**Type**: TEXT \
**MID**: 5fe39dedfa4640d2bd7127ff23b0e3de

Valispace provides a Python API, including an example script for exporting all
project requirements in JSON format. See
[Examples: Get a complete project requirements tree](https://github.com/valispace/ValispacePythonAPI/pull/22).

The `GetAllProjectRequirementsTree.py` script can be used to create a
converter that generates SDoc text files customized to the specifics of the
project.

## Experimental features

**Type**: SECTION \
**MID**: e3596b4fb0804ac28a8bb3d06bd81953 \
**UID**: SDOC_UG_EXPERIMENTAL_FEATURES

**Type**: TEXT \
**MID**: 5b400736aec54789b2ed3ebcffcf961e

At any point in time, StrictDoc supports features that are still experimental.
These features are either not fully developed or their testing has not been
completed yet.

A feature is considered stable when all its known edge cases have been covered
and enough users report that they have used and tested this feature.

See also [LINK: SDOC_UG_CONFIG_FEATURES] for general instructions.

### Markdown support (experimental)

**Type**: SECTION \
**MID**: f32e122437ba4f6193d9eac3b8eb8abd \
**UID**: SECTION-UG-Markdown-support

**Type**: TEXT \
**MID**: 5ca22eb4638e4b13867a88176b217ce0

StrictDoc supports Markdown as an input and output format for traceable
documents. Markdown documents can contain sections, requirements, custom node
types, metadata, and traceability relations.

This section provides a short introduction. For custom node types, fields,
grammars, and relations, see [LINK: SDOC_MARKDOWN_SPEC].

**1. Minimal example:**

```markdown
# Document example

## Section example

### Requirement example

**UID**: REQ-1

System A shall do B.
```

In the example above, the line `System A shall do B.` is implicitly converted
to a requirement statement.

**2. Example with relations and all explicit content fields:**

```markdown
# Requirements specification

## Section A

This is a section with two requirements.

### Requirement

**UID**: REQ-1 \
**Status**: Active

**Statement**: The system shall show a message.

**Rationale**: Users need feedback.

### Requirement

**UID**: REQ-2 \
**Status**: Active \
**Relations**:
- **Type**: Parent \
  **ID**: REQ-1

**Statement**: The system shall show "Hello".

**Rationale**: This is a simple example.
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

The backward slashes are needed to ensure that, when browsing in
non-StrictDoc Markdown browsers, the meta fields are rendered close to each
other, forming a meta information block.

</div>

#### Moving SDoc documents to Markdown files

**Type**: SECTION \
**MID**: 1ddd60ba487b473297cf32f27f21c965 \
**UID**: SECTION-UG-SDoc-to-Markdown-files

**Type**: TEXT \
**MID**: f182d59397b54149a7668e8b3251ef30

The fields of a document are in Markdown since the RST markup was removed. The
container can be Markdown too: a `.sdoc` document becomes a `.md` file, and the
grammar written inside the document becomes a `.gra.md` file. The script
`developer/tools/sdoc_to_markdown.py` of the StrictDoc sources does the
conversion. It is not part of the installed package.

```text
python developer/tools/sdoc_to_markdown.py PATH --output-dir DIR --check
python developer/tools/sdoc_to_markdown.py PATH --in-place --rename-only
python developer/tools/sdoc_to_markdown.py PATH --in-place --check
```

- `--check` converts into a staging folder, reads the source tree and the
  converted tree with StrictDoc and compares them node by node: the documents,
  the nodes, their fields and their relations. Nothing is written when they
  differ, unless `--force` is given.
- `--rename-only` runs `git mv x.sdoc x.md` and nothing else. Commit the rename
  first, then the conversion, so that `git log --follow` follows the file.
- `--baseline FILE` (or a `trace_baseline.json` in the folder) gives the links
  that were reviewed the hash of the converted parent. A field has not exactly
  the same text in Markdown (a line end more or less), so without this every
  link to a converted requirement would turn suspect.

What the conversion does not carry over, and says so:

- The options of the document other than the markup (`ENABLE_MID`, `VIEW_STYLE`,
  `NODE_IN_TOC`, `ROOT`, `AUTO_LEVELS`, `LAYOUT`, `DEFAULT_VIEW`,
  `REQUIREMENT_STYLE`) and the MID of the document. The MID of the nodes stay
  when the grammar has a `MID` field.
- A document that includes another one (`DOCUMENT_FROM_FILE`), the documents it
  includes, and a document whose grammar is in an `.sgra` file. They stay as
  they are.

A Markdown document is a file for Git and for the tools around it:

- The synchronization screen merges a `.md` document node by node, like an
  `.sdoc` one: a node is a heading with its text, and what comes before the
  first heading below the title is the first block.
- The Word import writes `.sdoc` files. It stops when a `.md` file of the same
  name exists in the folder.
- Several TEXT nodes in a row are written with a `**Type**: TEXT` line before
  each one after the first, so that they are read back as separate nodes. See
  [LINK: SDOC_MARKDOWN_SPEC].

#### HTML elements in a Markdown field

**Type**: SECTION \
**MID**: d2877cc4f1ae4edb88d2fc995dba85de \
**UID**: SECTION-UG-Markdown-HTML-elements

**Type**: TEXT \
**MID**: 22fa0f0c03054a1889bf3ec14737e102

A Markdown field can contain HTML. StrictDoc keeps the elements that draw a
document and shows the others as text, so that a field never runs a script.
The allowed elements are `a`, `abbr`, `aside`, `b`, `blockquote`,
`br`, `caption`, `cite`, `code`, `col`, `colgroup`, `dd`,
`del`, `details`, `dfn`, `div`, `dl`, `dt`, `em`,
`figcaption`, `figure`, `h1` to `h6`, `hr`, `i`, `img`, `ins`,
`kbd`, `li`, `mark`, `ol`, `p`, `pre`, `q`, `s`, `samp`,
`small`, `span`, `strong`, `sub`, `summary`, `sup`, `table`,
`tbody`, `td`, `tfoot`, `th`, `thead`, `time`, `tr`, `u`,
`ul`, `var` and `wbr`. An element that is not in the list, such as
`script`, `iframe` or `form`, appears as text.

On an element, StrictDoc keeps `class`, `id`, `title`, `lang`, `dir`,
`role` and the `aria-*` attributes that name or hide it, and the attributes
that the element needs (`href` of a link, `src`, `alt`, `width` and
`height` of an image, `colspan` and `rowspan` of a cell, and so on).
Event attributes such as `onclick` are removed. The addresses of `href`,
`src` and `cite` can use `http`, `https`, `mailto`, `tel` or be
relative; `src` also accepts a base64 image of type PNG, JPEG, GIF, WebP or
BMP. In `style`, only `text-align`, `background-color`, `color`,
`width`, `max-width`, `height`, the margins, `font-weight`,
`font-style`, `text-decoration` and `vertical-align` are kept. The rule
applies to documents in Markdown only.

**Admonitions.** Markdown has no equivalent of the `note` and `warning`
directives of RST. Write a `div` with the classes `sdoc-admonition` and
`sdoc-` followed by the type. The empty lines let Markdown work inside the
box:

```markdown
<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Text in **Markdown**.

</div>
```

The types are `note`, `hint`, `tip`, `important`, `attention`,
`caution`, `danger`, `error` and `warning`. Without a type class, the
box has the colour of the text. The title is written in the document, in the
language of the document.

**Definition lists.** Write `<dl><dt>Term</dt><dd>Definition</dd></dl>`.

**Superscripts and subscripts.** Write `H<sub>2</sub>O` and
`E = mc<sup>2</sup>`.

**Side box.** `<aside class="sdoc-sidebar">` floats a box to the right of the
text.

**Footnotes.** Write the note as an anchor, `[ANCHOR: <anchor uid>, <title>]`,
and the reference as `[LINK: <anchor uid>]`. StrictDoc checks that the anchor
exists and lists the links that point to it.

**Numbered equations.** Write the number in the formula with `\tag`, and the
reference as plain text:

```markdown
$$
E = mc^2 \tag{1}
$$

Equation (1) gives the energy.
```

**What is not available.** A code block has no line numbers. The directives of
RST that describe a page and not a node (`contents`, `sectnum`,
`header`, `footer`, `include`, `only` and `toctree`) have no
equivalent.

In the web editor, an HTML element is kept as written and appears as its
source text, except the admonitions, which are drawn as a box with their title.
Type `/` and choose one of the nine admonition items (`Note box`,
`Warning box`...) to insert a box. The type and the title of a box cannot be
changed in the editor: delete the box and insert another one.

The Word export writes an admonition as paragraphs of the Word style of its
kind, with the title in bold, a definition list as a bold term followed by its
definition, and `<sub>` and `<sup>` as subscript and superscript. Any other
HTML block is written as its text, and an HTML comment is dropped.

#### Migrating the RST fields to Markdown

**Type**: SECTION \
**MID**: b543e23e6da8414db233a517bbe6ae28 \
**UID**: SECTION-UG-Migrate-RST-to-Markdown

**Type**: TEXT \
**MID**: 4e775a2127d94fe887b1e625f41490a6

StrictDoc keeps the Markdown and HTML markups only. A document without a
`MARKUP` option used to be read as RST: the tool
`developer/tools/rst_to_markdown.py` rewrites such a document in Markdown (the
Git tag `rst-to-markdown-converter` keeps it now that the RST support is
removed).

**Before.**

1. Commit your changes. The tool refuses a working tree with changes in the
   given paths, unless you pass `--force`.
2. Put a version tag on the commit, for example `git tag before-markdown`.
   The conversion cannot be undone: there is no conversion from Markdown to
   RST.
3. Back up the production projects.

**Run.**

```text
python developer/tools/rst_to_markdown.py path/to/project --dry-run --verify --report report
python developer/tools/rst_to_markdown.py path/to/project --verify --report report
```

The first command writes nothing and lists what would change. `--verify`
compares the words of every field before and after the conversion and lists
the fields that differ. `--strict` makes the exit code 1 when anything could
not be converted faithfully. `--text` also converts the documents with
`MARKUP: Text`. `report/conversion_report.md` and `conversion_report.json`
list the RST constructs that were met, the warnings (document, node, field and
line) and the files that were skipped.

The tool rewrites the content fields (`STATEMENT`, `RATIONALE`,
`COMMENT`, `DESCRIPTION`, `CONTENT` and the other multiline fields) of the
documents in RST, writes `MARKUP: Markdown` in them and leaves the rest of the
file as it is, line endings included. A document that another document includes
takes the markup of the document that includes it. A second run changes nothing.
The tool does not commit: one commit per document or per project is yours to
make.

**What the RST becomes.**

- Emphasis, strong text, literals and links become their Markdown form. The
  special characters of Markdown are escaped. `[LINK: ...]` and
  `[ANCHOR: ...]` are never touched.
- `.. code::` and `.. code-block::` become fenced code blocks with their
  language, without line numbers. A line that starts with three less-than signs
  inside such a block gets one space in front, because that line would end the
  field of the SDoc file.
- `.. note::`, `.. warning::` and the other admonitions become the HTML box
  described in [LINK: SECTION-UG-Markdown-HTML-elements].
- `.. list-table::`, `.. csv-table::`, grid tables and simple tables become
  an HTML table with its header rows, `colspan` and `rowspan`. The CSV file
  of a `csv-table` is not needed any more: delete it yourself.
- `.. image::` and `.. figure::` become a Markdown image, or an HTML image
  when the directive has a width or an alignment. An image path with a wildcard
  (`diagram.*`) is replaced by the file that exists in the folder: the SVG,
  otherwise the PNG.
- `.. math::` and `:math:` become `$$...$$` and `$...$`. A formula with a
  `:label:` is numbered with `\tag{n}`, and `:eq:` becomes the number in
  parentheses.
- `.. raw:: html` becomes plain HTML. A raw block for another format
  (`latex`) is dropped with a warning.
- Definition lists become `<dl>`, `:sub:` and `:sup:` become `<sub>` and
  `<sup>`, field lists become bullet items, line blocks end each line with a
  backslash, a quote starts with `>`, a transition is `---`.
- Lists numbered with letters or Roman numerals keep their labels as text.
- An RST comment becomes an HTML comment, and the header `.. sdoc-comment:` of
  a review comment becomes `<!-- sdoc-comment ... -->`.
- A construct that has no equivalent (`contents`, `sectnum`, `header`,
  `footer`, footnotes, an unknown directive) is dropped or kept as an HTML
  comment, with a warning.

**After.**

1. Read the report, then open a few documents and a PDF.
2. If the project uses suspect links, pass `--baseline trace_baseline.json`
   (or run the tool on the folder that holds the file): the text of every
   parent changes with the conversion, so the links that were reviewed take the
   hash of the converted parent, and the links that were already suspect stay
   suspect. Without it, every link turns suspect.
3. Commit, and publish a new version of each converted document (*Version
   document*). The change bars of the PDF and the comparison of the versions of
   a document use its latest version: before the new version they show every
   converted node as changed.
4. A table that was converted to HTML is written again as a pipe table by the
   web editor the first time someone edits it, which makes a small diff in
   Git.

#### Editing Markdown in the web interface

**Type**: SECTION \
**MID**: 5bf99b072e4b4aa08c14f2f776a57f49

**Type**: TEXT \
**MID**: b85cab87fa7443899fa0cb9b3a2d7e66

When a document has `MARKUP: Markdown`, the web interface edits the content of
a node (the `STATEMENT`, `DESCRIPTION` or `CONTENT` field of a requirement,
and the text of a `TEXT` node) in a WYSIWYG editor with a toolbar. The editor
handles headings, bold, italic, code, lists, quotes, links, tables and images.
Documents with another markup, and all other fields, keep the plain text editor.

Images are uploaded to the `_assets` folder of the document, next to the
document, and written as ordinary Markdown images. An image can only be uploaded
for a node that exists; if `ENABLE_MID` is off, save a new node first.

The inline links and anchors of StrictDoc (the `LINK` and `ANCHOR` markers)
stay as they are and appear as small labels in the editor.

A second bar under the toolbar works on tables. It is shown with the table
button of the toolbar, and while the cursor is in a table cell. It inserts a
table (the size is chosen on a grid), adds and deletes rows and columns, makes
the first rows header rows, merges and splits cells, selects a cell, a row, a
column or the table, and fills the selected cells with a colour. A simple table
(one header row, no merged cell, no colour) is written as a Markdown pipe table.
Any other table is written as an HTML `<table>`, because Markdown cannot express
a merged cell or a colour; the HTML is rendered as it is. An HTML table is
opened as a table in the editor only if all its tags and attributes are known to
it (`thead`, `tbody`, `th`, `td`, `colspan`, `rowspan`, a background colour and
a text alignment). Any other HTML table stays as written.

The diagram button of the toolbar opens a diagram editor over the page. The
editor draws shapes (rectangle, rounded rectangle, ellipse, diamond, triangle,
cylinder, note and text box) and connectors with arrowheads, and gives each of
them a text label. A bar changes the fill, the line, the text, the alignment and
the order of the selected shapes. The toolbar of the diagram editor also aligns
the selected shapes (left, centre, right, top, middle, bottom) and distributes
three or more of them horizontally or vertically. Save stores the diagram as an
SVG file in the `_assets` folder of the node and inserts it as an image.

The SVG file holds the model of the diagram, so a double click on the image
opens the diagram again, and Save overwrites the file. The diagram button of the
toolbar does the same when a diagram is selected. The file is written when Save
is used in the diagram editor, not when the form of the node is saved. An SVG
image that the diagram editor did not draw has no model and stays a plain image.
The labels are plain text without wrapping. The diagram editor loads the first
time the button is used.

Handles on a selected diagram change its width and its height. The corner keeps
the proportions unless Shift is held. The size is stored in the SVG file, so the
document view and the exports show it.

Four buttons of the toolbar align the paragraphs of the selection to the left,
to the centre, to the right, or justify them. A paragraph that is not aligned to
the left is written as an HTML paragraph (`<p style="text-align: center">`) with
its content as inline HTML (bold, italic, code, links and line breaks). The
editor reads such a paragraph back as an aligned paragraph only if all its tags
and attributes are known to it.

The same buttons align an image or a diagram when it is selected (left, centre
or right; an image that is not aligned is on the left), and a table when the
cursor is in it. An aligned image is written as an HTML paragraph that holds the
image. An aligned table is written as an HTML table, and it has the width of its
content: the button that is already on puts the table back to the full width.
Inside a table the alignment of the text of the cells is the one of the table
bar. The Word export keeps the text and the pictures of an aligned paragraph or
image, not their alignment.

Every button of the toolbars shows a tooltip with its name when the pointer
rests on it, or when it has the keyboard focus.

The field is written again by the editor only if its text was changed. When it
is, the text is normalised: for example a table is re-aligned, a hard break
becomes a backslash at the end of the line, and an empty paragraph becomes
`<br />`. A line that starts with `<<<` is refused in any multiline field
because it would end the field in the `.sdoc` file.

The editor is a script bundle that is committed with StrictDoc. To rebuild it,
see `developer/milkdown/README.md` in the repository.

#### PREFIX

**Type**: SECTION \
**MID**: 02948e1a50634a3ba993500500380c9e

**Type**: TEXT \
**MID**: eb5d29a4dc144f0587f25a2bb7d0a420

The `PREFIX` meta field controls the prefix used when auto-generating UIDs. It
can be set at the document level or at the section level. See
[LINK: SECTION-UG-Automatic-assignment-of-requirements-UID].

**1. Document-level PREFIX:**

The `PREFIX` field is placed in the H1 meta block, immediately after the
document title.

```markdown
# Requirements specification

**PREFIX**: MYDOC-

## Section

### Requirement

**UID**: MYDOC-001

System A shall do B.
```

**2. Section-level PREFIX:**

A section can declare its own prefix by using the `**TYPE**: SECTION` meta
field together with `**PREFIX**`. The section-level prefix overrides the
document-level prefix for all requirements within that section.

```markdown
# Requirements specification

## Chapter 2

**TYPE**: SECTION \
**PREFIX**: LEVEL2-REQ-

### Requirement

**UID**: LEVEL2-REQ-001

System A shall do B.
```

#### Deep headings (more than six levels)

**Type**: SECTION \
**MID**: 3f33a1441f8140ba886ff91371197503 \
**UID**: SECTION-UG-Markdown-deep-headings

**Type**: TEXT \
**MID**: 299c3572be2d4e5c9d06b2ce327d377b

CommonMark recognizes headings with at most six `#` characters, so a
Markdown document can normally nest sections only five levels below the
document title. SDoc documents, however, support arbitrary nesting depth.

To allow deeply nested documents to round-trip through the Markdown format,
StrictDoc deviates from CommonMark on this point: the Markdown reader accepts
headings with seven or more `#` characters, following the precedent of
Pandoc's Markdown reader, and the Markdown writer emits such headings for
nodes nested deeper than six levels.

**Example of a requirement nested seven levels below the document title:**

```markdown
# Deep headings example

## Level 1

### Level 2

#### Level 3

##### Level 4

###### Level 5

####### Level 6

######## Deep requirement

**UID**: REQ-DEEP-1

**Statement**: Statement nested seven levels below the document.
```

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

Headings deeper than six levels are a non-CommonMark extension: other
Markdown tools, such as GitHub or VS Code, render seven or more `#`
characters as plain paragraph text. Documents that must remain fully
portable to such tools should not nest sections deeper than six levels.

</div>

### Search and filtering

**Type**: SECTION \
**MID**: 72fdb23051184714ab32e22859504a77 \
**UID**: SECTION-UG-Search-and-filtering

**Type**: TEXT \
**MID**: de584af947a445e5bcc782bab6a93baf

StrictDoc supports search and filtering of document content. However, this
feature has not been extensively tested and is hidden behind a feature flag. To
activate it, enable the corresponding setting in the `strictdoc_config.py`
configuration file:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_features=["SEARCH"],
    )
    return config
```

The web interface includes the Search screen, designed for conducting queries
against a document tree. The command-line interface supports filtering of
requirements and sections through the `export` commands.

#### Query engine

**Type**: SECTION \
**MID**: f2d766a310ef41959b0c6d581d042420

**Type**: TEXT \
**MID**: 29ffc3e91d8045589b0837f647286128

The syntax of the search query is inspired by Python, utilizing a fixed grammar
that converts search queries into corresponding Python expressions.

Important rules:

- Node properties and functions are accessed through `node.` or
  `node["FIELD"]` expressions.
- `and` and `or` expressions must be grouped using round brackets.
- Only double quotes are accepted for strings.
- For text fields, `"text" in node["FIELD"]` checks substring membership. The
  quantified forms `any([...]) in node["FIELD"]`, `all([...]) in node["FIELD"]`, and `none([...]) in node["FIELD"]` apply the same substring
  check to each listed string.
- For `node["TAGS"]`, quantified list membership checks exact
  comma-space-separated tag values.

**Query examples**

<table>
<thead>
<tr><th><strong>Query</strong></th><th><strong>Description</strong></th></tr>
</thead>
<tbody>
<tr><td><code>node.is_requirement</code></td><td>Find all requirements.</td></tr>
<tr><td><code>node.is_section</code></td><td>Find all sections.</td></tr>
<tr><td><code>node.is_root</code></td><td>Find all requirements or sections from documents with <code>ROOT: True</code>. See [LINK: SECTION-UG-Document] for the description of the <code>ROOT</code> option.</td></tr>
<tr><td><code>(node.is_requirement and "System" in node["TITLE"])</code></td><td>Find all requirements with a TITLE that contains "System".</td></tr>
<tr><td><code>(node.is_requirement and node.has_parent_requirements)</code></td><td>Find all requirements which have parent requirements.</td></tr>
<tr><td><code>(node.is_requirement and node.has_child_requirements)</code></td><td>Find all requirements which have child requirements.</td></tr>
<tr><td><code>any(["tag_a", "tag_b"]) in node["TAGS"]</code></td><td>Find all nodes that have at least one of the listed tags.</td></tr>
<tr><td><code>all(["tag_a", "tag_b"]) in node["TAGS"]</code></td><td>Find all nodes that have every listed tag.</td></tr>
<tr><td><code>none(["excluded_a", "excluded_b"]) in node["TAGS"]</code></td><td>Find all nodes that have none of the listed tags.</td></tr>
</tbody>
</table>

#### Filtering content

**Type**: SECTION \
**MID**: 2da071ad45054d168a5ae2982266fb77

**Type**: TEXT \
**MID**: d52d86750ad54ce1b3263ebb092451c0

The `export` command-line interface command supports filtering documentation
content with the `--filter-nodes` option.

The option is based on the Query Engine, so the same rules that are valid for
Search also apply for filtering. When a filter is applied, only the whitelisted
nodes will be exported.

Example:

```text
strictdoc export . --filter-nodes '"System" in node["TITLE"]'
```

```text
strictdoc export . --filter-nodes 'any(["tag_a", "tag_b"]) in node["TAGS"]'
```

### Diff/changelog screen

**Type**: SECTION \
**MID**: aa7ebc36cd2947ac9aa293d6c76d8848 \
**UID**: SECTION-UG-Diff-changelog-screen

**Type**: TEXT \
**MID**: 131a7392a33f4225a62539dd173a920b

The "Git Diff/Changelog" experimental feature in StrictDoc allows users to track
changes between different versions of requirement documents. This feature
provides a visual diff by highlighting what content has been added, removed, or
modified within the SDoc files, using a style similar to Git diffs. It helps in
maintaining version history, ensuring that changes are traceable, and supports
auditing by showing how requirements evolve over time.

To activate the Diff/Changelog screen, add/edit the strictdoc_config.py config
file in the root of your repository with documentation content.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="My project",
        project_features=["DIFF"],
    )
    return config
```

With the feature enabled, the editable web server interface displays the
corresponding Diff/Changelog screen, where users can select Git revisions to
compare for change tracking.

To use the feature with a command-line interface:

```text
strictdoc export . --generate-diff-git="HEAD^..HEAD"
```

<div class="sdoc-admonition" role="note">
<p class="sdoc-admonition-title">Robust MID-based change tracking</p>

For optimal results when using the Diff/Changelog feature in a StrictDoc-based
project, it is strongly recommended to enable Machine Identifiers (MIDs) for all
project artifacts, such as TEXT, REQUIREMENT, and others. Without MIDs,
StrictDoc relies on change tracking based on node UIDs, which is less reliable
due to at least the following two issues:

1. The need to maintain UIDs for sections and text nodes, not only for
   requirements.
2. Possible changes to node UIDs. If a node UID changes, for example due to a
   change in project conventions, StrictDoc cannot reliably determine whether
   the node has been modified or relocated in later versions of the
   documentation tree.

For more details, see [LINK: SECTION-UG-Machine-identifiers-MID].

</div>

### HTML2PDF document generator

**Type**: SECTION \
**MID**: 0a4573d025f14e61b84aad14349d42f4 \
**UID**: SECTION-UG-HTML2PDF-document-generator

**Type**: TEXT \
**MID**: 6e610b9a381f4b5d9d26004dd286e001

StrictDoc offers an experimental feature for converting HTML documents into PDF
files. This feature aims to deliver a good PDF printing experience without the
necessity of installing more sophisticated printing systems like LaTeX.

There are three methods of PDF printing available:

1. Through the command-line interface with the `strictdoc export --formats=html2pdf ...` command.
2. Within the web interface by clicking the 'Export to PDF' button.
3. Also in the web interface, by navigating to a 'PDF' view of a document and
   using the browser's built-in Print function.

The first two methods require the Chrome browser and chromedriver to be
installed on the user's computer. StrictDoc downloads chromedriver on demand by
default, or uses a pre installed executable if `strictdoc export
--chromedriver=/path/to/chromedriver` or the equivalent `strictdoc_config.py`
option is given.

By default, StrictDoc attempts to detect an existing Chrome/Chromium
installation. If Chrome is installed in a non-standard location, its binary can
be specified explicitly with `strictdoc export --chrome-binary=/path/to/chrome`
or the equivalent `strictdoc_config.py` option.

When printing from the command line (the first method), you can use the
`--generate-bundle-document` option to have StrictDoc generate a single PDF
document that bundles together all individual PDFs. The bundle document gets the
document version/date information from Git by default which can be controlled in
the `strictdoc_config.py` config (the default values are shown):

```text
bundle_document_version = "@GIT_VERSION (Git branch: @GIT_BRANCH)"
bundle_document_date = "@GIT_COMMIT_DATETIME"
```

To disable bundle document version/date automatic generation, set
`bundle_document_version`/`bundle_document_date` to empty strings or use any
custom values.

The third method, the PDF screen, presents a version of the document that is
optimized for browser printing. This approach allows for the creation of neatly
formatted PDF documents or directly printed documents. Although this method is
compatible with any browser, Chrome is recommended for the best printing
results. Unlike Firefox and Safari, Chrome maintains the document's internal
hyperlinks in the printed PDF.

To activate the HTML2PDF screen in the web interface, add/edit the
`strictdoc_config.py` config file in the root of your repository with
documentation content.

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="My project",
        project_features=["HTML2PDF"],
    )
    return config
```

This feature is not enabled by default because the implementation has not been
completed yet. The underlying JavaScript library is being improved with respect
to how the SDoc HTML content is split between pages, in particular the splitting
of HTML `<table>` tags is being worked out.

#### Forcing a page break for each node

**Type**: SECTION \
**MID**: 2f3f0488d9564d43a7fdb6f071b1cae9

**Type**: TEXT \
**MID**: 202f6fffba9f4000a95cd69933839fc3

The `html2pdf_forced_page_break_nodes` allows specifying which nodes should
always start on a new page when printed to PDF using the HTML2PDF feature. It is
especially useful for documents that contain very large, descriptive requirement
nodes with a lot of text. In such cases, starting each node on a new page helps
avoid having the beginning of a node lost in the middle of a page.

Example of `strictdoc_config.py`:

```py
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_features=[
            "HTML2PDF",
        ],
        html2pdf_forced_page_break_nodes=["REQUIREMENT"],
    )
    return config
```

### Shadow features

**Type**: SECTION \
**MID**: 66e608bfa6b8448598c0a732a27ddaad

**Type**: TEXT \
**MID**: 38fa0af0d01e479ba7f5be046bae02eb

At any given moment, StrictDoc may contain one or more features that have been
implemented and are supported in the codebase, yet lack documentation.

In most cases, these features are still in their early stages and may not even
be documented as experimental features.

The testing of these experimental features is typically done by developers or by
selected users who have either requested or expressed interest in a specific
feature.

If you happen to stumble upon such a hidden feature, we encourage you to use it
and provide bug reports or share your experiences with it. However, please be
prepared to encounter various unknown or undefined behaviors in the process.

## StrictDoc's limitations

**Type**: SECTION \
**MID**: c3c6d6fe6e8140ca905d26dbbaae22b3 \
**UID**: SDOC_UG_LIMIT

### Limitations of web user interface

**Type**: SECTION \
**MID**: 076c2ae8d627491a85ddcacc132a4bc5 \
**UID**: SDOC_UG_LIMIT_WEB

**Type**: TEXT \
**MID**: 911c454331634018b8de24186ae8e742

The existing implementation of the web user interface has the following
limitations.

The user interface and the underlying backend implementation are not yet
autonomous from the command-line workflow. A user still has to access the
command line to run the server and commit the documents to Git manually.

The currently supported workflow for the `server` command must be hybrid:

- In one terminal window: run the server.
- In another window: check the changes made by the server in the .sdoc files.
  Commit the .sdoc files to Git.

The following essential features are still missing and will be worked on in the
future:

- A dedicated screen where a user can commit and push changes to GitHub/GitLab
  or other Git servers.
- Adding/editing sections with `LEVEL: None`.
- Deleting a document.
- Deleting a section recursively with a correct cleanup of all traceability
  information.
- A separate screen for editing project settings.
- Editing File-based relations.
- Moving the TOC nodes of a document when it has one or more included documents.
- Editing `.sgra` grammar files.

## Known issues

**Type**: SECTION \
**MID**: c5cfb2c7892f4137a3bc0c3136a55a89

**Type**: TEXT \
**MID**: 9282f2d7218a4f2e967b6df45b0347ab

This section used to document known issues and non-obvious implementation
details, but it has recently been decomposed into more specific sections such
as:

- [LINK: SECTION-UG-Security-considerations]
- [LINK: SECTION-UG-Performance-considerations]
- [LINK: UG_PORTABILITY_CONSIDERATIONS]
- [LINK: SDOC_UG_LIMIT]

## Appendices

**Type**: SECTION \
**MID**: b55c23b113d54802b5717f7a82a45bd2

### FREETEXT-TEXT migration (June 2024)

**Type**: SECTION \
**MID**: a72ae310493a42ba8ecdc7de2c42d4f2 \
**UID**: SECTION-UG-FREETEXT-TEXT

**Type**: TEXT \
**MID**: 2509cce7ee634c7a8878c5e1094b83f2

A new grammar node called `TEXT` has been introduced in the SDoc grammar,
replacing the `FREETEXT` node as a more powerful feature.

The reasons for the migration:

- The `[FREETEXT]..[/FREETEXT]` markup element is limited. Unlike
  `REQUIREMENT` it is not possible to attach fields like MID or UID, which can
  be important for change tracking and importing/exporting from formats like
  ReqIF and SPDX, which assign unique identifiers to all nodes of the document /
  requirements graph, not just the requirements nodes.
- Historically, the `[FREETEXT]` node was implemented differently compared to
  the `REQUIREMENT` node, creating a lot of branching and requiring two
  separate sets of code to handle free text and requirements slightly
  differently.
- 15000 lines of code are removed, eliminating numerous branches, such as `if node.is_requirement ... elif node.is_free_text`.

<img src="_assets/StrictDoc_Workspace-FREETEXT-TEXT.drawio.png" alt="The FREE-TEXT migration" width="100%" />

There are three important consequences of this migration.

**Consequence #1:** The `TEXT` nodes can now have `UID` (if declared in a
grammar) and `MID` (if the `ENABLE_MID: True` option is enabled), but the
automatic generation of UIDs is disabled for `TEXT` nodes in the first version
after the migration. User feedback regarding the potential use cases for
`TEXT` node's UID/MID identifiers would be nice to have.

**Consequence #2:** Now it is possible to create a `[LINK]` to any custom
elements, not only `FREETEXT` elements like it was before.

**Consequence #3**: It is now possible to place `[TEXT]` nodes anywhere within
a document or a section. Previously, `[FREETEXT]` nodes could only be placed
directly after the Document or Section titles. This limitation originated from
the original implementation of `FREETEXT` but has now been removed. This
should improve the experience for users whose documents contain a mix of
requirements and text nodes.

**Consequence #4**: Previously, it was not possible to reference FREETEXT nodes
because FREETEXT lacked a UID field. Now, TEXT nodes can be
referenced by a UID, just like any other REQUIREMENT-like node.

#### How to migrate from FREETEXT to TEXT

**Type**: SECTION \
**MID**: bbe50de9a4d845a7aa91e32dd9335abe

**Type**: TEXT \
**MID**: 5d2f033604824264b1cc05840997c6b8

The backward compatibility is preserved. The users can still create SDoc
documents with `FREETEXT` but internally the free text nodes will be anyway
converted to `TEXT` nodes, and the FREETEXT node no longer exist in the SDoc
document model.

The users are encouraged to perform the migration as follows.

The free text node:

```text
[FREETEXT]
This is a free text node.
[/FREETEXT]
```

becomes

```strictdoc
[TEXT]
STATEMENT: >>>
This is a free text node.
 <<<
```

The `TEXT` node is now included to a default StrictDoc grammar by default. If
a custom grammar is used, the default grammar definition for the `TEXT` node
is as follows:

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: TEXT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: TITLE
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
```

The `strictdoc export --formats sdoc --free-text-to-text ...` command can be
used for converting all FREETEXT nodes to TEXT nodes automatically. See
`strictdoc export --help` for more details.

### [[NODE]] migration (2025 Q2-Q3)

**Type**: SECTION \
**MID**: 2ed20461aeb4462b812432c08aa006be \
**UID**: SECTION-UG-NODE-MIGRATION

**Type**: TEXT \
**MID**: 9d55b69bf789487e814210da06fc4164

As of 2025 Q2, the following changes are made to StrictDoc's grammar in a
partially backward-incompatible manner. The relevant GitHub issue related to the
migration:

[Migration: SDoc model: Merge Section, Node, Composite Node into just Node #2193](https://github.com/strictdoc-project/strictdoc/issues/2193)

1\) The `[[CUSTOM_NODE]]` syntax with two square brackets around the element
name has been introduced for composite nodes.

Example of declaring a composite node in a grammar and using it in a document:

```strictdoc
[GRAMMAR]
ELEMENTS:
- TAG: SECTION
  PROPERTIES:
    IS_COMPOSITE: True
    PREFIX: None
    VIEW_STYLE: Narrative
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: False
  - TITLE: UID
    TYPE: String
    REQUIRED: False
  - TITLE: TITLE
    TYPE: String
    REQUIRED: True

[[SECTION]]
TITLE: Section #1

[[/SECTION]]
```

Using the new syntax, it is now possible to declare any custom composite
element, such as what `[COMPOSITE_REQUIREMENT]` used to provide before.

2\) The previously used `[SECTION]` syntax with one square bracket around the
SECTION is now DEPRECATED, but the old behavior is still supported. The users
are encouraged to migrate all `[SECTION]` elements to the new `[[SECTION]]`
syntax. To support the new behavior, the grammar must include a declaration for
a composite SECTION element similar to the example provided above.

3\) The `[COMPOSITE_REQUIREMENT]` node has been removed from the codebase.
This is a backward-incompatible change, but it is assumed that no users should
be affected since this feature has never been developed enough to be useful.

4\) The document-level `REQ_PREFIX` has been renamed/aliased to `PREFIX`.
The REQ_PREFIX form will still be recognized but writing SDoc files back to disk
will result in the new PREFIX field to be written.

#### How to migrate from [SECTION] to [[SECTION]]

**Type**: SECTION \
**MID**: 6f15ef6876ba48598d5560aaf4664ec9

**Type**: TEXT \
**MID**: 19fe5099aa034eddb960cc88953ace0e

The migration from `[SECTION]` to the new composite `[[SECTION]]` syntax is
mostly straightforward and can be done manually. However, StrictDoc also
provides a dedicated configuration option to assist with this migration.

1\) **Manual approach**

Update all instances of `[SECTION]` to `[[SECTION]]` manually, or use a
combination of `find` and `sed`. Additionally, make sure to update all
document grammar declarations to include the new composite `[[SECTION]]`
element like described in the previous section.

<div class="sdoc-admonition sdoc-note" role="note">
<p class="sdoc-admonition-title">Note</p>

StrictDoc can automatically create the `[[SECTION]]` element even if it is not
explicitly defined in the document grammar. However, since 2025 Q2, it is
recommended that users always define explicit grammars with the SECTION element
included.

</div>

Examples of a sed command for Linux and macOS:

```text
# Linux
find . -type f -name '*.sdoc' -exec sed -i -e 's/^\[SECTION\]/[[SECTION]]/g' -e 's/^\[\/SECTION\]/[[\/SECTION]]/g' {} +

# macOS
find . -type f -name '*.sdoc' -exec sed -i '' -e 's/^\[SECTION\]/[[SECTION]]/g' -e 's/^\[\/SECTION\]/[[\/SECTION]]/g' {} +
```

2\) **Semi-automated approach (experimental)**

StrictDoc can automatically migrate SDoc files if the project configuration
option `section_behavior` is set as follows:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        section_behavior="[[SECTION]]",
    )
    return config
```

With this option enabled, StrictDoc's `export` command will convert all
`[SECTION]` nodes to `[[SECTION]]` when writing SDoc files.

To perform the migration, run the export command:

```text
strictdoc export . --formats=sdoc
```

The resulting files will have all `[SECTION]` nodes replaced with
`[[SECTION]]`.

Additionally, when the section behavior is specified to `[[SECTION]]`, the UI
will mark the old section node as Deprecated.

<img src="_assets/StrictDoc_NodeMigration_DeprecatedSection.png" alt="UI: The deprecated SECTION" width="100%" />

### Migrating StrictDoc Configuration: Python Replaces TOML (2025 Q4)

**Type**: SECTION \
**MID**: d20ff7cbf64f4db7afb6c82b70445e55 \
**UID**: SECTION-UG-MIGRATE-CONFIG-2025-Q4

**Type**: TEXT \
**MID**: f72351be40d84f23970f93720c3625c7

Until 2025-Q4, StrictDoc has been using TOML for its `strictdoc.toml`
configuration file.

Since 2025-Q4, the new configuration format moving forward is Python. Once the
new Python configuration syntax has been sufficiently tested, using TOML will
trigger deprecation warnings. The removal of TOML support is expected to take
place in 2026-Q1.

The rationale for this change is that configuring StrictDoc with a Python file
provides greater flexibility for users who need to:

- Create custom generators
- Remove existing generators
- Customize requirement and document tree validations
- Customize project statistics

With a configuration file written directly in Python, it becomes much easier for
users to inject their own Python code into StrictDoc’s traceability pipeline.
Achieving the same with TOML would require additional layers of indirection.

Instead of using `strictdoc.toml`, the new approach includes
`strictdoc_config.py` with the following syntax:

```python
from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation",
        dir_for_sdoc_assets="assets",
        dir_for_sdoc_cache="output/_cache",
        project_features=[
            "TRACEABILITY_SCREEN",
            "SEARCH",
        ],
        # ...
    )
    return config
```

All TOML configuration options specified in StrictDoc’s documentation are still
valid but must be migrated to their Python equivalents.

See
[StrictDoc's own config file](https://github.com/strictdoc-project/strictdoc/blob/main/strictdoc_config.py)
for a realistic example.

Refer to the
[ProjectConfig](https://github.com/strictdoc-project/strictdoc/blob/main/strictdoc/core/project_config.py)
class for a complete overview of all available options.
