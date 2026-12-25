"""Offline guards installed for every test (AC-18)."""

import ipaddress
import socket
from typing import Any

import pytest

from photos_finder.vision import face_engine


class BlockedNetworkError(RuntimeError):
    """Raised when a test tries to leave localhost."""


class RealModelBlockedError(RuntimeError):
    """Raised when a test tries to build a real InsightFace model."""


class BlockedFaceAnalysis:
    """Replaces insightface FaceAnalysis. Building it is a test bug."""

    constructed = 0

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        type(self).constructed += 1
        raise RealModelBlockedError(
            "real face model blocked: build FaceEngine only behind an engine_factory fake "
            "or the realmodel marker with PF_REAL_MODEL=1"
        )


def is_local_host(host: object) -> bool:
    """True for loopback addresses, localhost and wildcard bind addresses."""
    if host is None or host in {"", "localhost", "0.0.0.0", "::"}:
        return True
    if isinstance(host, bytes):
        host = host.decode("ascii", "ignore")
    text = str(host)
    if text.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(text.split("%")[0]).is_loopback
    except ValueError:
        return False


def _host_of(address: Any) -> object:
    if isinstance(address, tuple | list) and address:
        return address[0]
    return None  # unix socket paths and the like stay local


def install_socket_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow connections to loopback only."""
    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex
    real_getaddrinfo = socket.getaddrinfo

    def check(host: object) -> None:
        if not is_local_host(host):
            raise BlockedNetworkError(f"network access blocked in tests: {host!r}")

    def connect(self: socket.socket, address: Any) -> None:
        check(_host_of(address))
        return real_connect(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        check(_host_of(address))
        return real_connect_ex(self, address)

    def getaddrinfo(host: Any, *args: Any, **kwargs: Any) -> Any:
        check(host)
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


def install_model_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make any real FaceAnalysis construction fail loudly."""
    BlockedFaceAnalysis.constructed = 0
    monkeypatch.setattr(face_engine, "FaceAnalysis", BlockedFaceAnalysis)
