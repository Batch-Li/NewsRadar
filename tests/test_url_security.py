import asyncio
import gzip
import socket

import httpx
import pytest

from src.common import url_security as safety


ORIGIN = "https://paper.test/start"


@pytest.mark.parametrize("url", [
    "file:///etc/hosts", "data:text/plain,x", "//paper.test/start", "https:///news",
    "https://reader:sample@paper.test", "http://localhost", "https://a.localhost/",
    "https://[broken", "http://paper.test:0", "http://paper.test:65536",
    "http://paper.test:notaport",
])
def test_invalid_destinations_fail_before_resolution(url):
    with pytest.raises(safety.UnsafeURLError):
        safety.validate_http_url(url)


@pytest.mark.parametrize("host", [
    "0.0.0.0", "127.0.0.5", "10.8.0.1", "172.21.1.2", "192.168.7.4",
    "169.254.169.254", "224.0.0.1", "[::1]", "[fe80::1]", "[fd00::1]",
    "[::ffff:127.0.0.1]",
])
def test_literal_must_be_public(host):
    with pytest.raises(safety.UnsafeURLError):
        asyncio.run(safety.validate_public_http_url(f"http://{host}/article"))


@pytest.mark.parametrize(("answers", "permitted"), [
    ([], False),
    (["8.8.8.8", "192.168.1.1"], False),
    (["8.8.8.8", "2001:4860:4860::8888"], True),
])
def test_all_dns_answers_are_checked(monkeypatch, answers, permitted):
    def lookup(host, port, *args, **kwargs):
        assert host == "paper.test"
        assert port == 443
        return [
            (socket.AF_INET6 if ":" in address else socket.AF_INET, socket.SOCK_STREAM,
             6, "", (address, port)) for address in answers
        ]

    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    check = safety.validate_public_http_url(ORIGIN)
    if permitted:
        assert asyncio.run(check) == ORIGIN
    else:
        with pytest.raises(safety.UnsafeURLError):
            asyncio.run(check)


@pytest.fixture
def request_page(monkeypatch, run_offline):
    async def resolve(hostname, port):
        return {"10.1.1.1"} if hostname == "private.test" else {"8.8.8.8"}

    monkeypatch.setattr(safety, "_resolve_hostname", resolve)

    def fetch(handler, *, method="GET", start=ORIGIN, client_auth=None, **options):
        return run_offline(
            handler, lambda client: safety.safe_request(client, method, start, **options),
            follow_redirects=True, auth=client_auth,
        )

    return fetch


@pytest.mark.parametrize("limit", [None, 30])
def test_unsafe_second_hop_never_reaches_transport(request_page, limit):
    seen = []

    def redirect(request):
        seen.append(request.url)
        return httpx.Response(302, headers={"Location": "//private.test/inside"})

    with pytest.raises(safety.UnsafeURLError):
        request_page(redirect, max_bytes=limit)
    assert seen == [httpx.URL(ORIGIN)]


@pytest.mark.parametrize("limit", [None, 30])
@pytest.mark.parametrize(("start", "location", "keep_auth"), [
    (ORIGIN, "/news", True),
    (ORIGIN, "https://paper.test:443/next", True),
    ("http://paper.test/a", "https://paper.test/b", True),
    (ORIGIN, "http://paper.test/news", False),
    (ORIGIN, "https://paper.test:9000/news", False),
    (ORIGIN, "//second.test/news", False),
])
def test_redirects_enforce_auth_scope(request_page, start, location, keep_auth, limit):
    chain = []

    def serve(request):
        chain.append(request)
        if len(chain) == 1:
            return httpx.Response(307, headers={"Location": location})
        return httpx.Response(200, content=b"published")

    response = request_page(
        serve, method="POST", start=start, max_bytes=limit, content=b"form",
        headers={"Authorization": "Bearer fixture", "Cookie": "mode=test", "X-Trace": "42"},
    )
    first, final = chain
    assert response.content == b"published"
    assert final.url == first.url.join(location)
    assert final.headers["host"] == final.url.netloc.decode()
    assert final.headers["x-trace"] == "42"
    assert final.method == "POST" and final.content == b"form"
    assert "cookie" not in final.headers
    assert final.headers.get("authorization") == ("Bearer fixture" if keep_auth else None)


def test_client_auth_is_not_reintroduced_after_redirect(request_page):
    chain = []

    def serve(request):
        chain.append(request)
        if len(chain) == 1:
            return httpx.Response(303, headers={"location": "https://external.test/news"})
        return httpx.Response(200)

    request_page(serve, method="POST", client_auth=("offline", "example"), content=b"q=4")
    before, after = chain
    assert "authorization" in before.headers
    assert "authorization" not in after.headers
    assert after.method == "GET" and after.content == b""
    assert not {"content-length", "transfer-encoding"}.intersection(after.headers)


@pytest.mark.parametrize("limit", [None, 10])
def test_redirect_budget_stops_cycle(request_page, limit):
    history = []

    def repeat(request):
        history.append(request.url)
        return httpx.Response(301, headers={"location": "/loop"})

    with pytest.raises(safety.UnsafeURLError):
        request_page(repeat, max_bytes=limit, max_redirects=2)
    assert len(history) == 3


class Chunks(httpx.AsyncByteStream):
    def __init__(self, *parts):
        self.parts = parts
        self.reads = 0
        self.closed = False

    async def __aiter__(self):
        for part in self.parts:
            self.reads += 1
            yield part

    async def aclose(self):
        self.closed = True


@pytest.mark.parametrize("cap", [0, -10])
def test_size_limit_is_positive(request_page, cap):
    with pytest.raises(ValueError, match="max_bytes"):
        request_page(lambda request: pytest.fail("unexpected I/O"), max_bytes=cap)


@pytest.mark.parametrize(("headers", "reads"), [
    ({"Content-Length": "14"}, 0),
    ({"Content-Length": "unknown"}, 2),
    ({"Transfer-Encoding": "chunked"}, 2),
    ({}, 2),
])
def test_stops_on_first_evidence_of_overflow(request_page, headers, reads):
    stream = Chunks(b"1234", b"56", b"unneeded")
    with pytest.raises(safety.ResponseTooLargeError):
        request_page(lambda r: httpx.Response(200, headers=headers, stream=stream), max_bytes=5)
    assert stream.reads == reads
    assert stream.closed


@pytest.mark.parametrize("compressed", [False, True])
@pytest.mark.parametrize("length", [256, 257])
def test_final_decoded_size_controls_redirected_response(request_page, compressed, length):
    data = b"a" * length

    def publish(request):
        if request.url.path == "/start":
            return httpx.Response(302, headers={"Location": "story"})
        headers = {"Content-Encoding": "gzip"} if compressed else {}
        wire = gzip.compress(data) if compressed else data
        return httpx.Response(200, stream=Chunks(wire[:10], wire[10:]), headers=headers)

    if length > 256:
        with pytest.raises(safety.ResponseTooLargeError):
            request_page(publish, max_bytes=256)
    else:
        response = request_page(publish, max_bytes=256)
        assert response.content == data
        assert response.url.path == "/story"
