"""Container health check: ``python -m slicebook.healthcheck``. Avoids shipping curl."""

import http.client

from slicebook.core.config import SERVER_PORT


def main(port: int = SERVER_PORT) -> int:
    """Return 0 when the health route answers 200, 1 otherwise."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/api/v1/health")
        return 0 if connection.getresponse().status == http.HTTPStatus.OK else 1
    except OSError:
        return 1
    finally:
        connection.close()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
