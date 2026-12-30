"""The source article must stay in reading order under a prompt budget."""

import pytest

from src.processing.content import select_content


@pytest.mark.parametrize("budget", [500, 501, 1024])
def test_prefix_uses_character_offsets(budget):
    text = "航海日志🧭\n" * 240
    assert select_content(text, budget, "prefix") == text[:budget]


@pytest.mark.parametrize("mode", ["prefix", "head-middle-tail"])
@pytest.mark.parametrize("length", [0, 120, 500])
def test_already_short_enough(mode, length):
    article = "铅" * length
    assert select_content(article, 500, mode) == article


@pytest.mark.parametrize("length,budget", [(501, 500), (999, 997), (5100, 700), (9017, 3059)])
def test_samples_are_disjoint_and_include_the_conclusion(length, budget):
    # Unique glyphs make even a one-character overlap detectable.
    text = "".join(chr(0x4E00 + position) for position in range(length))
    result = select_content(text, budget, "head-middle-tail")
    assert len(result) <= budget
    sections = result.split("\n\n")
    assert [part.splitlines()[0] for part in sections] == [
        "[Opening excerpt]", "[Middle excerpt]", "[Closing excerpt]"
    ]
    first, center, last = (part.split("\n", 1)[1] for part in sections)
    assert text.startswith(first) and text.endswith(last)
    assert text[length // 2] in center and center in text
    offsets = [text.index(fragment) for fragment in (first, center, last)]
    assert len(first) <= offsets[1] and offsets[1] + len(center) <= offsets[2]
    assert all(len(part) >= budget // 5 for part in (first, center, last))
