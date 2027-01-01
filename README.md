# Tarnfield submissions

Tarnfield prepares commercial insurance submissions for an underwriter: it reads the broker's files, checks what it read, and looks for anything in past records that changes the picture. A person then decides to quote, decline or refer, and the record shows what they saw and why they decided.

Tarnfield Commercial Insurance is a fictional insurer. Every company, person, document, policy record and underwriting rule here is invented.

## Try it

Open https://tarnfield.mondeep.xyz. Sign in with the email and password you were given. Accounts are made on the server, so there is no sign-up page.

Use "Viewing as" at the top right to switch person. The whole path takes about two minutes.

1. As Ines Varga, underwriting assistant, look at the list. Mercer Street Kitchens is first because it is outside the guide, so nobody should spend time on it. Osprey Ridge is next because nothing is missing, so the broker can have an answer today. Then open Calloway Cold Storage. The schedule says $48.2M and the application says $41.0M. Click a figure to see where it came from.
2. Open the first row under "Found by the AI agent", about the Macon site. The broker says a 2024 loss has "all been dealt with". Tarnfield's own records say otherwise.
3. Choose "Review email to broker" and send it. Nothing leaves the app. Then pass the file on. The button names Helen Strand, because an earlier decline and the value both need someone senior.
4. As Helen Strand, senior underwriter with a $50M limit, decide. She has to accept each open item before she can quote.
5. Smaller files with nothing against the guide go to Marcus Oyelaran, an underwriter with a $10M limit. Pass Osprey Ridge on as Ines, then quote it as Marcus. Anything larger goes to Renata Falk, the Chief Underwriting Officer.
6. As Tomasz Reid, compliance, open the record. He can read everything and change nothing. "Check for changes" shows whether any entry was edited, and "See an example of a change" shows what that looks like.

To see a broker's reply change a recommendation, open Quillan Auto Parts as Ines, choose "Add broker's reply" and use the example. It takes one model run, up to a minute.

"New submission" on the first page takes your own files, or one of six examples; [docs/examples.md](docs/examples.md) says what each should lead to. Use invented data. "Reset sample data" in the footer puts everything back. Each sign-in has a private copy, even on a shared account, so nobody sees your changes. Signing out ends that copy.

## How it works

```mermaid
flowchart LR
  A[Broker files] --> B[Model reads]
  B --> C[Code checks quotes and sums]
  C --> D[Code applies the rules]
  D --> E[Agent follows leads]
  E --> F[Code checks its quotes]
  F --> G[Person decides]
  G --> H[(Record)]
```

| Who | Does what | Why |
|---|---|---|
| Model | Sorts the files and reads each one, with a quote or a cell reference | Every broker lays documents out differently |
| Code | Finds each quote on the page, redoes the sums, compares documents, applies the appetite guide | The same reading always gives the same answer, and it can be tested |
| Agent | Searches past submissions and policies, opens what looks relevant, reports what it finds | Nobody can write down in advance which lead matters |
| Person | Corrects facts, sends the email, accepts open items, decides | They hold the authority and answer for the decision |

The agent has four tools and all of them only read. It can't send an email, change a file or record a decision.

The model is Claude Opus 5.6. The web app is Next.js and only shows things. The rules, the record and the queue of files to prepare live in a Python API with Postgres. A separate worker runs the agents, and only it holds the model key.

## What Tarnfield told us

- Files are worked oldest first. Keying one in takes about 45 minutes, and about three in ten turn out to be outside the appetite guide, usually after that work is done.
- A wrong insured value is the most serious mistake, because the price depends on it. When the form and the schedule differ, they ask the broker.
- The guide covers industries, building types and states. Underwriters can quote up to $10M and senior underwriters up to $50M. Larger accounts go to the Chief Underwriting Officer. Any exception to the guide is referred, whatever its size.
- Auditors pick files at random and ask what was known at the time and why the decision was made.
- Underwriters gave up on an earlier reading tool because they couldn't see where a figure came from.
- Success means a same-day first answer for complete submissions, and underwriters spending their time on business Tarnfield wants.

They asked what we would assume about the rest:

| Question | What we assumed | What the app does |
|---|---|---|
| What slows assistants down most? | Keying files that were never going to be accepted | Files outside the guide come first in the list, marked, before anyone keys them. Complete files come next |
| What goes wrong with insured values? | Locations missing from the form, old totals left in a spreadsheet, and amounts in thousands | Code adds up the schedule again, compares it with the form and drafts the question to the broker |
| Where are the gaps in today's notes? | They say what was decided, but not what was known or what was missing | The record keeps every fact with its source, the open items, the recommendation and the reason in the person's own words |
| How does the assistant's job change? | Less typing, and more checking and talking to brokers | An assistant still checks each file, corrects it and sends the email |

## Assumptions

