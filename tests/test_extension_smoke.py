"""The extension loads in a real Chromium and its pages render (CI-safe).

Unlike test_extension_e2e.py, this needs no local listing samples and no native
helper: it loads browser/ as an unpacked extension, finds its id from the
service worker, and opens the options, side-panel and results pages, checking
that each renders its main controls with no script errors.

Needs Playwright and its Chromium; skipped where they aren't installed.
"""
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api")

EXT = Path(__file__).resolve().parent.parent / "browser"
PAGES = ["options.html", "sidepanel.html", "results.html"]


@pytest.fixture(scope="module")
def ext(tmp_path_factory):
    with playwright.sync_playwright() as p:
        try:
            ctx = p.chromium.launch_persistent_context(
                str(tmp_path_factory.mktemp("profile")), headless=True, channel="chromium",
                args=[f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
        except Exception as e:  # no browser installed
            pytest.skip(f"Chromium not available: {e}")
        sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker", timeout=15000)
        ext_id = sw.url.split("/")[2]
        yield ctx, ext_id
        ctx.close()


@pytest.mark.parametrize("page_name", PAGES)
def test_page_renders_without_script_errors(ext, page_name):
    ctx, ext_id = ext
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"chrome-extension://{ext_id}/{page_name}")
    page.wait_for_load_state("load")
    page.wait_for_timeout(800)
    # Text in the page or in a shadow root (the side panel draws inside one).
    text = page.evaluate("""() => document.body.innerText + [...document.querySelectorAll('*')]
        .filter(e => e.shadowRoot).map(e => e.shadowRoot.textContent).join(' ')""")
    assert text.strip(), f"{page_name} rendered nothing"
    assert errors == [], f"{page_name} script errors: {errors}"
    page.close()


def test_manifest_service_worker_is_running(ext):
    ctx, ext_id = ext
    assert len(ext_id) == 32
