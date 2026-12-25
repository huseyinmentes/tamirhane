"""Who may talk to the server: this computer, and for a change only our own page.

There is no login, and the server listens on this computer alone. That does not keep out the other pages open in
the same browser. A page can send a request to localhost, and one whose domain points at 127.0.0.1 can also read
the answers. Either could press "Onayla", so what the owner decides would not be the owner's any more.
"""

from __future__ import annotations

from collections.abc import Iterable
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

HERE = frozenset({"localhost", "127.0.0.1", "::1"})


def _name(address: str) -> str:
    """The host in `host:port`; empty when there is none to read."""
    try:
        return urlsplit("//" + address).hostname or ""
    except ValueError:
        return ""


class OnlyThisComputer:
    def __init__(self, app: ASGIApp, hosts: Iterable[str] = ()) -> None:
        self.app, self.own = app, frozenset(host.lower() for host in hosts)

    def refused(self, host: str, origin: str | None) -> str | None:
        """The address that may not ask, or None. Browsers send the origin with every change a page asks for."""
        if _name(host) not in HERE | self.own:
            return host or "adı olmayan bir istek"
        if origin is None:
            return None
        page = origin.partition("://")[2]
        return None if page.lower() == host.lower() or _name(page) in self.own else origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            headers = Headers(scope=scope)
            stranger = self.refused(headers.get("host", ""), headers.get("origin"))
            if stranger is not None:
                problem = (f"Bu istek kabul edilmedi: {stranger}. Arayüz yalnız bu bilgisayardan ve kendi sayfasından kullanılır. "
                           "Kendi adresinizse adını .env dosyasındaki TAMIRHANE_HOSTS satırına yazın.")
                return await JSONResponse({"detail": problem}, status_code=403)(scope, receive, send)
        await self.app(scope, receive, send)
