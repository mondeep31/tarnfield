"""Works out the recommendation and its reasons from the rules. No model runs here."""
from . import guide
from .case import Case
from .contract import Item, Reason, Recommendation, Rule
from .rules import Gate
from .wording import a_role, count, dollars, join, millions, sentence

# Most important first. A decline always comes before a referral.
ORDER = ("E-01", "E-02", "P-08", "U-05", "L-06", "A-1", "P-03", "P-05", "G-04", "E-03", "U-07")
SMALL = ("No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine")


def reason(rule: Rule, case: Case) -> Reason:
    short, text = rule.title, f"{rule.because}."
    match rule.id:
        case "E-01":
            short = "business outside the guide" if rule.result == "decline" else "business not in the guide"
        case "E-02":
            short = "state outside the guide"
        case "E-03":
            short, text = "wood frame", f"{rule.because}. The guide refers these."
        case "P-08":
            short, text = "no hood suppression" if rule.result == "decline" else "hood suppression unclear", f"{rule.because}. Commercial cooking needs it."
        case "U-05":
            short, text = "earlier decline", f"{rule.because}. The file has to show that the reason was resolved."
        case "L-06":
            worst = max(case.lines, key=lambda x: x.incurred)
            short = f"{'open ' if worst.open else ''}{dollars(worst.incurred)} loss"
            text = f"{worst.description}, {worst.date:%B %Y}, is over {dollars(guide.LARGE_LOSS)}{' and still open' if worst.open else ''}."
        case "A-1":
            role, limit = next((r, n) for r, n in reversed(guide.AUTHORITY) if n < case.value.value)
            short, text = f"over {millions(limit)}", f"{millions(case.value.value)} is over the {millions(limit)} limit for {a_role(role)}."
        case "P-03":
            short = "no ammonia safety plan"
        case "P-05":
            short, text = "no dust hazard analysis", "The business makes combustible dust and there is no dust hazard analysis."
        case "G-04":
            short = "alcohol share of receipts"
    return Reason(short=short, text=text, rule=rule.id, sources=rule.sources)


def recommend(case: Case, gate: Gate, items: list[Item]) -> Recommendation:
    rank = {"decline": 0, "refer": 1}
    weigh = sorted((r for r in gate.rules if r.result in rank), key=lambda r: (rank[r.result], ORDER.index(r.id) if r.id in ORDER else len(ORDER)))
    if gate.action == "decline":  # Referring no longer matters once the guide says no.
        weigh = [r for r in weigh if r.result == "decline" and r.id != "A-1"]
    if weigh:
        summary = "Decline: outside the appetite guide" if gate.action == "decline" else f"Refer to {a_role(gate.authority)}"
        return Recommendation(action=gate.action, summary=summary, because=[reason(r, case) for r in weigh[:3]])
    because = [Reason(short="no rule against it", text="No rule calls for a referral or a decline.", rule=None, sources=[])]
    if items:
        because.append(Reason(short=count(len(items), "open item"), text=f"{count(len(items), 'item')} still to settle or accept: {join([i.title for i in items[:3]])}.", rule=None, sources=[]))
    return Recommendation(action="quote", summary="Quote once the open items are settled" if items else "Quote", because=because)


def headline(case: Case, gate: Gate, items: list[Item], because: list[Reason]) -> str:
    """The most important thing in one sentence."""
    by_id = {i.id: i for i in items}
    if gate.action == "decline":
        return because[0].text
    if earlier := next((r for r in because if r.rule == "U-05"), None):
        return earlier.text
    if extra := case.not_on_application():
        many = len(extra) > 1
        number = SMALL[len(extra)] if len(extra) < len(SMALL) else str(len(extra))
        return f"{number} location{'s' if many else ''} worth {millions(sum(x.total for x in extra))} {'are' if many else 'is'} on the schedule but not on the application."
    if "duplicate" in by_id:
        return "Two brokers have sent this insured for the same term."
    if "loss_runs" in by_id and by_id["loss_runs"].title == "No loss runs":
        return "There are no loss runs, so past claims are unknown."
    if gate.action == "refer":
        return because[0].text
    if items:
        return sentence(items[0].title) + "."
    return "Nothing in the file or in our records calls for a referral."
