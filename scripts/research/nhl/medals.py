"""Read the men's Olympic ice hockey podium rosters, stopping at the June 2024 cutoff."""
from html.parser import HTMLParser
import re

from ..common import normalize

URL = "https://en.wikipedia.org/wiki/List_of_Olympic_medalists_in_ice_hockey"


class MedalTable(HTMLParser):
    def __init__(self):
        super().__init__()
        self.number = 0
        self.rows = []
        self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.number += 1
        if self.number == 1:
            if tag == "tr":
                self.rows.append([])
            if tag in ("th", "td"):
                self.cell = []

    def handle_data(self, data):
        if self.cell is not None and data.strip():
            self.cell.append(data.strip())

    def handle_endtag(self, tag):
        if self.number == 1 and tag in ("td", "th") and self.cell is not None:
            self.rows[-1].append(self.cell)
            self.cell = None


def podiums(html, cutoff):
    table = MedalTable()
    table.feed(html)
    if table.rows[0] != [["Games"], ["Gold"], ["Silver"], ["Bronze"]]:
        raise ValueError("Check Olympic table headers")
    records = {}
    for cells in table.rows[1:]:
        if len(cells) != 4 or not cells[0] or not re.match(r"^\d{4}", cells[0][0]):
            continue
        year = int(cells[0][0][:4])
        if 1992 <= year <= cutoff:
            for colour, names in zip(("GOLD", "SILVER", "BRONZE"), cells[1:]):
                for name in names:
                    records.setdefault(normalize(name), {}).setdefault(colour, set()).add(year)
    return records
