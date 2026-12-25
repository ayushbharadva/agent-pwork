from types import SimpleNamespace

from app.search import merge


class FakeChunk(SimpleNamespace):
    __hash__ = object.__hash__


A, B, C = (FakeChunk(id=number) for number in (1, 2, 3))


def test_good_in_both_lists_beats_best_in_one():
    assert merge([(A, 1), (B, 2)], [(C, 1), (B, 2)])[0] is B


def test_every_chunk_appears_once():
    assert sorted(chunk.id for chunk in merge([(A, 1), (B, 2)], [(B, 1), (C, 2)])) == [1, 2, 3]


def test_equal_points_keep_a_fixed_order():
    assert merge([(B, 1)], [(A, 1)]) == [A, B]
