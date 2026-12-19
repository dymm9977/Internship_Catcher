from types import SimpleNamespace
from internship_catcher.browser_session import BrowserSession


class Page:
    closed = False
    def is_closed(self): return self.closed
    def set_default_timeout(self, timeout): self.timeout = timeout
    def evaluate(self, expression):
        if getattr(self, 'broken', False):
            raise RuntimeError('renderer gone but close event not processed yet')
        return 1


def fake_browser():
    launches=[]
    def launch(profile, **options):
        page=Page()
        browser=SimpleNamespace(connected=True)
        browser.is_connected=lambda: browser.connected
        context=SimpleNamespace(pages=[page], browser=browser, close=lambda: None)
        launches.append((profile, options, context))
        return context
    playwright=SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=launch))
    return playwright, launches


def test_closed_login_window_reopens_headless_with_same_profile(tmp_path):
    playwright, launches=fake_browser()
    session=BrowserSession(playwright,tmp_path/'profile',headed=True)
    old=session.current()
    assert launches[0][1]['headless'] is False
    old.closed=True
    new=session.current()
    assert old is not new
    assert len(launches)==2
    assert launches[1][1]['headless'] is True
    assert launches[0][0]==launches[1][0]
    assert session.current() is new and len(launches)==2


def test_disconnected_browser_is_rebuilt_even_if_page_object_survives(tmp_path):
    playwright, launches=fake_browser()
    session=BrowserSession(playwright,tmp_path/'profile')
    old=session.current()
    launches[0][2].browser.connected=False
    assert session.current() is not old
    assert len(launches)==2


def test_health_probes_renderer_even_when_cached_flags_are_stale(tmp_path):
    playwright, launches=fake_browser()
    session=BrowserSession(playwright,tmp_path/'profile')
    old=session.current()
    old.broken=True
    assert old.is_closed() is False
    assert launches[0][2].browser.is_connected() is True
    assert session.current() is not old
    assert len(launches)==2


def test_http_listener_without_browser_readiness_is_not_healthy(monkeypatch):
    import pytest
    from internship_catcher.service import browser_ready
    called={}
    def get(*args, **kwargs):
        called.update(kwargs)
        return SimpleNamespace(is_success=True, json=lambda:{'data':{'backend':'old-service'}})
    monkeypatch.setattr('internship_catcher.service.httpx.get', get)
    with pytest.raises(RuntimeError, match='未确认浏览器就绪'):
        browser_ready(SimpleNamespace(xhs_base_url='http://127.0.0.1:18061'))
    assert called['trust_env'] is False


def test_unstarted_local_port_can_trigger_startup(monkeypatch):
    import httpx
    from internship_catcher.service import browser_ready
    def get(*args, **kwargs):
        raise httpx.ConnectTimeout('local port not listening')
    monkeypatch.setattr('internship_catcher.service.httpx.get', get)
    assert browser_ready(SimpleNamespace(xhs_base_url='http://127.0.0.1:18061')) is False


def test_slow_existing_service_does_not_start_duplicate_browser(monkeypatch):
    import httpx
    import pytest
    from internship_catcher.service import browser_ready
    def get(*args, **kwargs):
        raise httpx.ReadTimeout('busy service')
    monkeypatch.setattr('internship_catcher.service.httpx.get', get)
    with pytest.raises(RuntimeError, match='未启动重复浏览器'):
        browser_ready(SimpleNamespace(xhs_base_url='http://127.0.0.1:18061'))
