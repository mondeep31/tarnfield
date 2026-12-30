"""What the model is asked to return. Every value carries the words it came from."""
from typing import Literal

from pydantic import BaseModel, Field

Kind = Literal["application", "schedule", "loss_runs", "covering_note", "other"]


class SortedFile(BaseModel):
    file: str = Field(description="File name exactly as given")
    kind: Kind


class Sorting(BaseModel):
    files: list[SortedFile]


class Quoted(BaseModel):
    """A value and the exact words in the document that state it."""
    value: str | None = Field(description="Null when the document leaves it blank or never mentions it")
    quote: str | None = Field(description="Copied character for character, on one line of the document. For a blank answer, the question's own label")
    page: int = Field(description="Page number, starting at 1")


class Application(BaseModel):
    named_insured: Quoted
    fein: Quoted
    operations: Quoted
    effective_date: Quoted = Field(description="Value as YYYY-MM-DD")
    location_count: Quoted = Field(description="Value as digits only")
    total_insured_value: Quoted = Field(description="Value in dollars, digits only")
    ammonia_refrigeration: Quoted = Field(description="The refrigerant, if ammonia is used")
    process_safety_plan: Quoted = Field(description="The answer about a process safety management plan")


class ScheduleLayout(BaseModel):
    """Where things are in the spreadsheet. The model finds them; code reads the cells."""
    sheet: str
    address: str = Field(description="Column letter")
    occupancy: str
    year_built: str
    roof_year: str
    sprinklered: str
    building: str
    contents: str
    business_income: str
    total: str
    location_rows: list[int] = Field(description="Every row that is one insured location. Not headings, subtotals or totals")
    total_row: int | None = Field(description="The row with the grand total")
    cold_storage_rows: list[int] = Field(description="The location rows whose occupancy is refrigerated storage")


class Loss(BaseModel):
    date: str = Field(description="Date of loss as YYYY-MM-DD")
    description: str
    paid: int
    reserved: int
    open: bool
    quote: str = Field(description="The whole line for this loss, copied character for character")
    page: int


class YearPremium(BaseModel):
    year: int
    premium: int
    quote: str = Field(description="The whole line, copied character for character")
    page: int


class LossRuns(BaseModel):
    insured: Quoted
    valued: Quoted = Field(description="Valuation date as YYYY-MM-DD")
    losses: list[Loss] = Field(description="One entry per loss. Leave out years with no losses, and totals")
    premiums: list[YearPremium]


class CoveringNote(BaseModel):
    broker_contact: Quoted
    broker_firm: Quoted
    target_premium: Quoted = Field(description="Value in dollars, digits only")
    says_no_open_claims: Quoted = Field(description="Value 'yes' if the broker states that there are no open claims, otherwise null")
