class Problem(Exception):
    """Why a file was refused, in words for the person who sent it."""


DAMAGED = "This file is damaged or incomplete. Open it on your computer, save it again and send the new copy."
PASSWORD = "This file is password-protected. Remove the password and send it again."
MACROS = "This file contains macros, which we can't accept. Save it as .xlsx or .docx and send it again."
UNKNOWN = "We can't accept this type of file. Send a PDF, Excel, CSV, Word, picture, email or text file."
EXPANDS = "We couldn't open this file safely. Save a new copy and send that."
TOO_MUCH = "This file is too large or complicated to open."
