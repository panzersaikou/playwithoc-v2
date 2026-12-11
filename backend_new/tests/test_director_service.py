import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from story_client import director_service


class DirectorServiceTest(unittest.TestCase):
    def test_build_story_timeline_from_local_saga_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            ep = Path(tmp) / "demo" / "episodes" / "ep1"
            sub = ep / "subepisodes" / "sub1"
            (ep / "init").mkdir(parents=True)
            (sub / "init").mkdir(parents=True)
            (sub / "turns" / "1").mkdir(parents=True)
            (sub / "final").mkdir(parents=True)

            (ep / "init" / "director.json").write_text(
                json.dumps({"episode_intent": "Find the hidden signal."}),
                encoding="utf-8",
            )
            (sub / "init" / "director.json").write_text(
                json.dumps({"goal": "Mira questions Leon", "scene": "Inside the workshop."}),
                encoding="utf-8",
            )
            (sub / "turns" / "1" / "merged_text.txt").write_text(
                "Mira: What did you hide?",
                encoding="utf-8",
            )
            (sub / "final" / "story.txt").write_text(
                "Mira caught Leon beside the broken signal box.",
                encoding="utf-8",
            )

            with patch.object(director_service, "SESS_ROOT", tmp):
                timeline = director_service.build_story_timeline("demo")

            self.assertEqual(len(timeline["nodes"]), 2)
            self.assertEqual(timeline["nodes"][0]["type"], "episode")
            self.assertEqual(timeline["nodes"][1]["type"], "subepisode")
            self.assertEqual(timeline["nodes"][1]["status"], "finalized")
            self.assertEqual(timeline["nodes"][1]["turn_count"], 1)
            self.assertEqual(timeline["edges"][0]["type"], "next_subepisode")

    def test_build_scene_panel_story_prefers_final_story(self):
        with tempfile.TemporaryDirectory() as tmp:
            sub = Path(tmp) / "demo" / "episodes" / "ep1" / "subepisodes" / "sub1"
            (sub / "init").mkdir(parents=True)
            (sub / "final").mkdir(parents=True)
            (sub / "init" / "director.json").write_text(
                json.dumps({"goal": "Mira questions Leon"}),
                encoding="utf-8",
            )
            (sub / "final" / "story.txt").write_text(
                "Mira stood on the left side of the frame.",
                encoding="utf-8",
            )

            with patch.object(director_service, "SESS_ROOT", tmp):
                panel = director_service.build_scene_panel_story("demo", "ep1", "sub1")

            self.assertEqual(panel["title"], "Mira questions Leon")
            self.assertEqual(panel["source"], "final_story")
            self.assertIn("left side", panel["story"])


if __name__ == "__main__":
    unittest.main()
