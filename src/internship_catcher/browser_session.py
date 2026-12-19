"""Own the browser lifetime independently from the HTTP listener."""
class BrowserSession:
    def __init__(self, playwright, profile, headed=False):
        self.playwright = playwright
        self.profile = profile
        self.context = None
        self.page = None
        self._first_headed = headed

    def current(self):
        alive = self.page is not None and not self.page.is_closed()
        if alive and self.context.browser:
            alive = self.context.browser.is_connected()
        if alive:
            try:
                self.page.evaluate('1')  # Pump events and probe the actual renderer, not cached flags.
                return self.page
            except Exception:
                pass
        self.close()
        self.context = self.playwright.chromium.launch_persistent_context(
            str(self.profile), channel='chrome', headless=not self._first_headed,
            locale='zh-CN', viewport={'width': 1280, 'height': 900})
        self._first_headed = False  # Only explicit interactive login opens a window.
        self.page = self.context.pages[0] if self.context.pages else self.context.new_page()
        self.page.set_default_timeout(25000)
        return self.page

    def close(self):
        if self.context is not None:
            try:
                self.context.close()
            except Exception:
                pass  # A user-closed browser may already be disconnected.
        self.page = self.context = None
