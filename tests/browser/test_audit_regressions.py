"""Browser regressions for reading live evidence, returning with Back, small screens and print."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from duress.external.onboarding import initialize
from duress.external.storage import ProjectStore, register_project

pytestmark = [pytest.mark.browser, pytest.mark.skipif(
    os.getenv("DURESS_BROWSER_TESTS") != "1", reason="opt in with DURESS_BROWSER_TESTS=1")]
ROOT = Path(__file__).resolve().parents[2]
DNA_ID = "ab" * 32


@pytest.fixture
def restorable(server):
    """A page in a browser with the back/forward cache, which Playwright turns off."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chromium", ignore_default_args=["--disable-back-forward-cache"])
        page = browser.new_context(base_url=server[0]).new_page()
        yield page
        browser.close()


@pytest.fixture
def running(server):
    """A record that stays active, so the page keeps polling."""
    record = json.loads((ROOT / "showcase/investigation.json").read_text())
    record.update(investigation_id="inv-audit-running", status="running", phase="exploring", showcase=False)
    path = server[1] / "investigations" / "inv-audit-running.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(record))
    yield "/investigations/inv-audit-running"
    path.unlink()


@pytest.fixture
def project(server, tmp_path):
    """A registered project with one artifact and operations in every state."""
    home = server[1]
    register_project(initialize(tmp_path / "owned", "audit-project"), home)
    store = ProjectStore("audit-project", home)
    store.save("dna", {"schema": "external-dna@1", "dna_id": DNA_ID, "reproducer": {"scenario": {"id": "one"}},
                       "characterization": {"p0": 1.0}}, DNA_ID)
    for status in ("interrupted", "failed", "timed_out"):
        store.save("operations", {"operation_id": f"op-{status}", "operation": "investigation", "status": status}, f"op-{status}")
    store.save("operations", {"operation_id": "op-done", "operation": "replay", "status": "completed", "result": {"outcome": "REPRODUCED"}}, "op-done")
    return "/projects/audit-project"


def test_a_poll_keeps_what_the_reader_opened_focused_and_scrolled_to(page, running):
    page.goto(running)
    summary = page.locator("summary", has_text="Inspect complete persisted investigation record")
    summary.click()
    page.evaluate("window.scrollTo({top: document.body.scrollHeight - 1400, behavior: 'instant'})")
    before = page.evaluate("({y: scrollY, mark: document.querySelector('#investigation-live').dataset.seen = '1'})")
    page.wait_for_function("!document.querySelector('#investigation-live').dataset.seen", timeout=10_000)
    assert summary.evaluate("node => node.parentElement.open")
    assert summary.evaluate("node => node === document.activeElement")
    assert abs(page.evaluate("scrollY") - before["y"]) <= 2


@pytest.mark.parametrize("start, form, endpoint, reply", [
    ("/investigations", "#investigation-create-form", "/api/investigations", {"investigation_id": "showcase"}),
    ("/differential", "#differential-form", "/api/differential", {"differential_id": "diff-absent"}),
])
def test_back_after_a_start_leaves_a_usable_form(restorable, start, form, endpoint, reply):
    page = restorable
    # Only the POST is answered here; a routed page would not enter the back/forward cache.
    page.add_init_script(f"""
      const real = window.fetch;
      window.fetch = (url, options) => url === {json.dumps(endpoint)} && options?.method === 'POST'
        ? Promise.resolve(new Response({json.dumps(json.dumps(reply))}, {{status: 202}})) : real(url, options);
      window.addEventListener('pageshow', event => {{ window.restored = event.persisted; }});""")
    page.goto(start)
    button = page.locator(f"{form} button[type=submit]")
    label = button.text_content()
    button.click()
    page.wait_for_url(lambda url: not url.endswith(start))
    page.wait_for_load_state()
    page.evaluate("history.back()")  # go_back() waits for a load event a restored page never fires
    page.wait_for_url("**" + start, wait_until="commit")
    page.wait_for_function("window.restored !== undefined")
    assert page.evaluate("window.restored"), "the page was reloaded, so this did not exercise the cache"
    assert button.is_enabled()
    assert button.text_content() == label


def test_project_page_lists_operations_without_a_result_and_fits_a_phone(page, project):
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.goto(project).status == 200
    assert page.get_by_text("investigation · interrupted").is_visible()
    assert page.get_by_text("REPRODUCED").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_a_same_page_command_closes_the_mobile_drawer(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto("/investigations")
    page.get_by_role("button", name="Open navigation").click()
    page.locator(".app-sidebar .search-trigger").click()
    page.get_by_role("option", name="New investigation").click()
    page.wait_for_function("!document.body.classList.contains('nav-open')")
    assert not page.evaluate("document.querySelector('.app-body').inert")


def test_a_printed_report_uses_dark_ink(page, tmp_path):
    from duress.web import render_report
    report = tmp_path / "report.html"
    report.write_text(render_report(json.loads((ROOT / "showcase/investigation.json").read_text())))
    missing = []
    page.on("requestfailed", lambda request: missing.append(request.url))
    page.goto(report.as_uri())
    page.evaluate("document.fonts.ready.then(() => true)")
    ink = "getComputedStyle(document.querySelector('h1')).color"
    assert page.evaluate(ink) == "rgb(236, 241, 248)"
    page.emulate_media(media="print")
    assert page.evaluate(ink) == "rgb(18, 23, 34)"
    assert missing == []
