import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import agent


class CourseLookupTests(unittest.TestCase):
    def test_extracts_credit_values_near_course_code(self):
        text = (
            "ENG 101 English Composition. Prerequisite: placement. "
            "Credits: 3 credit hours. ENG 102 has 4 credits."
        )

        credits = agent._extract_credits_near_course(text, "ENG", "101")

        self.assertEqual(credits, ["3"])

    def test_extracts_plain_credit_value_from_catalog_table(self):
        soup = agent.BeautifulSoup(
            """
            <table>
              <tr><th>Course</th><th>Title</th><th>Credits</th></tr>
              <tr><td>ENG 101</td><td>English Composition</td><td>3.00</td></tr>
            </table>
            """,
            "html.parser",
        )

        credits = agent._extract_credits_from_tables(soup, "ENG", "101")

        self.assertEqual(credits, ["3.00"])

    def test_uses_search_snippet_when_page_has_no_credit_value(self):
        response = SimpleNamespace(
            headers={"content-type": "text/html"},
            text="<title>Course catalog</title><p>ENG 101 Composition</p>",
            raise_for_status=Mock(),
        )

        with patch.object(agent.requests, "get", return_value=response):
            source = agent._fetch_source(
                {
                    "title": "Yavapai course catalog",
                    "href": "https://catalog.yc.edu/courses/eng-101",
                    "body": "ENG 101 English Composition, 3 credit hours",
                },
                "ENG",
                "101",
            )

        self.assertEqual(source["credits"], ["3"])
        self.assertEqual(source["credit_source"], "search-result snippet")

    def test_lookup_fetches_catalog_and_caches_result(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            cache_path = Path(temp_dir) / "catalog.sqlite3"
            search = Mock()
            search.text.return_value = [
                {
                    "title": "Yavapai College Catalog 2025-2026",
                    "href": "https://catalog.yc.edu/courses/eng-101",
                    "body": "ENG 101 English Composition credits",
                }
            ]
            response = SimpleNamespace(
                headers={"content-type": "text/html"},
                text=(
                    "<title>Yavapai College Catalog 2025-2026</title>"
                    "<h1>ENG 101 English Composition</h1>"
                    "<p>Credits: 3 credit hours</p>"
                ),
                raise_for_status=Mock(),
            )

            with (
                patch.object(agent, "_cache_path", return_value=cache_path),
                patch.object(agent, "DDGS", return_value=search) as ddgs_factory,
                patch.object(agent.requests, "get", return_value=response) as get,
            ):
                first_result = agent.fetch_course_credits(
                    "Yavapai College", "ENG", "101", "2025-2026"
                )
                second_result = agent.fetch_course_credits(
                    "yavapai college", "eng", "101", "2025-2026"
                )

            self.assertFalse(first_result["cached"])
            self.assertTrue(second_result["cached"])
            self.assertEqual(first_result["sources"][0]["credits"], ["3"])
            self.assertEqual(
                first_result["sources"][0]["catalog_year"], "2025-2026"
            )
            search.text.assert_called_once()
            ddgs_factory.assert_called_once_with(timeout=6)
            get.assert_called_once()

    def test_cache_key_includes_catalog_year(self):
        current_year_key = agent._cache_key("School", "ENG", "101", "2025-2026")
        previous_year_key = agent._cache_key("School", "ENG", "101", "2024-2025")

        self.assertNotEqual(current_year_key, previous_year_key)

    def test_summarizes_matching_values_across_sources(self):
        summary = agent.summarize_credit_values(
            [
                {"credits": ["3.00"], "fetch_error": None},
                {"credits": ["3"], "fetch_error": None},
            ]
        )

        self.assertEqual(summary, {"3": 2})

    def test_preserves_conflicting_credit_values(self):
        summary = agent.summarize_credit_values(
            [
                {"credits": ["3"], "fetch_error": None},
                {"credits": ["4"], "fetch_error": None},
            ]
        )

        self.assertEqual(summary, {"3": 1, "4": 1})


if __name__ == "__main__":
    unittest.main()
