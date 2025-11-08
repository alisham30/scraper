from typing import List, Optional

from pydantic import BaseModel, Field, HttpUrl


class SpecificationRow(BaseModel):
    attribute: str = Field(..., description="Name of the specification attribute")
    value: str = Field(..., description="Value associated with the attribute")


class TableRow(BaseModel):
    label: str = Field(..., description="Row label for a concise table")
    value: str = Field(..., description="Row value for a concise table")


class ProductSpecification(BaseModel):
    name: str = Field(..., description="Product name as captured from the tender document")
    quantity: Optional[str] = Field(
        None, description="Quantity requirement extracted for the product if available"
    )
    specification_link: Optional[HttpUrl] = Field(
        None, description="Hyperlink to the technical specification PDF for the product"
    )
    specification_rows: List[SpecificationRow] = Field(
        default_factory=list,
        description="Structured technical specification rows parsed from the PDF",
    )
    specification_raw_text: Optional[str] = Field(
        None,
        description="Fallback raw technical specification text when structured parsing is not feasible",
    )
    parsing_notes: Optional[str] = Field(
        None, description="Any warnings or notes captured during parsing"
    )
    formatted_table_html: Optional[str] = Field(
        None, description="HTML table generated via Gemini for presenting the specification"
    )


class TenderMetadata(BaseModel):
    tender_id: Optional[str] = Field(None, description="Primary tender identifier")
    bid_start_date: Optional[str] = Field(None, description="Bid start date if supplied")
    bid_end_date: Optional[str] = Field(None, description="Bid closing date")
    bid_opening_date: Optional[str] = Field(None, description="Bid opening date")
    bid_document_date: Optional[str] = Field(None, description="Document dated value")
    buying_organization: Optional[str] = Field(
        None, description="Ministry or state issuing the tender"
    )
    buying_department: Optional[str] = Field(
        None, description="Department under the organisation"
    )
    organisation_name: Optional[str] = Field(
        None, description="Specific organisation or office name"
    )


class TenderExtractionResponse(BaseModel):
    metadata: TenderMetadata
    products: List[ProductSpecification] = Field(
        default_factory=list, description="List of products referenced in the tender"
    )
    summary_table_html: Optional[str] = Field(
        None,
        description="HTML table summarising tender-level metadata and product list",
    )
    concise_summary_rows: List[TableRow] = Field(
        default_factory=list,
        description="Key tender facts formatted as label/value rows for rendering concise tables",
    )
    concise_technical_rows: List[TableRow] = Field(
        default_factory=list,
        description="Key technical specification highlights formatted as label/value rows",
    )

