"""
Orchestrates table formatting using available LLM providers.
"""

from __future__ import annotations

from html import escape
from typing import List

from app.models import ProductSpecification
from app.services import gemini_formatter, openai_formatter


def enrich_products_with_tables(products: List[ProductSpecification]) -> None:
    """
    Try to format product specification tables via OpenAI first, then Gemini.
    """
    if not products:
        return

    if openai_formatter.enrich_products_with_tables(products):
        return

    gemini_formatter.enrich_products_with_tables(products)


def build_summary_table_html(
    tender_id: str | None,
    bid_document_date: str | None,
    bid_start_date: str | None,
    bid_end_date: str | None,
    bid_opening_date: str | None,
    ministry: str | None,
    department: str | None,
    organisation: str | None,
    products: List[ProductSpecification],
) -> str:
    """
    Construct an HTML summary table covering tender metadata and product list.
    """
    product_names = ", ".join(
        escape(product.name) for product in products if product and product.name
    )
    product_links = [
        (
            product.name,
            product.specification_link,
        )
        for product in products
        if product.specification_link
    ]

    rows = [
        ("Tender ID", tender_id),
        ("Bid Document Date", bid_document_date),
        ("Bid Start Date", bid_start_date),
        ("Bid End Date", bid_end_date),
        ("Bid Opening Date", bid_opening_date),
        ("Ministry / State", ministry),
        ("Department", department),
        ("Organisation / Office", organisation),
        ("Products", product_names or None),
    ]

    rows_html = ""
    for label, value in rows:
        rows_html += (
            f"<tr><td>{escape(label)}</td><td>{escape(value) if value else ''}</td></tr>"
        )

    if product_links:
        links_html = "<ul>" + "".join(
            f'<li>{escape(name)}: <a href="{escape(str(link))}" target="_blank">{escape(str(link))}</a></li>'
            for name, link in product_links
        ) + "</ul>"
        rows_html += (
            "<tr><td>Specification Documents</td>"
            f"<td>{links_html}</td></tr>"
        )

    return (
        "<table>"
        "<thead><tr><th>Field</th><th>Value</th></tr></thead>"
        f"<tbody>{rows_html}</tbody>"
        "</table>"
    )


