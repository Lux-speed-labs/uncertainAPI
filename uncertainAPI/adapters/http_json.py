"""Deterministic HTTP/JSON source adapter.

This adapter is optional. Importing uncertainAPI core/runtime does not require
httpx; install `uncertainapi[http]` to use HTTPJSONAdapter.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger

from uncertainAPI.core.specs import SourceSpec
from uncertainAPI.core.types import CHECKPOINT_METADATA_KEY, ExecutionContext, RawPayload

if TYPE_CHECKING:
    import httpx


class HTTPJSONAdapter:
    """Fetch JSON over HTTP without browser or AI infrastructure."""

    source_types = frozenset({"http_json", "rest", "json"})

    def __init__(
        self,
        *,
        client: httpx.AsyncClient | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._client = client
        self._timeout = timeout

    def supports(self, source: SourceSpec) -> bool:
        return source.type.lower() in self.source_types

    async def fetch(self, source: SourceSpec, context: ExecutionContext) -> RawPayload:
        try:
            import httpx
        except ImportError as exc:
            raise ImportError(
                "HTTPJSONAdapter requires the optional HTTP dependency. "
                "Install with: pip install 'uncertainapi[http]'"
            ) from exc

        owns_client = self._client is None
        client = self._client or httpx.AsyncClient(timeout=self._timeout)
        try:
            response = await client.request(
                method=source.method,
                url=source.endpoint,
                headers=source.headers,
                params=source.params,
                json=source.body,
            )
            logger.info(
                f"{source.method} {source.endpoint} -> {response.status_code}",
                method=source.method,
                endpoint=source.endpoint,
                status_code=response.status_code,
            )
            response.raise_for_status()
            raw_body = response.text
            headers = dict(response.headers)
            checkpoint: dict[str, object] = {"headers": headers, "body": raw_body}
            for name in ("etag", "last-modified", "cache-control", "expires", "vary"):
                value = headers.get(name)
                if value is not None:
                    checkpoint[name] = value
            return RawPayload(
                data=response.json(),
                content_type=headers.get("content-type"),
                status_code=response.status_code,
                headers=headers,
                metadata={
                    "source_type": source.type,
                    CHECKPOINT_METADATA_KEY: checkpoint,
                },
            )
        finally:
            if owns_client:
                await client.aclose()
