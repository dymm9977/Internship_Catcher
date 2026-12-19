"""Skill-only loopback links. Keep Xiaohongshu navigation parameters in memory."""

from collections import OrderedDict
from dataclasses import asdict, dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import secrets
import subprocess
import sys
from threading import Lock
import time
from urllib.parse import urlencode

from filelock import FileLock, Timeout
import httpx

from .client import InternshipClient
from .config import load_settings
from .errors import LoginRequired, VerificationRequired
from .storage import read_json, write_json
from .tools.xiaohongshu import XiaohongshuClient

SITE = "https://www.xiaohongshu.com"
ID = re.compile(r"[0-9a-f]{24}")
FRESH = 600
MAX_LINKS = 512


@dataclass
class Source:
    note_id: str
    token: str
    title: str
    query: str

    def refresh(self, client):
        # A title can change or be shared by many posts. Only the original ID is valid.
        with client._session():
            for term in dict.fromkeys((self.query, self.title)):
                if not term:
                    continue
                for card in client.source.search(term):
                    if card.note_id == self.note_id and card.xsec_token:
                        return card.xsec_token
        return ""

    def destination(self):
        if not self.token or not ID.fullmatch(self.note_id):
            return None
        query = urlencode({"xsec_token": self.token, "xsec_source": "pc_search"})
        return f"{SITE}/explore/{self.note_id}?{query}"


class SkillSource(XiaohongshuClient):
    """Remember only locally observed cards and titles, never model-supplied URLs."""

    def __init__(self, base_url):
        super().__init__(base_url)
        self.queries = {}
        self.sources = {}

    def search(self, keyword):
        cards = super().search(keyword)
        for card in cards:
            self.queries.setdefault(card.note_id, keyword)
        return cards

    def detail(self, candidate):
        note = super().detail(candidate)
        if ID.fullmatch(note.note_id):
            title = note.title.strip() or next(iter(note.text.strip().splitlines()), "")
            self.sources[note.note_id] = Source(
                note.note_id, candidate.xsec_token, title[:80], self.queries.get(note.note_id, "")[:80]
            )
        return note


class Registry:
    def __init__(self, client):
        self.client = client
        self.entries = OrderedDict()
        self.lock = Lock()

    def register(self, sources):
        paths = {}
        with self.lock:
            for source in sources:
                path = "/open/" + secrets.token_urlsafe(24)
                self.entries[path] = (source, time.monotonic() + FRESH)
                paths[source.note_id] = path
                if len(self.entries) > MAX_LINKS:
                    self.entries.popitem(last=False)
        return paths

    def resolve(self, path):
        with self.lock:
            source, expires = self.entries[path]
            if time.monotonic() < expires and source.token:
                return source.destination()
            source.token = ""
        token = source.refresh(self.client)
        with self.lock:
            if token and path in self.entries:
                source.token = token
                self.entries[path] = (source, time.monotonic() + FRESH)
                return source.destination()
        return None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Do not record the opaque link or the redirect.

    def respond(self, status, text="", location=None):
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        if location:
            self.send_header("Location", location)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if (self.path != "/register" or self.headers.get("Origin")
                or self.headers.get("Host") != self.server.host
                or self.headers.get("X-Catcher") != self.server.secret):
            return self.respond(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 131072:
                raise ValueError
            sources = [Source(**row) for row in json.loads(self.rfile.read(size))]
            if not 1 <= len(sources) <= 30 or any(not ID.fullmatch(s.note_id) for s in sources):
                raise ValueError
        except (TypeError, ValueError):
            return self.respond(400)
        paths = self.server.registry.register(sources)
        self.respond(200, json.dumps(paths))

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.respond(403)
        if self.path == "/health" and not self.headers.get("Origin"):
            return self.respond(200, self.server.identity)
        try:
            link = self.server.registry.resolve(self.path)
        except KeyError:
            return self.respond(404, "本机链接已失效，请在 Skill 中重新检索该笔记。")
        except LoginRequired:
            return self.respond(401, "登录已失效，请在实习抓手中重新扫码登录。")
        except VerificationRequired:
            return self.respond(409, "请暂停检索，在普通浏览器按小红书提示完成验证。")
        except Timeout:
            return self.respond(409, "采集服务正在使用，请稍后再试。")
        except Exception:
            return self.respond(503, "暂时无法获取原帖链接，请稍后重试。")
        if not link:
            return self.respond(404, "未找到相同 ID 的笔记，原帖可能已删除、转为私密或不再出现在搜索中。")
        self.respond(303, location=link)


class LinkServer(ThreadingHTTPServer):
    def __init__(self, client):
        super().__init__(("127.0.0.1", 0), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.secret = secrets.token_urlsafe(32)
        self.identity = secrets.token_urlsafe(24)
        self.registry = Registry(client)

    def service_actions(self):
        # Retain only the lookup hints once the navigation parameter expires.
        now = time.monotonic()
        with self.registry.lock:
            for source, expiry in self.registry.entries.values():
                if expiry <= now:
                    source.token = ""


def _running(http, path):
    info = read_json(path, {})
    if not info:
        return None
    base = "http://127.0.0.1:" + str(int(info["port"]))
    try:
        if http.get(base + "/health", timeout=1).text == info["identity"]:
            return base, info["secret"]
    except httpx.HTTPError:
        pass
    return None


def _connect(http, settings):
    folder = settings.state_dir
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "skill-links.json"
    with FileLock(str(folder / "skill-links.lock"), timeout=15):
        running = _running(http, path)
        if running:
            return running
        process = subprocess.Popen(
            [sys.executable, "-m", "internship_catcher.links"],
            env=dict(os.environ, INTERNSHIP_CATCHER_HOME=str(settings.project_root.resolve())),
            cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            start_new_session=os.name != "nt",
        )
        for _ in range(100):
            if process.poll() is not None:
                break
            time.sleep(0.1)
            running = _running(http, path)
            if running:
                return running
    raise RuntimeError("本机原帖链接服务启动失败")


def attach_links(payload, observed, settings):
    rows = payload.get("notes", payload.get("records", []))
    ids = {row["note_id"] for row in rows}
    sources = [asdict(observed[key]) for key in ids if key in observed]
    if not sources:
        return
    try:
        with httpx.Client(trust_env=False, timeout=5) as http:
            base, secret = _connect(http, settings)
            response = http.post(base + "/register", headers={"X-Catcher": secret}, json=sources)
            response.raise_for_status()
            paths = response.json()
        for row in rows:
            path = paths.get(row["note_id"], "")
            if re.fullmatch(r"/open/[A-Za-z0-9_-]{32}", path):
                row["open_url"] = base + path
    except (OSError, RuntimeError, ValueError, KeyError, Timeout, httpx.HTTPError):
        payload["warnings"].append("本机原帖链接服务不可用，公开地址可能无法直接打开。")


def recover_link(settings, note_id, keyword, title=""):
    source = Source(note_id, "", title.strip()[:80], keyword.strip()[:80])
    source.token = source.refresh(InternshipClient(settings))
    if not source.token:
        return {"notes": [], "warnings": ["搜索结果中未找到相同 ID 的原帖。"]}
    result = {"notes": [{"note_id": note_id, "source_url": f"{SITE}/explore/{note_id}"}], "warnings": []}
    attach_links(result, {note_id: source}, settings)
    return result


if __name__ == "__main__":
    settings = load_settings()
    with LinkServer(InternshipClient(settings)) as server:
        path = settings.state_dir / "skill-links.json"
        write_json(path, dict(port=server.server_port, identity=server.identity, secret=server.secret))
        if os.name != "nt":
            path.chmod(0o600)
        server.serve_forever()
