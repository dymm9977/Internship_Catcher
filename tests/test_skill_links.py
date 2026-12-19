"""Exercise click-through links without a real login or any external requests."""

from contextlib import nullcontext
import json
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from internship_catcher import LoginRequired, VerificationRequired, cli, links
from internship_catcher.models import NoteCandidate, RawNote, beijing_now
from internship_catcher.storage import write_json
from internship_catcher.tools.xiaohongshu import XiaohongshuClient

NOTE = "ab" * 12
OTHER = "cd" * 12
TOKEN = "test-private+a&b="
PUBLIC = f"https://www.xiaohongshu.com/explore/{NOTE}"


def card(note_id=NOTE, token=TOKEN):
    return NoteCandidate(note_id=note_id, xsec_token=token, source_url=PUBLIC + "?xsec_token=private")


@pytest.fixture
def running(tmp_path):
    client = SimpleNamespace(_session=Mock(side_effect=nullcontext), source=Mock())
    with links.LinkServer(client) as server, httpx.Client(trust_env=False) as http:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        info = dict(port=server.server_port, identity=server.identity, secret=server.secret)
        write_json(tmp_path / "skill-links.json", info)
        try:
            yield server, http
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("mode", ["collect", "search"])
def test_cli_link_only_for_local_delivery(mode, running, tmp_path, monkeypatch, capsys):
    server, http = running
    settings = SimpleNamespace(state_dir=tmp_path, xhs_base_url="http://127.0.0.1")
    monkeypatch.setattr(cli, "load_settings", lambda: settings)
    monkeypatch.setattr(XiaohongshuClient, "search", lambda self, keyword: [card()])
    monkeypatch.setattr(XiaohongshuClient, "detail", lambda self, c: RawNote(
        note_id=NOTE, source_url=c.source_url, title="", text="同名实习\n投递条件", published_at=beijing_now()
    ))

    class Client:
        def collect(self, request):
            candidate, = self.source.search("实习")
            note = self.source.detail(candidate)
            rows = [dict(note_id=NOTE, source_url=note.public_url)] * 2
            data = {"notes" if mode == "collect" else "records": rows, "warnings": []}
            return SimpleNamespace(model_dump=lambda **kwargs: data)

        search = collect

    monkeypatch.setattr(cli, "InternshipClient", lambda settings: Client())
    path = tmp_path / "req.json"
    path.write_text('{"directions":["研究"]}', encoding="utf-8")
    assert cli.main([mode, str(path) if mode == "search" else "实习", "--local-links"]) == 0
    raw = capsys.readouterr().out
    assert "xsec_token" not in raw and TOKEN not in raw and server.secret not in raw
    rows = json.loads(raw)["notes" if mode == "collect" else "records"]
    url = rows[0]["open_url"]
    assert rows[1]["open_url"] == url and rows[0]["source_url"] == PUBLIC
    assert url.startswith("http://" + server.host + "/open/") and NOTE not in url
    assert server.registry.entries[urlsplit(url).path][0].title == "同名实习"
    reply = http.get(url)
    assert reply.status_code == 303
    assert reply.headers["cache-control"] == "no-store" and reply.headers["referrer-policy"] == "no-referrer"
    destination = urlsplit(reply.headers["location"])
    assert destination.geturl().split("?")[0] == PUBLIC
    assert parse_qs(destination.query) == {"xsec_token": [TOKEN], "xsec_source": ["pc_search"]}
    server.registry.client._session.assert_not_called()


def test_expired_uses_exact_id_not_first_match(running, monkeypatch):
    server, http = running
    monkeypatch.setattr(links, "FRESH", -1)
    path = server.registry.register([links.Source(NOTE, TOKEN, "实际标题", "原关键词")])[NOTE]
    server.service_actions()
    assert not server.registry.entries[path][0].token
    search = server.registry.client.source.search
    search.side_effect = [[card(OTHER)], [card(OTHER), card(token="refreshed")]]
    response = http.get("http://" + server.host + path)
    assert "xsec_token=refreshed" in response.headers["location"]
    assert [call.args[0] for call in search.call_args_list] == ["原关键词", "实际标题"]


@pytest.mark.parametrize("failure,status", [(None, 404), (LoginRequired, 401), (VerificationRequired, 409)])
def test_missing_or_blocked_does_not_redirect(running, failure, status):
    server, http = running
    path = server.registry.register([links.Source(NOTE, "", "同名实习", "同名实习")])[NOTE]
    search = server.registry.client.source.search
    search.return_value = [card(OTHER)]
    search.side_effect = failure
    result = http.get("http://" + server.host + path)
    assert result.status_code == status and "location" not in result.headers
    search.assert_called_once()


def test_unknown_links_and_foreign_registration_rejected(running):
    server, http = running
    base = "http://" + server.host
    assert http.get(base + "/open/unknown").status_code == 404
    assert http.get(base + "/health", headers={"Host": "example.org"}).status_code == 403
    assert http.post(base + "/register", json=[]).status_code == 403
    headers = {"X-Catcher": server.secret, "Origin": "https://example.org"}
    assert http.post(base + "/register", headers=headers, json=[]).status_code == 403
    assert not server.registry.entries


def test_service_error_keeps_results_and_redacts_error(monkeypatch, tmp_path):
    source = SimpleNamespace(sources={NOTE: links.Source(NOTE, TOKEN, "岗位", "关键词")})
    monkeypatch.setattr(links, "_connect", Mock(side_effect=OSError(TOKEN)))
    payload = {"notes": [{"note_id": NOTE, "source_url": PUBLIC}], "warnings": []}
    links.attach_links(payload, source.sources, SimpleNamespace(state_dir=tmp_path))
    assert payload["warnings"] and TOKEN not in str(payload)
    assert payload["notes"] == [{"note_id": NOTE, "source_url": PUBLIC}]


def test_recover_only_the_requested_note(running, tmp_path, monkeypatch, capsys):
    server, http = running
    client = server.registry.client
    monkeypatch.setattr(links, "InternshipClient", lambda settings: client)
    monkeypatch.setattr(cli, "load_settings", lambda: SimpleNamespace(state_dir=tmp_path))
    client.source.search.side_effect = [[card(OTHER)], [card()], [card(OTHER)]]
    assert cli.main(["link", NOTE, "原检索", "--title", "笔记标题"]) == 0
    raw = capsys.readouterr().out
    assert TOKEN not in raw
    note, = json.loads(raw)["notes"]
    assert note["source_url"] == PUBLIC and http.get(note["open_url"]).status_code == 303
    assert cli.main(["link", NOTE, "同名笔记"]) == 0
    assert not json.loads(capsys.readouterr().out)["notes"]
    assert cli.main(["link", "../other", "标题"]) == 2
    client.source.detail.assert_not_called()
