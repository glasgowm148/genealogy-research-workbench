"""Possible duplicate people: pairs a researcher may want to compare.

A pair is a lead, never a conclusion: two records with one name may describe
one person or two people who shared a name. Nothing here merges anything.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re
from typing import Any, Iterable
import unicodedata

YEARS_APART = 2  # birth years at most this far apart count as close
LIMIT = 500  # pairs listed; past this the page says how many more were found
PER_PAGE = 100  # pairs per page, so a long list stays a set of small pages


def fold(text: str) -> str:
    """Case and diacritics folded: "Ádá" and "ada" match."""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold()


def given_token(name: dict[str, Any]) -> str:
    """The first given name, folded: from ``given`` when recorded, else the full name without the surname."""
    surname = set(re.findall(r"[\w'’-]+", fold(str(name.get("surname") or ""))))
    if name.get("given"):
        tokens = re.findall(r"[\w'’-]+", fold(str(name["given"])))
    else:
        tokens = [t for t in re.findall(r"[\w'’-]+", fold(str(name.get("value") or ""))) if t not in surname]
    return tokens[0] if tokens else ""


def possible_pairs(people: Iterable[tuple[str, str, str, int | None, set[str]]],
                   related: set[frozenset[str]]) -> set[tuple[str, str]]:
    """Pairs ``(a, b)``, ``a < b``, from rows ``(id, surname key, given key, birth year, place ids)``.

    Same surname and first given name, and birth years within two, or (when
    either lacks a birth year) an event place in common. Pairs with a recorded
    relationship are left out. People are bucketed by name and each bucket is
    walked in birth-year order, so the work grows with the people and the pairs
    found, not with every possible pair.
    """
    buckets: dict[tuple[str, str], list[tuple[str, int | None, set[str]]]] = defaultdict(list)
    for pid, surname, given, year, places in people:
        if surname and given:
            buckets[(surname, given)].append((pid, year, places))
    found: set[tuple[str, str]] = set()

    def add(a: str, b: str) -> None:
        if a != b and frozenset((a, b)) not in related:
            found.add((a, b) if a < b else (b, a))

    for members in buckets.values():
        if len(members) < 2:
            continue
        dated = sorted((year, pid) for pid, year, _ in members if year is not None)
        for i, (year, a) in enumerate(dated):
            j = i + 1
            while j < len(dated) and dated[j][0] - year <= YEARS_APART:
                add(a, dated[j][1])
                j += 1
        at_place: dict[str, list[str]] = defaultdict(list)
        for pid, _, places in members:
            for place in places:
                at_place[place].append(pid)
        for pid, year, places in members:
            if year is None:
                for place in places:
                    for other in at_place[place]:
                        add(pid, other)
    return found

@dataclass(frozen=True)
class Comparison:
    left: str
    right: str
    score: int
    label: str
    reasons: tuple[str, ...]
    cautions: tuple[str, ...]


def rank(pairs, births, deaths, places, relationships, grades, parent_kinds, partner_kinds):
    """Score only pairs already selected for publication, using public family links."""
    spouses, children, parents = defaultdict(set), defaultdict(set), defaultdict(dict)
    documented = defaultdict(lambda: defaultdict(set))
    weight = {"documented": 28, "probable": 16, "unknown": 9, "possible": 4}
    for row in relationships:
        confidence = grades.get(row.get("grade"), {}).get("confidence") or row.get("confidence")
        if "disproved" in {confidence, row.get("confidence")}:
            continue
        a, b = row["subject_id"], row["object_id"]
        kind = row["kind"].casefold()
        if kind in partner_kinds:
            spouses[a].add(b)
            spouses[b].add(a)
        if kind in parent_kinds:
            children[b].add(a)
            parents[a][b] = max(parents[a].get(b, 0), weight.get(confidence, 4))
            if (confidence == "documented" and kind in {"father", "mother"}
                    and row.get("pedigree") in (None, "", "birth", "biological")
                    and row.get("tree_status") != "non_biological"):
                documented[a][kind].add(b)
    ranked = []
    for a, b in pairs:
        reasons = [(18, "Same first given name and surname group")]
        cautions = []
        family_or_place, strong, conflict = False, 0, False
        if births[a] is not None and births[b] is not None:
            delta = abs(births[a] - births[b])
            reasons.append((30, "Same birth year") if not delta else (25, "Birth years within two years"))
            strong += 1
        else:
            cautions.append("At least one birth year is missing.")
        if deaths[a] is not None and deaths[b] is not None:
            delta = abs(deaths[a] - deaths[b])
            if delta <= 5:
                reasons.append((15, "Same death year") if not delta else
                               (10 if delta <= 2 else 5, f"Death years differ by {delta}"))
                strong += int(delta <= 2)
            elif delta > 15:
                conflict = True
                if delta > 20:
                    reasons.append((-18, "Conflicting death years"))
                cautions.append(f"Death years differ by {delta} years.")
        if places[a] & places[b]:
            reasons.append((20, "Shared recorded place"))
            family_or_place, strong = True, strong + 1
        if spouses[a] & spouses[b]:
            reasons.append((30, "Same recorded partner"))
            family_or_place, strong = True, strong + 1
        if children[a] & children[b]:
            reasons.append((35, "Same recorded child"))
            family_or_place, strong = True, strong + 1
        common = parents[a].keys() & parents[b].keys()
        if common:
            points = max(min(parents[a][p], parents[b][p]) for p in common)
            reasons.append((points, "Same recorded parent"))
            family_or_place = True
            strong += int(points >= 16)
            cautions.append("Check for siblings who shared a given name.")
        for role in ("father", "mother"):
            first, second = documented[a][role], documented[b][role]
            if first and second and first.isdisjoint(second):
                conflict = True
                reasons.append((-35, f"Different documented {role}s"))
                cautions.append(f"The documented {role}s differ.")
        score = max(0, min(100, sum(points for points, _ in reasons)))
        likely = score >= 70 and strong >= 2 and family_or_place and not conflict
        ranked.append(Comparison(
            a, b, score, "Possible duplicate" if likely else "Similar profile",
            tuple(f"{cue} ({points:+d})" for points, cue in sorted(reasons, key=lambda item: -item[0])),
            tuple(cautions) or ("Compare the original records before drawing a conclusion.",),
        ))
    return sorted(ranked, key=lambda row: (-row.score, row.left, row.right))
