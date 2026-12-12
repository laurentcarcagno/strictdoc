import argparse
import sys

from strictdoc.backend.markdown.writer import SDMarkdownWriter
from strictdoc.backend.sdoc.errors.document_tree_error import DocumentTreeError
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.document_grammar import DocumentGrammar
from strictdoc.backend.sdoc.models.grammar_element import GrammarElement
from strictdoc.backend.sdoc.writer import SDWriter
from strictdoc.cli.base_command import BaseCommand, CLIValidationError
from strictdoc.commands.manage_autouid_config import ManageAutoUIDCommandConfig
from strictdoc.core.analyzers.document_stats import (
    DocumentStats,
    DocumentTreeStats,
)
from strictdoc.core.analyzers.document_uid_analyzer import DocumentUIDAnalyzer
from strictdoc.core.project_config import ProjectConfigLoader
from strictdoc.core.traceability_index import TraceabilityIndex
from strictdoc.core.traceability_index_builder import TraceabilityIndexBuilder
from strictdoc.helpers.cast import assert_cast
from strictdoc.helpers.parallelizer import Parallelizer
from strictdoc.helpers.string import (
    create_safe_acronym,
)


class ManageAutoUIDCommand(BaseCommand):
    HELP = "Generates missing requirements UIDs automatically."
    DETAILED_HELP = """\
This command generates missing requirement UID automatically.
The UIDs are generated based on the nearest section PREFIX (if provided) or
the document's PREFIX (if provided or "REQ-" by default).
"""

    @classmethod
    def add_arguments(cls, parser: argparse.ArgumentParser) -> None:
        command_parser_auto_uid = parser

        command_parser_auto_uid.add_argument(
            "input_path",
            type=str,
            help="Path to the project tree.",
        )
        command_parser_auto_uid.add_argument(
            "--include-sections",
            action="store_true",
            help=(
                "By default, the command only generates the UID for "
                "requirements. This option enables the generation of UID for "
                "sections."
            ),
        )
        parser.add_argument(
            "--config",
            type=str,
            help="Path to the StrictDoc TOML config file.",
        )

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.config: ManageAutoUIDCommandConfig = ManageAutoUIDCommandConfig(
            **vars(args)
        )

    def run(self, parallelizer: Parallelizer) -> None:  # noqa: ARG002
        manage_config: ManageAutoUIDCommandConfig = self.config
        try:
            manage_config.validate()
        except CLIValidationError as exception_:
            raise exception_

        project_config = ProjectConfigLoader.load_using_manage_autouid_config(
            manage_config
        )

        try:
            traceability_index: TraceabilityIndex = (
                TraceabilityIndexBuilder.create(
                    project_config=project_config,
                    parallelizer=parallelizer,
                )
            )
        except DocumentTreeError as exc:
            print(exc.to_print_message())  # noqa: T201
            sys.exit(1)

        document_tree_stats: DocumentTreeStats = (
            DocumentUIDAnalyzer.analyze_document_tree(
                traceability_index, project_config=project_config
            )
        )

        if project_config.autouuid_include_sections:
            document_stats_: DocumentStats
            for document_stats_ in document_tree_stats.single_document_stats:
                document_acronym = create_safe_acronym(
                    document_stats_.document.title
                )
                for section in document_stats_.sections_without_uid:
                    auto_uid = document_tree_stats.get_auto_section_uid(
                        document_acronym, section
                    )
                    section.reserved_uid = auto_uid

        for (
            prefix,
            prefix_requirements,
        ) in document_tree_stats.requirements_per_prefix.items():
            next_number = document_tree_stats.get_next_requirement_uid_number(
                prefix
            )

            for requirement in prefix_requirements.requirements_no_uid:
                requirement_document: SDocDocument = assert_cast(
                    requirement.get_document(), SDocDocument
                )
                requirement_grammar: DocumentGrammar = assert_cast(
                    requirement_document.grammar, DocumentGrammar
                )
                requirement_grammar_element: GrammarElement = (
                    requirement_grammar.elements_by_type[requirement.node_type]
                )
                requirement_uid = (
                    project_config.resolve_custom_node_uid(
                        prefix,
                        next_number,
                        node=requirement,
                        grammar_element=requirement_grammar_element,
                        document=requirement_document,
                        traceability_index=traceability_index,
                    )
                    or f"{prefix}{next_number}"
                )
                requirement.set_field_value(
                    field_name="UID",
                    form_field_index=0,
                    value=requirement_uid,
                )
                next_number += 1

        for document in traceability_index.document_tree.document_list:
            assert document.meta is not None

            # Generated documents must not be written back.
            if document.autogen:
                continue

            document_filename = document.meta.document_filename
            if document_filename.endswith(".sdoc"):
                document_content = SDWriter(project_config).write(document)
                document_meta = document.meta
                with open(
                    document_meta.input_doc_full_path, "w", encoding="utf8"
                ) as output_file:
                    output_file.write(document_content)
            elif document_filename.endswith(".md"):
                SDMarkdownWriter.write_to_file(
                    document, line_width=project_config.document_line_width
                )
