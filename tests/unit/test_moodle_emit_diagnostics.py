"""Per-course diagnostics: silent quiz/question compromises surface in counts.

When the Moodle emitter downgrades a question to ``description`` or clips a
matching distractor, the existing ``log.warning`` is good for ad-hoc
debugging but invisible to downstream automation. The diagnostics collector
turns those warnings into structured count entries on ``CourseResult.counts``
so audit-log consumers can flag affected courses.
"""

from __future__ import annotations

from canvas_export.emitters.moodle import diagnostics
from canvas_export.emitters.moodle._ids import MoodleIdAllocator
from canvas_export.emitters.moodle.qbank.mapping import render_question
from canvas_export.emitters.moodle.qbank.new_quiz_mapping import render_new_quiz_item


def test_classic_unknown_qtype_records_downgrade():
    qd = (
        '{"question_type":"alien_quiz_question","question_text":"<p>hi</p>",'
        '"points_possible":1.0}'
    )
    with diagnostics.collect_diagnostics() as bucket:
        render_question("q-alien", qd, ids=MoodleIdAllocator())
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_unknown_qtype" in kinds
    record = next(d for d in bucket if d.kind == "quiz_downgrade_unknown_qtype")
    assert "alien_quiz_question" in record.detail
    assert record.question_canvas_id == "q-alien"


def test_classic_calculated_question_without_data_records_downgrade():
    """Bare calculated_question with no formulas/variables/variants
    can't be rendered as a real Moodle calculated qtype — fall back to
    description and surface the degradation in diagnostics."""
    qd = (
        '{"question_type":"calculated_question","question_text":"<p>x</p>",'
        '"points_possible":1.0}'
    )
    with diagnostics.collect_diagnostics() as bucket:
        render_question("q-calc", qd, ids=MoodleIdAllocator())
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_calculated_no_variants" in kinds


def test_classic_calculated_question_with_data_renders_calculated():
    """A fully-specified calculated_question (formula + variables +
    pre-materialised variants) now renders as Moodle qtype=calculated
    instead of downgrading."""
    qd = (
        '{"question_type":"calculated_question",'
        '"question_text":"What is [a]+[b]?",'
        '"points_possible":1.0,'
        '"formulas":[{"formula":"a+b"}],'
        '"variables":[{"name":"a","min":1,"max":10,"scale":0},'
        '{"name":"b","min":1,"max":10,"scale":0}],'
        '"answer_tolerance":0.01,'
        '"answers":[{"id":"1","answer":3,"answer_data":{"a":1,"b":2},"weight":100},'
        '{"id":"2","answer":7,"answer_data":{"a":3,"b":4},"weight":100}]}'
    )
    with diagnostics.collect_diagnostics() as bucket:
        result = render_question("q-calc-ok", qd, ids=MoodleIdAllocator())
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "calculated"
    assert "<plugin_qtype_calculated_question>" in plugin_xml
    assert "<dataset_definition" in plugin_xml
    # Both wildcards present.
    assert "<name>a</name>" in plugin_xml
    assert "<name>b</name>" in plugin_xml
    # Formula text has {var} substitution.
    assert "{a}+{b}" in plugin_xml or "{b}+{a}" in plugin_xml
    # Question text [a]+[b] → {a}+{b}.
    assert "{a}" in ctx["questiontext"]
    assert "{b}" in ctx["questiontext"]
    # No downgrade diagnostic.
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_calculated_no_variants" not in kinds


def test_classic_cloze_with_no_blanks_records_downgrade():
    qd = (
        '{"question_type":"fill_in_multiple_blanks_question",'
        '"question_text":"<p>No blanks here.</p>","points_possible":1.0,'
        '"answers":[]}'
    )
    with diagnostics.collect_diagnostics() as bucket:
        render_question("q-cloze", qd, ids=MoodleIdAllocator())
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_cloze_no_blanks" in kinds


