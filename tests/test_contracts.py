"""Contracts that protect future model outputs before they reach tools."""

import pytest
from pydantic import ValidationError

from internship_catcher.models import (
    InteractionDecision,
    MaintenancePlan,
    SearchRequirements,
)


def test_persistent_update_requires_explicit_intent_and_requirements():
    with pytest.raises(ValidationError):
        InteractionDecision(intent="update_requirement", persist=True)
    with pytest.raises(ValidationError):
        InteractionDecision(intent="chat", persist=True, requirements=SearchRequirements())
    decision = InteractionDecision(
        intent="update_requirement", persist=True, requirements=SearchRequirements()
    )
    assert decision.requirements is not None


def test_unknown_facts_remain_unknown():
    from internship_catcher.models import InternshipRecord

    record = InternshipRecord(
        record_id="r1", note_id="n1", position="研究实习", source_url="https://example.com/n1"
    )
    assert record.remote is None
    assert record.paper_opportunity == "未提及"
    assert record.match_status == "待核实"
    assert record.published_at is None


def test_conflicting_changes_cannot_reach_excel():
    from internship_catcher.models import InternshipRecord, RecordChange

    record = InternshipRecord(
        record_id="r1", note_id="n1", position="研究实习", source_url="https://example.com/n1"
    )
    change = RecordChange(operation="update", record=record)
    with pytest.raises(ValidationError):
        MaintenancePlan(changes=[change, change])


def test_run_report_can_record_failure_without_claiming_a_write():
    from internship_catcher.models import RunReport, beijing_now

    report = RunReport(
        started_at=beijing_now(), requirements=SearchRequirements(),
        status="login_required", error="登录失效",
    )
    assert report.result is None
    with pytest.raises(ValidationError):
        RunReport(
            started_at=beijing_now(), requirements=SearchRequirements(), status="written"
        )
