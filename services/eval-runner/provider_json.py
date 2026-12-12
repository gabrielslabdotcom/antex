"""Strict validation of OpenAI-compatible provider responses before tool use."""

from __future__ import annotations

from typing import Any


class ProviderResponseValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _walk_bounds(
    obj: Any,
    *,
    depth: int,
    max_depth: int,
    max_collection: int,
    max_string: int,
) -> None:
    if depth > max_depth:
        raise ProviderResponseValidationError("json_too_deep", f"JSON depth exceeds {max_depth}")
    if isinstance(obj, str):
        if len(obj) > max_string:
            raise ProviderResponseValidationError(
                "json_string_too_long", f"JSON string exceeds {max_string}"
            )
        return
    if isinstance(obj, dict):
        if len(obj) > max_collection:
            raise ProviderResponseValidationError(
                "json_collection_too_large", f"object size exceeds {max_collection}"
            )
        for k, v in obj.items():
            if not isinstance(k, str):
                raise ProviderResponseValidationError("invalid_json", "object keys must be strings")
            if len(k) > max_string:
                raise ProviderResponseValidationError(
                    "json_string_too_long", f"JSON key exceeds {max_string}"
                )
            _walk_bounds(
                v,
                depth=depth + 1,
                max_depth=max_depth,
                max_collection=max_collection,
                max_string=max_string,
            )
        return
    if isinstance(obj, list):
        if len(obj) > max_collection:
            raise ProviderResponseValidationError(
                "json_collection_too_large", f"array size exceeds {max_collection}"
            )
        for item in obj:
            _walk_bounds(
                item,
                depth=depth + 1,
                max_depth=max_depth,
                max_collection=max_collection,
                max_string=max_string,
            )


def validate_provider_chat_response(
    data: Any,
    *,
    max_depth: int = 8,
    max_collection: int = 256,
    max_string: int = 8192,
    max_tool_calls: int = 16,
) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ProviderResponseValidationError("invalid_structure", "top-level response must be object")
    _walk_bounds(
        data,
        depth=0,
        max_depth=max_depth,
        max_collection=max_collection,
        max_string=max_string,
    )
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ProviderResponseValidationError("invalid_structure", "choices must be a non-empty array")
    if len(choices) > max_collection:
        raise ProviderResponseValidationError("json_collection_too_large", "too many choices")
    choice0 = choices[0]
    if not isinstance(choice0, dict):
        raise ProviderResponseValidationError("invalid_structure", "choices[0] must be object")
    message = choice0.get("message")
    if not isinstance(message, dict):
        raise ProviderResponseValidationError("invalid_structure", "choices[0].message must be object")
    tool_calls = message.get("tool_calls")
    if tool_calls is None:
        return data
    if not isinstance(tool_calls, list):
        raise ProviderResponseValidationError("invalid_structure", "tool_calls must be an array")
    if len(tool_calls) > max_tool_calls:
        raise ProviderResponseValidationError(
            "too_many_tool_calls", f"tool_calls exceeds {max_tool_calls}"
        )
    for tc in tool_calls:
        if not isinstance(tc, dict):
            raise ProviderResponseValidationError("invalid_structure", "tool_call must be object")
        fn = tc.get("function")
        if not isinstance(fn, dict):
            raise ProviderResponseValidationError("invalid_structure", "tool_call.function required")
        if not isinstance(fn.get("name"), str) or not fn["name"]:
            raise ProviderResponseValidationError("invalid_structure", "function.name required")
        args = fn.get("arguments", "{}")
        if not isinstance(args, (str, dict)):
            raise ProviderResponseValidationError(
                "invalid_structure", "function.arguments must be string or object"
            )
    return data
