"""
A "strictdoc server --projects" process for the end2end tests.

It follows SDocTestServer: the same port choice, the same log files and the
same stop. It differs by the command: the server of several projects, from a
registry file in the folder of the test. It runs without a login proxy, so
the server allows every write, and its root host is localhost, the host of the
browser.
"""

import os
from typing import Dict, List, Tuple

from tests.end2end.server import SDocTestServer

ROOT_HOST = "localhost"


class ProjectsTestServer(SDocTestServer):
    def _get_strictdoc_command(self) -> Tuple[List[str], Dict[str, str]]:
        # The command of the web server, with the interpreter and the coverage
        # options of the other end2end tests, up to the name of the command.
        server_arguments, strictdoc_env = super()._get_strictdoc_command()
        command_index = server_arguments.index("server")
        strictdoc_arguments = server_arguments[: command_index + 1] + [
            "--projects",
            os.path.join(self.path_to_tdoc_folder, "projects.py"),
            "--root-host",
            ROOT_HOST,
            "--data-root",
            os.path.join(self.path_to_tdoc_folder, "data"),
            "--output-path",
            os.path.join(self.path_to_tdoc_folder, "output"),
            "--port",
            str(self.server_port),
        ]
        return strictdoc_arguments, strictdoc_env
