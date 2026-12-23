import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import agent
from app import validate_inputs


class CourseCatalogSearchTests(unittest.TestCase):
    def test_only_school_and_subject_are_required(self):
        self.assertIsNone(validate_inputs("Arizona State University", "ENG"))
        self.assertEqual(validate_inputs("", "ENG"), "School name is required.")
        self.assertEqual(
            validate_inputs("Arizona State University", ""),
            "Course subject or prefix is required.",
        )

    def test_accepts_http_search_result_urls_and_skips_invalid_urls(self):
        self.assertEqual(
            agent._search_result_url(
                {
                    "href": "javascript:void(0)",
                    "url": "https://catalog.asu.edu/",
                }
            ),
            "https://catalog.asu.edu/",
        )
        self.assertEqual(
            agent._search_result_url({"href": "javascript:void(0)"}),
            "",
        )

    def test_matches_school_domain_acronym(self):
        self.assertTrue(
            agent._school_identity_matches(
                "Arizona State University",
                "https://catalog.asu.edu/courses",
            )
        )
        self.assertFalse(
            agent._school_identity_matches(
                "Arizona State University",
                "https://another-college.edu/catalog",
                "Course Catalog",
            )
        )

    def test_search_filters_unmatched_schools_and_caches_links(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            search = Mock()
            search.text.return_value = [
                {
                    "title": "ASU Academic Catalog",
                    "href": "https://catalog.asu.edu/",
                    "body": "Arizona State University academic catalog",
                },
                {
                    "title": "ENG courses at ASU",
                    "href": "https://catalog.asu.edu/courses/eng",
                    "body": "Arizona State University ENG courses",
                },
                {
                    "title": "Unrelated ENG catalog",
                    "href": "https://other-college.edu/eng",
                    "body": "English courses",
                },
                {
                    "title": "Invalid result",
                    "href": "javascript:void(0)",
                    "body": "",
                },
            ]

            with (
                patch.object(
                    agent, "_cache_path", return_value=Path(temp_dir) / "cache.sqlite3"
                ),
                patch.object(agent, "DDGS", return_value=search) as ddgs_factory,
            ):
                first_result = agent.find_course_catalogs(
                    "Arizona State University", "ENG"
                )
                second_result = agent.find_course_catalogs(
                    "arizona state university", "eng"
                )

            self.assertEqual(
                [source["url"] for source in first_result["sources"]],
                [
                    "https://catalog.asu.edu/courses/eng",
                    "https://catalog.asu.edu/",
                ],
            )
            self.assertFalse(first_result["cached"])
            self.assertTrue(second_result["cached"])
            search.text.assert_called_once_with(
                '"Arizona State University" "ENG" course catalog courses',
                max_results=12,
            )
            ddgs_factory.assert_called_once_with(timeout=6)

    def test_cache_key_includes_subject_and_school(self):
        key = agent._cache_key("Arizona State University", "ENG")

        self.assertEqual(
            key, agent._cache_key("arizona state university", "eng")
        )
        self.assertNotEqual(key, agent._cache_key("Arizona State University", "MAT"))
        self.assertNotEqual(key, agent._cache_key("Yavapai College", "ENG"))


if __name__ == "__main__":
    unittest.main()
