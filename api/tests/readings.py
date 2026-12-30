"""Hand-written readings of the sample files, in the shape the model returns. The tests use them in place of a model."""
import json
from datetime import date
from pathlib import Path

from tarnfield.case import Case, Reading, assemble
from tarnfield.documents import Document, name_them, open_folder
from tarnfield.schema import Application, CoveringNote, Loss, LossRuns, Quoted, ScheduleLayout, Workbook, YearPremium

SCANNED = "Proposed effective date 3/1/ 2027\nTota1 insured value $6, 310,000\nSigned Dr. Adeyemi"  # Page 3 of TF-20421 as OCR might read it
SAMPLES = Path(__file__).parent.parent / "samples"


def q(value, quote, page=1):
    return Quoted(value=value, quote=quote, page=page)


BLANK = q(None, None)


def application(business, **given):
    return Application(business=business, **{name: given.get(name, BLANK) for name in Application.model_fields if name != "business"})


def note(contact, firm, quote, premium, premium_quote, no_open=BLANK):
    return CoveringNote(expiring_terms=BLANK, broker_contact=q(contact, quote), broker_firm=q(firm, quote), target_premium=q(premium, premium_quote), says_no_open_claims=no_open)


def losses(insured, valued, lines, premiums):
    """Each line is (date, description, paid, reserved, the whole printed line)."""
    return LossRuns(insured=insured, valued=valued, losses=[Loss(date=d, description=t, paid=p, reserved=r, open=" open" in quote.lower(), quote=quote, page=1) for d, t, p, r, quote in lines],
                    premiums=[YearPremium(year=int(p.split()[0]), premium=int(p.split()[1].strip("$").replace(",", "")), quote=p, page=1) for p in premiums])


def table(sheet, columns, rows, total_row, **more):
    """`columns` are the letters for address, occupancy, year built, roof, sprinklers, building, contents, income and total."""
    names = ("address", "occupancy", "year_built", "roof_year", "sprinklered", "building", "contents", "business_income", "total")
    return Workbook(tables=[ScheduleLayout(**{"sheet": sheet, "city": None, "state": None, "cold_storage_rows": [], "location_rows": rows, "total_row": total_row, **dict(zip(names, columns.split())), **more})])


def calloway():
    return {
        "application": application(
            "Refrigerated warehousing", named_insured=q("Calloway Cold Storage, Inc.", "NAMED INSURED Calloway Cold Storage, Inc.", 2), fein=q("00-4418207", "FEIN 00-4418207", 2),
            operations=q("Refrigerated and dry warehousing for food distributors", "Refrigerated and dry warehousing", 2), effective_date=q("2027-02-01", "PROPOSED EFFECTIVE DATE 02/01/2027", 2),
            location_count=q("5", "NUMBER OF LOCATIONS 5", 2), total_insured_value=q("41000000", "TOTAL INSURED VALUE $41,000,000", 2),
            ammonia_refrigeration=q("Ammonia", "REFRIGERANT USED Ammonia (anhydrous)", 2), process_safety_plan=q(None, "PROCESS SAFETY MANAGEMENT PLAN? (Y/N, ATTACH)", 2)),
        "schedule": table("SOV 2027", "B C E F G H I J K", [5, 6, 7, 8, 9, 11, 12], 13, cold_storage_rows=[5, 6, 7, 9]),
        "loss_runs": losses(q("Calloway Cold Storage Inc", "Insured: Calloway Cold Storage Inc"), q("2026-09-14", "Valued as of: 09/14/2026"), [
            ("2022-07-11", "Forklift damage to racking, Columbia", 18400, 0, "2022 07/11/2022 Forklift damage to racking, Columbia 18,400 0 Closed"),
            ("2023-02-02", "Water damage, burst pipe, Charlotte", 41750, 0, "2023 02/02/2023 Water damage, burst pipe, Charlotte 41,750 0 Closed"),
            ("2023-10-19", "Third-party injury, loading dock, Macon", 22500, 0, "2023 10/19/2023 Third-party injury, loading dock, Macon 22,500 0 Closed"),
            ("2024-03-08", "Ammonia release, stock spoilage, Macon", 287000, 125000, "2024 03/08/2024 Ammonia release, stock spoilage, Macon 287,000 125,000 OPEN"),
            ("2026-04-30", "Hail, roof units, Greenville", 22900, 0, "2026 04/30/2026 Hail, roof units, Greenville 22,900 0 Closed"),
        ], ["2022 188,000", "2023 196,000", "2024 211,000", "2025 229,000", "2026 242,000"]),
        "covering_note": note("Dev Lattimer", "Lattimer & Rowe", "From: Dev Lattimer, Lattimer & Rowe", "265000", "around $265,000 all in", q("yes", "No open claims.")),
    }


