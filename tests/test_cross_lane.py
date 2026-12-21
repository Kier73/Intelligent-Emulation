from __future__ import annotations

import pytest

from intelligent_emulation.cross_lane import (
    CrossLaneError, CrossLaneRelation, MultiLaneRelation,
    discover_cross_lane_relations, plan_cross_lane_probe,
    discover_multi_lane_relations, plan_multi_lane_probe,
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
        discover_cross_lane_relations(_affine_frames(5), validation=2, holdout=2)
    with pytest.raises(CrossLaneError, match="unique"):
        discover_cross_lane_relations(
            _affine_frames(), source_lanes=(0, 0), target_lanes=(1,),
        )



def test_active_probe_plan_selects_a_byte_that_separates_candidate_laws():
    affine = CrossLaneRelation(
        source_lane=0, target_lane=1, kind="affine_mod256",
        parameters=(3, 5), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    xor = CrossLaneRelation(
        source_lane=0, target_lane=1, kind="xor_mask",
        parameters=(0xA5,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    plan = plan_cross_lane_probe(
        (affine, xor), source_lane=0, target_lane=1,
    )
    predictions = dict(plan.candidate_predictions)
    assert plan.status == "discriminating-input-found"
    assert plan.distinguished_pairs == 1
    assert predictions[affine.relation_digest] != predictions[xor.relation_digest]
    assert plan.to_dict()["execution_status"] == "not-executed"
    assert plan.plan_digest == plan.to_dict()["plan_digest"]


def test_active_probe_plan_reports_when_candidate_domain_cannot_discriminate():
    identity = CrossLaneRelation(
        source_lane=0, target_lane=1, kind="affine_mod256",
        parameters=(1, 0), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    double = CrossLaneRelation(
        source_lane=0, target_lane=1, kind="affine_mod256",
        parameters=(2, 0), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    plan = plan_cross_lane_probe(
        (identity, double), source_lane=0, target_lane=1,
        candidate_values=(0,),
    )
    assert plan.status == "no-discriminating-input-in-candidate-domain"
    assert plan.distinguished_pairs == 0


def test_active_probe_plan_enforces_candidate_and_input_budgets():
    relation = CrossLaneRelation(
        source_lane=0, target_lane=1, kind="affine_mod256",
        parameters=(1, 0), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    other = CrossLaneRelation(
        source_lane=0, target_lane=1, kind="xor_mask",
        parameters=(1,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    with pytest.raises(CrossLaneError, match="max_relations"):
        plan_cross_lane_probe(
            (relation, other), source_lane=0, target_lane=1, max_relations=1,
        )
    with pytest.raises(CrossLaneError, match="contain bytes"):
        plan_cross_lane_probe(
            (relation, other), source_lane=0, target_lane=1,
            candidate_values=(0, 256),
        )



def _multi_source_frames(count=30, family="add"):
    frames = []
    for index in range(count):
        left = (index * 7) & 0xFF
        right = (index * 13) & 0xFF
        if family == "add":
            target = (left + right + 9) & 0xFF
        else:
            target = left ^ right ^ 0xA5
        frames.append(bytes((left, right, target)))
    return frames


def test_discovers_two_source_modular_addition_law():
    report = discover_multi_lane_relations(
        _multi_source_frames(), source_lanes=(0, 1), target_lanes=(2,),
        validation=5, holdout=5,
    )
    relation, = report.relations
    assert relation.kind == "add_pair_mod256"
    assert relation.parameters == (9,)
    assert relation.validation_exact
    assert relation.holdout_exact
    assert relation.evaluate(bytes((20, 30, 0))) == 59
    assert report.candidate_triples_examined == 1


def test_discovers_directional_two_source_subtraction_without_reordering_lanes():
    frames = []
    for index in range(30):
        lane0 = (index * 7) & 0xFF
        lane1 = (index * 13) & 0xFF
        frames.append(bytes((lane0, lane1, (lane1 - lane0 + 17) & 0xFF)))
    report = discover_multi_lane_relations(
        frames, source_lanes=(1, 0), target_lanes=(2,),
        validation=5, holdout=5,
    )
    relation, = report.relations
    assert relation.kind == "sub_pair_mod256"
    assert relation.source_lanes == (1, 0)
    assert relation.parameters == (17,)
    assert relation.validation_exact
    assert relation.holdout_exact
    assert relation.evaluate(bytes((20, 30, 0))) == 27


def test_discovers_two_source_xor_law():
    report = discover_multi_lane_relations(
        _multi_source_frames(family="xor"), source_lanes=(0, 1),
        target_lanes=(2,), validation=5, holdout=5,
    )
    relation, = report.relations
    assert relation.kind == "xor_pair"
    assert relation.parameters == (0xA5,)
    assert relation.validation_exact
    assert relation.holdout_exact


def test_multi_source_holdout_can_refute_training_law():
    frames = _multi_source_frames()
    left, right, _ = frames[-1]
    frames[-1] = bytes((left, right, (left + right + 10) & 0xFF))
    report = discover_multi_lane_relations(
        frames, source_lanes=(0, 1), target_lanes=(2,),
        validation=5, holdout=5,
    )
    relation, = report.relations
    assert relation.validation_exact
    assert not relation.holdout_exact
    assert relation.holdout_mismatches == 1


def test_multi_source_discovery_enforces_triple_budget_and_lane_selection():
    frames = [bytes((i, i + 1, i + 2, i + 3, i + 4)) for i in range(10)]
    with pytest.raises(CrossLaneError, match="exceeds max_candidates"):
        discover_multi_lane_relations(
            frames, source_lanes=(0, 1, 2, 3), target_lanes=(4,),
            validation=2, holdout=2, max_candidates=5,
        )
    with pytest.raises(CrossLaneError, match="unique"):
        discover_multi_lane_relations(
            frames, source_lanes=(0, 0), target_lanes=(2,),
        )



def test_multi_lane_probe_plan_separates_addition_and_xor_candidates():
    add = MultiLaneRelation(
        source_lanes=(0, 1), target_lane=2, kind="add_pair_mod256",
        parameters=(9,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    xor = MultiLaneRelation(
        source_lanes=(0, 1), target_lane=2, kind="xor_pair",
        parameters=(0xA5,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    plan = plan_multi_lane_probe(
        (add, xor), source_lanes=(0, 1), target_lane=2,
        source_value_pairs=((0, 0), (1, 2), (5, 7)),
    )
    predictions = dict(plan.candidate_predictions)
    assert plan.status == "discriminating-input-found"
    assert plan.distinguished_pairs == 1
    assert predictions[add.relation_digest] != predictions[xor.relation_digest]
    assert plan.to_dict()["execution_status"] == "not-executed"
    assert plan.plan_digest == plan.to_dict()["plan_digest"]


def test_multi_lane_probe_plan_reports_non_discriminating_domain():
    add = MultiLaneRelation(
        source_lanes=(0, 1), target_lane=2, kind="add_pair_mod256",
        parameters=(0,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    xor = MultiLaneRelation(
        source_lanes=(0, 1), target_lane=2, kind="xor_pair",
        parameters=(0,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    plan = plan_multi_lane_probe(
        (add, xor), source_lanes=(0, 1), target_lane=2,
        source_value_pairs=((0, 0),),
    )
    assert plan.status == "no-discriminating-input-in-candidate-domain"
    assert plan.distinguished_pairs == 0


def test_multi_lane_probe_plan_enforces_pair_and_candidate_budgets():
    add = MultiLaneRelation(
        source_lanes=(0, 1), target_lane=2, kind="add_pair_mod256",
        parameters=(0,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    xor = MultiLaneRelation(
        source_lanes=(0, 1), target_lane=2, kind="xor_pair",
        parameters=(0xA5,), training_count=8, validation_count=2,
        holdout_count=2, validation_mismatches=0, holdout_mismatches=0,
    )
    with pytest.raises(CrossLaneError, match="max_probes"):
        plan_multi_lane_probe(
            (add, xor), source_lanes=(0, 1), target_lane=2,
            source_value_pairs=((0, 0), (1, 1)), max_probes=1,
        )
    with pytest.raises(CrossLaneError, match="ordered lane pair"):
        plan_multi_lane_probe(
            (add, xor), source_lanes=(1, 0), target_lane=2,
            source_value_pairs=((0, 0),),
        )
