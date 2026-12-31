"""What a broker's reply changed. Plain code compares two results, so nothing here is the model's opinion.

Findings are left out: the agent words them differently each time, so a difference would not mean that anything changed.
"""
from .contract import Change, Prepared, Source


def changes(before: Prepared, after: Prepared, new_files: set[str]) -> list[Change]:
    from_reply = lambda sources: [s for s in sources if s.file in new_files]  # noqa: E731
    out, was, now = [], before.recommendation, after.recommendation
    if was.summary != now.summary:
        out.append(Change(kind="recommendation", label="Recommendation", was=was.summary, now=now.summary, why=now.because[0].text if now.because else "", sources=now.because[0].sources if now.because else []))
    if before.authority != after.authority:
        out.append(Change(kind="authority", label="Can quote", was=before.authority or "Nobody", now=after.authority or "Nobody"))
    old_items, items = {i.id: i for i in before.items}, {i.id: i for i in after.items}
    out += [Change(kind="new", label="New open item", was=old_items[i.id].title if i.id in old_items else "", now=i.title, why=i.detail, sources=i.sources)
            for i in after.items if i.id not in old_items or old_items[i.id].title != i.title]
    out += [Change(kind="settled", label="Settled", was=i.title, now="") for i in before.items if i.id not in items]
    old_facts = {f.id: f.value for f in before.facts}
    # A value from the first files can be worded differently on a second reading. Only what the reply itself says counts.
    out += [Change(kind="answer", label=f.label, was=old_facts.get(f.id, "Not given"), now=f.value, sources=from_reply(f.sources))
            for f in after.facts if from_reply(f.sources) and f.value != old_facts.get(f.id, "Not given")]
    return out


def in_words(change: Change) -> str:
    """One line for the record."""
    match change.kind:
        case "settled":
            return f"Settled: {change.was}"
        case "new":
            return f"New open item: {change.now}"
    return f"{change.label}: {change.was} \u2192 {change.now}"
