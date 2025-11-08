from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tabulate import tabulate

# Ensure package imports work when executing this file directly.
CURRENT_DIR = Path(__file__).resolve().parent
PARENT_DIR = CURRENT_DIR.parent
if str(PARENT_DIR) not in sys.path:
    sys.path.insert(0, str(PARENT_DIR))

from app.services.tender_parser import extract_tender_details


def _format_summary_table(result) -> str:
    metadata = result.metadata
    fields = [
        ("Tender ID", metadata.tender_id),
        ("Bid Document Date", metadata.bid_document_date),
        ("Bid Start Date", metadata.bid_start_date),
        ("Bid End Date", metadata.bid_end_date),
        ("Bid Opening Date", metadata.bid_opening_date),
        ("Ministry / State", metadata.buying_organization),
        ("Department", metadata.buying_department),
        ("Organisation / Office", metadata.organisation_name),
    ]
    lines = [f"{label}: {value}" for label, value in fields if value]

    spec_links = [
        f"- {product.name}: {product.specification_link}"
        for product in result.products
        if product.specification_link
    ]
    if spec_links:
        lines.append("Specification Documents:")
        lines.extend(spec_links)

    return "\n".join(lines)


def _format_product_table(product) -> str:
    lines = []
    for row in product.specification_rows:
        attribute = (row.attribute or "").strip()
        value = (row.value or "").strip()
        if not attribute and not value:
            continue
        if value:
            lines.append(f"- {attribute}: {value}" if attribute else f"- {value}")
        else:
            lines.append(f"- {attribute}")
    if lines:
        return "\n".join(lines)
    if product.specification_raw_text:
        return product.specification_raw_text
    return "No structured data found; please review the specification document."


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Print tender summary and technical specification tables."
    )
    parser.add_argument(
        "pdf",
        type=Path,
        help="Path to the tender PDF file containing product specification links.",
    )
    args = parser.parse_args(argv)

    if not args.pdf.exists():
        parser.error(f"Tender PDF not found: {args.pdf}")

    result = extract_tender_details(args.pdf)

    print("=" * 80)
    print("TENDER SUMMARY")
    print("=" * 80)
    print(_format_summary_table(result))

    for product in result.products:
        print("\n" + "=" * 80)
        print(f"TECHNICAL SPECIFICATIONS — {product.name}")
        print("=" * 80)
        print(_format_product_table(product))

    return 0


if __name__ == "__main__":  # pragma: no cover - manual execution helper
    raise SystemExit(main())


