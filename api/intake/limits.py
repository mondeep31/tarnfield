MB = 1024 * 1024

MAX_FILES = 10
MAX_FILE_BYTES = 10 * MB
MAX_TOTAL_BYTES = 25 * MB
MAX_PAGES = 60  # In the whole submission. Each page costs model tokens.

MAX_OUTPUT_FILES = 25  # After unpacking emails
MAX_TEXT = 300_000  # Characters in one file
MAX_CELLS = 20_000  # Filled cells in one workbook
MAX_GRID = 2_000_000  # Rows times columns that a reader would have to walk

MAX_ZIP_ENTRIES = 2_000
MAX_UNZIPPED = 60 * MB
MAX_ZIP_RATIO = 200

MAX_PIXELS = 50_000_000
LONGEST_SIDE = 3_500  # About 300 dots an inch on a letter page
SMALLEST_SIDE = 300

CHILD_SECONDS = 25
CHILD_MEMORY = 1024 * MB
CHILD_OUTPUT = 60 * MB
