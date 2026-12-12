from datetime import datetime
from typing import List, Union

from markupsafe import Markup

from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.core.document_iterator import SDocDocumentIterator
from strictdoc.core.project_config import ProjectConfig
from strictdoc.core.traceability_index import TraceabilityIndex
from strictdoc.export.html.html_templates import HTMLTemplates
from strictdoc.export.html.renderers.link_renderer import LinkRenderer
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.project_statistics.metric import Metric, MetricSection
from strictdoc.features.project_statistics.models.project_tree_stats import (
    DocumentTreeStats,
)
from strictdoc.features.project_statistics.view_object import (
    ProjectStatisticsViewObject,
)
from strictdoc.helpers.cast import assert_cast
from strictdoc.helpers.git_client import GitClient


class ProgressStatisticsGenerator:
    @staticmethod
    def export(
        project_config: ProjectConfig,
        traceability_index: TraceabilityIndex,
        link_renderer: LinkRenderer,
        html_templates: HTMLTemplates,
    ) -> Markup:
        """
        Export default project statistics to an HTML page.
        """

        git_client = GitClient()

        document_tree_stats: DocumentTreeStats = DocumentTreeStats()

        document_tree_stats.total_documents = len(
            traceability_index.document_tree.document_list
        )
        document_tree_stats.git_commit_hash = git_client.get_commit_hash()

        for document in traceability_index.document_tree.document_list:
            document_iterator = SDocDocumentIterator(document)
            for node, _ in document_iterator.all_content(print_fragments=False):
                if isinstance(node, SDocNode) and node.node_type == "SECTION":
                    document_tree_stats.total_sections += 1
                    if not node.has_any_text_nodes():
                        document_tree_stats.sections_without_text_nodes += 1

                elif isinstance(node, SDocNode):
                    if (
                        node.is_normative_node()
                        and node.node_type == "REQUIREMENT"
                    ):
                        requirement: SDocNode = assert_cast(node, SDocNode)
                        document_tree_stats.total_requirements += 1

                        if requirement.reserved_uid is None:
                            document_tree_stats.requirements_no_uid += 1

                        if requirement.reserved_status != "Backlog":
                            if document.config.root:
                                if (
                                    len(
                                        traceability_index.get_children_requirements(
                                            requirement
                                        )
                                    )
                                    == 0
                                ):
                                    document_tree_stats.requirements_root_no_links += 1
                            else:
                                if (
                                    len(
                                        traceability_index.get_parent_requirements(
                                            requirement
                                        )
                                    )
                                    == 0
                                ):
                                    document_tree_stats.requirements_no_links += 1

                        # RATIONALE.
                        if (
                            requirement.ordered_fields_lookup.get("RATIONALE")
                            is None
                        ):
                            document_tree_stats.requirements_no_rationale += 1

                        # STATUS.
                        if requirement.reserved_status is None:
                            document_tree_stats.requirements_status_breakdown[
                                None
                            ] += 1
                        else:
                            document_tree_stats.requirements_status_breakdown[
                                requirement.reserved_status
                            ] += 1

                    for requirement_field_ in node.enumerate_fields():
                        field_value = requirement_field_.get_text_value()
                        if "TBD" in field_value:
                            document_tree_stats.total_tbd += 1
                        if "TBC" in field_value:
                            document_tree_stats.total_tbc += 1

        document_tree_stats.sort_requirements_status_breakdown()

        #
        # Create all metrics.
        #

        metrics: List[Union[Metric, MetricSection]] = []

        section = MetricSection(name=gettext("General information"), metrics=[])
        metrics.append(section)

        section.metrics.append(
            Metric(
                name=gettext("Project name"), value=project_config.project_title
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Statistics generation date"),
                value=datetime.today().strftime("%Y-%m-%d %H:%M:%S"),
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Last modification of project data"),
                value=traceability_index.strictdoc_last_update.strftime(
                    "%Y-%m-%d %H:%M:%S"
                ),
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Git commit/release"),
                value=document_tree_stats.git_commit_hash,
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Total documents"),
                value=str(document_tree_stats.total_documents),
            )
        )

        section = MetricSection(name=gettext("Sections"), metrics=[])
        metrics.append(section)

        section.metrics.append(
            Metric(
                name=gettext("Total sections"),
                value=str(document_tree_stats.total_sections),
                link="search?q=node.is_section()",
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Sections without any text"),
                value=str(document_tree_stats.sections_without_text_nodes),
                link="search?q=(node.is_section() and not node.contains_any_text)",
            )
        )

        section = MetricSection(name=gettext("Requirements"), metrics=[])
        metrics.append(section)

        section.metrics.append(
            Metric(
                name=gettext("Total requirements"),
                value=str(document_tree_stats.total_requirements),
                link="search?q=node.is_requirement()",
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Requirements with no UID"),
                value=str(document_tree_stats.requirements_no_uid),
                link='search?q=(node.is_requirement() and node["UID"] == None)',
            )
        )
        section.metrics.append(
            Metric(
                name=gettext(
                    "Root-level requirements not connected to by any requirement"
                ),
                value=str(document_tree_stats.requirements_root_no_links),
                link='search?q=(node.is_requirement() and node.is_root and node["STATUS"] != "Backlog" and not node.has_child_requirements)',
            )
        )
        section.metrics.append(
            Metric(
                name=gettext(
                    "Non-root-level requirements not connected to any parent requirement"
                ),
                value=str(document_tree_stats.requirements_no_links),
                link='search?q=(node.is_requirement() and not node.is_root and node["STATUS"] != "Backlog" and not node.has_parent_requirements)',
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Requirements with no RATIONALE"),
                value=str(document_tree_stats.requirements_no_rationale),
                link='search?q=(node.is_requirement() and node["RATIONALE"] == None)',
            )
        )

        #
        # If there are requirement statuses, collect status metrics.
        #
        statuses = document_tree_stats.requirements_status_breakdown.keys()
        if any(key is not None for key in statuses):
            section = MetricSection(
                name=gettext("Requirements status breakdown"), metrics=[]
            )
            metrics.append(section)

            for (
                status_,
                status_count_,
            ) in document_tree_stats.requirements_status_breakdown.items():
                status_query_value = (
                    f'"{status_}"' if status_ is not None else "None"
                )
                section.metrics.append(
                    Metric(
                        name=gettext("Requirements with status %(status)s")
                        % {"status": status_},
                        value=str(status_count_),
                        link='search?q=(node.is_requirement() and node["STATUS"] == '
                        + status_query_value
                        + ")",
                    )
                )

        #
        # TBD/TBC metrics.
        #

        section = MetricSection(name=gettext("TBD/TBC"), metrics=[])
        metrics.append(section)

        section.metrics.append(
            Metric(
                name=gettext("Total TBD"),
                value=str(document_tree_stats.total_tbd),
                link='search?q=node.contains("TBD")',
            )
        )
        section.metrics.append(
            Metric(
                name=gettext("Total TBC"),
                value=str(document_tree_stats.total_tbc),
                link='search?q=node.contains("TBC")',
            )
        )

        #
        # Return the final view object.
        #
        view_object = ProjectStatisticsViewObject(
            traceability_index=traceability_index,
            project_config=project_config,
            link_renderer=link_renderer,
            metrics=metrics,
        )
        return view_object.render_screen(html_templates.jinja_environment())
