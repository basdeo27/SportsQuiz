"""Standalone private review for story drafts and visual briefs."""
import json
from html import escape


def card(row):
    fact = row["evidence"]
    kind = "Story" if row["category"] == "story" else "Image brief"
    flags = " · ".join(row["flags"] + row.get("checks", [])) or "Needs review"
    edit = row.get("edit")
    alternative = ""
    if edit:
        note = f'<aside>{escape(edit["note"])}</aside>' if edit["note"] else ""
        alternative = f"""<hr><small>Suggested edit · {escape(edit['difficulty'])}</small>
        <p>{escape(edit['suggestion'])}</p>{note}"""
    state = "flagged" if row.get("checks") else row["status"]
    if "sonnet" in row:
        other = row["sonnet"]
        if other["flags"] or other.get("checks"):
            state = "flagged"
        alternative = f"""<section class="option"><header>Claude Sonnet 4.6
        <span>{escape(" · ".join(other["flags"] + other.get("checks", [])) or "Needs review")}</span></header>
        <p>{escape(other["text"] or "No draft")}</p></section>"""
    prior = ""
    if "prior" in row:
        prior = ("<details><summary>First run</summary><strong>Qwen</strong><p>" + escape(row["prior"][0])
                 + "</p><strong>Claude</strong><p>" + escape(row["prior"][1]) + "</p></details>")
    connection = ""
    publisher = "Wikipedia"
    if "evidenceIds" in row:
        publisher = escape(fact["source"]["sourceId"])
        kind += " · " + escape(row["difficulty"])
        connection = ("<p>" + escape(row["connection"]) + "</p><small>"
                      + escape(", ".join(row["evidenceIds"])) + "</small>")
    return f"""<article data-state="{state}" data-kind="{row['category']}">
    <div class="pair"><section class="option"><header>{kind} · {escape(row.get("provider", "Qwen3 8B"))}<span>{escape(flags)}</span></header>
    <p>{escape(row['text'] or 'No draft')}</p></section>{alternative}</div>
    {prior}<details><summary>Evidence and connection</summary>{connection}
    {("<p>Prompt fact · " + escape(fact["summary"]) + "</p>") if "summary" in fact else ""}
    <blockquote>{escape(fact['excerpt'])}</blockquote>
    <a href="{escape(fact['source']['url'], quote=True)}" target="_blank" rel="noopener">
    {publisher} · {escape(row['athlete'])} ↗</a></details></article>"""


