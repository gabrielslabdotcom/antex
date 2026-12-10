from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

DEFAULT_LIMIT = 50
MAX_LIMIT = 100
MAX_OFFSET = 10000
MAX_QUERY_VALUE_LEN = 128


class QueryValidationError(ValueError):
    pass


@dataclass(frozen=True)
class ListQuery:
    limit: int
    offset: int
    sort: str
    filters: dict[str, str]


def parse_list_query(
    raw: Mapping[str, str] | None,
    *,
    allowed_sort: tuple[str, ...] = ("id",),
    allowed_filters: tuple[str, ...] = (),
) -> ListQuery:
    params = dict(raw) if raw else {}
    for k, v in params.items():
        if len(str(k)) > 64 or len(str(v)) > MAX_QUERY_VALUE_LEN:
            raise QueryValidationError("query parameter exceeds maximum length")

    limit = DEFAULT_LIMIT
    if "limit" in params and params["limit"] != "":
        try:
            limit = int(params["limit"])
        except ValueError as exc:
            raise QueryValidationError("limit must be an integer") from exc
        if limit < 1 or limit > MAX_LIMIT:
            raise QueryValidationError(f"limit must be between 1 and {MAX_LIMIT}")

    offset = 0
    if "offset" in params and params["offset"] != "":
        try:
            offset = int(params["offset"])
        except ValueError as exc:
            raise QueryValidationError("offset must be an integer") from exc
        if offset < 0 or offset > MAX_OFFSET:
            raise QueryValidationError(f"offset must be between 0 and {MAX_OFFSET}")

    sort = params.get("sort", allowed_sort[0] if allowed_sort else "id") or "id"
    if sort not in allowed_sort:
        raise QueryValidationError(f"unsupported sort field: {sort}")

    filters: dict[str, str] = {}
    for fk in allowed_filters:
        if fk in params and params[fk] != "":
            filters[fk] = str(params[fk])

    return ListQuery(limit=limit, offset=offset, sort=sort, filters=filters)


def apply_list_query(items: list[dict[str, Any]], query: ListQuery) -> dict[str, Any]:
    filtered = items
    for fk, fv in query.filters.items():
        filtered = [it for it in filtered if str(it.get(fk, "")) == fv]

    ordered = sorted(filtered, key=lambda it: (str(it.get(query.sort, "")), str(it.get("id", ""))))
    total = len(ordered)
    page = ordered[query.offset : query.offset + query.limit]
    return {
        "items": page,
        "total": total,
        "limit": query.limit,
        "offset": query.offset,
    }