def bowling():
    return {
        "application": application(
            "Bowling centers", named_insured=q("Northgate Lanes", "Named insured Northgate Lanes"), fein=q("00-8155206", "FEIN 00-8155206"), operations=q("Bowling centers", "Bowling centers with snack bar and lounge"),
            effective_date=q("2027-01-15", "Policy effective date January 15, 2027"), location_count=q("3", "Number of locations 3"), total_insured_value=q("8760000", "Total insured value $8,760,000"),
            commercial_cooking=q("yes", "Commercial cooking [X] Yes   [ ] No"), hood_suppression=q("yes", "Hood suppression system at every cooking location [X] Yes   [ ] No"),
            hood_serviced=q("2026-11-09", "Date hood suppression last serviced November 9, 2026"), combustible_dust=q("no", "Combustible dust from woodworking, milling or grain [ ] Yes   [X] No"),
            sells_alcohol=q("yes", "Alcohol sold or served [X] Yes   [ ] No"), alcohol_receipts_share=q(None, "Alcohol receipts as a percentage of total receipts")),
        "schedule": table("Centers", "C E F G H I J K L", [5, 6, 7], 8),
        "loss_runs": losses(q("Northgate Lanes", "Insured Northgate Lanes"), q("2026-12-03", "Valuation date 12/3/2026"), [
            ("2022-11-19", "Customer slipped on lane approach, Gastonia", 14200, 0, "2022 11/19/2022 $0 $14,200 Closed Customer slipped on lane approach, Gastonia"),
            ("2024-04-27", "Ball return injured customer's hand, Dalton", 21600, 0, "2024 4/27/2024 $0 $21,600 Closed Ball return injured customer's hand, Dalton"),
            ("2025-08-08", "Fight between customers in lounge, Spartanburg", 38500, 0, "2025 8/8/2025 $0 $38,500 Closed Fight between customers in lounge, Spartanburg"),
        ], ["2022 $61,000", "2023 $63,400", "2024 $66,900", "2025 $72,300", "2026 $77,800"]),
        "covering_note": note("Sofia Marchetti", "Bayline Risk", "From: Sofia Marchetti, Bayline Risk", "82500", "Target premium is $82,500.", q("yes", "No open claims.")),
    }


def storage():
    return {
        "application": application(
            "Self storage", named_insured=q("Halden Self Storage", "NAMED INSURED Halden Self Storage"), fein=q("00-9014372", "FEDERAL TAX ID 00-9014372"), operations=q("Self storage", "Self storage, drive-up and climate controlled units"),
            effective_date=q("2027-01-10", "PROPOSED EFFECTIVE DATE 10-Jan-2027"), location_count=q("12", "NUMBER OF LOCATIONS 12"), total_insured_value=q("38050000", "TOTAL INSURED VALUE $38,050,000"),
            commercial_cooking=q("no", "COOKING ON PREMISES None"), sells_alcohol=q("no", "ALCOHOL SOLD OR SERVED No")),
        "schedule": table("Portfolio", "B E F G H J K L M", [5, 6, 7, 8, 9, 11, 12, 13, 14, 16, 17, 18], 20, city="C", state="D"),
        "loss_runs": losses(q("Halden Self Storage", "Insured: Halden Self Storage."), q("2026-09-22", "Losses valued as of: 2026-09-22"), [
            ("2022-06-14", "Hail, roof panels, Augusta", 64100, 0, "HS2201883 2022-06-14 Augusta Hail, roof panels 64,100 0 Closed"),
            ("2023-09-02", "Fire in unit 114, Chattanooga", 118700, 0, "HS2304420 2023-09-02 Chattanooga Fire in unit 114, tenant battery 118,700 0 Closed"),
            ("2024-02-21", "Burst pipe, Albany", 22350, 0, "HS2400712 2024-02-21 Albany Burst pipe, office 22,350 0 Closed"),
            ("2025-07-19", "Break-in, Macon", 9800, 0, "HS2503308 2025-07-19 Macon Break-in, 11 units 9,800 0 Closed"),
            ("2026-05-06", "Truck hit gate, Columbia", 17250, 0, "HS2602254 2026-05-06 Columbia Truck hit gate and keypad 17,250 0 Closed"),
        ], ["2022 205,000", "2023 214,000", "2024 226,500", "2025 238,000", "2026 251,000"]),
        "covering_note": note("Martin Oduya", "Corwin Partners", "Martin Oduya Corwin Partners", "262000", "Our client would move for $262,000."),
    }


