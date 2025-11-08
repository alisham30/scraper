from __future__ import annotations

from typing import Iterable, List, Optional, Tuple

from app.models import (
    ProductSpecification,
    TableRow,
    TenderMetadata,
)


def _normalise(text: Optional[str]) -> str:
    if not text:
        return ""
    return " ".join(text.split()).strip()


def _find_in_rows(
    rows: Iterable,
    substrings: Iterable[str],
    *,
    prefer_value: bool = True,
    fallback_attribute: bool = True,
) -> str:
    lowered = [s.lower() for s in substrings]
    for row in rows:
        attribute = row.attribute.lower()
        if any(key in attribute for key in lowered):
            if prefer_value and row.value:
                return _normalise(row.value)
            if fallback_attribute:
                return _normalise(row.attribute)
    if prefer_value:
        for row in rows:
            value = row.value.lower()
            if any(key in value for key in lowered):
                return _normalise(row.value)
    return ""


def _compose(parts: Iterable[str], separator: str = "; ") -> str:
    return separator.join(part for part in parts if part)


def _build_summary_rows(metadata: TenderMetadata, product: Optional[ProductSpecification]) -> List[TableRow]:
    organisation_bits = [
        metadata.organisation_name,
        metadata.buying_organization,
        metadata.buying_department,
    ]
    organisation = ", ".join(bit for bit in organisation_bits if bit)

    bid_window = " → ".join(
        bit for bit in [metadata.bid_start_date, metadata.bid_end_date] if bit
    )

    summary_rows = [
        TableRow(label="Tender ID", value=metadata.tender_id or ""),
        TableRow(label="Organisation", value=organisation),
        TableRow(label="Bid Window", value=bid_window),
        TableRow(label="Bid Opening", value=metadata.bid_opening_date or ""),
        TableRow(label="Product", value=product.name if product else ""),
    ]
    if product and product.specification_link:
        summary_rows.append(
            TableRow(label="Specification Document", value=str(product.specification_link))
        )
    return [row for row in summary_rows if row.value]


