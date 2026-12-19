"""Exercise routing and bounded cooperation using in-memory ports, not services."""

from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from internship_catcher.config import Settings
from internship_catcher.errors import LoginRequired
from internship_catcher.models import (
    ConversationContext, InteractionDecision, MaintenancePlan, SearchBatch,
    SearchRequirements, WriteResult,
)
from internship_catcher.workflow import Application


def make_app(tmp_path, decision=None, logged_in=True):
    state = SimpleNamespace(
        searches=[], reviews=0, reads=0, writes=0, saved_requirements=[], turns=[], reports=[]
    )
    requirements = SearchRequirements()
    memory = SimpleNamespace(
        load_context=lambda: ConversationContext(requirements=requirements),
        load_requirements=lambda: requirements,
        save_requirements=lambda value: state.saved_requirements.append(value),
        append_turn=lambda user, reply: state.turns.append((user, reply)),
        compact_if_needed=lambda: None,
        update_lock=nullcontext,
        save_batch=lambda batch: None,
        save_run=lambda report: state.reports.append(report),
    )

    def read():
        state.reads += 1
        return []

    def apply(plan):
        state.writes += 1
        return WriteResult(status="written")

    def collect(current, budget, follow_up=None):
        budget.consume_query()
        state.searches.append((current, budget, follow_up))
        return SearchBatch()

    def review(current, batch, existing):
        state.reviews += 1
        # Even a repeated request after the second review must not loop again.
        return MaintenancePlan(follow_up=["补充地点证据"])

    interaction = SimpleNamespace(
        decide=lambda message, context: decision or InteractionDecision(intent="chat", reply="你好"),
        answer=lambda message, context, records: "表内目前没有记录。",
    )
    app = Application(
        settings=Settings(project_root=tmp_path, excel_path=tmp_path / "untouched.xlsx"),
        interaction=interaction,
        search=SimpleNamespace(collect=collect),
        curator=SimpleNamespace(review=review),
        memory=memory,
        excel=SimpleNamespace(read=read, apply=apply, retry_pending=lambda: None),
        xhs=SimpleNamespace(check_login=lambda: logged_in),
    )
    return app, state


def test_follow_up_is_bounded_and_uses_the_same_budget(tmp_path):
    app, state = make_app(tmp_path)
    report = app.update_once()
    assert len(state.searches) == 2
    assert state.reviews == 2
    assert state.searches[0][1] is state.searches[1][1]
    assert report.queries_used == 2
    assert state.writes == 1
    assert report.warnings


def test_ordinary_chat_does_not_read_or_write_excel_or_collect(tmp_path):
    app, state = make_app(tmp_path)
    assert app.chat("你好") == "你好"
    assert state.reads == state.writes == 0
    assert state.searches == []
    assert len(state.turns) == 1


def test_workbook_query_reads_but_does_not_start_collection(tmp_path):
    app, state = make_app(tmp_path, InteractionDecision(intent="query"))
    assert "没有记录" in app.chat("表里有什么？")
    assert state.reads == 1
    assert state.writes == 0
    assert state.searches == []


def test_temporary_and_persistent_requirement_updates_are_distinct(tmp_path):
    temporary = SearchRequirements(locations=["上海"], allow_remote=False)
    app, state = make_app(
        tmp_path, InteractionDecision(intent="update_requirement", requirements=temporary)
    )
    app.chat("这次看上海")
    assert app.session_requirements == temporary
    assert state.saved_requirements == []

    app.interaction.decide = lambda message, context: InteractionDecision(
        intent="update_requirement", requirements=temporary, persist=True
    )
    app.chat("以后也都按这个要求")
    assert state.saved_requirements == [temporary]
    assert state.searches == []


def test_missing_login_stops_before_collection_and_write(tmp_path):
    app, state = make_app(tmp_path, logged_in=False)
    with pytest.raises(LoginRequired):
        app.update_once()
    assert state.searches == []
    assert state.writes == 0
