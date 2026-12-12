from strictdoc.api import ProjectConfig


def create_config() -> ProjectConfig:
    config = ProjectConfig(
        project_title="StrictDoc Documentation",
        dir_for_sdoc_assets="assets",
        dir_for_sdoc_cache="output/_cache",
        project_features=[
            # Stable features.
            "TABLE_SCREEN",
            "TRACEABILITY_SCREEN",
            "SEARCH",
            # Stable features but not used by StrictDoc.
            # Experimental features.
            "PROJECT_STATISTICS_SCREEN",
            # "REQIF",
            "TRACEABILITY_MATRIX_SCREEN",
            "HTML2PDF",
            "DIFF",
        ],
        include_doc_paths=[
            "/docs/",
            "/reports/",
            "/spec/",
        ],
        exclude_doc_paths=[
            "/.*/",
            "/strictdoc/",
            "/tests/",
        ],
        document_line_width=80,
        # Waiting for a fix to be released soon.
        html2pdf_strict=False,
        reqif_multiline_is_xhtml=True,
        reqif_enable_mid=True,
        section_behavior="[[SECTION]]",
        statistics_generator="docs.sdoc_project_statistics.SDocStatisticsGenerator",
    )
    return config
