"""Les exemples Python de la documentation doivent réellement fonctionner."""

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parent.parent / "docs"


@pytest.mark.parametrize("name", ["AI_INTEGRATION.md"])
def test_documentation_examples_run(name):
    blocks = re.findall(r"```python\n(.*?)```", (DOCS / name).read_text("utf-8"), re.DOTALL)
    assert len(blocks) >= 8
    namespace = {"__name__": "documentation"}
    for index, block in enumerate(blocks, 1):
        exec(compile(block, f"{name}, exemple {index}", "exec"), namespace)