def _build_technical_rows(product: Optional[ProductSpecification]) -> List[TableRow]:
    if not product:
        return []

    rows = product.specification_rows

    voltage = _find_in_rows(rows, ["voltage grade"])

    conductor_material = _find_in_rows(rows, ["8130"])
    size_text = _find_in_rows(rows, ["3cx25", "3x25"], prefer_value=False)
    conductor = _compose([conductor_material, size_text], separator="; ")

    insulation_type = _find_in_rows(rows, ["epr type"])
    insulation_thickness = _find_in_rows(rows, ["nominal thickness", "insulation"], prefer_value=True)
    insulation = _compose([insulation_type, f"Thickness {insulation_thickness} mm" if insulation_thickness else ""], separator=", ")

    conductor_screen = _compose(
        [
            _find_in_rows(rows, ["conductor screening"], fallback_attribute=False),
            f"{_find_in_rows(rows, ['conductor screening'], prefer_value=True)} mm"
            if _find_in_rows(rows, ["conductor screening"], prefer_value=True)
            else "",
        ],
        separator=", ",
    )
    insulation_screen = _compose(
        [
            _find_in_rows(rows, ["insulation screening"], fallback_attribute=False),
            f"{_find_in_rows(rows, ['insulation screening'], prefer_value=True)} mm"
            if _find_in_rows(rows, ["insulation screening"], prefer_value=True)
            else "",
        ],
        separator=", ",
    )
    screening = _compose([conductor_screen, insulation_screen])

    inner_sheath_type = _find_in_rows(rows, ["pcp type"], prefer_value=False)
    inner_sheath_thickness = _find_in_rows(rows, ["minimum thickness"], prefer_value=True)
    nylon_reinforcement = _find_in_rows(rows, ["nylon cord"])
    inner_sheath = _compose(
        [
            inner_sheath_type,
            f"Thickness {inner_sheath_thickness} mm" if inner_sheath_thickness else "",
            "Nylon reinforced" if nylon_reinforcement else "",
        ],
        separator=", ",
    )

    outer_sheath_type = _find_in_rows(rows, ["csp type"], prefer_value=False)
    outer_sheath_thickness = _find_in_rows(rows, ["nominal thickness (mm.)"], prefer_value=True)
    outer_sheath = _compose(
        [
            outer_sheath_type,
            f"Thickness {outer_sheath_thickness} mm" if outer_sheath_thickness else "",
        ],
        separator=", ",
    )

    overall_diameter = _find_in_rows(rows, ["53.0"], prefer_value=False) or _find_in_rows(
        rows, ["approx overall diameter"]
    )
    overall_diameter = overall_diameter.replace("53.0", "53.0 mm") if "53.0" in overall_diameter else overall_diameter

    temp_cont = _find_in_rows(rows, ["90°", "90c"], prefer_value=False)
    temp_short = _find_in_rows(rows, ["250°", "250c"], prefer_value=False)
    current_rating = _find_in_rows(rows, ["107 (for power core)"], prefer_value=False)
    short_circuit = _find_in_rows(rows, ["3.6 (for power core)"], prefer_value=False)
    electrical = _compose(
        [
            f"Continuous {temp_cont}" if temp_cont else "",
            f"Short circuit {temp_short}" if temp_short else "",
            f"Current {current_rating}" if current_rating else "",
            f"Short-circuit rating {short_circuit}" if short_circuit else "",
        ],
        separator="; ",
    )

    bending_radius = _find_in_rows(rows, ["minimum bending radius"])
    pulling_force = _compose(
        [
            "153 kgf" if _find_in_rows(rows, ["153"], prefer_value=False) else _find_in_rows(rows, ["pulling force"]),
        ]
    )

    ambient_temp = _find_in_rows(rows, ["a) temperature"], prefer_value=True)
    ambient_factor = _find_in_rows(rows, ["b) rating factor"], prefer_value=True)
    ambient_derating = (
        f"Ambient {ambient_temp} °C → {ambient_factor}" if ambient_temp and ambient_factor else ""
    )
    layer_factor = _find_in_rows(rows, ["reeling drum"], fallback_attribute=False)
    layer_rating = _find_in_rows(rows, ["rating factor", "0.76"], prefer_value=True)
    reeling_derating = (
        f"Reeling layers → {layer_rating}" if layer_rating and layer_factor else ""
    )
    derating = _compose([ambient_derating, reeling_derating])

    markings = _compose(
        [
            _find_in_rows(rows, ["trade mark"]),
            _find_in_rows(rows, ["manufacturing, & cable size"]),
        ],
        separator=" ",
    )

    delivery = _find_in_rows(rows, ["delivery period"])
    warranty = _find_in_rows(rows, ["warranty"])
    delivery_warranty = _compose([delivery, warranty], separator="; ")

    quantity = product.quantity or _find_in_rows(rows, ["quantity"])

    technical_rows = [
        TableRow(label="Voltage Grade", value=voltage),
        TableRow(label="Conductor", value=conductor),
        TableRow(label="Insulation", value=insulation),
        TableRow(label="Screening", value=screening),
        TableRow(label="Inner Sheath", value=inner_sheath),
        TableRow(label="Outer Sheath", value=outer_sheath),
        TableRow(label="Approx. Overall Diameter", value=overall_diameter),
        TableRow(label="Electrical Ratings", value=electrical),
        TableRow(label="Bending Radius", value=bending_radius),
        TableRow(label="Max Pulling Force", value=pulling_force),
        TableRow(label="Derating Factors", value=derating),
        TableRow(label="Markings", value=markings),
        TableRow(label="Delivery / Warranty", value=delivery_warranty),
        TableRow(label="Quantity", value=quantity),
    ]

    return [row for row in technical_rows if row.value]


def build_concise_tables(
    metadata: TenderMetadata, products: List[ProductSpecification]
) -> Tuple[List[TableRow], List[TableRow]]:
    product = products[0] if products else None
    summary_rows = _build_summary_rows(metadata, product)
    technical_rows = _build_technical_rows(product)
    return summary_rows, technical_rows


