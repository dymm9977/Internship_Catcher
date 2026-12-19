"""Start the local service only after probing its real browser state."""
import os
import subprocess
import sys
import time
import httpx
from filelock import FileLock


def browser_ready(settings):
    try:
        response = httpx.get(settings.xhs_base_url + '/health',
                             timeout=httpx.Timeout(50, connect=2), trust_env=False)
    except (httpx.ConnectError, httpx.ConnectTimeout):
        return False
    except httpx.HTTPError as exc:
        raise RuntimeError('采集服务未能响应，请检查日志；未启动重复浏览器。') from exc
    if not response.is_success:
        raise RuntimeError('采集浏览器恢复失败：' + response.text[:500])
    data = response.json().get('data', {})
    if not data.get('browser_ready'):
        raise RuntimeError('采集服务未确认浏览器就绪，需要重启旧版服务。')
    return True


def ensure_service(settings):
    if browser_ready(settings):
        return
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    with FileLock(str(settings.state_dir / 'service-start.lock'), timeout=70):
        if browser_ready(settings):
            return
        env = dict(os.environ, INTERNSHIP_CATCHER_HOME=str(settings.project_root.resolve()),
                   LOCALAPPDATA=str(settings.state_dir / 'cache'),
                   PYTHONIOENCODING='utf-8')
        with (settings.state_dir / 'xhs-service.log').open('ab') as log:
            subprocess.Popen([sys.executable, '-m', 'internship_catcher.browser_service'],
                cwd=settings.state_dir, env=env, stdout=log, stderr=log,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        for _ in range(45):
            if browser_ready(settings):
                return
            time.sleep(1)
        raise RuntimeError('浏览器服务启动超时，请查看 .data/xhs-service.log。')
