"""Consecutive balanced windows on small, invented coverage ledgers."""

from copy import deepcopy
import unittest

from eco_evidence.core import EvidenceError
from eco_evidence.panel_windows import find_panel_windows


def complete(year, *codes):
    return [{"year": year, "country_code": code, "complete_case": True} for code in codes]


class PanelWindowTests(unittest.TestCase):
    def test_rotating_countries_give_two_overlapping_ties_without_a_three_year_panel(self):
        rows = [
            *complete(2021, "USA", "IND"),
            *complete(2019, "USA", "CAN"),
            *complete(2020, "CAN", "USA", "IND"),
        ]
        original = deepcopy(rows)
        result = find_panel_windows(rows, min_countries=2)
        self.assertEqual(result, {
            "country_count": 3,
            "minimum_countries": 2,
            "longest_year_count": 2,
            "windows": [
                {"start_year": 2019, "end_year": 2020, "country_codes": ["CAN", "USA"]},
                {"start_year": 2020, "end_year": 2021, "country_codes": ["IND", "USA"]},
            ],
            "by_minimum_countries": [
                {"minimum_countries": 1, "longest_year_count": 3, "window_count": 1},
                {"minimum_countries": 2, "longest_year_count": 2, "window_count": 2},
                {"minimum_countries": 3, "longest_year_count": 1, "window_count": 1},
            ],
            "by_end_year": [
                {"year": 2019, "complete_country_count": 2, "longest_year_count": 1},
                {"year": 2020, "complete_country_count": 3, "longest_year_count": 2},
                {"year": 2021, "complete_country_count": 2, "longest_year_count": 2},
            ],
        })
        self.assertEqual(rows, original)
        self.assertEqual(find_panel_windows(list(reversed(rows)), 2), result)
        self.assertEqual(find_panel_windows(rows), find_panel_windows(rows, 3))
        self.assertEqual(find_panel_windows(rows)["windows"], [
            {"start_year": 2020, "end_year": 2020, "country_codes": ["CAN", "IND", "USA"]},
        ])

    def test_missing_calendar_year_separates_ties_and_each_keeps_its_full_cohort(self):
        rows = [
            *complete(2017, "USA", "CAN", "IND"), *complete(2018, "IND", "USA", "CAN"),
            *complete(2020, "CAN", "USA"), *complete(2021, "CAN", "IND", "USA"),
        ]
        result = find_panel_windows(rows, 2)
        self.assertEqual(result["windows"], [
            {"start_year": 2017, "end_year": 2018, "country_codes": ["CAN", "IND", "USA"]},
            {"start_year": 2020, "end_year": 2021, "country_codes": ["CAN", "USA"]},
        ])
        self.assertEqual([(r["year"], r["longest_year_count"]) for r in result["by_end_year"]],
                         [(2017, 1), (2018, 2), (2020, 1), (2021, 2)])
        self.assertEqual([r["window_count"] for r in result["by_minimum_countries"]], [2, 2, 1])

    def test_thresholds_count_periods_once_and_discard_shorter_ties(self):
        # Earlier one-year periods tie until a longer pair arrives. Requiring
        # one country still counts each interval once, even when three qualify.
        rows = [*complete(2012, "IND", "CAN"), *complete(2014, "CAN", "IND"),
                *complete(2016, "USA", "CAN", "IND"), *complete(2017, "USA", "CAN", "IND"),
                {"year": 2017, "country_code": "BRA", "complete_case": False}]
        summary = find_panel_windows(rows)["by_minimum_countries"]
        self.assertEqual([(r["minimum_countries"], r["longest_year_count"], r["window_count"])
                          for r in summary], [(1, 2, 1), (2, 2, 1), (3, 2, 1), (4, 0, 0)])
        for row in summary:
            result = find_panel_windows(rows, row["minimum_countries"])
            self.assertEqual(result["by_minimum_countries"], summary)
            self.assertEqual(result["longest_year_count"], row["longest_year_count"])
            self.assertEqual(len(result["windows"]), row["window_count"])

    def test_absent_country_and_incomplete_row_each_interrupt_a_run(self):
        rows = [
            *complete(2017, "CAN"), *complete(2018, "IND"), *complete(2019, "CAN"),
            {"year": 2020, "country_code": "CAN", "complete_case": False},
            *complete(2021, "CAN"), *complete(2022, "CAN"),
        ]
        result = find_panel_windows(rows, 1)
        self.assertEqual([r["longest_year_count"] for r in result["by_end_year"]],
                         [1, 1, 1, 0, 1, 2])
        self.assertEqual(result["windows"], [
            {"start_year": 2021, "end_year": 2022, "country_codes": ["CAN"]},
        ])

    def test_default_counts_never_complete_countries_and_zero_is_available(self):
        rows = [
            {"year": 2022, "country_code": "USA", "complete_case": True,
             "population_value": "0", "population_source_obs_status": "estimated"},
            {"year": 2022, "country_code": "IND", "complete_case": False},
        ]
        self.assertEqual(find_panel_windows(rows), {
            "country_count": 2,
            "minimum_countries": 2,
            "longest_year_count": 0,
            "windows": [],
            "by_minimum_countries": [
                {"minimum_countries": 1, "longest_year_count": 1, "window_count": 1},
                {"minimum_countries": 2, "longest_year_count": 0, "window_count": 0},
            ],
            "by_end_year": [{"year": 2022, "complete_country_count": 1, "longest_year_count": 0}],
        })
        self.assertEqual(find_panel_windows(rows, 1)["windows"], [
            {"start_year": 2022, "end_year": 2022, "country_codes": ["USA"]},
        ])

    def test_empty_input_fails_but_an_all_incomplete_year_is_retained(self):
        with self.assertRaises(EvidenceError):
            find_panel_windows([])
        result = find_panel_windows([{"year": 2019, "country_code": "CAN", "complete_case": False}])
        self.assertEqual(result["windows"], [])
        self.assertEqual(result["by_end_year"], [
            {"year": 2019, "complete_country_count": 0, "longest_year_count": 0},
        ])

    def test_threshold_must_be_a_strict_integer_within_the_country_union(self):
        rows = complete(2020, "IND", "CAN")
        for invalid in (False, True, 1.0, "1", -1, 0, 3):
            with self.subTest(invalid=invalid), self.assertRaises(EvidenceError):
                find_panel_windows(rows, invalid)


if __name__ == "__main__":
    unittest.main()
