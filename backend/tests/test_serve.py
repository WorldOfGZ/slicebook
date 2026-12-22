"""Server socket and container health check."""

import http.client
import socket
import threading
import time

import pytest

from slicebook import healthcheck, serve


def test_the_socket_accepts_ipv4_connections() -> None:
    """The health check and most LAN clients use IPv4."""
    with serve.listening_socket(port=0) as server:
        port = server.getsockname()[1]
        with socket.create_connection(("127.0.0.1", port), timeout=5):
            pass


def test_the_socket_falls_back_to_ipv4(monkeypatch: pytest.MonkeyPatch) -> None:
    """Some hosts boot without IPv6."""
    monkeypatch.setattr(socket, "has_dualstack_ipv6", lambda: False)
    with serve.listening_socket(port=0) as server:
        assert server.family == socket.AF_INET


def test_a_header_without_an_end_is_cut() -> None:
    """Anyone could otherwise fill the memory, without an account."""
    server = serve._Server(serve.configuration())
    with serve.listening_socket(port=0) as listening:
        port = listening.getsockname()[1]
        thread = threading.Thread(target=server.run, kwargs={"sockets": [listening]})
        thread.start()
        try:
            while not server.started:
                assert thread.is_alive()
                time.sleep(0.05)
            assert healthcheck.main(port) == 0
            with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                client.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nX-A: ")
                with pytest.raises(OSError):
                    for _ in range(200):
                        client.sendall(b"a" * 100_000)
            assert healthcheck.main(port) == 0
        finally:
            server.should_exit = True
            thread.join(10)


@pytest.mark.parametrize(("status", "exit_code"), [(200, 0), (503, 1)])
def test_healthcheck_follows_the_health_route(status: int, exit_code: int) -> None:
    """The container is healthy only when the route answers 200."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]

        def answer() -> None:
            connection, _ = server.accept()
            with connection:
                connection.recv(1024)
                reason = http.client.responses[status]
                connection.sendall(
                    f"HTTP/1.1 {status} {reason}\r\nContent-Length: 0\r\n\r\n".encode()
                )

        thread = threading.Thread(target=answer)
        thread.start()
        assert healthcheck.main(port) == exit_code
        thread.join()


def test_healthcheck_fails_when_nothing_listens() -> None:
    """A stopped server is an unhealthy container, not a crash of the check."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
    assert healthcheck.main(port) == 1
