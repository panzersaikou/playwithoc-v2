import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from story_client import sub_turn_service_scene as service


class TurnServiceTest(unittest.TestCase):
    def test_turn_writes_frontend_display_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            sub_base = Path(tmp) / "saga" / "episodes" / "episode" / "subepisodes" / "sub"
            agents = sub_base / "init" / "agents"
            memories = sub_base / "memory" / "agents"
            agents.mkdir(parents=True)
            memories.mkdir(parents=True)
            (sub_base / "memory" / "global.json").write_text("{}", encoding="utf-8")
            (sub_base / "init" / "director.json").write_text("{}", encoding="utf-8")

            for name in ("Mira", "Leon"):
                (agents / f"{name}.card.json").write_text("{}", encoding="utf-8")
                (memories / f"{name}.memory.json").write_text("{}", encoding="utf-8")

            def fake_turn(*args, **kwargs):
                actor = args[1].splitlines()[1]
                return {
                    "stage_direction": "looks up",
                    "bubble_text": f"{actor} replies.",
                    "state_delta": {},
                }

            with patch.object(service, "SESS_ROOT", tmp), patch.object(
                service, "call_single_json", side_effect=fake_turn
            ):
                result = service.run_sub_constrained_turn(
                    "saga", "episode", "sub", "Talk.", ["Mira"]
                )

            self.assertEqual(result["actors"], ["Mira"])
            self.assertIn("Mira replies.", result["merged_text"])
            turn_dir = sub_base / "turns" / "1"
            display = json.loads((turn_dir / "display_messages.json").read_text(encoding="utf-8"))
            self.assertEqual(display["messages"][0]["speaker"], "Mira")
            self.assertTrue((turn_dir / "merged_text.txt").is_file())


if __name__ == "__main__":
    unittest.main()
