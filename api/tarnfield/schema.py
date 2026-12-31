"""What the model is asked to return. Every value carries the words it came from."""
from pydantic import BaseModel, Field

from .contract import DocKind


class SortedFile(BaseModel):
    file: str = Field(description="File name exactly as given")
    kind: DocKind = Field(description="What the file mainly is. 'other' for anything that is not one of the named documents, even if it is about insurance")
    also: list[DocKind] = Field(description="Other named documents bound into the same file, such as loss runs behind an application. Usually empty")


class Sorting(BaseModel):
    files: list[SortedFile]


class Quoted(BaseModel):
    """A value and the exact words in the document that state it."""
    value: str | None = Field(description="Null when the document leaves it blank or never mentions it")
    quote: str | None = Field(description="Copied character for character, on one line of the document. In a spreadsheet, include the cell references. For an answer on a form, include the question's label. For a blank answer, the label alone")
    page: int = Field(description="Page number, starting at 1")


class Application(BaseModel):
    business: str = Field(description="The kind of business in two to four words, such as 'Refrigerated warehousing'")
    named_insured: Quoted
    fein: Quoted
    operations: Quoted
    cover_requested: Quoted = Field(description="The lines of cover asked for, in the document's own words, such as 'Property, General Liability'")
    effective_date: Quoted = Field(description="Value as YYYY-MM-DD")
    location_count: Quoted = Field(description="Value as digits only")
    total_insured_value: Quoted = Field(description="Value in dollars, digits only")
    ammonia_refrigeration: Quoted = Field(description="The refrigerant, if ammonia is used. Otherwise null")
    process_safety_plan: Quoted = Field(description="The answer about a process safety management plan")
    commercial_cooking: Quoted = Field(description="Value 'yes' if the document shows that food is cooked on the premises, 'no' if it says there is none, otherwise null")
    hood_suppression: Quoted = Field(description="Value 'yes' if every cooking location has a fire suppression system over the cooking equipment, 'no' if any location lacks one, null if blank or not mentioned. An exhaust hood or hood cleaning is not suppression")
    hood_serviced: Quoted = Field(description="Date that system was last serviced, as YYYY-MM-DD")
    combustible_dust: Quoted = Field(description="Value 'yes' if the operations include woodworking, milling or grain handling, or the document says there is combustible dust. 'no' if it says there is none, otherwise null")
    dust_hazard_analysis: Quoted = Field(description="Value 'yes' or 'no': has a dust hazard analysis been done? Null if blank")
    sells_alcohol: Quoted = Field(description="Value 'yes' if alcohol is sold, 'no' if the document says it is not, otherwise null")
    alcohol_receipts_share: Quoted = Field(description="Alcohol's share of receipts as a percentage, digits only. Null if the document does not state the percentage itself")


class ScheduleLayout(BaseModel):
    """Where things are in the spreadsheet. The model finds them; code reads the cells."""
    sheet: str
    address: str = Field(description="Column letter of the street address")
    city: str | None = Field(description="Column letter, if the city has a column of its own. Otherwise null")
    state: str | None = Field(description="Column letter, if the state has a column of its own. Otherwise null")
    occupancy: str
    year_built: str | None = Field(description="Column letter, or null if there is no such column. The same goes for the others")
    roof_year: str | None
    sprinklered: str | None
    building: str
    contents: str | None
    business_income: str | None
    total: str | None = Field(description="Column of the row totals")
    location_rows: list[int] = Field(description="Every row that is one insured location. Not headings, subtotals or totals")
    total_row: int | None = Field(description="The row with the grand total")
    cold_storage_rows: list[int] = Field(description="The location rows whose occupancy is refrigerated storage")


class Workbook(BaseModel):
    tables: list[ScheduleLayout] = Field(description="One entry for each table that lists insured locations. Leave out summaries, other years and older copies of the same table")


class ScheduleRow(BaseModel):
    """One insured location in a printed table."""
    address: str = Field(description="Street, city and state as printed")
    occupancy: str
    year_built: int | None
    roof_year: int | None
    sprinklers: str | None = Field(description="Exactly as printed, null if blank")
    amounts: list[int] = Field(description="The building, contents and income amounts, in the order printed. Leave out the row's total")
    total: int | None = Field(description="The row's total, if one is printed")
    cold_storage: bool = Field(description="True when the occupancy is refrigerated storage")
    quote: str = Field(description="The whole row, copied character for character")
    page: int


class PrintedSchedule(BaseModel):
    """A schedule that is not a spreadsheet, so the figures have to be copied."""
    rows: list[ScheduleRow] = Field(description="One entry per insured location. Leave out subtotals and totals")
    total: Quoted = Field(description="The printed grand total in dollars, digits only. Null if none is printed")


class Loss(BaseModel):
    date: str = Field(description="Date of loss as YYYY-MM-DD")
    description: str
    paid: int
    expenses: int = Field(0, description="Expenses paid, when they have a column of their own. Otherwise 0")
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
    expiring_terms: Quoted = Field(description="What the note says about the current insurer or its renewal price, in the note's own words. Null if it says nothing")
    says_no_open_claims: Quoted = Field(description="Value 'yes' if the broker states outright that there are no open claims, otherwise null")


class BrokerReply(CoveringNote):
    """A later email. As well as what a covering note holds, it can answer in words what the application left blank."""
    hood_suppression: Quoted = Field(description="Value 'yes' if every cooking location has a fire suppression system over the cooking equipment, 'no' if any location lacks one, null if blank or not mentioned. An exhaust hood or hood cleaning is not suppression")
    hood_serviced: Quoted = Field(description="Date that system was last serviced, as YYYY-MM-DD")
    dust_hazard_analysis: Quoted = Field(description="Value 'yes' or 'no': has a dust hazard analysis been done? Null if blank")
    alcohol_receipts_share: Quoted = Field(description="Alcohol's share of receipts as a percentage, digits only. Null if the document does not state the percentage itself")
