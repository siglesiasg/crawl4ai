"""/crawl and /crawl/stream run on config.yml's browser, like /md.

Their browser was built from the request alone, so without a browser_config
they got the library defaults (headless, 1080x600, another user agent) on a
second Chromium, and Cloudflare challenges that /md passes never cleared.

Handlers called directly, crawler stubbed: no browser or Redis needed.
"""

import asyncio
import copy

import pytest
from fastapi import HTTPException

from crawl4ai.models import CrawlResult

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/159.0.0.0 Safari/537.36"
SERVER_BROWSER = {
    "kwargs": {
        "headless": False,
        "text_mode": False,
        "viewport_width": 1920,
        "viewport_height": 1080,
        "user_agent": UA,
    },
    "extra_args": ["--no-sandbox", "--lang=en-US"],
}


class _Crawler:
    async def arun(self, url, config=None, **kwargs):
        return CrawlResult(url=url, html="", success=True)

    async def arun_many(self, urls, config=None, **kwargs):
        return [CrawlResult(url=url, html="", success=True) for url in urls]


@pytest.fixture(params=["crawl", "stream"])
def browser(request, server_module, monkeypatch):
    """Run a request on one endpoint's handler, return the BrowserConfig it asked for."""
    import api
    import crawler_pool

    monkeypatch.setitem(server_module.config["crawler"], "browser", SERVER_BROWSER)
    seen = []

    async def get_crawler(cfg):
        seen.append(cfg)
        return _Crawler()

    async def release_crawler(crawler):
        return None

    # Offline: the seed check resolves DNS.
    monkeypatch.setattr(api, "validate_url_destination", lambda url: None)
    monkeypatch.setattr(crawler_pool, "get_crawler", get_crawler)
    monkeypatch.setattr(crawler_pool, "release_crawler", release_crawler)
    handler = {
        "crawl": api.handle_crawl_request,
        "stream": api.handle_stream_crawl_request,
    }[request.param]

    def call(browser_config):
        asyncio.run(
            handler(
                urls=["https://example.com/"],
                browser_config=browser_config,
                crawler_config={},
                config=server_module.config,
            )
        )
        return seen[-1]

    return call


@pytest.mark.parametrize("body", [None, {}, {"type": "BrowserConfig", "params": {}}])
def test_no_browser_config_shares_the_permanent_browser(browser, server_module, body):
    import crawler_pool

    permanent = server_module.get_default_browser_config()
    assert crawler_pool._sig(browser(body)) == crawler_pool._sig(permanent)


@pytest.mark.parametrize("typed", [False, True])
def test_request_fields_win_over_the_server(browser, typed):
    params = {"headless": True, "viewport_width": 1200}
    cfg = browser({"type": "BrowserConfig", "params": params} if typed else params)
    assert (cfg.headless, cfg.viewport_width) == (True, 1200)
    assert (cfg.viewport_height, cfg.user_agent) == (1080, UA)
    assert cfg.extra_args == SERVER_BROWSER["extra_args"]


@pytest.mark.parametrize(
    "viewport",
    [
        {"width": 1200, "height": 800},
        {"type": "dict", "value": {"width": 1200, "height": 800}},
    ],
)
def test_request_viewport_dict_wins(browser, viewport):
    cfg = browser({"type": "BrowserConfig", "params": {"viewport": viewport}})
    assert (cfg.viewport_width, cfg.viewport_height) == (1200, 800)


def test_request_size_wins_over_a_server_viewport(browser, monkeypatch):
    kwargs = {"viewport": {"width": 1920, "height": 1080}}
    monkeypatch.setitem(SERVER_BROWSER, "kwargs", kwargs)
    assert browser({"viewport_width": 800}).viewport_width == 800


def test_other_engines_do_not_get_chromium_settings(browser):
    cfg = browser({"browser_type": "firefox"})
    assert cfg.extra_args == []
    assert cfg.user_agent != UA


def test_unknown_fields_are_still_dropped_and_sizes_clamped(browser):
    cfg = browser({"cdp_close_delay": 99, "viewport_width": 10**6})
    assert cfg.cdp_close_delay == 1.0
    assert cfg.viewport_width == 4000


@pytest.mark.parametrize("typed", [False, True])
def test_forbidden_fields_are_still_refused(browser, typed):
    params = {"extra_args": ["--proxy-server=http://evil"]}
    with pytest.raises(HTTPException) as refused:
        browser({"type": "BrowserConfig", "params": params} if typed else params)
    assert refused.value.status_code == 400


def test_the_server_config_is_not_modified(browser):
    before = copy.deepcopy(SERVER_BROWSER)
    browser({"headless": True})
    assert SERVER_BROWSER == before
