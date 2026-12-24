import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import torquelab as t


def video(category="facts", i=0):
    return {"id": f"test-{i}", "category": category, "topic": f"Distinct topic {i}",
            "title": f"Test title {i}", "description": "Test description",
            "hashtags": ["#Cars"], "made_for_kids": False, "facts_reviewed": True,
            "sources": [{"url": "https://example.com/one", "claim": "Claim one"},
                        {"url": "https://example.org/two", "claim": "Claim two"}],
            "scenes": [{"narration": "These are twenty sample words for the purpose of testing the schema without pretending to provide verified real automotive facts.",
                        "visual_reviewed": True, "asset": {"type": "local", "path": "test.png", "license": "Owned",
                                                          "author": "Owner"}} for _ in range(4)]}


class Validation(unittest.TestCase):
    def test_valid_batch(self):
        batch = {"date": "2026-12-24", "videos": [video(c, i) for i, c in enumerate(t.CATEGORIES)]}
        self.assertEqual(len(t.validate_batch(batch)[1]), 5)

    def test_missing_category(self):
        with self.assertRaises(ValueError):
            t.validate_batch({"date": "2026-12-24", "videos": [video("facts", i) for i in range(5)]})

    def test_unsafe_id(self):
        v = video()
        v["id"] = "../escape"
        with self.assertRaises(ValueError):
            t.validate_video(v)

    def test_no_facts_review(self):
        v = video()
        v["facts_reviewed"] = False
        with self.assertRaises(ValueError):
            t.validate_video(v)

    def test_duplicate_sources(self):
        v = video()
        v["sources"][1]["url"] = v["sources"][0]["url"]
        with self.assertRaises(ValueError):
            t.validate_video(v)

    def test_bad_local_license(self):
        v = video()
        v["scenes"][0]["asset"]["license"] = "CC BY-NC"
        with self.assertRaises(ValueError):
            t.validate_video(v)

    def test_visual_review(self):
        v = video()
        v["scenes"][0]["visual_reviewed"] = False
        with self.assertRaises(ValueError):
            t.validate_video(v)

    def test_local_traversal(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "assets").mkdir()
            (root / "test.png").write_bytes(b"not an image")
            a = {"type": "local", "path": "../test.png", "license": "Owned", "author": "Owner"}
            with self.assertRaises(ValueError):
                t.resolve_asset(a, root, root / "assets", "")

    def test_commons_license_rejection(self):
        raw = {"query": {"pages": {"1": {"imageinfo": [{"extmetadata": {
            "LicenseShortName": {"value": "CC BY-NC 4.0"}}}]}}}}
        with tempfile.TemporaryDirectory() as d, patch.object(t, "fetch", return_value=json.dumps(raw).encode()):
            with self.assertRaises(ValueError):
                t.commons_asset({"file": "File:test.jpg"}, Path(d), "test")

    def test_commons_credit(self):
        raw = {"query": {"pages": {"1": {"imageinfo": [{
            "mime": "image/jpeg", "url": "https://upload.wikimedia.org/test.jpg",
            "descriptionurl": "https://commons.wikimedia.org/wiki/File:Test.jpg",
            "extmetadata": {"LicenseShortName": {"value": "CC BY 4.0"},
                            "LicenseUrl": {"value": t.LICENSES["CC BY 4.0"]},
                            "Artist": {"value": "<b>Test Author</b>"}}}]}}}}
        with tempfile.TemporaryDirectory() as d, patch.object(t, "fetch", side_effect=[json.dumps(raw).encode(), b"image"]):
            path, credit = t.commons_asset({"file": "File:test.jpg"}, Path(d), "test")
            self.assertEqual(credit["author"], "Test Author")
            self.assertEqual(path.read_bytes(), b"image")

    def test_captions(self):
        self.assertEqual(t.ass_time(61.34), "0:01:01.34")
        self.assertEqual(t.ass_text("{bad}"), "(bad)")
        self.assertEqual(t.srt_time(61.34), "00:01:01,340")
        self.assertTrue(all(len(x.split()) <= 10 for x in t.phrases(video()["scenes"][0]["narration"])))

    def test_upload_locked_private(self):
        manifest = {"video": video(), "demo": False, "credits": [{"author": "A", "license": "CC BY 4.0",
                    "license_url": t.LICENSES["CC BY 4.0"], "source": "https://example.org/asset",
                    "changes": "resized"}]}
        manifest["credits"] *= len(manifest["video"]["scenes"])
        body = t.upload_body(manifest)
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertNotIn("publishAt", body["status"])
        self.assertIn("CC BY 4.0", body["snippet"]["description"])
        manifest["demo"] = True
        with self.assertRaises(ValueError):
            t.upload_body(manifest)

    def test_ledger(self):
        with tempfile.TemporaryDirectory() as d:
            db = t.db_open(Path(d) / "jobs.db")
            v = video()
            self.assertEqual(t.reserve(db, "2026-12-24", v), "pending")
            t.mark(db, v["id"], "rendered")
            self.assertEqual(t.reserve(db, "2026-12-24", v), "rendered")
            t.mark(db, v["id"], "uploading")
            self.assertEqual(t.reserve(db, "2026-12-24", v), "uploading")
            changed = copy.deepcopy(v)
            changed["title"] = "changed"
            with self.assertRaises(ValueError):
                t.reserve(db, "2026-12-24", changed)
            duplicate = video("history", 1)
            duplicate["topic"] = v["topic"]
            with self.assertRaises(ValueError):
                t.reserve(db, "2026-12-25", duplicate)
            db.close()


if __name__ == "__main__":
    unittest.main()
