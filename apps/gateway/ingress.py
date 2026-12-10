from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator


class PayloadTooLargeError(Exception):
    pass


class BodyReadTimeoutError(Exception):
    pass


async def read_stream_bounded(
    stream: AsyncIterator[bytes],
    *,
    max_bytes: int,
    chunk_timeout: float,
    total_timeout: float,
) -> bytes:
    """Read an async byte stream with strict byte ceiling and chunk/total timeouts.

    Aborts immediately as soon as cumulative bytes exceed `max_bytes` without
    buffering the rest of the stream.
    """
    buf = bytearray()
    deadline = time.monotonic() + total_timeout
    aiter = stream.__aiter__()

    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise BodyReadTimeoutError("total body read timeout exceeded")
        step_timeout = min(chunk_timeout, remaining)
        try:
            chunk = await asyncio.wait_for(aiter.__anext__(), timeout=step_timeout)
        except StopAsyncIteration:
            break
        except asyncio.TimeoutError as exc:
            raise BodyReadTimeoutError("body chunk read timed out") from exc

        if not chunk:
            continue
        if len(buf) + len(chunk) > max_bytes:
            raise PayloadTooLargeError("request body exceeded max_bytes")
        buf.extend(chunk)

    return bytes(buf)
