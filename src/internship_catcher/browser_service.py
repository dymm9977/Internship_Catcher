"""Project-local read-only browser service; standard Chrome, no third-party helper."""
import base64
import json
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlencode, urlparse
from playwright.sync_api import sync_playwright
from .config import load_settings
from .errors import LoginRequired, VerificationRequired
from .browser_session import BrowserSession


def serve():
    settings = load_settings()
    with sync_playwright() as playwright:
        session = BrowserSession(playwright, settings.state_dir / 'chrome-profile',
                                 headed='--headed' in sys.argv)
        page = session.current()

        def check_access():
            if '/website-login/error' in page.url:
                raise VerificationRequired('小红书平台限制访问，请在普通浏览器按平台提示处理。')

        def navigate(url):
            page.goto(url, wait_until='domcontentloaded', timeout=45000)
            check_access()
            page.wait_for_function('window.__INITIAL_STATE__ !== undefined')

        def logged_in():
            check_access()
            if 'xiaohongshu.com' not in page.url:
                navigate('https://www.xiaohongshu.com/explore')
            return page.evaluate("() => {const u=window.__INITIAL_STATE__?.user?.userInfo; const v=u?.value ?? u?._value ?? u; return Boolean(v && !v.guest && (v.userId || v.user_id));}")

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.handle_call('GET')

            def do_POST(self):
                self.handle_call('POST')

            def handle_call(self, method):
                nonlocal page
                endpoint = urlparse(self.path).path
                try:
                    page = session.current()
                    params = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or '{}')
                    if endpoint == '/health':
                        data = {'backend': 'playwright-chrome', 'browser_ready': True}
                    elif endpoint == '/api/v1/login/status':
                        # Only an explicit login after manual verification may revisit a blocked page.
                        if urlparse(self.path).query == 'refresh=1' and '/website-login/error' in page.url:
                            navigate('https://www.xiaohongshu.com/explore')
                        data = {'is_logged_in': logged_in()}
                    elif endpoint == '/api/v1/login/qrcode':
                        navigate('https://www.xiaohongshu.com/explore')
                        qr = page.locator('.qrcode-img')
                        if not qr.is_visible():
                            page.get_by_text('登录', exact=True).first.click(timeout=6000)
                        qr.wait_for(state='visible')
                        data = {'img': 'data:image/png;base64,' + base64.b64encode(qr.screenshot()).decode()}
                    elif endpoint == '/api/v1/feeds/search' and method == 'POST':
                        if not logged_in():
                            raise LoginRequired('请先扫码登录')
                        navigate('https://www.xiaohongshu.com/search_result?' + urlencode({'keyword': params['keyword'], 'source': 'web_explore_feed'}))
                        try:
                            page.locator('div.filter').hover(timeout=4000)
                            page.get_by_text('最新', exact=True).last.click(timeout=4000)
                        except Exception:
                            pass  # Exact publication dates are still checked after detail retrieval.
                        page.wait_for_timeout(1500)
                        data = {'feeds': page.evaluate('''() => {
                            const f=window.__INITIAL_STATE__.search?.feeds;
                            return JSON.parse(JSON.stringify(f?.value ?? f?._value ?? []));
                        }''')}
                    elif endpoint == '/api/v1/feeds/detail' and method == 'POST':
                        note_id = params['feed_id']
                        if not note_id.isalnum():
                            raise ValueError('Invalid note identifier')
                        navigate('https://www.xiaohongshu.com/explore/' + note_id + '?' + urlencode({'xsec_token': params['xsec_token'], 'xsec_source': 'pc_search'}))
                        page.wait_for_timeout(1200)
                        data = page.evaluate('''id => {
                            const m=window.__INITIAL_STATE__.note?.noteDetailMap;
                            return JSON.parse(JSON.stringify(m?.[id] ?? {}));
                        }''', note_id)
                    else:
                        raise ValueError('Unsupported read-only endpoint')
                    payload, status = {'success': True, 'data': data}, 200
                except Exception as exc:
                    if isinstance(exc, VerificationRequired) or '/website-login/error' in page.url:
                        status, message = 409, '小红书平台限制访问，请按平台提示处理。'
                    elif isinstance(exc, LoginRequired):
                        status, message = 401, '请先扫码登录'
                    else:
                        status = 503 if endpoint == '/health' else 500
                        message = '浏览器请求失败：' + type(exc).__name__
                    print(message, flush=True)
                    payload = {'success': False, 'error': message}
                raw = json.dumps(payload, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

        if '--headed' in sys.argv:
            page.goto('https://www.xiaohongshu.com/explore', wait_until='domcontentloaded', timeout=45000)
            page.bring_to_front()
        try:
            HTTPServer(('127.0.0.1', 18061), Handler).serve_forever()
        finally:
            session.close()


if __name__ == '__main__':
    serve()