def auto_parts():
    return {
        "application": application(
            "Auto parts wholesaler", named_insured=q("Quillan Auto Parts", "1. Named insured Quillan Auto Parts"), fein=q("00-7246615", "2. Federal employer ID 00-7246615"), operations=q("Wholesale distribution", "10. Describe your operations Wholesale distribution of auto parts to repair shops", 2),
            effective_date=q("2027-02-01", "9. Proposed effective date 2/1/2027"), location_count=q("4", "11. Number of locations 4", 2), total_insured_value=q("14190000", "12. Total insured value $14,190,000", 2)),
        "schedule": table("Locs", "A B G H I C D E F", [4, 5, 6, 7], 8),
        "covering_note": note("Colin Hale", "Hale Brokerage", "From: Colin Hale, Hale Brokerage", "88000", "Budget is $88,000."),
    }


def restaurants():
    return {
        "application": application(
            "Full-service restaurants", named_insured=q("Mercer Street Kitchens, LLC", "NAMED INSURED Mercer Street Kitchens, LLC"), fein=q("00-6603418", "FEIN 00-6603418"), operations=q("Full-service restaurants", "DESCRIPTION OF OPERATIONS Full-service restaurants"),
            effective_date=q("2027-01-20", "PROPOSED EFFECTIVE DATE 01/20/2027"), location_count=q("9", "NUMBER OF LOCATIONS 9"), total_insured_value=q("11875000", "TOTAL INSURED VALUE $11,875,000"),
            commercial_cooking=q("yes", "COOKING ON PREMISES? Yes, all sites.", 2), hood_suppression=q("no", "HOOD SUPPRESSION SYSTEM AT EVERY COOKING LOCATION? No", 2), hood_serviced=q("2026-10-06", "LAST SERVICE, OTHER SITES 10/06/2026", 2),
            sells_alcohol=q("yes", "ALCOHOL RECEIPTS, PERCENT OF TOTAL 18%", 2), alcohol_receipts_share=q("18", "ALCOHOL RECEIPTS, PERCENT OF TOTAL 18%", 2)),
        "schedule": table("SOV", "C G H I J K L M N", list(range(4, 13)), 13, city="D", state="E"),
        "loss_runs": losses(q("Mercer Street Kitchens, LLC", "Named insured: Mercer Street Kitchens, LLC"), q("2026-10-20", "Losses valued at: 10/20/26"), [
            ("2022-05-09", "Customer slip, Marietta", 12400, 0, "05/09/22 Closed 12,400 0 12,400 Customer slip, Marietta"),
            ("2023-09-17", "Food spoilage, power outage", 8150, 0, "09/17/23 Closed 8,150 0 8,150 Food spoilage, power outage"),
            ("2024-03-11", "Kitchen fire, fryer, Decatur", 96300, 0, "03/11/24 Closed 96,300 0 96,300 Kitchen fire, fryer, Decatur"),
            ("2025-07-26", "Customer fall, patio, Roswell", 3200, 10000, "07/26/25 Open 3,200 10,000 13,200 Customer fall, patio, Roswell"),
        ], ["2022 84,000", "2023 88,500", "2024 93,200", "2025 101,700", "2026 108,400"]),
        "covering_note": note("Dev Lattimer", "Lattimer & Rowe", "From: Dev Lattimer, Lattimer & Rowe", "104000", "Looking for $104,000."),
    }


