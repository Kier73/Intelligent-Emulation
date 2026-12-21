from __future__ import annotations

import pytest

from intelligent_emulation.cross_lane import (
    CrossLaneError, discover_cross_lane_relations,
)


def _affine_frames(count: int = 30):
    return [
        bytes((x, (3 * x + 5) & 0xFF, (x + 91) & 0xFF))
        for x in ((index * 7) & 0xFF for index in range(count))
    ]


def test_discovers_affine_cross_lane_law_on_disjoint_suffixes():
    report = discover_cross_lane_relations(
        _affine_frames(), source_lanes=(0,), target_lanes=(1,),
        validation=5, holdout=5,
    )
    assert report.candidate_pairs_examined == 1
    relation, = report.relations
    assert relation.kind == "affine_mod256"
    assert relation.parameters == (3, 5)
    assert relation.validation_exact
    assert relation.holdout_exact
    assert report.validated_relations == (relation,)
    assert report.holdout_exact_relations == (relation,)
    assert relation.evaluate(bytes((123, 0, 0))) == (3 * 123 + 5) & 0xFF


def test_holdout_is_evaluation_only_and_can_refute_training_law():
    frames = _affine_frames(30)
    # Keep training and validation under the original law; change only holdout.
    for index in range(25, 30):
        x = frames[index][0]
        frames[index] = bytes((x, (3 * x + 6) & 0xFF, frames[index][2]))
    report = discover_cross_lane_relations(
        frames, source_lanes=(0,), target_lanes=(1,),
        validation=5, holdout=5,
    )
    relation, = report.relations
    assert relation.validation_exact
    assert not relation.holdout_exact
    assert relation.holdout_mismatches == 5


def test_discovers_xor_relation_without_confusing_it_with_affine_fit():
    frames = [
        bytes((x, x ^ 0xA5))
        for x in ((index * 13) & 0xFF for index in range(30))
    ]
    report = discover_cross_lane_relations(
        frames, source_lanes=(0,), target_lanes=(1,),
        validation=5, holdout=5,
    )
    xor_relations = [item for item in report.relations if item.kind == "xor_mask"]
    assert len(xor_relations) == 1
    assert xor_relations[0].parameters == (0xA5,)
    assert xor_relations[0].validation_exact
    assert xor_relations[0].holdout_exact


def test_wide_trace_requires_explicit_bounded_lane_selection():
    frames = [bytes([i & 0xFF]) * 65 for i in range(8)]
    with pytest.raises(CrossLaneError, match="explicit"):
        discover_cross_lane_relations(frames)
    report = discover_cross_lane_relations(
        frames, source_lanes=(0,), target_lanes=(1,), validation=2, holdout=2,
    )
    assert report.candidate_pairs_examined == 1


def test_pair_budget_is_enforced_before_search():
    frames = [bytes((i, i + 1, i + 2)) for i in range(8)]
    with pytest.raises(CrossLaneError, match="exceeds"):
        discover_cross_lane_relations(
            frames, source_lanes=(0, 1, 2), target_lanes=(0, 1, 2),
            validation=2, holdout=2, max_pairs=2,
        )


def test_rejects_invalid_splits_and_inconsistent_frames():
    with pytest.raises(CrossLaneError, match="common"):
        discover_cross_lane_relations([b"ab", b"abc", b"ab", b"ab", b"ab"])
    with pytest.raises(CrossLaneError, match="training"):
        discover_cross_lane_relations(_affine_frames(4), validation=2, holdout=2)
    with pytest.raises(CrossLaneError, match="unique"):
        discover_cross_lane_relations(
            _affine_frames(), source_lanes=(0, 0), target_lanes=(1,),
        )
