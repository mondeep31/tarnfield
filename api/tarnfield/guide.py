"""Tarnfield's appetite guide 4.2 and authority table 2.0. Both are invented for this project."""

VERSION, AUTHORITY_VERSION = "4.2", "2.0"

MAX_VALUE = 50_000_000  # P-11
ROOF_MAX_YEARS = 20  # P-07
SPRINKLER_VALUE = 5_000_000  # P-09
LOSS_RUN_MAX_DAYS = 90  # L-04
LARGE_LOSS = 250_000  # L-06
HOOD_SERVICE_DAYS = 183  # P-08
MAX_ALCOHOL_SHARE = 30  # G-04, percent
DECLINE_MONTHS = 36  # U-05
COASTAL = ("Savannah GA", "Brunswick GA", "Charleston SC", "Myrtle Beach SC", "Wilmington NC")  # C-02
AUTHORITY = (("Underwriter", 25_000_000), ("Senior underwriter", 50_000_000))  # A-1

SECTIONS: dict[str, tuple[str, str]] = {
    "P-03": ("Ammonia refrigeration", "Cold storage and food plants that use anhydrous ammonia need a current process safety management plan in the file. Without one, refer. Ask for the date of the last mechanical integrity inspection and whether its recommendations are closed."),
    "P-05": ("Combustible dust", "Woodworking, milling and grain handling need a dust hazard analysis. Without one, refer."),
    "P-07": ("Roof age", "A building over 20 years old needs the year its roof was last replaced. Roofs over 20 years old are written at actual cash value."),
    "P-08": ("Cooking operations", "Commercial cooking needs a hood suppression system serviced within 6 months. Without one, decline."),
    "P-09": ("Sprinklers", "Buildings valued above $5,000,000 need full sprinkler protection. A lower-value building without sprinklers is acceptable."),
    "P-11": ("Total insured value", "Tarnfield writes up to $50,000,000 total insured value on one account. Above that, decline."),
    "C-02": ("Named storm", "Locations in coastal counties carry a separate named-storm deductible of at least 2 percent. Set it at quote."),
    "G-02": ("Truck terminals", "General liability for truck terminals excludes auto. Confirm that a commercial auto policy is in force with another insurer."),
    "G-04": ("Liquor", "Refer when alcohol is over 30 percent of receipts. The share of receipts must be given."),
    "L-04": ("Loss run age", "Loss runs must be valued within 90 days of the submission date."),
    "L-06": ("Large losses", "Any single loss over $250,000 incurred is referred to a senior underwriter, with the cause and what was done to prevent a repeat."),
    "U-02": ("Current business", "If the insured or an affiliate is already on the books, tell the underwriter on that account before quoting."),
    "U-05": ("Earlier declines", "If Tarnfield declined the insured, an affiliate, or an operation at the same premises in the last 36 months, refer. The file must show that the earlier reason has been resolved."),
    "U-07": ("Duplicate submissions", "If another broker has submitted the same insured for the same term, the first broker to submit is recognised until the insured signs a broker of record letter."),
    "A-1": ("Authority", "An underwriter may quote up to $25,000,000 total insured value. A senior underwriter may quote up to $50,000,000."),
}
