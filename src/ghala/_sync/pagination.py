# Generated from ghala/_async by scripts/generate_sync.py. Do not edit.
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from typing import Any, Generic, TypeVar

from .._core import Request
from .._model import Model
from .transport import Transport

T = TypeVar("T", bound=Model)


class Page(Generic[T]):
    """One page of a list.

    ``data`` holds this page only. Iterating walks every item from this page
    on, fetching the next page when it is needed.
    """

    __slots__ = ("_model", "_request", "_transport", "data", "next_cursor")

    def __init__(self, transport: Transport, request: Request, model: type[T], body: Any) -> None:
        self._transport = transport
        self._request = request
        self._model = model
        values = body if isinstance(body, dict) else {}
        items = values.get("data")
        self.data: tuple[T, ...] = (
            tuple(map(model.from_dict, items)) if isinstance(items, list) else ()
        )
        self.next_cursor: str | None = values.get("next_cursor") or None

    @classmethod
    def fetch(cls, transport: Transport, request: Request, model: type[T]) -> Page[T]:
        return cls(transport, request, model, transport.request(request))

    @property
    def has_more(self) -> bool:
        return self.next_cursor is not None

    def next_page(self) -> Page[T] | None:
        """The following page, or None on the last one."""
        params = dict(self._request.params or {})
        if self.next_cursor is None or params.get("cursor") == self.next_cursor:
            return None
        params["cursor"] = self.next_cursor
        return self.fetch(self._transport, replace(self._request, params=params), self._model)

    def pages(self) -> Iterator[Page[T]]:
        """This page, then each one after it."""
        page: Page[T] | None = self
        while page is not None:
            yield page
            page = page.next_page()

    def __iter__(self) -> Iterator[T]:
        for page in self.pages():
            for item in page.data:
                yield item

    def __repr__(self) -> str:
        return f"<{type(self).__name__} items={len(self.data)} has_more={self.has_more}>"
