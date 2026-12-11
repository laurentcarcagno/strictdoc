import os
from typing import List

from strictdoc.features.projects.registry import ProjectSpec

HERE = os.path.dirname(os.path.abspath(__file__))


def create_projects() -> List[ProjectSpec]:
    return [
        ProjectSpec(
            slug="alpha",
            title="Alpha program",
            path=os.path.join(HERE, "data", "alpha"),
        ),
        ProjectSpec(
            slug="beta",
            title="Beta program",
            path=os.path.join(HERE, "data", "beta"),
        ),
    ]
