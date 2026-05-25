from __future__ import annotations

from canvas_export.emitters.identifiers import unique_slugs


def test_unique_slugs_basic_disambiguation():
    assert unique_slugs(["Foo", "Foo", "Foo"]) == ["foo", "foo-1", "foo-2"]


def test_unique_slugs_collision_with_suffixed_title():
    # "Foo 1" slugifies to "foo-1", which would otherwise collide with the
    # disambiguated second "Foo". The function must walk the counter past
    # already-used outputs.
    out = unique_slugs(["Foo", "Foo", "Foo 1"])
    assert len(out) == len(set(out))
    assert out == ["foo", "foo-1", "foo-1-1"] or out == ["foo", "foo-1", "foo-2"]


def test_unique_slugs_no_duplicates_under_pathological_input():
    titles = ["A", "A", "A 1", "A 1", "A 2", "A 1 1"]
    out = unique_slugs(titles)
    assert len(out) == len(titles)
    assert len(set(out)) == len(titles)