def review_page(batch, identity=None):
    from .athlete_hints import DOSSIER_KEYS
    from .quality import assess_quality

    reports = assess_quality(batch, identity)

    warning = ""
    if any(not report["aliasesChecked"] for report in reports.values()):
        warning = "<aside>Aliases unavailable. Check nicknames and alternate spellings manually.</aside>"

    def render(value):
        return escape(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) if not isinstance(value, str) else value)

    sections = []
    gaps = {gap["category"]: gap for gap in batch["gaps"]}
    for category in DOSSIER_KEYS:
        target = batch["targets"][category]
        rows = [row for row in batch["candidates"] if row["category"] == category]
        sections.append(f'<h2>{escape(category.replace("_", " ").title())} · {len(rows)}/{target}</h2>')
        if category in gaps:
            gap = gaps[category]
            details = " · ".join([gap["reason"], *gap["details"]])
            sections.append(f'<aside>{gap["missing"]} missing · {escape(details)}</aside>')
        for row in rows:
            notes = {k: v for k, v in row.items()
                     if k not in ("content", "evidence", "difficulty", "category", "athleteId", "id")}
            notes["quality"] = reports[row["id"]]
            sections.append(f"""<article id="{escape(row['id'])}"><strong>{render(row['difficulty'])}</strong>
            <pre>{render(row['content'])}</pre><pre>{render(notes)}</pre>
            <details><summary>Evidence</summary><pre>{render(row['evidence'])}</pre></details></article>""")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Private review</title>
    <style>body{{font:16px/1.5 system-ui;max-width:850px;margin:auto;padding:1rem}}
    article{{border-top:1px solid #aaa;padding:1rem}}pre{{white-space:pre-wrap;overflow-wrap:anywhere}}
    aside{{color:#983600}}summary{{cursor:pointer}}</style>
    <h1>Private review · {escape(batch['athlete'])}</h1>
    <p>Difficulty is provisional. Media briefs need asset and rights checks.</p>
    {warning}{''.join(sections)}</html>"""


def page(batch, identity=None):
    if batch.get("privateReview"):
        return review_page(batch, identity)
    rows = batch["candidates"]
    flagged = sum(bool(r["flags"]) for r in rows)
    groups = []
    for name in dict.fromkeys(r["athlete"] for r in rows):
        cards = "".join(card(r) for r in rows if r["athlete"] == name)
        groups.append(f'<section><h2>{escape(name)}</h2><div>{cards}</div></section>')
    title = "Stories and image briefs"
    summary = f"{len(rows)} drafts · {flagged} flagged · No approvals"
    intro = "Flags apply to the original Qwen drafts. Suggested edits are from Codex and need review."
    css = ".pair { display:block }"
    if "gaps" in batch:
        summary += f" · {len(batch['gaps'])} missing or rejected drafts"
        intro = "Verify each private connection, difficulty and clue against the cited evidence."
    if "paidModel" in batch:
        title = "Qwen3 8B vs Claude Sonnet 4.6"
        other = sum(bool(r["sonnet"]["flags"]) for r in rows)
        summary = (f'{len(rows)} matched pairs · Qwen flags {flagged} · Claude flags {other} · '
                   f'Estimated Claude spend ${batch["paidCost"]:.6f}')
        if batch.get("reservedCost"):
            summary += f' · Unconfirmed request allowance ${batch["reservedCost"]:.6f}'
        intro = "Both models received the same passages and prompts. Flagged shows pairs where either draft triggered a check. Neither model has been approved."
        css = "section>div {display:block} article {margin-bottom:18px} .pair {display:grid} .option {padding:6px}"
    if batch.get("league") == "NHL":
        title = "NHL · " + title
        intro = ("Both models received the same manually summarised facts. Check accuracy, originality and spoilers. "
                 "Flags apply to either model in a pair. All drafts need review.")
    image_option = '<option value="image">Image briefs</option>'
    if "imageBriefs" in batch:
        title = "Story trial · Qwen3 8B vs Claude Sonnet 4.6"
        q, c = batch["scores"]["qwen"], batch["scores"]["sonnet"]
        summary = (f"Original checks passed · Qwen {q[0]} → {q[1]} of 25 · Claude {c[0]} → {c[1]} of 25 · "
                   f"New Claude spend ${batch['paidCost']:.6f}")
        intro = ("The filter also flags amount, hosting and length issues excluded from those scores. "
                 "The same 25 stories were rewritten with names masked. Two Claude batches needed a JSON formatting retry. "
                 "Expand First run for older drafts. Image briefs are unchanged from the first Claude run.")
        for name in dict.fromkeys(r["athlete"] for r in batch["imageBriefs"]):
            images = [r for r in batch["imageBriefs"] if r["athlete"] == name]
            cards = "".join(card(dict(r, category="image", status="flagged" if r["flags"] else "review",
                                      provider="Claude Sonnet 4.6")) for r in images)
            groups.append(f'<section><h2>{escape(name)} · Saved image briefs</h2><div>{cards}</div></section>')
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>{escape(batch.get("league", "NBA"))} creative review</title>
    <style>
    *{{box-sizing:border-box}}body{{background:#0d121a;color:#f3f5f7;font:16px/1.5 system-ui;margin:auto;
    max-width:1100px;padding:24px}}h1{{font-size:clamp(30px,5vw,52px);margin:10px 0;line-height:1.1}}
    h2{{margin:36px 0 14px}}small,summary,a{{color:#ff9588}}small,header{{font-weight:650;letter-spacing:.04em}}
    aside,blockquote{{color:#b7c3d4;max-width:75ch}}nav{{display:flex;gap:12px;flex-wrap:wrap;
    padding:14px 0;background:#0d121a;position:sticky;top:0}}select{{color:inherit;background:#1b2431;
    border:1px solid #45536a;border-radius:8px;padding:10px;font:inherit}}div{{display:grid;gap:14px;
    grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr))}}
    article{{background:#151c26;border:1px solid #2b3545;padding:20px;border-radius:14px}}
    header{{font-size:13px;color:#a5b1c3;display:flex;justify-content:space-between;gap:12px}}
    span{{text-align:right}}[data-state=flagged] span{{color:#e9c66e}}p{{font-size:18px}}
    hr{{border:0;border-top:1px solid #344357;margin:18px 0}}details{{margin-top:14px}}summary{{cursor:pointer}}blockquote{{margin:12px 0}}a,details{{font-size:14px}}
    {css}</style><body><small>PRIVATE REVIEW · {escape(batch['model'])}</small>
    <h1>{title}</h1>
    <p>{summary}</p>
    <aside>{intro} Image briefs are directions for an artist.
    Source extracts are private research notes. Follow the article links for context, citations and contributor history.</aside>
    <nav><select aria-label="Clue type" id="kind"><option value="">All clues</option><option value="story">Stories</option>
    {image_option}</select>
    <select aria-label="Checks" id="state"><option value="">All checks</option><option value="flagged">Flagged</option>
    <option value="review">No automatic flags</option></select></nav>
    {''.join(groups)}
    <script>
    document.querySelector('nav').onchange=()=>{{
      const filters=[...document.querySelectorAll('select')];
      for(const el of document.querySelectorAll('article'))
        el.hidden=filters.some(f=>f.value && el.dataset[f.id]!==f.value);
      for(const el of document.querySelectorAll('body > section'))
        el.hidden=!el.querySelector('article:not([hidden])');
    }};
    </script></body></html>"""
