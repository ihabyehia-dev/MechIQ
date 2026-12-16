"""Actual Chromium same-origin account API checks; synthetic credentials only."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from mechiq.accounts import AccountStore
from mechiq.makai_web import MakaiServer


def check_account_api(browser):
    with TemporaryDirectory() as directory:
        store = AccountStore(Path(directory) / "accounts.sqlite3")
        with MakaiServer(0, account_store=store) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            page = browser.new_page()
            try:
                page.goto("http://" + server.host + "/api/health")
                result = page.evaluate("""async () => {
                    const credentials = {username: 'synthetic.browser', password: 'synthetic browser password'};
                    async function call(route, data = {}, token = null, csrf = true) {
                        const headers = {'Content-Type': 'application/json'};
                        if (csrf) headers['X-MAKINA-CSRF'] = '1';
                        if (token) headers.Authorization = 'Bearer ' + token;
                        const response = await fetch('/api/account/' + route, {
                            method: 'POST', credentials: 'omit', headers, body: JSON.stringify(data)
                        });
                        return {status: response.status, body: await response.json()};
                    }
                    const denied = await call('register', credentials, null, false);
                    const registered = await call('register', credentials);
                    const login = await call('login', credentials);
                    if (login.status !== 200) return {login: login.status};
                    const me = await call('me', {}, login.body.token);
                    const loggedOut = await call('logout', {}, login.body.token);
                    const revoked = await call('me', {}, login.body.token);
                    return {denied: denied.status, registered: registered.status, login: login.status,
                            profile: me.body.account?.username, me: me.status, logout: loggedOut.status,
                            revoked: revoked.status};
                }""")
                assert result == {"denied": 403, "registered": 201, "login": 200,
                                  "profile": "synthetic.browser", "me": 200,
                                  "logout": 200, "revoked": 401}, result
                assert not page.context.cookies(), "Account API must not set ambient cookies"
            finally:
                page.close()
                server.shutdown()
                thread.join(timeout=5)
