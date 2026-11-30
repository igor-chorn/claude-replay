"""Capture with plain mitmdump and the options run_case uses (no addon)."""

import hashlib
import http.client
import os
import socket
import ssl
import time

import pytest
from mitmproxy import io as mitm_io

from conftest import GZIP_PIECES, PAUSE, PLAIN_BODY, SSE_EVENTS, load_tool, start_proxy


def call(proxy_port: int, url: str, method: str = "GET", body: bytes | None = None):
    """Request through the proxy; return (body, monotonic time of each read)."""
    conn = http.client.HTTPConnection("127.0.0.1", proxy_port, timeout=30)
    conn.request(method, url, body=body)
    resp = conn.getresponse()
    assert resp.status == 200
    received, times = b"", []
    while True:
        data = resp.read1(65536)
        if not data:
            break
        times.append(time.monotonic())
        received += data
    conn.close()
    return received, times


def stored_flows(proxy):
    proxy.stop()
    with open(proxy.flows, "rb") as f:
        return {flow.request.path: flow for flow in mitm_io.FlowReader(f).stream()}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.mark.parametrize("path, pieces", [("/sse", SSE_EVENTS), ("/sse-gzip", GZIP_PIECES)])
def test_stream_is_not_buffered_and_is_stored_as_sent(proxy, sse_server, path, pieces):
    received, recv_times = call(proxy.port, f"http://127.0.0.1:{sse_server.server_port}{path}")
    sent = sha256(b"".join(pieces))
    assert sha256(received) == sent

    send_times = sse_server.send_times
    assert len(send_times) == len(pieces)
    # the client had the first event before the server sent the last one
    assert recv_times[0] < send_times[-1]
    assert recv_times[0] - send_times[0] < PAUSE

    response = stored_flows(proxy)[path].response
    assert sha256(response.raw_content) == sent
    # the gzip stream is stored compressed, as received, and decompresses
    assert response.content == b"".join(SSE_EVENTS)


def test_large_request_body_is_streamed_and_stored(proxy, sse_server):
    payload = os.urandom(100_000)
    received, _ = call(proxy.port, f"http://127.0.0.1:{sse_server.server_port}/upload", "POST", payload)
    assert received == PLAIN_BODY
    assert sse_server.received == [payload]

    flow = stored_flows(proxy)["/upload"]
    assert flow.request.raw_content == payload
    assert flow.response.raw_content == PLAIN_BODY
    assert "Streaming request to 127.0.0.1." in proxy.log.read_text()


def test_tls_handshake_failures_are_found_in_the_log(tmp_path, confdir):
    def tunnel(port):
        sock = socket.create_connection(("127.0.0.1", port), timeout=10)
        sock.sendall(b"CONNECT untrusted.test:443 HTTP/1.1\r\nHost: untrusted.test:443\r\n\r\n")
        assert sock.recv(4096).startswith(b"HTTP/1.1 200")
        return sock

    # no upstream needed: the proxy answers the handshake with its own certificate
    offline = ["--set", "upstream_cert=false", "--set", "connection_strategy=lazy"]
    with start_proxy(tmp_path, confdir, offline) as proxy:
        with tunnel(proxy.port) as sock:
            with pytest.raises(ssl.SSLCertVerificationError):
                ssl.create_default_context().wrap_socket(sock, server_hostname="untrusted.test")
        with tunnel(proxy.port) as sock:
            sock.sendall(b"\x16\x03\x01")  # start of a TLS record, then hang up
        deadline = time.monotonic() + 10
        while proxy.log.read_text().count("handshake failed") < 2 and time.monotonic() < deadline:
            time.sleep(0.05)

    log = proxy.log.read_text()
    assert "Client TLS handshake failed. The client does not trust the proxy's certificate for untrusted.test" in log
    assert "Client TLS handshake failed. The client disconnected during the handshake." in log
    tls, other = load_tool("inventory").read_proxy_log(proxy.log)
    assert tls == {"untrusted.test": 2}
    assert not other
