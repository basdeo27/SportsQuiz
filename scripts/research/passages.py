"""Extract self-attributed evidence from decoded public HTML snapshots."""
from html.parser import HTMLParser
import re


_SKIP = set("head nav menu header footer aside script style template noscript svg form button select".split())
_VOID = set("area base br col embed hr img input link meta param source track wbr".split())
_NOISE = re.compile(r"\b(menu|navigation|sidebar|related|advertisement|share|social|breadcrumb|promo)\b", re.I)


def _excluded(tag, attrs):
    fields = dict(attrs)
    labels = " ".join(fields.get(key) or "" for key in ("role", "class", "id"))
    return (tag in _SKIP or "hidden" in fields or fields.get("aria-hidden") == "true"
            or _NOISE.search(labels.replace("_", " ")))


class _Blocks(HTMLParser):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.lines = [0] + [match.end() for match in re.finditer("\n", page)]
        self.rows = []
        self.hidden = []
        self.block = None

    def position(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        if self.hidden or _excluded(tag, attrs):
            if tag not in _VOID:
                self.hidden.append(tag)
                self.block = None
            return
        if tag in ("p", "blockquote"):
            self.block = tag
            self.start = self.position() + len(self.get_starttag_text())
            self.parts = []
        elif tag == "br" and self.block:
            self.parts.append(" ")
        elif tag in ("article", "section", "div", "li", "hr"):
            self.block = None

    def handle_data(self, data):
        if self.block:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
        elif tag == self.block:
            end = self.position()
            text = " ".join("".join(self.parts).split())
            if text:
                self.rows.append(dict(start=self.start, end=end, text=text,
                                      excerpt=self.page[self.start:end]))
            self.block = None


def _supported(text, names):
    # Require local attribution even on single-player pages. Never inherit a
    # subject from headings, nearby paragraphs or the order of search results.
    sentence = text.rstrip("”\"’')")
    if not sentence.endswith((".", "!", "?")) or sentence.endswith("..."):
        return False
    for name in names:
        if len(name.split()) < 2 or not text.casefold().startswith(name.casefold()):
            continue
        tail = text[len(name):]
        if not tail.startswith((" ", ":")) or len(re.findall(r"\w+", tail)) < 4:
            continue
        # Reject a second speaker or an extended name sharing this prefix.
        if ":" in tail[1:] or re.match(r" [A-Z][a-z]+(?: |[.,])", tail):
            continue
        if re.match(r" (?:and|or|with|&)(?: |$)", tail, re.I):
            continue
        return True
    return False


def article_blocks(page):
    parser = _Blocks(page)
    parser.feed(page)
    parser.close()
    return parser.rows


def extract_passages(page, player, record):
    """Use half-open character offsets in the cache's UTF-8-sig decoded HTML.

    excerpt is verbatim markup for replay. text is its readable rendering.
    Neighbours supply review context only.
    """
    rows = article_blocks(page)
    names = (player.canonical_name, *player.aliases)
    return [
        dict(row, stableId=player.stable_id, sourceId=record["sourceId"],
             sha256=record["sha256"], url=record["url"],
             before=rows[i-1]["text"] if i else None,
             after=rows[i+1]["text"] if i+1 < len(rows) else None)
        for i, row in enumerate(rows) if _supported(row["text"], names)
    ]
