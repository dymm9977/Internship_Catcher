"""Inspect the model HTTP payload, including follow-ups and per-run overrides."""

import json
from unittest.mock import Mock, patch

import httpx
import pytest

from internship_catcher import InternshipClient, SearchRequest, Settings
from internship_catcher.cli import main
from internship_catcher.config import load_settings
from internship_catcher.models import NoteCandidate, RawNote, beijing_now


@pytest.mark.parametrize("default,override,images", [
    (False, None, False), (False, True, True), (True, None, True), (True, False, False),
])
def test_review_payload(tmp_path, monkeypatch, default, override, images):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "offline-test")
    source = Mock()
    source.search.side_effect = lambda q: [NoteCandidate(note_id=q, source_url="https://example.org/post")]
    source.detail.side_effect = lambda c: RawNote(
        note_id=c.note_id, title="北京实习", text="研究实习生", published_at=beijing_now(),
        image_urls=["https://example.org/image.jpg"], source_url=c.source_url,
    )
    settings = Settings(project_root=tmp_path, include_images=default)
    client = InternshipClient(settings, source=source)
    reviews = []

    def respond(request):
        content = json.loads(request.content)["messages"][1]["content"]
        payload = json.loads(content[0]["text"])
        if "note" not in payload:
            answer = {"queries": ["second" if payload["follow_up"] else "first"]}
        else:
            reviews.append(content)
            answer = {
                "recruiting": True, "reason": "实习", "follow_up": ["补查"],
                "records": [{
                    "record_id": "x", "note_id": "x", "position": "研究实习生",
                    "organization": "示例公司", "location": "北京", "source_url": "x",
                    "match_status": "符合", "is_internship": True, "direction_match": True,
                    "screening_reason": "招聘", "paper_opportunity": "明确支持",
                    "evidence": [{"field": "岗位", "quote": "研究实习生"},
                                 {"field": "论文", "quote": "发论文", "source": "image", "image_index": 1}],
                }],
            }
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})

    real = httpx.Client
    with patch("internship_catcher.llm.httpx.Client", side_effect=lambda **kw: real(
        transport=httpx.MockTransport(respond), **kw
    )):
        result = client.search(SearchRequest(directions=["研究"]), include_images=override)
    assert settings.include_images is default
    assert len(reviews) == len(result.records) == 2
    for content, record in zip(reviews, result.records):
        assert "image.jpg" not in content[0]["text"]
        assert [part["type"] for part in content] == (["text", "image_url"] if images else ["text"])
        assert record.match_status == "符合"
        assert len(record.evidence) == (2 if images else 1)
        assert record.paper_opportunity == ("明确支持" if images else "未提及")


def test_default_and_env(tmp_path, monkeypatch):
    monkeypatch.delenv("CATCHER_INCLUDE_IMAGES", raising=False)
    assert not load_settings(tmp_path).include_images
    monkeypatch.setenv("CATCHER_INCLUDE_IMAGES", "true")
    assert load_settings(tmp_path).include_images


@pytest.mark.parametrize("command", ["chat", "update-once", "search"])
@pytest.mark.parametrize("switch,expected", [("--with-images", True), ("--text-only", False)])
def test_local_overrides(command, switch, expected, monkeypatch):
    monkeypatch.setattr("internship_catcher.cli.load_settings", lambda: Settings(include_images=not expected))
    def capture(settings, *args):
        assert settings.include_images is expected
        raise StopIteration
    monkeypatch.setattr("internship_catcher.cli.build_application", capture)
    monkeypatch.setattr("internship_catcher.cli.run_json", capture)
    with pytest.raises(StopIteration):
        main([command, switch] + (["-"] if command == "search" else []))
