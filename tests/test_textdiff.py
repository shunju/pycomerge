from __future__ import annotations

from modules.textdiff import diff_parts
from modules.model import counter


def test_number_grouping_and_unicode_independence():
    parts = diff_parts("The value 21.5 and Cu²(H₂).", "The value 23.8 and Cu₂(H³).", counter())
    variants = [p for p in parts if isinstance(p, dict)]
    assert [(p["A"], p["B"]) for p in variants] == [
        ("21.5", "23.8"), ("²", "₂"), ("₂", "³")
    ]
