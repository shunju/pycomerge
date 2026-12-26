from __future__ import annotations

import pytest

from modules.comparison import compare
from modules.model import reconstruct


def test_reconstruction_detects_tampering():
    model = compare("hello\n", "hello\n")
    model["passages"][0]["parts"][0] = "tampered\n"
    with pytest.raises(ValueError, match="digest mismatch"):
        reconstruct(model, "A")
