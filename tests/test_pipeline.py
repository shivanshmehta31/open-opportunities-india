"""Run: python -m unittest discover -s tests -v"""
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from pipeline import build
from pipeline.normalize import (classify_category, classify_level, clean_text,
                                is_india_eligible, to_iso_date)

FIX = Path(__file__).parent / "fixtures"


class Location(unittest.TestCase):
    def test_india_cities(self):
        for loc in ["Bengaluru, India", "Gurugram", "Delhi NCR", "Remote - India", "Navi Mumbai"]:
            self.assertTrue(is_india_eligible(loc), loc)

    def test_not_india(self):
        for loc in ["Indianapolis, IN", "San Francisco, CA", "Remote - US", "Remote (Europe)", ""]:
            self.assertFalse(is_india_eligible(loc), loc)

    def test_remote_rules(self):
        self.assertTrue(is_india_eligible("Remote (Worldwide)"))
        self.assertTrue(is_india_eligible("Remote - APAC"))
        self.assertFalse(is_india_eligible("Remote"))
        self.assertTrue(is_india_eligible("Remote", company_remote_ok=True))


class Level(unittest.TestCase):
    def test_levels(self):
        cases = {
            "Software Engineering Intern": "Internship",
            "Summer Analyst 2027": "Internship",
            "Graduate Engineer Trainee": "Entry level",
            "SDE 1": "Entry level",
            "Software Engineer I": "Entry level",
            "Associate Product Manager": "Entry level",
            "Associate Director, Sales": "Experienced",
            "Senior Backend Engineer": "Experienced",
            "Software Engineer II": "Experienced",
            "Backend Engineer": "Not specified",
        }
        for title, want in cases.items():
            self.assertEqual(classify_level(title), want, title)

    def test_experience_from_text_and_hint(self):
        self.assertEqual(classify_level("Data Analyst", "Requires 0-1 years of experience"), "Entry level")
        self.assertEqual(classify_level("Cloud Engineer", hint="Entry Level"), "Entry level")


class Misc(unittest.TestCase):
    def test_category(self):
        self.assertEqual(classify_category("Machine Learning Engineer"), "Data & AI")
        self.assertEqual(classify_category("Product Designer"), "Design")
        self.assertEqual(classify_category("Associate Product Manager"), "Product")
        self.assertEqual(classify_category("Android Developer"), "Software Engineering")

    def test_clean_and_dates(self):
        self.assertEqual(clean_text("&lt;p&gt;Hi &amp;amp; bye&lt;/p&gt;"), "Hi & bye")
        self.assertEqual(to_iso_date(1764500000000), "2025-11-30")
        self.assertEqual(to_iso_date("2026-11-30 10:00:00 UTC"), "2026-11-30")
        self.assertEqual(to_iso_date("2026-11-30T08:00:00.000Z"), "2026-11-30")


class EndToEnd(unittest.TestCase):
    def test_fixture_build(self):
        fresh, health = build.run_fixtures(FIX)
        self.assertFalse(health["greenhouse:brokenco"]["ok"])  # bad slug doesn't crash
        now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        jobs = build.merge(fresh, health, [], now)
        titles = [j["title"] for j in jobs]
        self.assertNotIn("Android Developer", titles)        # Indianapolis
        self.assertNotIn("Support Engineer", titles)         # Remote - US
        self.assertEqual(titles.count("Customer Success Associate"), 1)  # deduped
        dup = next(j for j in jobs if j["title"] == "Customer Success Associate")
        self.assertEqual(dup["source"], "Greenhouse")         # ATS beats aggregator

    def test_carry_over_when_source_fails(self):
        now = datetime(2026, 12, 2, tzinfo=timezone.utc)
        prev = [{"id": "x1", "origin": "lever:gone", "source": "Lever", "company": "Gone", "title": "Intern",
                 "location": "Pune", "posted": "2026-11-30", "first_seen": "2026-11-30",
                 "last_seen": "2026-12-01", "level": "Internship"}]
        health = {"lever:gone": {"ok": False, "error": "HTTP 500"}}
        jobs = build.merge([], health, prev, now)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["first_seen"], "2026-11-30")

    def test_main_writes_files(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "data"
            self.assertEqual(build.main(["--fixtures", str(FIX), "--prev", "/nonexistent", "--out", str(out)]), 0)
            meta = json.loads((out / "meta.json").read_text())
            self.assertGreater(meta["total"], 10)
            self.assertTrue((Path(d) / "feed.xml").exists())


if __name__ == "__main__":
    unittest.main()
