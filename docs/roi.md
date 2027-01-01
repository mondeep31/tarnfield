# What it could save, and what we don't know

This is an estimate, not a result. Nobody at Tarnfield has been timed. Tarnfield is fictional, but the sums work the same way for a real insurer: replace our assumptions with yours.

## What Tarnfield told us

- About 1,200 new submissions a month.
- Nine underwriting assistants and 14 underwriters.
- First response takes three working days on average.
- Brokers send the same business to several insurers.
- Keying in a submission takes about 45 minutes.
- About three in ten turn out to be outside the appetite guide, usually after they have been keyed.

From that, each assistant handles about 133 submissions a month. Keying takes about 900 hours a month (1,200 × 45 minutes). About 270 of those hours go on the 360 submissions Tarnfield doesn't want.

## What we measured

Three runs of one sample, Calloway, took 30, 33 and 30 seconds. At [Anthropic's list price](https://platform.claude.com/docs/en/models/opus-5-6/overview) of $4 per million input tokens and $20 per million output tokens, they cost 23 to 24 cents each. Prompt caching changes that slightly. We use 25 cents. A longer file will cost more.

## What we assumed

Every number below is a guess to be replaced.

| | Assumption | Low | Base | High |
|---|---|---:|---:|---:|
| A | Assistant minutes saved per submission, after checking the agent's work | 10 | 20 | 30 |
| B | Share of submissions where it helps | 60% | 80% | 90% |
| C | Full cost of an assistant hour | $40 | $45 | $50 |
| D | Model cost per run | $0.50 | $0.25 | $0.25 |
| E | Runs per submission | 2 | 1.5 | 1 |
| F | Hosting and support per month | $3,000 | $2,000 | $1,000 |

## The estimate

| Per month | Low | Base | High |
|---|---:|---:|---:|
| Assistant hours freed: 1,200 × A × B ÷ 60 | 120 | 320 | 540 |
| Value of those hours: hours × C | $4,800 | $14,400 | $27,000 |
| Model cost: 1,200 × D × E | $1,200 | $450 | $300 |
| Hosting and support: F | $3,000 | $2,000 | $1,000 |
| Net value per month | $600 | $11,950 | $25,700 |
| Net value per year | $7,200 | $143,400 | $308,400 |

A quick check: at 140 working hours a month, nine assistants have 1,260 hours. Keying alone takes 900 of them, or 71%. The high case frees 43% of that time, which is a lot. The low case frees about 10%. The base case saves 20 of the 45 minutes, not all of them, because an assistant still checks each file and the policy system isn't connected yet.

The 270 hours are not added on top. They show where the first savings should come from: a file outside the guide can be passed on before anyone keys it. The app can only catch what the guide and the broker's files make plain, so it won't reach all 360.

Freed hours are only worth money if they are used, for example to answer brokers sooner. They are not automatically a budget cut.

## Response time

The run takes about half a minute, but that doesn't turn three days into half a minute. Most of the wait may be queues or slow broker replies, and we don't know the split.

| First response, in working days | Low | Base | High |
|---|---:|---:|---:|
| Target to test, not a forecast | 2.5 | 2 | 1 |

Tarnfield's goal is a same-day first answer for complete submissions. Those files are marked in the assistant's list, and turn late after 8 hours. For the rest, an email asking for what's missing could go out the day they arrive.

## What isn't counted

- New business won by answering sooner. It may be the largest benefit, but we have no win rate or premium figures. The sum is: extra accounts won × average premium × expected margin.
- Underwriter time.
- Losses avoided by catching something like Calloway's earlier decline.
- The one-off cost of connecting the policy system, email and sign-on. Divide that cost by the net monthly value to get the months to pay back. In the low case that could take years.

## How to replace the guesses

Time 50 submissions the current way. Run the agents beside the team for four weeks. Compare minutes per file, hours to first response, corrections per file and cost per run. A and B matter most, so measure those first.
