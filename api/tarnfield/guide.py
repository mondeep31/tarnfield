"""Tarnfield's appetite guide and authority table.

The client gave the limits in A-1, and said that the guide covers industries, building types and states. The detail is invented.
"""

VERSION, AUTHORITY_VERSION = "4.3", "3.0"

ROOF_MAX_YEARS = 20  # P-07
SPRINKLER_VALUE = 5_000_000  # P-09
LOSS_RUN_MAX_DAYS = 90  # L-04
LARGE_LOSS = 250_000  # L-06
HOOD_SERVICE_DAYS = 183  # P-08
MAX_ALCOHOL_SHARE = 30  # G-04, percent
DECLINE_MONTHS = 36  # U-05
COASTAL = ("Savannah GA", "Brunswick GA", "Charleston SC", "Myrtle Beach SC", "Wilmington NC")  # C-02
NO_LIMIT = 10**12
AUTHORITY = (("Underwriter", 10_000_000), ("Senior underwriter", 50_000_000), ("Chief Underwriting Officer", NO_LIMIT))  # A-1. Lowest first
STATES = {"AL": "Alabama", "GA": "Georgia", "NC": "North Carolina", "SC": "South Carolina", "TN": "Tennessee"}  # E-02

# E-01. Looked for in the insured's own description of the business, the second list first
ACCEPTED = (r"warehous|storage|distribut|wholesale|logistics", r"manufactur|fabricat|machin|casting|foundry|millwork|woodwork|furniture|packaging|printing|assembl", r"retail|shop|store|showroom|dealer",
            r"restaurant|cafe|cater|brewer|winer|vineyard|cellar|hotel|inn\b|bowling|theat|fitness|gym", r"office|dent|medic|clinic|veterinar|accounting|legal|consult|software|school|education", r"boat|marine|marina|hull|repair|bakery|food|farm supply|nursery")
NOT_ACCEPTED = {"fireworks or explosives": r"firework|explosiv|ammunition|pyrotechnic", "scrap or salvage": r"scrap|salvage|junk ?yard", "tire recycling": r"tire (recycl|storage|retread)|waste tire", "cannabis": r"cannabis|marijuana|dispensar",
                "night clubs": r"night ?club|strip club|adult entertainment", "vacant buildings": r"vacant", "oil and gas": r"oil (and|&) gas|refiner|petrochemical|drilling", "mining": r"\bmin(e|es|ing)\b|quarr"}

SECTIONS: dict[str, tuple[str, str]] = {
    "E-01": ("Industries", "Tarnfield insures warehousing, wholesale, light manufacturing, retail, restaurants and hospitality, offices, medical practices, and boat and equipment repair. It doesn't insure fireworks or explosives, scrap and salvage, tire recycling, cannabis, night clubs, vacant buildings, oil and gas, or mining. Refer any other business."),
    "E-02": ("States", "Tarnfield writes in Alabama, Georgia, North Carolina, South Carolina and Tennessee. Decline an account with every location elsewhere. Refer one with some locations elsewhere."),
    "E-03": ("Building types", "Fire resistive, noncombustible, masonry and joisted masonry buildings are accepted. Refer wood frame buildings."),
    "P-03": ("Ammonia refrigeration", "Cold storage and food plants that use anhydrous ammonia need a current process safety management plan in the file. Without one, refer. Ask for the date of the last mechanical integrity inspection and whether its recommendations are closed."),
    "P-05": ("Combustible dust", "Woodworking, milling and grain handling need a dust hazard analysis. Without one, refer."),
    "P-07": ("Roof age", "A building over 20 years old needs the year its roof was last replaced. Roofs over 20 years old are written at actual cash value."),
    "P-08": ("Cooking operations", "Commercial cooking needs a hood suppression system serviced within 6 months. Without one, decline."),
    "P-09": ("Sprinklers", "Buildings valued above $5,000,000 need full sprinkler protection. A lower-value building without sprinklers is acceptable."),
    "P-11": ("Total insured value", "Every account needs a total insured value, because the price and the authority to quote depend on it. Use the schedule of values, and ask the broker when the application differs."),
    "C-02": ("Named storm", "Locations in coastal counties carry a separate named-storm deductible of at least 2 percent. Set it at quote."),
    "G-02": ("Truck terminals", "General liability for truck terminals excludes auto. Confirm that a commercial auto policy is in force with another insurer."),
    "G-04": ("Liquor", "Refer when alcohol is over 30 percent of receipts. The share of receipts must be given."),
    "L-04": ("Loss run age", "Loss runs must be valued within 90 days of the submission date."),
    "L-06": ("Large losses", "Any single loss over $250,000 incurred is referred to a senior underwriter, with the cause and what was done to prevent a repeat."),
    "U-02": ("Current business", "If the insured or an affiliate is already on the books, tell the underwriter on that account before quoting."),
    "U-05": ("Earlier declines", "If Tarnfield declined the insured, an affiliate, or an operation at the same premises in the last 36 months, refer. The file must show that the earlier reason has been resolved."),
    "U-07": ("Duplicate submissions", "If another broker has submitted the same insured for the same term, the first broker to submit is recognised until the insured signs a broker of record letter."),
    "A-1": ("Authority", "An underwriter may quote up to $10,000,000 total insured value and a senior underwriter up to $50,000,000. Above that, the Chief Underwriting Officer decides. An exception to the guide is always referred, whatever its size."),
}
