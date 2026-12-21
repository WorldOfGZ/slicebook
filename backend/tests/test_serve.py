"""Server socket and container health check."""

import http.client
import socket
import threading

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
