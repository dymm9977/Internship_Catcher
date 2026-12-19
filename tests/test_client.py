"""Offline integration tests that use the actual search and review agents."""

import io
import json
import sys
from unittest.mock import Mock

import pytest
from filelock import FileLock, Timeout
from pydantic import ValidationError

from internship_catcher import (
    InternshipClient, LoginRequired, SearchRequest, SearchResult, Settings,
)
from internship_catcher.agents.curator import Assessment
from internship_catcher.agents.search import QueryPlan
from internship_catcher.cli import main
from internship_catcher.models import NoteCandidate, RawNote, beijing_now


@pytest.fixture
def request_data():
    return SearchRequest(directions=["  产品设计  "])


@pytest.fixture
def client(tmp_path):
    source = Mock()
    source.check_login.return_value = True
    source.search.return_value = [
        NoteCandidate(note_id="n1", source_url="https://example.org/n1?xsec_token=private#share"),
    ]
    source.detail.side_effect = lambda card: RawNote(
        note_id=card.note_id, source_url=card.source_url, published_at=beijing_now(),
        title="设计招聘", text="上海招聘设计实习生",
    )

    def generate(system, payload, response_model, **kwargs):
        if response_model is QueryPlan:
            return QueryPlan(queries=["产品设计实习"])
        assert response_model is Assessment
        return Assessment.model_validate({
            "recruiting": True, "reason": "实习",
            "records": [{
                "record_id": "placeholder", "position": "设计实习生", "note_id": "wrong",
                "organization": "示例企业", "location": "上海", "remote": False,
                "source_url": "https://example.org/wrong", "personal_note": "私人内容",
                "is_internship": True, "direction_match": True, "screening_reason": "方向符合",
                "match_status": "符合", "evidence": [{"field": "岗位", "quote": "设计实习生"}],
            }],
        })

    settings = Settings(project_root=tmp_path, excel_path=tmp_path / "book.xlsx")
    llm = Mock()
    llm.generate.side_effect = generate
    return InternshipClient(settings, source=source, llm=llm)


def test_sdk_returns_public_records_without_local_state(client, request_data, tmp_path, capsys):
    # Any attempt to treat these sentinel files as valid data would fail.
    client.settings.excel_path.write_bytes(b"untouched")
    client.settings.state_dir.mkdir()
    (client.settings.state_dir / "requirements.json").write_bytes(b"not JSON")
    result = client.search(request_data)
    assert result.requirements.directions == ["产品设计"]
    assert result.requirements.locations == result.requirements.preferences == []
    assert result.queries_used == result.details_used == 1
    record, = result.records
    assert record.note_id == "n1" and record.match_status == "符合"
    assert record.source_url == "https://example.org/n1"
    assert record.evidence[0].quote == "设计实习生"
    raw = result.model_dump_json()
    assert SearchResult.model_validate_json(raw) == result
    assert "personal_note" not in raw and "私人内容" not in raw and "xsec_token" not in raw
    assert "xsec_token" not in str(client.llm.generate.call_args_list)
    assert capsys.readouterr().out == ""
    assert client.settings.excel_path.read_bytes() == b"untouched"
    assert list(client.settings.state_dir.iterdir()) == [client.settings.state_dir / "requirements.json"]


def test_repeated_calls_have_stable_identity_and_no_shared_budget(client, request_data):
    progress = []
    a = client.search(request_data, progress=progress.append)
    b = client.search(request_data)
    assert a.run_id != b.run_id
    assert a.records[0].record_id == b.records[0].record_id
    assert a.details_used == b.details_used == 1
    assert client.source.detail.call_count == 2
    assert progress == ["搜索：产品设计实习", "审核：设计招聘"]


def test_no_matches_is_distinct_from_failure(client, request_data):
    assert client.search(SearchRequest(directions=["设计"], locations=["北京"])).records == []
    client.source.search.return_value = []
    assert client.search(request_data).records == []
    client.source.search.side_effect = RuntimeError("offline")
    with pytest.raises(RuntimeError, match="未能获得"):
        client.search(request_data)


def test_login_required_stops_before_model_call(client, request_data):
    client.source.check_login.return_value = False
    with pytest.raises(LoginRequired):
        client.search(request_data)
    client.llm.generate.assert_not_called()


def test_failed_followup_keeps_initial_evidence_and_exposes_warning(client, request_data):
    generate = client.llm.generate.side_effect

    def request_followup(*args, **kwargs):
        response = generate(*args, **kwargs)
        if isinstance(response, Assessment):
            response.follow_up = ["补查投递渠道"]
        return response

    client.llm.generate.side_effect = request_followup
    client.source.search.side_effect = [client.source.search.return_value, RuntimeError("offline")]
    result = client.search(request_data)
    assert result.queries_used == 2 and result.details_used == 1
    assert len(result.records) == 1
    assert any("搜索失败" in warning for warning in result.warnings)
    assert client.llm.generate.call_count == 3


def test_all_review_failures_are_reported(client, request_data):
    client.llm.generate.side_effect = [QueryPlan(queries=["招聘"]), RuntimeError("offline")]
    with pytest.raises(RuntimeError, match="所有候选审核失败"):
        client.search(request_data)


def test_sdk_respects_existing_update_lock(client, request_data, monkeypatch):
    monkeypatch.setattr("internship_catcher.client.ensure_service", lambda settings: None)
    monkeypatch.setattr("internship_catcher.client.XiaohongshuClient", lambda url: client.source)
    managed = InternshipClient(client.settings, llm=client.llm)
    client.settings.state_dir.mkdir()
    with FileLock(client.settings.state_dir / "update.lock"), pytest.raises(Timeout):
        managed.search(request_data)
    client.source.check_login.assert_not_called()


@pytest.mark.parametrize("data", [
    {}, {"directions": []}, {"directions": [" "]},
    {"directions": ["设计"], "days": 0}, {"directions": ["设计"], "write_excel": True},
])
def test_invalid_requests(data):
    with pytest.raises(ValidationError):
        SearchRequest.model_validate(data)


def test_json_cli_uses_same_contract(client, request_data, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr("internship_catcher.cli.InternshipClient", lambda settings: client)
    path = tmp_path / "request.json"
    path.write_text(request_data.model_dump_json(), encoding="utf-8-sig")
    assert main(["search", str(path)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["schema_version"] == "1.0" and result["records"][0]["position"] == "设计实习生"
    client.source.check_login.return_value = False
    assert main(["search", str(path)]) == 4
    captured = capsys.readouterr()
    assert not captured.out and "登录" in captured.err
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(b"{}")))
    assert main(["search", "-"]) == 2
    captured = capsys.readouterr()
    assert not captured.out and "directions" in captured.err
