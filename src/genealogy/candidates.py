"""Rank leads for unresolved parent roles using only the published projection.

A score prioritises a comparison. It never changes a relationship, places
someone on the tree or substitutes for a researcher's recorded estimate.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re

from .cohorts import sex_label
from .dates import year_of
from .duplicates import fold

# These windows select candidates for a search, not validity rules for records.
AGES = {"Father": (16, 20, 45, 55, 60), "Mother": (15, 18, 40, 47, 52)}
ROLES = {"Male": "Father", "Female": "Mother"}
BROAD = {"country", "state", "province", "county", "region", "continent", "national", "unknown"}
BOUNDED = re.compile(r"^(?:bef(?:ore)?|aft(?:er)?|from|to|between|bet)\b", re.I)


@dataclass(frozen=True)
class Lead:
    child: str
    parent: str
    role: str
    score: int
    reasons: tuple[str, ...]
    caution: str
    event: str | None

    @property
    def label(self):
        if self.score >= 65 and len(self.reasons) >= 4:
            return "Strong multi-factor lead"
        if self.score >= 40:
            return "Moderate lead" if len(self.reasons) >= 3 else "Compatible household"
        return "Weak lead" if len(self.reasons) > 1 else "Chronology only"


def birth_surnames(person, variants):
    """A married, display or imported name alone cannot establish a birth surname."""
    surnames = set()
    for name in person.get("names", []):
        value = str(name.get("surname") or "").strip()
        if value and name.get("kind") in {"birth", "maiden"}:
            key = fold(variants.get(value.casefold(), value))
            if key not in {"unknown", "unnamed", "unknown surname", "n/a", "?"}:
                surnames.add(key)
    return surnames


def _year(event):
    value = str(event.get("date") or "").strip()
    if event.get("date_precision") in {"before", "after", "range"} or BOUNDED.match(value):
        return None
    return year_of(value)


def leads(reader, parent_kinds, grades):
    """One best public comparison per open role, with explicit ties and caveats."""
    sexes = defaultdict(set)
    for claim in reader.claims.values():
        if claim["predicate"] == "sex" and claim.get("status") not in {"rejected", "disputed"}:
            sexes[claim["subject_id"]].add(sex_label(claim.get("value")))
    roles = {}
    for pid, values in sexes.items():
        if len(values) == 1 and (role := ROLES.get(next(iter(values)))):
            roles[pid] = role
    if not roles:
        return
    variants = reader.config.name_variants
    names = {p: birth_surnames(person, variants) for p, person in reader.people.items()}
    years = defaultdict(set)
    deaths = defaultdict(set)
    locations = defaultdict(lambda: defaultdict(list))
    for eid, event in reader.events.items():
        year = _year(event)
        place = event.get("place_id")
        for pid in reader.participants[eid]:
            if year is not None:
                if event["kind"] == "birth":
                    years[pid].add(year)
                if event["kind"] == "death":
                    deaths[pid].add(year)
            if place in reader.places:
                locations[pid][place].append((year, eid))
    born = {p: next(iter(values)) for p, values in years.items() if len(values) == 1}
    partners, excluded, siblings = (defaultdict(set) for _ in range(3))
    parents, children, settled, competing = (defaultdict(set) for _ in range(4))
    family_parents, family_children = defaultdict(set), defaultdict(set)
    for row in reader.rels.values():
        a, b, kind = row["subject_id"], row["object_id"], row["kind"].casefold()
        if a not in reader.people or b not in reader.people:
            continue
        # Includes rejected links. Never resurface one as a new suggestion.
        excluded[a].add(b)
        excluded[b].add(a)
        grade = grades.get(row.get("grade"), {}).get("confidence") or row.get("confidence")
        if "disproved" in (grade, row.get("confidence")):
            continue
        if kind in {"partner", "spouse", "husband", "wife", "marriage"}:
            partners[a].add(b)
            partners[b].add(a)
        elif kind in {"sibling", "brother", "sister", "half_sibling", "half-sibling"}:
            siblings[a].add(b)
            siblings[b].add(a)
        elif kind in parent_kinds:
            parents[a].add(b)
            children[b].add(a)
            if (kind == "adoptive_parent" or row.get("pedigree") not in (None, "", "birth", "biological")
                    or row.get("tree_status") == "non_biological"):
                continue
            family_parents[a].add(b)
            family_children[b].add(a)
            role = kind.title() if kind in {"father", "mother"} else roles.get(b)
            if role:
                (settled if grade in {"documented", "probable"} else competing)[a].add(role)

    # Index by year and birth name. No all-pairs scan of the tree. A mother's
    # own or her partner's *birth* surname may qualify her for comparison.
    pool = defaultdict(set)
    for p, role in roles.items():
        if p not in born or p not in names:
            continue
        keys = set(names[p])
        if role == "Mother":
            for partner in partners[p]:
                keys.update(names[partner])
        for surname in keys:
            pool[role, surname, born[p]].add(p)

    def related(start, targets, graph):
        seen, stack = {start}, [start]
        while stack:
            for node in graph.get(stack.pop(), ()):
                if node not in seen:
                    seen.add(node)
                    stack.append(node)
        return targets & seen

    for pid, child_year in sorted(born.items()):
        if not names.get(pid) or (deaths[pid] and min(deaths[pid]) < child_year):
            continue
        for role, (low, ideal_low, ideal_high, typical, high) in AGES.items():
            if role in settled[pid]:
                continue
            options = set()
            for surname in names[pid]:
                for year in range(child_year - high, child_year - low + 1):
                    options.update(pool.get((role, surname, year), ()))
            if not options:
                continue
            options.difference_update(excluded[pid])
            for partner in partners[pid]:
                options.difference_update(parents[partner])
            for parent in parents[pid]:
                options.difference_update(children[parent])
            # A proposed link must not close a cycle, skip a generation on
            # an existing line, or turn the child's spouse into a sibling.
            for graph in (children, parents):
                if options:
                    options.difference_update(related(pid, options, graph))
            ranked = []
            for candidate in sorted(options):
                if deaths[candidate] and min(deaths[candidate]) < child_year - int(role == "Father"):
                    continue
                age = child_year - born[candidate]
                age_points = 18 if ideal_low <= age <= ideal_high else 10 if age <= typical else 2
                factors = [(age_points, f"Birth years are {age} years apart")]
                caution = []
                event_id = None
                birthplace = reader.births.get(pid, {}).get("place_id")
                shared = locations[pid].keys() & locations[candidate].keys()
                local = sorted(
                    p for p in shared if (reader.places[p].get("precision") or "").casefold() not in BROAD
                    and reader.places[p]["name"].casefold() != (reader.places[p].get("region") or "").casefold()
                )
                if birthplace in local:
                    def proximity(item, born_in=child_year):
                        year, eid = item
                        return (abs(year - born_in) if year is not None else 10000, eid)
                    year, event_id = min(locations[candidate][birthplace], key=proximity)
                    delta = abs(year - child_year) if year is not None else None
                    points = (10 if delta is None else 32 if delta <= 15 else 24 if delta <= 35
                              else 12 if delta <= 60 else 6)
                    at = reader.places[birthplace]["name"]
                    factors.append((points, f"Event at the child’s recorded birthplace, {at}" + (f", in {year}" if year else "")))
                    if year is None or delta > 15:
                        caution.append("Check whether the candidate lived there at the time of the birth.")
                elif local:
                    factors.append((10, "Both profiles mention " + reader.places[local[0]]["name"]))
                elif shared:
                    factors.append((1, "Only a broad area is shared"))
                couple = partners[candidate] & family_parents[pid]
                if couple:
                    factors.append((8, "Partner of a recorded parent"))
                shared_children = {c for other in couple for c in family_children[other] & family_children[candidate]}
                nearby = [c for c in shared_children if c in born and abs(born[c] - child_year) <= 12]
                if nearby:
                    factors.append((16, "The couple have a recorded child within twelve years of this birth"))
                    if birthplace in local and any(reader.births.get(c, {}).get("place_id") == birthplace for c in nearby):
                        factors.append((10, "A child of the couple has the same birthplace"))
                if family_children[candidate] & siblings[pid]:
                    factors.append((28, "Parent of a recorded sibling"))
                if role in competing[pid]:
                    factors.append((-6, "Another parent is already proposed for this role"))
                    caution.insert(0, "Compare the existing proposal before following this lead.")
                if not (shared_children or family_children[candidate] & siblings[pid]):
                    caution.append("Check whether the two households were related.")
                score = max(0, min(100, sum(n for n, _ in factors)))
                reasons = tuple(f"{message} ({n:+d})" for n, message in sorted(factors, key=lambda v: -v[0]))
                ranked.append((score, len(factors), candidate, reasons, caution, event_id))
            if ranked:
                ranked.sort(key=lambda row: (-row[0], -row[1], row[2]))
                score, _, candidate, reasons, caution, eid = ranked[0]
                ties = sum(row[0] == score for row in ranked)
                if ties > 1:
                    caution.insert(0, f"{ties} candidates have this score. Check each identity.")
                caution.append("Look for a record naming the parent.")
                yield Lead(pid, candidate, role, score, reasons, " ".join(caution), eid)


METHOD = (
    '<details id="lead-method"><summary>How the scores work</summary>'
    '<p>Recorded proposals keep their own assessments. A calculated lead is the highest ranked comparison '
    'for an unresolved father or mother. A score out of 100 ranks the search. It gives no probability of parentage.</p>'
    '<p>The search uses recorded birth surnames and configured spelling variants. A mother can also qualify '
    'through a partner’s birth surname. Birth years must be 16–60 years apart for a father or 15–52 for a mother. '
    'If a year, a role or a name is unclear, a plausible candidate may be absent.</p>'
    '<p>Each lead shows its points for timing, shared places and family connections. A shared surname earns '
    'no points. A competing proposal lowers the score. The initial threshold is 40. Set it to zero to inspect '
    'weaker leads. No relationship or assessment in the project changes.</p></details>'
)
