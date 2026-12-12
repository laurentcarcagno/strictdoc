import importlib.util

from strictdoc.cli import main


def test_command_registry_has_no_launcher():
    assert "launcher" not in main.create_command_registry()
    assert (
        importlib.util.find_spec("strictdoc.commands.launcher_command") is None
    )
    assert importlib.util.find_spec("strictdoc.features.launcher") is None
