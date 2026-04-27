from __future__ import annotations

import json
from typing import Any, Awaitable, Callable

from jsonschema import Draft202012Validator

SUPPORTED_CITIES = [
    "臺南市",
    "新竹縣",
    "臺中市",
    "新北市",
    "雲林縣",
    "臺北市",
    "桃園市",
    "彰化縣",
    "南投縣",
    "基隆市",
    "高雄市",
    "花蓮縣",
    "屏東縣",
    "臺東縣",
    "苗栗縣",
    "澎湖縣",
    "金門縣",
    "連江縣",
    "宜蘭縣",
    "嘉義縣",
    "嘉義市",
    "新竹市",
]

ITINERARY_JSON_SCHEMA: dict[str, Any] = {
    "type": "array",
    "items": {
        "type": "object",
        "required": [
            "day",
            "type",
            "name",
            "description",
            "duration",
            "transport_suggestion",
        ],
        "properties": {
            "day": {"type": "integer", "minimum": 1},
            "type": {"type": "string", "enum": ["major", "sub"]},
            "name": {"type": "string", "minLength": 1},
            "description": {"type": "string", "minLength": 1},
            "duration": {"type": "integer", "minimum": 1},
            "transport_suggestion": {"type": "string", "minLength": 1},
        },
        "additionalProperties": True,
    },
}

_validator = Draft202012Validator(ITINERARY_JSON_SCHEMA)


def validate_itinerary_json(
    payload_text: str,
    *,
    require_non_empty: bool = True,
) -> tuple[bool, list[str], list[dict[str, Any]]]:
    """
    驗證行程 JSON 輸出是否符合 schema。

    回傳: (is_valid, error_messages, parsed_payload)
    """
    try:
        parsed = json.loads(payload_text)
    except json.JSONDecodeError as exc:
        return False, [f"輸出不是合法 JSON：{exc.msg}"], []

    if not isinstance(parsed, list):
        return False, ["輸出必須是 JSON array。"], []

    errors = sorted(_validator.iter_errors(parsed), key=lambda e: list(e.path))
    messages = []
    for err in errors:
        loc = "$"
        if err.path:
            loc = "$." + ".".join(str(x) for x in err.path)
        messages.append(f"{loc}: {err.message}")

    if require_non_empty and len(parsed) == 0:
        messages.append("當工具有資料時，不可輸出空陣列 []。")

    return len(messages) == 0, messages, parsed


def build_retry_feedback(errors: list[str]) -> str:
    """
    依驗證錯誤產生下一輪模型重試提示。
    """
    joined = "\n".join(f"- {msg}" for msg in errors[:20])
    return (
        "你的上一版輸出不符合規範，請只輸出合法 JSON array，並修正以下問題：\n"
        f"{joined}\n"
        "請不要輸出 Markdown、不要輸出解釋文字、不要輸出 code fence。"
    )


async def generate_itinerary_with_retry(
    generator: Callable[[str | None], Awaitable[str]],
    *,
    max_retries: int = 2,
    require_non_empty: bool = True,
) -> tuple[str, list[str]]:
    """
    以「生成 -> 驗證 -> 失敗重試」流程確保輸出可直接被程式消費。

    generator(feedback) 需回傳模型輸出的原始文字。
    """
    feedback: str | None = None
    errors: list[str] = []

    for _ in range(max(0, max_retries) + 1):
        output = await generator(feedback)
        ok, errors, _parsed = validate_itinerary_json(
            output,
            require_non_empty=require_non_empty,
        )
        if ok:
            return output, []
        feedback = build_retry_feedback(errors)

    return output, errors
