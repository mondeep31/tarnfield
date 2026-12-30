"""Prints a prepared submission in the terminal."""
from .contract import Prepared, Source


def where(sources: list[Source]) -> str:
    return "; ".join(dict.fromkeys(s.label for s in sources))


def print_report(p: Prepared) -> None:
    print(f"\n{p.id}  {p.insured}  ({p.business})  {p.broker}, {p.broker_contact}\n{p.finding}\n\nFacts")
    for f in p.facts:
        print(f"  {f.state:<11}{f.label:<34}{f.value}  [{where(f.sources)}]{'  ' + f.problem if f.problem else ''}")
    print("\nOpen items")
    for i in p.items:
        print(f"  {i.id}: {i.title}. {i.detail}\n      Ask: {i.ask}")
    print("\nFindings")
    for f in p.findings:
        print(f"  {'Quotes checked' if f.quotes_checked else 'NOT CHECKED: ' + f.problem}, link {f.link}, rules {', '.join(f.rules) or 'none'}\n    {f.headline}\n    {f.detail}\n      From: {where(f.sources)}\n      Ask: {f.ask}")
    print("\nRules")
    for r in p.rules:
        print(f"  {r.result:<9}{r.id:<6}{r.title}: {r.because}")
    print(f"\n{p.recommendation.summary}. Can be quoted by: {p.authority}")
    for r in p.recommendation.because:
        print(f"  {r.short}: {r.text}")
    print(f"\n{len(p.calls)} model calls, {sum(c.input_tokens for c in p.calls):,} tokens in, {sum(c.output_tokens for c in p.calls):,} out")
