"""What we ask the AI to read from each quote. None means "the quote doesn't say"."""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class QuoteLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # First on purpose: the AI copies the wording before it picks out the numbers.
    source_text: str = Field(description="The words in the quote this line came from, copied exactly")
    description: str = Field(description="Item as written in the quote")
    request_item: Optional[int] = Field(description="Number of the matching requested item, or null if none matches")
    quantity: Optional[float] = Field(description="Number of packs quoted, in the unit the price applies to")
    pack_size: Optional[int] = Field(
        description="Individual pieces, tablets or sachets in one priced pack. Multiply nested packs: a carton of 12 x 50 "
        "is 600. 1 if priced individually. Null only if the quote gives no pack size"
    )
    unit_price: Optional[float] = Field(description="Price for one pack")
    line_total: Optional[float] = Field(description="Line total exactly as printed, even if it looks wrong")
    shelf_life: Optional[str] = Field(description="Shelf life or expiry date as written")
    page: Optional[int] = Field(description="PDF page number, starting at 1")


class Quote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supplier_name: str
    quote_number: Optional[str]
    quote_date: Optional[str] = Field(description="YYYY-MM-DD")
    valid_until: Optional[str] = Field(description="YYYY-MM-DD")
    currency: Optional[str] = Field(description="Three-letter code, such as KES, USD or EUR")
    lines: list[QuoteLine]
    freight_cost: Optional[float] = Field(description="Separate freight or delivery charge. 0 only if stated as free or included")
    stated_total: Optional[float] = Field(description="Grand total exactly as printed, even if it looks wrong")
    delivery_days: Optional[int] = Field(description="Longest delivery time stated, in days")
    delivery_terms: Optional[str] = Field(description="Incoterm or delivery place as written")
    payment_terms: Optional[str]
    certifications: list[str] = Field(description="Quality certificates the quote mentions. Empty if none")
