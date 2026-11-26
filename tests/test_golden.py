"""The package must behave exactly like the original single file (tests/golden.json).

After an intentional change, re-record with: python -m tests.make_golden --package"""
import json
import pathlib

import pytest

from tests.compat import load
from tests.golden_lib import compute

GOLDEN = json.loads((pathlib.Path(__file__).parent / "golden.json").read_text())


@pytest.fixture(scope="module")
def result(qapp):
    return json.loads(json.dumps(compute(load()), sort_keys=True, default=str))


@pytest.mark.parametrize("key", sorted(GOLDEN))
def test_matches_original(result, key):
    want = GOLDEN[key]
    if isinstance(want, dict) and isinstance(result[key], dict):
        for k in want:
            assert result[key].get(k) == want[k], f"{key}/{k}"
    else:
        assert result[key] == want
