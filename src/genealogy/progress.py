"""Aggregate public parent networks over successive publications.

Snapshots are observations at publication, never a reconstruction of past
relationships from today's tree. Only the current publication's membership
checksums are needed to detect changes to a birth cohort.
"""

from collections import defaultdict
from hashlib import sha256
import json

LINES = ("all", "father", "mother")
LEVELS = (0, 2, 3)
COLUMNS = ("links", "assessed", "covered", "joined", "largest", "pairs", "components")
ALL = 10001  # final bucket also includes undated people


class _Network:
    """Add links once as each successive birth cutoff includes both people."""

    def __init__(self):
        self.parents = {}
        self.sizes = {}
        self.children = set()
        self.edges = self.assessed = self.joined = self.pairs = self.unions = 0
        self.largest = 1

    def root(self, i):
        while i in self.parents:
            parent = self.parents[i]
            self.parents[i] = self.parents.get(parent, parent)
            i = parent
        return i

    def join(self, child, parent, score):
        self.edges += 1
        self.assessed += int(score > 0)
        self.children.add(child)
        a, b = self.root(child), self.root(parent)
        if a == b:
            return
        m, n = self.sizes.pop(a, 1), self.sizes.pop(b, 1)
        if m < n:
            a, b = b, a
        self.parents[b] = a
        self.sizes[a] = m + n
        self.largest = max(self.largest, m + n)
        self.joined += (m == 1) + (n == 1)
        self.pairs += m * n
        self.unions += 1

    def totals(self, size):
        return [self.edges, self.assessed, len(self.children), self.joined, min(self.largest, size),
                self.pairs, size - self.unions]


def measure(rows, edges):
    cutoffs = [((p[3] + 49) // 50) * 50 if p[3] and 0 < p[3] < 10000 else ALL for p in rows]
    births, links = defaultdict(list), defaultdict(list)
    for i, cutoff in enumerate(cutoffs):
        births[cutoff].append(rows[i][0])
    for child, parent, role, score, _ in edges:
        links[max(cutoffs[child], cutoffs[parent])].append((child, parent, role, score))
    counters = {(line, level): _Network() for line in LINES for level in LEVELS}
    members, totals, checksums = [], {}, {}
    years = [year for year in births if year != ALL]
    buckets = list(range(min(years), max(years) + 1, 50)) if years else []
    checksum = ""
    for year in [*buckets, ALL]:
        key = "all" if year == ALL else str(year)
        if births[year] or not checksum:
            members.extend(births[year])
            checksum = sha256(json.dumps(sorted(members), separators=(",", ":")).encode()).hexdigest()
        for child, parent, role, score in links[year]:
            for line in (("all", role) if role in ("father", "mother") else ("all",)):
                for level in LEVELS:
                    if score >= level:
                        counters[line, level].join(child, parent, score)
        checksums[key] = checksum
        totals[key] = [len(members), *(network.totals(len(members)) for network in counters.values())]
    return totals, checksums


def _valid(row):
    if (not isinstance(row, list) or len(row) != 1 + len(LINES) * len(LEVELS)
            or type(row[0]) is not int or not 0 <= row[0] <= 10**9):
        return False
    size = row[0]
    for values in row[1:]:
        if (not isinstance(values, list) or len(values) != len(COLUMNS)
                or not all(type(n) is int and 0 <= n < 2**53 for n in values)):
            return False
        links, assessed, covered, joined, largest, pairs, components = values
        if (assessed > links or covered > links or max(covered, joined, largest, components) > size
                or pairs > size * (size - 1) // 2):
            return False
    return True


def series(rows, edges, dates, date, previous):
    """Read back only recognized aggregate cells on accepted publication dates."""
    schema = {"columns": list(COLUMNS), "lines": list(LINES), "levels": list(LEVELS)}
    if not isinstance(previous, dict) or any(previous.get(k) != v for k, v in schema.items()):
        previous = {}
    series = {}
    valid_keys = {"all", *(str(y) for y in range(50, ALL, 50))}
    old = previous.get("series")
    if isinstance(old, dict):
        for d in dates:
            if d != date and isinstance(old.get(d), dict):
                series[d] = {k: v for k, v in old[d].items() if k in valid_keys and _valid(v)}
    since, current = {}, {}
    if date in dates:
        series[date], current = measure(rows, edges)
        prior, start = previous.get("current"), previous.get("since")
        for k, checksum in current.items():
            first = start.get(k) if isinstance(start, dict) else None
            since[k] = date
            if isinstance(prior, dict) and prior.get(k) == checksum and isinstance(first, str):
                # When the oldest snapshot rolls out of the retained window,
                # continue from the oldest remaining observation.
                since[k] = next((d for d in dates if first <= d <= date and k in series.get(d, {})), date)
    return {**schema, "series": series, "since": since, "current": current}
