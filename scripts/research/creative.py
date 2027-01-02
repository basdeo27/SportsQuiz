"""Shared public biography parsing and creative draft screening."""
from html.parser import HTMLParser
import re

from .common import spoiler


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.parts = None
        self.skip = False

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.parts = []
        if tag == "sup":
            self.skip = True

    def handle_data(self, text):
        if self.parts is not None and not self.skip:
            self.parts.append(text)

    def handle_endtag(self, tag):
        if tag == "sup":
            self.skip = False
        if tag == "p" and self.parts is not None:
            text = " ".join("".join(self.parts).split())
            if len(text) > 40:
                self.rows.append(text)
            self.parts = None


def issues(text, fact, name, aliases, previous):
    if not isinstance(text, str) or not text.strip():
        return ["Missing response"]
    flags = []
    if spoiler(text, name, aliases):
        flags.append("Possible answer disclosure")
    if len(text.encode()) > 400 or re.search(r'https?://|["“”]|[\r\n]', text):
        flags.append("Length, link or quotation")
    source = fact["excerpt"]
    words = re.findall(r"\w+", text.lower())
    original = " ".join(re.findall(r"\w+", source.lower()))
    if any(" ".join(words[i:i+5]) in original for i in range(len(words)-4)):
        flags.append("Source wording overlap")
    if set(re.findall(r"\d+", text)) - set(re.findall(r"\d+", source)):
        flags.append("Unsupported number")
    if fact["category"] == "image" and re.search(
            r"\b(?:logo|caption|inscription|printed|lettering|reading|labeled|labelled|portrait|handwritten|face|title|engraving|embossed)\b", text, re.I):
        flags.append("Check visual spoiler")
    important = {w for w in words if len(w) > 3 and w not in {"with", "that", "this", "from", "beside", "next"}}
    if important and any(len(important & old) / len(important | old) >= .65 for old in previous):
        flags.append("Similar to another clue")
    previous.append(important)
    return flags
