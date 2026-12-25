"""Published parent counts by cutoff, line and evidence threshold."""

from __future__ import annotations

import json
import random
import unittest

from genealogy.progress import LINES, LEVELS, measure, series


class NetworkHistoryTests(unittest.TestCase):
    def test_progressive_cutoffs_match_independent_traversal(self):
        rng = random.Random(948)
        people = [[str(i), "", "", rng.choice((1651, 1750, 1800, 1801, None))] for i in range(30)]
        edges = [[*rng.sample(range(30), 2), rng.choice(("parent", "father", "mother")), rng.randrange(4), ""]
                 for _ in range(50)]
        snapshots, digest = measure(people, edges)
        self.assertEqual(set(digest), {"1700", "1750", "1800", "1850", "all"})
        for cutoff, measures in snapshots.items():
            members = {i for i, row in enumerate(people) if cutoff == "all" or row[3] and row[3] <= int(cutoff)}
            expected = [len(members)]
            for line in LINES:
                for level in LEVELS:
                    selected = [e for e in edges if e[0] in members and e[1] in members
                                and (line == "all" or line == e[2]) and e[3] >= level]
                    neighbours = {i: set() for i in members}
                    for a, b, *_ in selected:
                        neighbours[a].add(b)
                        neighbours[b].add(a)
                    todo, groups = set(members), []
                    while todo:
                        pending, size = [todo.pop()], 0
                        while pending:
                            size += 1
                            new = neighbours[pending.pop()] & todo
                            pending.extend(new)
                            todo -= new
                        groups.append(size)
                    expected.append([len(selected), sum(e[3] > 0 for e in selected), len({e[0] for e in selected}),
                                     sum(n for n in groups if n > 1), max(groups, default=0),
                                     sum(n * (n - 1) // 2 for n in groups), len(groups)])
            self.assertEqual(measures, expected, cutoff)

    def test_fixed_population_resets_only_for_changed_membership_and_discards_untrusted_text(self):
        people = [["one", "", "", 1685], ["two", "", "", 1750], ["three", "", "", None]]
        dates = ["2025", "2026", "2027"]
        first = series(people, [], dates[:1], dates[0], {})
        second = series(people[::-1], [[1, 2, "father", 3, ""]], dates[:2], dates[1], first)
        self.assertEqual(second["since"], {"1700": "2025", "1750": "2025", "all": "2025"})
        rolled = series(people, [], dates[1:], dates[2], second)
        self.assertEqual(rolled["since"]["all"], dates[1])
        second["series"]["2025"]["unexpected"] = "Withheld text"
        second["series"]["2026"]["all"][1][0] = "Withheld text"
        second["since"]["1700"] = "Withheld text"
        second["current"]["all"] = "Withheld text"
        people[1][0] = "replacement"
        third = series(people, [], dates, dates[2], second)
        self.assertNotIn("Withheld text", json.dumps(third))
        self.assertEqual(third["since"]["1750"], "2027")
        self.assertNotIn("all", third["series"]["2026"])
        self.assertNotIn("replacement", json.dumps(third))
        self.assertEqual(third, series(people, [], dates, dates[2], third))

    def test_singleton_and_undated_people(self):
        totals, _ = measure([["one", "", "", None]], [])
        self.assertEqual(totals["all"][1], [0, 0, 0, 0, 1, 0, 1])
        self.assertEqual(measure([], [])[0]["all"][1], [0] * 7)