def test_nq_hot_spot_records_unsupported_downgrade():
    item = {
        "id": "nq-hs-1",
        "points_possible": 1.0,
        "entry_type": "Item",
        "entry": {"interaction_type_slug": "hot-spot", "stem": "<p>Click.</p>"},
    }
    with diagnostics.collect_diagnostics() as bucket:
        render_new_quiz_item(item, canvas_key="nq_item:nq-hs-1", ids=MoodleIdAllocator())
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_nq_unsupported_interaction" in kinds
    record = next(d for d in bucket if d.kind == "quiz_downgrade_nq_unsupported_interaction")
    assert record.question_canvas_id == "nq-hs-1"
    assert "hot-spot" in record.detail


def test_nq_bank_entry_random_pull_renders_qtype_random():
    """Random pulls with a known bank id now map to ``qtype=random`` and
    the slot's question_set_reference points at the bank category. The
    legacy ``quiz_downgrade_nq_bank_entry_random`` diagnostic is only
    recorded when the bank id is missing."""
    item = {
        "id": "nq-be-1",
        "points_possible": 2.0,
        "entry_type": "BankEntry",
        "entry": {"bank_id": "B42", "id": "be-x"},  # no inner entry → random-pull
    }
    with diagnostics.collect_diagnostics() as bucket:
        result = render_new_quiz_item(
            item, canvas_key="nq_item:nq-be-1", ids=MoodleIdAllocator()
        )
    assert result is not None
    qtype, plugin_xml, ctx, _refs = result
    assert qtype == "random"
    # Real Moodle backups emit no per-question plugin payload for
    # qtype=random — match that.
    assert plugin_xml.strip() == ""
    assert ctx["extras"]["random_bank_id"] == "B42"
    # No "downgrade" diagnostic when the bank is resolvable.
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_nq_bank_entry_random" not in kinds
    assert "quiz_downgrade_nq_bank_entry_random_no_bank" not in kinds


def test_nq_bank_entry_random_pull_without_bank_id_records_downgrade():
    """No bank id → we can't point a question_set_reference anywhere, so
    fall back to the description placeholder and record the degradation."""
    item = {
        "id": "nq-be-orphan",
        "points_possible": 2.0,
        "entry_type": "BankEntry",
        "entry": {"id": "be-y"},  # no bank_id, no inner entry
    }
    with diagnostics.collect_diagnostics() as bucket:
        result = render_new_quiz_item(
            item, canvas_key="nq_item:nq-be-orphan", ids=MoodleIdAllocator()
        )
    assert result is not None
    qtype, _plugin_xml, _ctx, _refs = result
    assert qtype == "description"
    kinds = [d.kind for d in bucket]
    assert "quiz_downgrade_nq_bank_entry_random_no_bank" in kinds


def test_no_diagnostics_when_collector_inactive():
    # No `collect_diagnostics` context — records should be dropped, not raise.
    diagnostics.record("quiz_downgrade_unknown_qtype", "test", question_canvas_id="x")
    # No assertion needed — survival without an active context is the point.


def test_aggregate_counts_groups_by_kind():
    records = [
        diagnostics.Diagnostic("a", "d1"),
        diagnostics.Diagnostic("a", "d2"),
        diagnostics.Diagnostic("b", "d3"),
    ]
    counts = diagnostics.aggregate_counts(records)
    assert counts == {"a": 2, "b": 1}


def test_nested_collect_diagnostics_shares_bucket():
    # Two nested context managers must roll up into the same list — used
    # when the orchestrator wraps an emit that internally collects, so
    # nothing gets lost.
    with diagnostics.collect_diagnostics() as outer:
        with diagnostics.collect_diagnostics() as inner:
            diagnostics.record("k", "from-inner")
            assert outer is inner
        diagnostics.record("k", "from-outer")
    assert [d.detail for d in outer] == ["from-inner", "from-outer"]
