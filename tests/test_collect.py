"""Validate the host-agent API and run the installed CLI against loopback fixtures."""

import json
import os
import subprocess
import sys
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from internship_catcher import (
    CollectionRequest, CollectionResult, InternshipClient, LoginRequired, Settings,
    VerificationRequired,
)
from internship_catcher.models import NoteCandidate, RawNote, beijing_now


def test_login_uses_explicit_refresh_and_cleans_up_qr(tmp_path, monkeypatch):
    from internship_catcher import cli
    app = Mock()
    app.xhs.check_login.side_effect = [False, True]
    app.xhs.login_qr.return_value = "data:image/png;base64,ZGVtbw=="
    monkeypatch.setattr(cli, "build_application", lambda settings: app)
    monkeypatch.setattr(cli, "load_settings", lambda: Settings(project_root=tmp_path))
    monkeypatch.setattr(cli, "ensure_service", lambda settings: None)
    seen = []
    monkeypatch.setattr(os, "startfile", lambda path: seen.append(path.read_bytes()), raising=False)
    monkeypatch.setattr("webbrowser.open", lambda url: seen.append(b"demo"))
    monkeypatch.setattr("time.sleep", lambda delay: None)
    assert cli.main(["login"]) == 0
    assert app.xhs.check_login.call_args_list[0].kwargs == {"refresh": True}
    assert seen == [b"demo"] and not list(tmp_path.rglob("*.png"))


def test_collect_without_model_or_files(tmp_path, monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    source = Mock()
    llm = Mock()
    source.check_login.return_value = True
    source.search.return_value = [
        NoteCandidate(note_id=n, source_url=f"https://example.com/{n}?xsec_token=secret")
        for n in ["old", "1", "1", "2", "3"]
    ]

    def detail(card):
        published = beijing_now() - timedelta(days=21) if card.note_id == "old" else None
        return RawNote(
            note_id=card.note_id, title="招聘", text="示例正文", source_url=card.source_url,
            published_at=published, image_urls=["https://example.com/private.jpg"],
        )

    source.detail.side_effect = detail
    client = InternshipClient(Settings(project_root=tmp_path), source=source, llm=llm)
    result = client.collect(CollectionRequest(queries=["  设计  ", "设计"], days=14, limit=3))
    source.search.assert_called_once_with("设计")
    assert not llm.mock_calls and not list(tmp_path.iterdir())
    assert result.details_used == 3 and [n.note_id for n in result.notes] == ["1", "2"]
    assert all(n.has_images and n.published_at is None for n in result.notes)
    raw = result.model_dump_json()
    assert "secret" not in raw and "private.jpg" not in raw
    assert CollectionResult.model_validate_json(raw) == result


@pytest.mark.parametrize("invalid", [
    {"queries": ["  "]}, {"queries": []}, {"queries": ["a"] * 7},
    {"queries": ["a"], "limit": 31}, {"queries": ["a"], "days": 0},
])
def test_collection_limits(invalid):
    with pytest.raises(ValidationError):
        CollectionRequest(**invalid)


@pytest.mark.parametrize("exception", [LoginRequired, VerificationRequired])
def test_access_failure_stops_collection(tmp_path, exception):
    source = Mock()
    source.search.return_value = [
        NoteCandidate(note_id=n, source_url="https://example.com") for n in ["1", "2"]
    ]
    source.detail.side_effect = exception("stop")
    with pytest.raises(exception):
        InternshipClient(Settings(project_root=tmp_path), source=source).collect(
            CollectionRequest(queries=["示例"])
        )
    assert source.detail.call_count == 1


@pytest.fixture
def browser():
    calls = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            calls.append(self.path)
            if self.path == "/health":
                self.reply({"browser_ready": True})
            elif self.path == "/api/v1/login/status":
                self.reply({"is_logged_in": self.server.logged_in})
            else:
                self.send_error(404)

        def do_POST(self):
            calls.append(self.path)
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/v1/feeds/search":
                if self.server.restricted:
                    self.reply({}, 409)
                else:
                    self.reply({"feeds": [{"id": "abc", "xsecToken": "do-not-return"}]})
            elif self.path == "/api/v1/feeds/detail" and data["xsec_token"] == "do-not-return":
                self.reply({"note": {
                    "noteId": "abc", "title": "北京实习", "desc": "研究方向，地点北京",
                    "imageList": [{"url": "https://example.com/demo.jpg"}],
                }})
            else:
                self.send_error(404)

        def reply(self, data, status=200):
            raw = json.dumps({"data": data}).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.logged_in = True
        server.restricted = False
        server.calls = calls
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize("status", [0, 4, 5])
def test_skill_subprocess(browser, tmp_path, status):
    browser.logged_in = status != 4
    browser.restricted = status == 5
    root = Path(__file__).resolve().parents[1]
    runner = root / "skills/internship-catcher/scripts/run.py"
    env = dict(
        os.environ, INTERNSHIP_CATCHER_HOME=str(tmp_path),
        XHS_BASE_URL=f"http://127.0.0.1:{browser.server_port}",
        PYTHONPATH=str(root / "src"), PYTHONUTF8="1",
    )
    env.pop("DEEPSEEK_API_KEY", None)
    proc = subprocess.run(
        [sys.executable, str(runner), "collect", "北京 实习", "研究 实习", "--limit", "2"],
        cwd=tmp_path, env=env, capture_output=True, encoding="utf-8", timeout=45,
    )
    assert proc.returncode == status, proc.stderr
    if status:
        assert not proc.stdout and proc.stderr
        assert len(browser.calls) == (2 if status == 4 else 3)
    else:
        data = CollectionResult.model_validate_json(proc.stdout)
        note, = data.notes
        assert data.details_used == 1 and note.has_images and note.title == "北京实习"
        assert note.source_url == "https://www.xiaohongshu.com/explore/abc"
        assert "do-not-return" not in proc.stdout
        assert data.queries == ["北京 实习", "研究 实习"]
    assert not list(tmp_path.rglob("*.xlsx"))
