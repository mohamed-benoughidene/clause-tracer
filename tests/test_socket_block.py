"""The default suite blocks every socket, Unix sockets too (S6-M1-T1, Q-B11)."""

import socket
import sys

import pytest
from pytest_socket import SocketBlockedError


def test_inet_socket_is_blocked() -> None:
    with pytest.raises(SocketBlockedError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)


def test_name_lookup_is_blocked() -> None:
    with pytest.raises(SocketBlockedError):
        socket.getaddrinfo("localhost", 80)


def test_unix_socket_is_blocked() -> None:
    if hasattr(socket, "AF_UNIX"):
        with pytest.raises(SocketBlockedError):
            socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    else:
        # Windows without AF_UNIX must say so, never skip quietly (Q-B11).
        assert sys.platform == "win32"
