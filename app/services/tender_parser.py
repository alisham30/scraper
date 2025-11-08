"""
Core extraction routine for tender PDFs.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

import fitz
import requests

from app.models import ProductSpecification, TenderExtractionResponse, TenderMetadata
from app.services.spec_parser import parse_specification_pdf
from app.services.table_formatter import (
    enrich_products_with_tables,
    build_summary_table_html,
)


PRODUCT_NAME_KEYWORDS = ("item category", "product name", "item description")
SPEC_LINK_KEYWORDS = ("spec", "catalog", "technical", "item_specs")
PDF_EXTENSION = ".pdf"


@dataclass
class ProductAnchor:
    name: str
    quantity: Optional[str] = None
    spec_link: Optional[str] = None


def _normalise_text(text: str) -> str:
    return re.sub(r"[ \t]+", " ", text.strip())


def _extract_metadata(full_text: str) -> TenderMetadata:
    def search(pattern: str) -> Optional[str]:
        match = re.search(pattern, full_text, re.IGNORECASE)
        return match.group(1).strip() if match else None

    tender_id = search(r"Bid Number:\s*([A-Z0-9/_-]+)")
    bid_end = search(r"Bid End Date/Time\s*([0-9:\- ]+)")
    bid_open = search(r"Bid Opening\s*Date/Time\s*([0-9:\- ]+)")
    document_date = search(r"Dated:\s*([0-9\-]+)")
    start_date = search(r"Bid Start Date/Time\s*([0-9:\- ]+)") or document_date
    ministry = search(r"Ministry/State Name\s*(.+)")
    department = search(r"Department Name\s*(.+)")
    organisation = search(r"Organisation Name\s*(.+)")
    office = search(r"Office Name\s*(.+)")

    return TenderMetadata(
        tender_id=tender_id,
        bid_start_date=start_date,
        bid_end_date=bid_end,
        bid_opening_date=bid_open,
        bid_document_date=document_date,
        buying_organization=ministry,
        buying_department=department,
        organisation_name=organisation or office,
    )


def _extract_products(full_text: str) -> List[ProductAnchor]:
    lines = [_normalise_text(line) for line in full_text.splitlines()]
    lines = [line for line in lines if line]

    products: List[ProductAnchor] = []
    for idx, line in enumerate(lines):
        lower_line = line.lower()
        if any(keyword in lower_line for keyword in PRODUCT_NAME_KEYWORDS):
            # Heuristic: product name follows on next non-empty line.
            name = ""
            quantity = None

            for next_line in lines[idx + 1 :]:
                if any(keyword in next_line.lower() for keyword in PRODUCT_NAME_KEYWORDS):
                    break
                if name and re.match(r"^\d+$", next_line):
                    continue
                if not name:
                    name = next_line
                elif "quantity" in next_line.lower():
                    quantity_match = re.search(r"Quantity\s*:?([\w ./-]+)", next_line, re.IGNORECASE)
                    if quantity_match:
                        quantity = quantity_match.group(1).strip()
                else:
                    # Stop once we have consumed the immediate product name block.
                    break
            if name and all(name != product.name for product in products):
                products.append(ProductAnchor(name=name, quantity=quantity))
    return products


def _extract_spec_links(doc: fitz.Document) -> List[str]:
    urls: List[str] = []
    for page in doc:
        for link in page.get_links():
            uri = link.get("uri")
            if not uri or not uri.lower().endswith(PDF_EXTENSION):
                continue
            if any(keyword in uri.lower() for keyword in SPEC_LINK_KEYWORDS):
                urls.append(uri)
    # De-duplicate while maintaining order
    unique_urls = []
    seen = set()
    for url in urls:
        if url not in seen:
            unique_urls.append(url)
            seen.add(url)
    return unique_urls


def _download_file(url: str, directory: Path) -> Optional[Path]:
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
    except Exception:
        return None

    filename = url.split("/")[-1] or "spec.pdf"
    target_path = directory / filename
    target_path.write_bytes(response.content)
    return target_path


def extract_tender_details(pdf_path: Path) -> TenderExtractionResponse:
    with fitz.open(pdf_path) as doc:
        full_text = "\n".join(page.get_text("text") for page in doc)
        metadata = _extract_metadata(full_text)
        products = _extract_products(full_text)
        spec_links = _extract_spec_links(doc)

    for idx, product in enumerate(products):
        if idx < len(spec_links):
            product.spec_link = spec_links[idx]

    extracted_products: List[ProductSpecification] = []
    if products:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_dir_path = Path(tmp_dir)
            for product in products:
                spec_path = None
                if product.spec_link:
                    spec_path = _download_file(product.spec_link, tmp_dir_path)
                parsed: Optional[ProductSpecification] = None
                if spec_path:
                    parsed = parse_specification_pdf(
                        product_name=product.name,
                        pdf_path=spec_path,
                        specification_link=product.spec_link,
                        quantity=product.quantity,
                    )

                if not parsed:
                    parsed = ProductSpecification(
                        name=product.name,
                        quantity=product.quantity,
                        specification_link=product.spec_link,
                        specification_rows=[],
                        specification_raw_text=None,
                        parsing_notes="Technical specification document missing or unreachable.",
                    )
                extracted_products.append(parsed)
    enrich_products_with_tables(extracted_products)

    summary_html = build_summary_table_html(
        tender_id=metadata.tender_id,
        bid_document_date=metadata.bid_document_date,
        bid_start_date=metadata.bid_start_date,
        bid_end_date=metadata.bid_end_date,
        bid_opening_date=metadata.bid_opening_date,
        ministry=metadata.buying_organization,
        department=metadata.buying_department,
        organisation=metadata.organisation_name,
        products=extracted_products,
    )

    return TenderExtractionResponse(
        metadata=metadata,
        products=extracted_products,
        summary_table_html=summary_html,
    )


