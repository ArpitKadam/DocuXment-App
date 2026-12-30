import socket

import pytest
from pytest_socket import SocketConnectBlockedError


def test_outside_connection_is_blocked() -> None:
    # 192.0.2.1 is reserved for documentation, so nothing real is ever contacted.
    with pytest.raises(SocketConnectBlockedError):
        socket.create_connection(("192.0.2.1", 443), timeout=1)
