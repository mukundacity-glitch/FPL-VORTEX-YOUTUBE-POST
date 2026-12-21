import importlib
import pkgutil

import pytest

import day2
from day2 import env_check

# Old files held only until rebuilt: Day 1's workflow needs the paths.
LEGACY = {"day2.youtube", "day2.run_notebook"}
DEPS = ["requests", "jsonschema", "pandas", "pyarrow", "playwright.async_api", "edge_tts"]
OWN = [m.name for m in pkgutil.walk_packages(day2.__path__, "day2.")
       if m.name not in LEGACY and ".tests" not in m.name]


@pytest.mark.parametrize("name", DEPS + OWN)
def test_import(name):
    importlib.import_module(name)


def test_environment():
    assert env_check.check() == []


def test_wrong_python_and_missing_tools_are_reported():
    assert len(env_check.check((3, 9), lambda _: None)) == 3
