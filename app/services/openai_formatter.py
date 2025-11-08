"""
Helpers to post-process tender specifications using the OpenAI API.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Iterable, List

from openai import OpenAI, OpenAIError

from app.models import ProductSpecification





LOGGER = logging.getLogger(__name__)

_CLIENT: OpenAI | None = None
_MODEL_NAME: str | None = None


def _init_client() -> bool:
    global _CLIENT, _MODEL_NAME
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        LOGGER.debug("OPENAI_API_KEY environment variable not set; skipping OpenAI formatting.")
        return False

    try:
        _CLIENT = OpenAI(api_key=api_key)
    except Exception as exc:  # pragma: no cover - runtime only
        LOGGER.error("Failed to initialise OpenAI client: %s", exc)
        return False

    _MODEL_NAME = os.getenv("OPENAI_MODEL_NAME", "gpt-4o-mini")
    return True


def _client_ready() -> bool:
    return _CLIENT is not None and _MODEL_NAME is not None


def _build_prompt(products: Iterable[ProductSpecification]) -> str:
    payload = []
    for product in products:
        payload.append(
            {
                "name": product.name,
                "quantity": product.quantity,
                "specification_rows": [
                    {"attribute": row.attribute, "value": row.value} for row in product.specification_rows
                ],
                "raw_text": product.specification_raw_text or "",
            }
        )
    return json.dumps(payload, ensure_ascii=False)


def _parse_response_text(text: str) -> dict[str, str]:
    """
    Expect JSON of the shape:
    {
        "products": [
            {"name": "...", "table_html": "<table>...</table>"}
        ]
    }
    """
    text = text.strip().strip("`")
    if text.startswith("json"):
        text = text[4:].strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        LOGGER.error("OpenAI response was not valid JSON: %s", exc)
        return {}

    tables: dict[str, str] = {}
    for product in payload.get("products", []):
        name = product.get("name")
        html = product.get("table_html")
        if isinstance(name, str) and isinstance(html, str):
            tables[name] = html
    return tables


def enrich_products_with_tables(products: List[ProductSpecification]) -> bool:
    """
    Attempt to populate `formatted_table_html` for each product using OpenAI.

    Returns True if tables were successfully generated, otherwise False.
    """
    if not products:
        return False

    if not _client_ready() and not _init_client():
        return False

    assert _CLIENT is not None and _MODEL_NAME is not None  # for type checking

    instructions = (
        "You are formatting tender specification data.\n"
        "Given JSON describing products and their specification rows, produce clean HTML tables.\n"
        "Each table must contain `<table>`, a header row with `Attribute` and `Value`, and body rows for each spec.\n"
        "Fill obvious missing values from the provided raw text where possible; otherwise leave blank.\n"
        "Return ONLY JSON with the schema "
        '`{"products": [{"name": "...", "table_html": "<table>...</table>"}]}`. '
        "Do not include code fences, markdown, or explanations."
    )

    prompt_payload = _build_prompt(products)

    try:
        response = _CLIENT.chat.completions.create(
            model=_MODEL_NAME,
            messages=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": f"Products JSON:\n{prompt_payload}"},
            ],
            response_format={"type": "json_object"},
            temperature=0.2,
        )
    except OpenAIError as exc:  # pragma: no cover - depends on remote API
        LOGGER.error("OpenAI request failed: %s", exc)
        return False
    except Exception as exc:  # pragma: no cover - defensive
        LOGGER.error("Unexpected error during OpenAI request: %s", exc)
        return False

    if not response.choices:
        LOGGER.error("OpenAI response missing choices content.")
        return False
    message = response.choices[0].message
    if not message or not getattr(message, "content", None):
        LOGGER.error("OpenAI response did not include message content.")
        return False

    tables = _parse_response_text(message.content)
    if not tables:
        LOGGER.warning("OpenAI did not return any table HTML; leaving specifications unchanged.")
        return False

    for product in products:
        html = tables.get(product.name)
        if html:
            product.formatted_table_html = html

    return True


