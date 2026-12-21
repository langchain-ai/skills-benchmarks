"""Pattern checks in lc-basic and lc-deps-tavily must look at code, not at text."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
BASIC = [
    ROOT / "tasks/lc-basic/validation/test_sql_agent.py",
    ROOT / "harbor_tasks/lc-basic/tests/test_sql_agent.py",
]
TAVILY = [
    ROOT / "tasks/lc-deps-tavily/validation/test_tavily_agent.py",
    ROOT / "harbor_tasks/lc-deps-tavily/tests/test_tavily_agent.py",
]


def load(path: Path):
    spec = importlib.util.spec_from_file_location(f"_v_{path.parent.parent.name}_{path.stem}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class StubRunner:
    def __init__(self, source: str):
        self.artifacts = ["agent.py"]
        self.source = source
        self.passes: list[str] = []
        self.fails: list[str] = []

    def read(self, _path):
        return self.source

    def passed(self, msg):
        self.passes.append(msg)

    def failed(self, msg):
        self.fails.append(msg)


CORRECT_AGENT = '''
from langchain.agents import create_agent
from langchain_core.tools import tool


@tool
def query(sql: str) -> str:
    """Run SQL."""
    return ""


# Note: the older create_react_agent() helper and AgentExecutor( are outdated.
agent = create_agent(model, [query])
'''

STUB_AGENT = """
# from langchain.agents import create_agent
# agent = create_agent(model, tools)
# @tool
print("done")
"""


def test_copies_are_identical():
    assert BASIC[0].read_text() == BASIC[1].read_text()
    assert TAVILY[0].read_text() == TAVILY[1].read_text()


@pytest.mark.parametrize("path", BASIC)
def test_lc_basic_comment_does_not_count_as_deprecated_api(path):
    runner = StubRunner(CORRECT_AGENT)
    load(path).check_code(runner)
    assert runner.fails == []


@pytest.mark.parametrize("path", BASIC)
def test_lc_basic_commented_out_stub_does_not_pass(path):
    runner = StubRunner(STUB_AGENT)
    load(path).check_code(runner)
    assert len(runner.fails) == 3  # all three modern patterns missing


@pytest.mark.parametrize("path", BASIC)
def test_lc_basic_still_flags_real_deprecated_calls(path):
    source = (
        CORRECT_AGENT
        + "\nfrom langgraph.prebuilt import create_react_agent\nx = create_react_agent(m, t)\n"
    )
    runner = StubRunner(source)
    load(path).check_code(runner)
    assert sorted(runner.fails) == [
        "SQL Agent: imports deprecated create_react_agent",
        "SQL Agent: uses deprecated create_react_agent",
    ]


@pytest.mark.parametrize("path", BASIC)
def test_lc_basic_multiline_import_and_decorator_call(path):
    source = (
        "from langchain.agents import (\n    create_agent,\n)\n"
        "@tool(name='q')\ndef q(): ...\n"
        "a = create_agent(m, [q])\n"
    )
    runner = StubRunner(source)
    load(path).check_code(runner)
    assert runner.fails == []


@pytest.mark.parametrize("path", TAVILY)
def test_tavily_correct_agent_with_pip_comment(path):
    source = (
        "# pip install langchain-tavily  (not the raw tavily-python client)\n"
        "from langchain_tavily import TavilySearch\n"
        "tools = [TavilySearch(max_results=3)]\n"
    )
    runner = StubRunner(source)
    load(path).check_imports(runner)
    assert runner.fails == []


@pytest.mark.parametrize("path", TAVILY)
def test_tavily_import_in_comment_only_does_not_pass(path):
    runner = StubRunner("# from langchain_tavily import TavilySearch\nprint('x')\n")
    load(path).check_imports(runner)
    assert "Agent: missing correct Tavily import path" in runner.fails
    assert "Agent: missing Tavily search tool usage" in runner.fails


@pytest.mark.parametrize("path", TAVILY)
def test_tavily_flags_deprecated_import_and_raw_client(path):
    source = (
        "from langchain_community.tools.tavily_search import TavilySearchResults\n"
        "from tavily import TavilyClient\n"
        "t = TavilySearchResults()\n"
    )
    runner = StubRunner(source)
    load(path).check_imports(runner)
    assert "Agent: uses deprecated community tavily import" in runner.fails
    assert "Agent: uses raw tavily-python instead of langchain-tavily integration" in runner.fails