- Files arrive as PDFs, scans, photos, Excel, CSV, Word, text and saved emails. Anything else is refused with a reason, and so are damaged, locked and macro files. The type is decided by content, not by name.
- A scanned page is read twice, by the model and by Tesseract. A value they disagree on goes to a person.
- A full submission has an application, a schedule of values, loss runs and a covering note. A missing one becomes an open item, not a failure.
- Going against the guide takes a senior underwriter or the Chief Underwriting Officer, who must record it as an exception.
- The limits are Tarnfield's. The lists of industries, building types and states are ours: Alabama, Georgia, the Carolinas and Tennessee, with wood frame buildings referred. One location in another state is referred, and an account with every location elsewhere is a decline.
- When an assistant passes a file on, it goes straight to the first person who can quote it. That is not a decision, and the record says why it went to them. A file the guide turns down goes to an underwriter, because any underwriter can decline. An underwriter can still refer a file by choice.
- A business the guide doesn't mention is referred, never declined. Building types are read only from spreadsheets. Otherwise the rule asks a person to check them.
- "Same day" means within 8 hours of arriving, for files that are complete or outside the guide. Other files are late after 24 hours. Nights and weekends are not taken out.
- Files outside the guide come last in an underwriter's list, so their time goes to the others first.
- A later answer from the broker fills a gap. If it contradicts something already on file, a person decides which is right.
- When two documents disagree on total value, the rules use the higher one.
- The appetite guide is version 4.3 and the authority table is version 3.0. A real guide would be longer.
- Past policies and submissions come from a small stand-in file, not a real policy system.

## What is left out

- Pricing. That needs Tarnfield's rates and an actuary, and a made-up price would be worse than none.
- Live email. A demo should not be able to write to a real broker.
- Single sign-on. It depends on the company's identity provider.
- Collecting replies from an inbox. An assistant adds a broker's reply by hand. In a typed message, the app reads only alcohol's share of receipts, kitchen fire suppression and dust analysis. Other answers need the document, or a person to correct the fact.
- A virus scanner. Uploads are opened in a separate, limited process and rebuilt, but not scanned.
- A real policy system. Nothing is written to one yet. The lookups sit behind a few read-only tools, so a real one can replace the stand-in there.

## How accuracy is measured

Each sample has an answer key: the facts, the open items, the right action, and any past record a finding must cite. The evaluation compares a real run with that key.

| Measured 30 December 2026, one run each | Facts right | Wrong value shown as checked | Recommendation right |
|---|---|---|---|
| 8 sample submissions | 108 of 108 | 0 | 8 of 8 |
| 9 uploads: scans, photos, Word, CSV, old Excel, email, two unfamiliar layouts | 119 of 123 | 0 | 9 of 9 |

Two more uploads, a menu and a holiday picture, were refused as they should be. The samples were in view while the system was built, so the second row is the fairer one. Its first run scored 118 of 123 and showed that a schedule in thousands of dollars was read at face value. That was fixed and the set was run again, so it is no longer a blind test. The four facts still wrong were left for a person or marked as missing. The scans and photos are simulated.

On 1 January 2027 the guide changed to match Tarnfield's limits. Quillan's values were lowered and it was prepared again. For the other seven samples the new rules were applied to the same readings. All eight still match their answer keys. The uploads have not been run again.

Repeat runs of one sample, Calloway, found the 2024 decline and gave the same recommendation every time, though the wording and number of findings vary. Invented files don't prove accuracy on real ones. The next real test is past Tarnfield submissions, marked by underwriters.

## Security and data

- Nothing but the sign-in page opens without an account. Passwords are kept as salted scrypt hashes, and repeated guesses from one address are stopped. Switching person is not a login. You can act as anyone inside your own copy, so names in the record prove nothing until each person has an account of their own.
- The app can add to the record but has no permission to change or delete it. Each entry carries a fingerprint of the one before, so a change made some other way shows. Someone with full control of the server could still rebuild it, which is why the newest fingerprint is also written to a log.
- Uploaded files are deleted after 7 days without a visit. The record of what was read and decided stays.
- "The sources are confirmed" means code found the quoted words in the source. It doesn't mean the conclusion is right.
- Text inside documents is treated as information, never as instructions. The limited tools matter more than that rule, because a model can still be fooled.
- Files are sent to Anthropic. Claude Opus 5.6 [requires 30-day data retention](https://platform.claude.com/docs/en/models/opus-5-6/overview) unless an organisation qualifies for zero retention.

More detail: [cost and return](docs/roi.md) and [compliance](docs/compliance.md).

## Run it

You need [uv](https://docs.astral.sh/uv/), Node.js, pnpm and an Anthropic API key.

You also need Postgres 18 installed, and Tesseract if you want scans confirmed.

Start the API on port 8100, with a worker and a throwaway database:

    cd api
    uv sync
    cp .env.example .env     # add ANTHROPIC_API_KEY
    uv run --env-file .env python -m server.local

The saved samples open without calling the model. Preparing a file calls it and costs about 25 cents. `uv run pytest` runs the tests, which never call it.

Start the web app, which looks for the API on port 8100 unless `API_URL` says otherwise:

    cd web
    pnpm install
    pnpm dev

To run it on a server, see [deploy](deploy/README.md).

## License

All rights reserved. You may read this code, and run it on your own computer to evaluate it. Any other use needs written permission. See [LICENSE](LICENSE).
