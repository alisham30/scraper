

"""
Helpers to post-process tender specifications using Google Gemini.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Dict, Iterable, List

import google.generativeai as genai
from pydantic import ValidationError

from app.models import ProductSpecification

LOGGER = logging.getLogger(__name__)

_CONFIGURED_MODEL_NAME = None
_CANDIDATE_MODELS = [
    "gemini-1.5-flash-latest",
    "gemini-1.5-flash",
    "gemini-1.5-flash-001",
    "models/gemini-1.5-flash-latest",
    "models/gemini-1.5-flash",
]


def _configure_if_needed() -> bool:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        LOGGER.warning("GEMINI_API_KEY environment variable is not set; skipping Gemini formatting.")
        return False
    try:
        genai.configure(api_key=api_key)
    except Exception as exc:  # pragma: no cover - depends on environment
        LOGGER.error("Failed to configure Gemini client: %s", exc)
        return False
    return True


def _resolve_model_name() -> str | None:
    global _CONFIGURED_MODEL_NAME
    if _CONFIGURED_MODEL_NAME:
        return _CONFIGURED_MODEL_NAME

    explicit = os.getenv("GEMINI_MODEL_NAME")
    model_candidates = [explicit] if explicit else []
    model_candidates.extend(_CANDIDATE_MODELS)

    # Filter out Nones and duplicates while preserving order
    seen = set()
    filtered = []
    for name in model_candidates:
        if not name or name in seen:
            continue
        filtered.append(name)
        seen.add(name)

    for candidate in filtered:
        try:
            genai.GenerativeModel(candidate)
            _CONFIGURED_MODEL_NAME = candidate
            return candidate
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("Model %s unavailable: %s", candidate, exc)

    LOGGER.error(
        "Unable to initialise any Gemini model. "
        "Set GEMINI_MODEL_NAME to a supported model (check your account for availability)."
    )
    return None


def _build_prompt_payload(products: Iterable[ProductSpecification]) -> str:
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


def _extract_tables_from_response(response_text: str) -> Dict[str, str]:
    """
    Expect the model to return JSON with structure:
    {
        "products": [
            {"name": "...", "table_html": "<table>...</table>"}
        ]
    }
    """
    try:
        cleaned = response_text.strip().strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].strip()
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        LOGGER.error("Gemini response was not valid JSON: %s", exc)
        return {}

    tables: Dict[str, str] = {}
    for product in payload.get("products", []):
        name = product.get("name")
        table_html = product.get("table_html")
        if isinstance(name, str) and isinstance(table_html, str):
            tables[name] = table_html
    return tables


def enrich_products_with_tables(products: List[ProductSpecification]) -> None:
    """
    Populate the `formatted_table_html` field for each product using Gemini output.

    On failure, this function leaves the products unchanged.
    """
    if not products:
        return
    if not _configure_if_needed():
        return

    prompt_payload = _build_prompt_payload(products)
    instructions = (
        "You will receive a JSON array describing tender products and their raw specification rows.\n"
        "For each product, produce an HTML table with a header row `<th>Attribute</th><th>Value</th>`.\n"
        "Fill missing values using the best interpretation of raw text if available, otherwise leave blank.\n"
        "Return ONLY JSON in the format:\n"
        '{"products": [{"name": "...", "table_html": "<table>...</table>"}]}.\n'
        "Do not include explanations or code fences."
    )

    model_name = _resolve_model_name()
    if not model_name:
        return

    try:
        model = genai.GenerativeModel(model_name)
        response = model.generate_content(
            [
                instructions,
                f"Products JSON:\n{prompt_payload}",
            ],
            safety_settings=[
                {"category": "HARM_CATEGORY_DANGEROUS", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUAL", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
            ],
        )
    except Exception as exc:  # pragma: no cover - depends on external API
        LOGGER.error("Gemini request failed: %s", exc)
        return

    response_text = getattr(response, "text", None)
    if not response_text:
        LOGGER.error("Gemini response missing text content.")
        return

    tables = _extract_tables_from_response(response_text)
    if not tables:
        LOGGER.warning("Gemini did not return any tables; leaving specifications unmodified.")
        return

    for product in products:
        table_html = tables.get(product.name)
        if table_html:
            product.formatted_table_html = table_html