def foundry():
    return {
        "application": application(
            "Metal foundry", named_insured=q("Brandt Precision Castings", "NAMED INSURED Brandt Precision Castings"), fein=q("00-3307721", "FEDERAL TAX ID 00-3307721"), operations=q("Gray and ductile iron castings", "Gray and ductile iron castings for pump and valve makers"),
            effective_date=q("2027-01-15", "PROPOSED EFFECTIVE DATE 15-Jan-2027"), location_count=q("3", "NUMBER OF LOCATIONS 3"), total_insured_value=q("22640000", "TOTAL INSURED VALUE $22,640,000"),
            commercial_cooking=q("no", "COOKING ON PREMISES None"), sells_alcohol=q("no", "ALCOHOL SOLD OR SERVED No")),
        "schedule": table("Locations", "B C E F D H I J K", [5, 6, 7], 9),
        "loss_runs": losses(q("Brandt Precision Castings", "Insured: Brandt Precision Castings"), q("2026-11-30", "Values as of: 30-Nov-2026"), [
            ("2025-06-18", "Molten iron spill, melt floor and cabling", 190400, 85000, "OC-25-04417 18-Jun-2025 Molten iron spill, melt floor and cabling, 900 Foundry Open 190,400 85,000 275,400"),
            ("2025-11-09", "Customer tooling damaged in handling", 9300, 0, "OC-25-07120 09-Nov-2025 Customer tooling damaged in handling Closed 9,300 0 9,300"),
            ("2026-03-02", "Crane hoist failure, machining", 14750, 0, "OC-26-01385 02-Mar-2026 Crane hoist failure, machining Closed 14,750 0 14,750"),
        ], ["2025 171,000", "2026 184,500"]),
        "covering_note": note("Priya Anand", "Corwin Partners", "From: Priya Anand, Corwin Partners", "198000", "Target is $198,000 for property and GL."),
    }


def millwork():
    return {
        "application": application(
            "Architectural millwork", named_insured=q("Tidewater Millwork Co.", "Named insured Tidewater Millwork Co."), fein=q("00-2874461", "FEIN 00-2874461"), operations=q("Architectural millwork", "Architectural millwork, moldings and doors"),
            effective_date=q("2027-02-01", "Policy effective date February 1, 2027"), location_count=q("3", "Number of locations 3"), total_insured_value=q("17420000", "Total insured value $17,420,000"),
            commercial_cooking=q("no", "Commercial cooking [ ] Yes   [X] No"), combustible_dust=q("yes", "Combustible dust from woodworking, milling or grain [X] Yes   [ ] No"), dust_hazard_analysis=q("yes", "Dust hazard analysis completed [X] Yes   [ ] No")),
        "schedule": table("Values 2-1-27", "B G C D E H I J K", [3, 4, 5], 6),
        "loss_runs": losses(q("Tidewater Millwork Co.", "Loss history for Tidewater Millwork Co."), q("2026-12-01", "All amounts valued as of December 1, 2026"), [
            ("2022-10-03", "Fire in dust collector duct, Wilmington", 48200, 0, "2022 October 3, 2022 Fire in dust collector duct, Wilmington $48,200 $0 Closed"),
            ("2024-08-06", "Wind damage to roof edge, Wilmington", 31900, 0, "2024 August 6, 2024 Wind damage to roof edge, Wilmington $31,900 $0 Closed"),
            ("2025-02-19", "Forklift struck customer truck, Florence", 7450, 0, "2025 February 19, 2025 Forklift struck customer truck, Florence $7,450 $0 Closed"),
        ], ["2022 $112,000", "2023 $118,500", "2024 $127,000", "2025 $134,000", "2026 $141,500"]),
        "covering_note": note("Sofia Marchetti", "Bayline Risk", "From: Sofia Marchetti, Bayline Risk", "146000", "would move for $146,000", q("yes", "There are no open claims.")),
    }


