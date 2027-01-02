"""Offline direct speech extraction from reviewed, single-occasion snapshots."""
import re

from .common import normalize, spoiler
from .passages import article_blocks


# Match an entire block. Never resume a search inside someone else's speech.
_DIRECT = re.compile(
    r'\s*(?P<speaker>[^"“”<>:!?\n]{1,100}?)'
    r'(?:\s+(?P<verb>said|says|explained|recalled|remembered)|(?=:))'
    r'(?:\s+about\s+(?P<subject>[^"“”<>:,!?\n]{1,100}))?'
    r'[:,]?\s+(?P<open>["“])(?P<body>[^"“”<>]+)(?P<close>["”])\.?\s*'
)
_UNSAFE = re.compile(
    r"\b(?:invented|fictional|imagined|fabricated|parody|"
    r"misattributed|unverified|disputed|allegedly|reportedly|might have said|"
    r"would have said|fake|satire|made[- ]up|hypothetical)\b", re.I)
_NESTED = re.compile(r"‘|«|»|(?<!\w)'|\b(?:said|told me|wrote|quoted)\b", re.I)
_FLAGS = {
    "translation": r"\b(?:translated|translation|through an interpreter)\b",
    "recollection": r"\b(?:recalled|remembered|recollection|I remember)\b",
    "omission": r"…|\.\s*\.\s*\.|\[omitted\]",
    "transcriptionLead": r"\b(?:audio|video|transcription|auto-generated captions)\b",
}


def extract_quotes(player, snapshots):
    """Return private by/about evidence across (decoded HTML, record) pairs.

    Enrich cache records with the reviewed occasion and any known other
    speakers (full names). Unknown speakers and indirect speech are skipped.
    Offsets select the exact quote body in decoded HTML, so skip markup and
    encoded entities within speech instead of reconstructing wording.
    """
    names = {n for n in (player.canonical_name, *player.aliases) if len(n.split()) >= 2}
    groups = {"by": [], "about": []}
    seen = set()
    for page, record in snapshots:
        occasion = record.get("occasion") or ""
        if not occasion.strip() or _UNSAFE.search(occasion) or not record.get("url"):
            continue
        rows = article_blocks(page)
        for index, row in enumerate(rows):
            if any(_UNSAFE.search(block["text"]) for block in rows[max(0, index-1):index+2]):
                continue
            match = _DIRECT.fullmatch(row["excerpt"])
            if not match or match["open"] + match["close"] not in ('""', '“”'):
                continue
            speaker, subject, body = match.group("speaker", "subject", "body")
            if speaker in names and subject is None:
                group = "by"
            elif (speaker not in names and speaker in record.get("speakers", ())
                  and len(speaker.split()) >= 2 and subject in names):
                group = "about"
            else:
                continue
            key = normalize(body)
            if (not key or key in seen or len(groups[group]) >= 5 or _NESTED.search(body)
                    or re.search(r"&[#\w]+;", body)):
                continue
            context = f"{occasion} {match[0]}"
            flags = [flag for flag, pattern in _FLAGS.items()
                     if re.search(pattern, context, re.I) or record.get(flag) is True]
            groups[group].append(dict(
                stableId=player.stable_id, speaker=speaker, occasion=occasion,
                spokenAt=record.get("spokenAt"), publishedAt=record.get("publishedAt"),
                retrievedAt=record.get("retrievedAt"), url=record["url"],
                sourceId=record["sourceId"], sha256=record["sha256"],
                start=row["start"] + match.start("body"), end=row["start"] + match.end("body"),
                text=body, flags=flags))
            seen.add(key)
    return groups


def _reveals_name(text, name, aliases=()):
    words = re.sub(r"[^\w@]+|_", " ", text)
    return spoiler(text, name, aliases) or spoiler(words, name, aliases)


def player_quotes(player, groups):
    """Only expose non-revealing words. Never forward attribution or leads."""
    return {
        group: [row["text"] for row in groups[group]
                if row["stableId"] == player.stable_id
                and "transcriptionLead" not in row["flags"]
                and not _reveals_name(row["text"], player.canonical_name, player.aliases)
                and not _reveals_name(row["text"], row["speaker"])]
        for group in ("by", "about")
    }
