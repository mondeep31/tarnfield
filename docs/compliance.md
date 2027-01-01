# For the Compliance lead

Tarnfield is a fictional insurer. The law below is real and was checked on 30 December 2026. This is not legal advice.

## What the record holds

For each submission: the files received, every fact read and where it came from, the open items, the rules and their versions, the findings, the recommendation, the model used, every correction, the broker email, and each decision with the person's name, role, reason and own words. It also says whether they agreed with the recommendation.

## If an auditor picks a file at random

They ask what was known at the time and why the decision was made. Open the record for that file. It shows what had arrived by then, what was still missing, which version of the guide applied, what was recommended, and the decision in the person's own words. A later reply or correction is added below it and never replaces it.

## How changes show up

Entries are added, never edited. Each carries a fingerprint calculated from its contents and the entry before it, so changing an old entry breaks every later link.

This makes quiet changes detectable, not impossible. Someone with full control of the database could rebuild the whole chain. So the newest fingerprint is also written to the server's log, and a command compares the two. A real deployment should keep that log on a separate system.

The app's own database account can add entries but can't change or delete them, and the database refuses edits to the record. The chain is checked each time someone opens a record.

"Check for changes" on the record page repeats that check in the reader's own browser. It can't show that entries were cut off the end; the server's log is for that. The page leaves out the fingerprints and file hashes to stay readable. An auditor can get them from `GET /api/submissions/ID/record`, and [the API notes](../api/server/README.md) give the method.

When a broker replies, the record adds the new files, who added them, and what the reply changed. The earlier recommendation stays in the record.

## How a person stays in charge

- The agent can only read. It has no tool to send, change or decide.
- Only an underwriter can quote, decline or refer, and must say why.
- Nobody can quote above their limit, or before accepting each open item.
- Any exception to the guide is referred to a senior underwriter, whatever its size. Above $50M only the Chief Underwriting Officer can quote.
- Quoting when the guide says to decline is recorded as an exception.
- "The sources are confirmed" means the quoted words are in the source. The underwriter still judges what they mean.

In this demo you choose who you are from a list, so names in the record prove nothing until each person has an account of their own.

## What regulators have said

The NAIC adopted its [model bulletin on insurers' use of AI](https://content.naic.org/sites/default/files/2023-12-4%252520Model%252520Bulletin_Adopted_0.pdf) on 4 December 2023. It asks insurers for a written AI program covering governance, risk controls, testing, record retention and outside vendors. It names underwriting, and says controls should reflect how far people are involved in the final decision. This product can supply evidence for that program. It isn't the program.

The [NAIC's status map](https://content.naic.org/sites/default/files/legal-adoption-map-ai-model-bulletin.pdf), dated 3 December 2026, lists 28 states, the District of Columbia and Puerto Rico as adopters.

| State | AI bulletin, per that map | Records and notices we found |
|---|---|---|
| NC | Adopted 18 Dec 2024 | Required records are kept [at least five years](https://www.law.cornell.edu/regulations/north-carolina/11-N-C-Admin-Code-19-0102). Examiners must have access to information on [commercial underwriting and declinations](https://www.law.cornell.edu/regulations/north-carolina/11-N-C-Admin-Code-19-0106) |
| SC | Adopted 24 Sep 2026 | Records of policies issued are kept [at least five years](https://www.scstatehouse.gov/code/t38c013.php) (38-13-120). A nonrenewal notice must give the [precise reason](https://www.scstatehouse.gov/code/t38c075.php) (38-75-740) |
| GA | Not listed | Commercial nonrenewal needs [45 days' notice](https://codes.findlaw.com/ga/title-33-insurance/ga-code-sect-33-24-47/). The law on explaining adverse decisions defines its transactions as [personal, not business, insurance](https://codes.findlaw.com/ga/title-33-insurance/ga-code-sect-33-39-3/) |
| TN | Not listed | Commercial nonrenewal needs [60 days' notice](https://codes.findlaw.com/tn/title-56-insurance/tn-code-sect-56-7-1805/) |

Our appetite guide also accepts Alabama, which we haven't researched.

The GA and TN links are to FindLaw copies from early 2024. The nonrenewal rules cover existing policies, not new submissions.

On loss runs, Tarnfield's 90-day limit is its own invented rule. We found no single standard. [Oregon](https://oregon.public.law/rules/oar_836-080-0800) requires loss runs supplied on request to be valued within the previous 90 days. [One insurer](https://help.coverwhale.com/knowledge/what-are-the-requirements-for-loss-runs-to-be-considered-valid) asks for 30 days.

## What Tarnfield's lawyers need to settle

1. How long to keep files on declined submissions. We found no period that clearly covers them in GA, SC or TN. In NC, the five-year rule and the examiner rule need reading together.
2. Whether a declined commercial applicant is owed a notice or reasons in each state. We found no clear duty, which doesn't mean there is none.
3. Whether to follow the NAIC bulletin in GA and TN anyway.
4. The Anthropic contract: audit rights, help with regulators, and data terms. Claude Opus 5.6 [requires 30-day retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) unless Tarnfield qualifies for zero retention.
5. How to test for unfair discrimination. We haven't tested for it.