def dental():
    return {
        "application": application(
            "Dental offices", named_insured=q("Osprey Ridge Dental Group", "1. Named insured Osprey Ridge Dental Group"), fein=q("00-5120943", "2. Federal employer ID 00-5120943"), operations=q("General and pediatric dentistry", "9. Describe your operations General and pediatric dentistry, outpatient only", 2),
            effective_date=q("2027-03-01", "Proposed effective date 3/1/2027", 3), location_count=q("4", "10. Number of locations 4", 2), total_insured_value=q("6310000", "Total insured value $6,310,000", 3)),
        "schedule": table("Sheet1", "F G H I J B C D E", [2, 3, 4, 5], 6),
        "loss_runs": losses(q("Osprey Ridge Dental Group", "Insured: Osprey Ridge Dental Group"), q("2026-11-18", "Valuation date: November 18, 2026"), [
            ("2023-08-14", "Water line leak, Hendersonville", 11280, 0, "08/14/2023 Water line leak, Hendersonville 11,280 0 Closed"),
            ("2025-06-05", "Burglary, hand tools, Boone", 6940, 0, "06/05/2025 Burglary, hand tools, Boone 6,940 0 Closed"),
        ], ["2022 21,400", "2023 22,150", "2024 23,600", "2025 24,900", "2026 26,300"]),
        "covering_note": note("Colin Hale", "Hale Brokerage", "From: Colin Hale, Hale Brokerage", "27500", "Hoping for about $27,500."),
    }


# For each sample: its files by kind, and the reading.
FILES = {
    "TF-20418": ({"scan_0142.pdf": "application", "Calloway SOV 2027 v3 FINAL.xlsx": "schedule", "LossRun_CCS_5yr.pdf": "loss_runs", "email.txt": "covering_note"}, calloway),
    "TF-20398": ({"BR7_NorthgateLanes.pdf": "application", "NGL values.xlsx": "schedule", "Penhallow loss run - NORTHGATE LANES.pdf": "loss_runs", "Northgate email.txt": "covering_note"}, bowling),
    "TF-20402": ({"CP20 Halden.pdf": "application", "Portfolio_SOV_HSS.xlsx": "schedule", "HS_LR_20261214.pdf": "loss_runs", "Cover letter Halden.pdf": "covering_note"}, storage),
    "TF-20406": ({"Quillan application.pdf": "application", "property schedule draft2.xlsx": "schedule", "message.txt": "covering_note"}, auto_parts),
    "TF-20409": ({"MSK app + restaurant supp.pdf": "application", "MSK SOV Dec26 (2).xlsx": "schedule", "calderridge_lossrun_0099127.pdf": "loss_runs", "email.txt": "covering_note"}, restaurants),
    "TF-20411": ({"Brandt_CP20_signed.pdf": "application", "BPC property values.xlsx": "schedule", "Ostrander_claims_export.pdf": "loss_runs", "email.txt": "covering_note"}, foundry),
    "TF-20414": ({"BR7_Tidewater Millwork.pdf": "application", "Tidewater values 2-1-27.xlsx": "schedule", "TMC_BFC_loss history.pdf": "loss_runs", "covering email.txt": "covering_note"}, millwork),
    "TF-20421": ({"OspreyRidge_app_SIGNED_rescan.pdf": "application", "Copy of Osprey locations.xlsx": "schedule", "FM claims history 11-18.pdf": "loss_runs", "FW_ Osprey Ridge Dental.txt": "covering_note"}, dental),
}


def files(id: str) -> list[Document]:
    docs = open_folder(SAMPLES / id)
    for d in docs:
        d.kind = FILES[id][0].get(d.name, "other")
    name_them(docs)
    return docs


def readings(id: str, answers: dict | None = None) -> list[Reading]:
    answers = FILES[id][1]() if answers is None else answers
    return [Reading(d.kind, d, answers[d.kind]) for d in files(id) if d.kind in answers]


def case(id: str, answers: dict | None = None, extra: list[Reading] = [], scans_read_twice: bool = True) -> Case:
    found = readings(id, answers) + extra
    for r in found if scans_read_twice else []:
        r.doc.second_readings = {page: [SCANNED] for page in r.doc.scans}
    received = json.loads((SAMPLES / id / "submission.json").read_text())["received"]
    return assemble(id, date.fromisoformat(received), found)
