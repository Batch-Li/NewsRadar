import asyncio
import sys
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from src.common import url_security
from src.extractors import TrafilaturaExtractor
from src.extractors import trafilatura as local
from src.models import TrafilaturaExtractorConfig


PAGE = "https://observatory.test/reports/june"


@pytest.fixture
def reader(monkeypatch):
    monkeypatch.setattr(url_security, "_resolve_hostname", AsyncMock(return_value={"1.1.1.1"}))
    return TrafilaturaExtractor(TrafilaturaExtractorConfig(favor_precision=True))


@pytest.fixture
def page_read(reader, run_offline):
    def read(body=b"<main>Observatory</main>", *, status=200, headers=None):
        def page(request):
            return httpx.Response(status, content=body, headers=headers)

        return run_offline(page, lambda client: reader.extract(PAGE, client))

    return read


def test_cpu_work_and_charset_decoding_run_off_loop(monkeypatch, page_read):
    observed = {}
    caller = threading.get_ident()
    decode = local._decode_page

    def decode_in_worker(response):
        observed["decode"] = threading.get_ident()
        return decode(response)

    def extract(markup, **options):
        observed["parse"] = threading.get_ident()
        observed["options"] = options
        return "Text from " + markup

    monkeypatch.setattr(local, "_decode_page", decode_in_worker)
    monkeypatch.setitem(sys.modules, "trafilatura", SimpleNamespace(extract=extract))
    assert page_read() == "Text from <main>Observatory</main>"
    assert caller not in (observed["decode"], observed["parse"])
    assert observed["options"]["favor_precision"] is True
    assert observed["options"]["favor_recall"] is False


@pytest.mark.parametrize("reason", ["empty", "missing", "exception", "unavailable", "blocked"])
def test_no_article_when_page_is_unreadable(monkeypatch, page_read, reader, run_offline, reason):
    extract = Mock(return_value="")
    if reason == "exception":
        extract.side_effect = ValueError("malformed document")
    package = None if reason == "missing" else SimpleNamespace(extract=extract)
    monkeypatch.setitem(sys.modules, "trafilatura", package)
    if reason == "blocked":
        result = run_offline(
            lambda _: pytest.fail("local destination fetched"),
            lambda c: reader.extract("http://localhost/inside", c),
        )
    else:
        result = page_read(status=404 if reason == "unavailable" else 200)
    assert result is None
    assert extract.call_count == int(reason in ("empty", "exception"))


@pytest.mark.parametrize(("body", "headers"), [
    (b"123456", {"Content-Length": "500"}),
    (b"123456789", {"Content-Length": "unknown"}),
])
def test_oversized_pages_never_reach_parser(monkeypatch, page_read, body, headers):
    extract = Mock(return_value="oversized")
    monkeypatch.setitem(sys.modules, "trafilatura", SimpleNamespace(extract=extract))
    monkeypatch.setattr(local, "MAX_ARTICLE_BYTES", 8)
    assert page_read(body, headers=headers) is None
    extract.assert_not_called()


@pytest.mark.parametrize(("wire", "charset", "snippet"), [
    ('<meta charset="gb2312"><p>观测记录</p>'.encode("gbk"), None, "观测记录"),
    ("<p>星の位置</p>".encode("shift_jis"), "shift_jis", "星の位置"),
    ("<p>São Paulo – 12°</p>".encode("cp1252"), "iso-8859-1", "São Paulo – 12°"),
    ("<p>流星雨</p>".encode("utf-8-sig"), None, "流星雨"),
    ("夜空".encode() + b"\xff" + "晴朗".encode(), "utf-8", "夜空�晴朗"),
])
def test_parser_receives_unicode(monkeypatch, page_read, wire, charset, snippet):
    extractor = Mock(return_value="article")
    monkeypatch.setitem(sys.modules, "trafilatura", SimpleNamespace(extract=extractor))
    content_type = "text/html" + (f"; charset={charset}" if charset else "")
    assert page_read(wire, headers={"content-type": content_type}) == "article"
    assert snippet in extractor.call_args.args[0]


def test_parallel_articles_remain_distinct(reader, run_offline):
    pytest.importorskip("trafilatura")
    targets = ["Mars", "Jupiter", "Saturn"]

    def serve(request):
        planet = request.url.path.rsplit("/", 1)[-1]
        text = (
            f"The observatory recorded {planet} above the western hills at midnight. "
            "The team compared three independent measurements before publishing the chart. "
            "Clouds disappeared shortly after sunset, leaving a clear view until dawn."
        )
        return httpx.Response(200, text=f"<html><body><article><p>{text}</p></article></body></html>")

    async def extract_all(client):
        return await asyncio.gather(*(reader.extract(f"{PAGE}/{p}", client) for p in targets))

    results = run_offline(serve, extract_all)
    for name, text in zip(targets, results, strict=True):
        assert name in text
        assert all(other not in text for other in targets if other != name)
