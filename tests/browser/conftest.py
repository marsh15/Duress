"""One local application per browser test module, and a page to drive it."""
from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    home = tmp_path_factory.mktemp("browser-home")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    command = (
        "from pathlib import Path; from duress.api import create_app,Settings; import uvicorn; "
        f"uvicorn.run(create_app(Settings(root=Path({str(ROOT)!r}),token='browser-test-only',"
        f"per_ip_per_hour=1000,per_day=1000)),host='127.0.0.1',port={port})"
    )
    env = {**os.environ, "DURESS_HOME": str(home)}
    log = (home / 'server.log').open('w')
    process = subprocess.Popen([sys.executable, "-c", command], cwd=ROOT, env=env,
                               stdout=log, stderr=log)
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(100):
            if process.poll() is not None:
                pytest.fail((home / 'server.log').read_text())
            try:
                if httpx.get(url + '/api/health').status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(.1)
        else:
            pytest.fail('local app did not become ready')
        yield url, home
    finally:
        process.terminate()
        process.wait(timeout=20)
        log.close()


@pytest.fixture
def page(server):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000},
                                      base_url=server[0], accept_downloads=True)
        page = context.new_page()
        page.set_default_timeout(15_000)
        yield page
        context.close()
        browser.close()
