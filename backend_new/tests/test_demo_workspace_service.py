import os
import json
import tempfile
import unittest

os.environ["STORY_DEMO_USE_LLM"] = "0"
os.environ["STORY_ALLOW_FALLBACK"] = "1"

from story_client import demo_workspace_service as service


class DemoWorkspaceServiceTest(unittest.TestCase):
    def test_branch_lineage_is_recorded_in_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            service.SESS_ROOT = tmp
            try:
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_branch_test",
                    episode_title="Warehouse",
                    world_name="Revision Warehouse",
                    oc_names=["Alice", "Viktor"],
                    outline="Alice investigates missing files.",
                )
                beat1 = service.initialize_sub_episode(
                    "saga_branch_test",
                    ep["episode_id"],
                    "Alice arrives at the district.",
                    ["Alice"],
                )
                beat2 = service.initialize_sub_episode(
                    "saga_branch_test",
                    ep["episode_id"],
                    "Alice meets Viktor and decides to trust him for now.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat1["subepisode_id"],
                )
                branch = service.initialize_sub_episode(
                    "saga_branch_test",
                    ep["episode_id"],
                    "Alice confronts Viktor instead of hiding suspicion.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat2["subepisode_id"],
                    is_branch=True,
                )

                timeline = service.build_story_timeline("saga_branch_test", ep["episode_id"])
                branch_beat = next(item for item in timeline["beats"] if item["subepisode_id"] == branch["subepisode_id"])
                branch_edges = [edge for edge in timeline["edges"] if edge["type"] == "branch_from"]

                self.assertEqual(branch_beat["branch_from"], beat2["subepisode_id"])
                self.assertNotEqual(branch_beat["branch_id"], "main")
                self.assertEqual(branch_beat["display_label"], "Beat 2-1")
                self.assertEqual(len(branch_edges), 1)
            finally:
                service.SESS_ROOT = original_root

    def test_generated_beat_updates_agent_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            service.SESS_ROOT = tmp
            try:
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_memory_test",
                    episode_title="Warehouse",
                    world_name="Revision Warehouse",
                    oc_names=["Alice"],
                    outline="Alice investigates missing goods.",
                    oc_profiles=[{
                        "name": "Alice",
                        "personality": "Careful, observant, and guarded under pressure.",
                        "ability": "Finds small physical inconsistencies at a scene.",
                    }],
                )
                beat = service.initialize_sub_episode(
                    "saga_memory_test",
                    ep["episode_id"],
                    "Alice enters the warehouse and finds goods missing.",
                    ["Alice"],
                )

                memory = service._load_episode("saga_memory_test", ep["episode_id"])["agent_memory"]["Alice"]

                self.assertIn("short_term_memory", memory)
                self.assertTrue(memory["short_term_memory"])
                self.assertEqual(memory["last_state"]["emotion"], "uncertain")
                self.assertIn("story", beat)
                self.assertNotIn("author intent", beat["story"].lower())
            finally:
                service.SESS_ROOT = original_root

    def test_finalize_replaces_old_instruction_template_story(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            service.SESS_ROOT = tmp
            try:
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_cleanup_test",
                    episode_title="Warehouse",
                    world_name="Revision Warehouse",
                    oc_names=["Alice", "Viktor"],
                    outline="Alice investigates missing goods.",
                )
                beat = service.initialize_sub_episode(
                    "saga_cleanup_test",
                    ep["episode_id"],
                    "Alice gets to see Viktor in the warehouse.",
                    ["Alice", "Viktor"],
                )
                sub_base = service._sub_base("saga_cleanup_test", ep["episode_id"], beat["subepisode_id"])
                service._write_text(
                    sub_base / "draft" / "story.txt",
                    "Alice and Viktor move the story forward from the accepted workspace state. "
                    "Guided by the new intent, Alice gets to see Viktor.",
                )

                final = service.finalize_subepisode_story_only(
                    "saga_cleanup_test",
                    ep["episode_id"],
                    beat["subepisode_id"],
                )

                self.assertNotIn("guided by the new intent", final["story"].lower())
                self.assertNotIn("accepted workspace state", final["story"].lower())
                self.assertIn("Viktor", final["story"])
            finally:
                service.SESS_ROOT = original_root

    def test_branch_generation_does_not_overwrite_main_agent_memory(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            service.SESS_ROOT = tmp
            try:
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_branch_memory_test",
                    episode_title="Warehouse",
                    world_name="Revision Warehouse",
                    oc_names=["Alice", "Viktor"],
                    outline="Alice investigates missing goods.",
                )
                beat1 = service.initialize_sub_episode(
                    "saga_branch_memory_test",
                    ep["episode_id"],
                    "Alice enters the warehouse.",
                    ["Alice"],
                )
                main_memory_before = service._load_episode(
                    "saga_branch_memory_test",
                    ep["episode_id"],
                )["agent_memory"]["Alice"]["last_state"].copy()

                service.initialize_sub_episode(
                    "saga_branch_memory_test",
                    ep["episode_id"],
                    "Alice confronts Viktor in an alternative branch.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat1["subepisode_id"],
                    is_branch=True,
                )
                main_memory_after = service._load_episode(
                    "saga_branch_memory_test",
                    ep["episode_id"],
                )["agent_memory"]["Alice"]["last_state"]

                self.assertEqual(main_memory_after, main_memory_before)
            finally:
                service.SESS_ROOT = original_root

    def test_revision_scope_reconsiders_later_beats_with_shared_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            service.SESS_ROOT = tmp
            try:
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_revision_scope_test",
                    episode_title="Warehouse",
                    world_name="Revision Warehouse",
                    oc_names=["Alice", "Marcus", "Viktor"],
                    outline="Alice investigates missing goods.",
                )
                beat1 = service.initialize_sub_episode(
                    "saga_revision_scope_test",
                    ep["episode_id"],
                    "Alice enters the warehouse.",
                    ["Alice"],
                )
                beat2 = service.initialize_sub_episode(
                    "saga_revision_scope_test",
                    ep["episode_id"],
                    "Alice meets Viktor and decides to trust him for now.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat1["subepisode_id"],
                )
                beat3 = service.initialize_sub_episode(
                    "saga_revision_scope_test",
                    ep["episode_id"],
                    "Alice calls Marcus after speaking with Viktor.",
                    ["Alice", "Marcus"],
                    parent_beat_id=beat2["subepisode_id"],
                )

                revision = service.rewrite_story(
                    "saga_revision_scope_test",
                    ep["episode_id"],
                    beat2["subepisode_id"],
                    "Make Alice suspicious of Viktor from this beat onward.",
                    selected_characters=["Alice", "Viktor"],
                )
                reconsider_ids = {
                    item["beat_id"]
                    for item in revision["dependency_analysis"]["reconsider"]
                }
                timeline = service.build_story_timeline("saga_revision_scope_test", ep["episode_id"])
                beat3_node = next(item for item in timeline["beats"] if item["subepisode_id"] == beat3["subepisode_id"])

                self.assertIn(beat3["subepisode_id"], reconsider_ids)
                self.assertEqual(beat3_node["status"], "reconsider")
                self.assertIn("Alice", beat3_node["shared_characters"])
                beat3_scope = next(
                    item for item in revision["dependency_analysis"]["reconsider"]
                    if item["beat_id"] == beat3["subepisode_id"]
                )
                self.assertEqual(beat3_scope["recommendation"], "less_need_to_revise")
                self.assertFalse(beat3_scope["selected_by_default"])
                self.assertIn("Alice", timeline["agent_memory"])
                self.assertIn("last_state", timeline["agent_memory"]["Alice"])
                self.assertIn("Alice", beat3_node["character_state_snapshot"])
                self.assertIn("Alice", beat3_node["collected_info"])
            finally:
                service.SESS_ROOT = original_root

    def test_revision_scope_preserves_later_beats_without_shared_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            original_call = service._call_llm_json
            service.SESS_ROOT = tmp
            try:
                def fake_call(system_prompt, user_prompt, fallback, max_tokens=1600):
                    if "classify downstream effects" in system_prompt.lower():
                        later = {
                            beat["subepisode_id"]: beat
                            for beat in json.loads(user_prompt)["later_beats"]
                        }
                        c_only_id = next(iter(later))
                        return {
                            "direct_target": fallback["direct_target"],
                            "reconsider": [{
                                "beat_id": c_only_id,
                                "title": later[c_only_id]["title"],
                                "reason": "Incorrectly marked by model.",
                                "shared_characters": [],
                                "recommendation": "very_need_to_revise",
                                "selected_by_default": True,
                            }],
                            "preserve": [],
                            "llm_used": True,
                        }
                    return original_call(system_prompt, user_prompt, fallback, max_tokens=max_tokens)

                service._call_llm_json = fake_call
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_no_overlap_scope_test",
                    episode_title="Warehouse",
                    world_name="",
                    oc_names=["Alice", "Viktor", "Clara"],
                    outline="Alice investigates missing goods.",
                )
                beat1 = service.initialize_sub_episode(
                    "saga_no_overlap_scope_test",
                    ep["episode_id"],
                    "Alice enters the warehouse.",
                    ["Alice"],
                )
                beat2 = service.initialize_sub_episode(
                    "saga_no_overlap_scope_test",
                    ep["episode_id"],
                    "Alice and Viktor argue about the missing files.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat1["subepisode_id"],
                )
                c_only = service.initialize_sub_episode(
                    "saga_no_overlap_scope_test",
                    ep["episode_id"],
                    "Clara finds a separate archive receipt.",
                    ["Clara"],
                    parent_beat_id=beat2["subepisode_id"],
                )

                revision = service.rewrite_story(
                    "saga_no_overlap_scope_test",
                    ep["episode_id"],
                    beat2["subepisode_id"],
                    "Make Alice suspicious of Viktor from this beat onward.",
                    selected_characters=["Alice", "Viktor"],
                )
                reconsider_ids = {
                    item["beat_id"]
                    for item in revision["dependency_analysis"]["reconsider"]
                }
                preserve_ids = {
                    item["beat_id"]
                    for item in revision["dependency_analysis"]["preserve"]
                }

                self.assertNotIn(c_only["subepisode_id"], reconsider_ids)
                self.assertIn(c_only["subepisode_id"], preserve_ids)

                service.accept_revision(
                    "saga_no_overlap_scope_test",
                    ep["episode_id"],
                    beat2["subepisode_id"],
                    propagate_beat_ids=[c_only["subepisode_id"]],
                )
                timeline = service.build_story_timeline("saga_no_overlap_scope_test", ep["episode_id"])
                c_only_node = next(item for item in timeline["beats"] if item["subepisode_id"] == c_only["subepisode_id"])
                self.assertNotEqual(c_only_node["status"], "auto_revised")
            finally:
                service._call_llm_json = original_call
                service.SESS_ROOT = original_root

    def test_accept_revision_does_not_propagate_preserved_shared_character_beat(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            original_call = service._call_llm_json
            service.SESS_ROOT = tmp
            try:
                def fake_call(system_prompt, user_prompt, fallback, max_tokens=1600):
                    if "classify downstream effects" in system_prompt.lower():
                        later = json.loads(user_prompt)["later_beats"]
                        beat = later[0]
                        return {
                            "direct_target": fallback["direct_target"],
                            "reconsider": [],
                            "preserve": [{
                                "beat_id": beat["subepisode_id"],
                                "title": beat["title"],
                                "reason": "Same character appears, but the event still holds without contradiction.",
                                "shared_characters": ["Alice"],
                                "recommendation": "preserve",
                                "selected_by_default": False,
                            }],
                            "llm_used": True,
                        }
                    return original_call(system_prompt, user_prompt, fallback, max_tokens=max_tokens)

                service._call_llm_json = fake_call
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_preserve_accept_test",
                    episode_title="Warehouse",
                    world_name="",
                    oc_names=["Alice", "Viktor"],
                    outline="Alice investigates missing goods.",
                )
                beat1 = service.initialize_sub_episode(
                    "saga_preserve_accept_test",
                    ep["episode_id"],
                    "Alice enters the warehouse.",
                    ["Alice"],
                )
                beat2 = service.initialize_sub_episode(
                    "saga_preserve_accept_test",
                    ep["episode_id"],
                    "Alice and Viktor argue about the missing files.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat1["subepisode_id"],
                )
                preserved = service.initialize_sub_episode(
                    "saga_preserve_accept_test",
                    ep["episode_id"],
                    "Alice finds the receipt under a floorboard.",
                    ["Alice"],
                    parent_beat_id=beat2["subepisode_id"],
                )

                revision = service.rewrite_story(
                    "saga_preserve_accept_test",
                    ep["episode_id"],
                    beat2["subepisode_id"],
                    "Make Alice suspicious of Viktor from this beat onward.",
                    selected_characters=["Alice", "Viktor"],
                )
                preserve_ids = {
                    item["beat_id"]
                    for item in revision["dependency_analysis"]["preserve"]
                }
                self.assertIn(preserved["subepisode_id"], preserve_ids)

                accepted = service.accept_revision(
                    "saga_preserve_accept_test",
                    ep["episode_id"],
                    beat2["subepisode_id"],
                    propagate_beat_ids=[preserved["subepisode_id"]],
                )
                self.assertEqual(accepted["propagated"], [])
                timeline = service.build_story_timeline("saga_preserve_accept_test", ep["episode_id"])
                preserved_node = next(item for item in timeline["beats"] if item["subepisode_id"] == preserved["subepisode_id"])
                self.assertNotEqual(preserved_node["status"], "auto_revised")
            finally:
                service._call_llm_json = original_call
                service.SESS_ROOT = original_root

    def test_branch_generation_uses_parent_history_not_future_main_beats(self):
        with tempfile.TemporaryDirectory() as tmp:
            original_root = service.SESS_ROOT
            original_generate = service._generate_beat_payload
            captured = []
            service.SESS_ROOT = tmp
            try:
                def fake_generate(instruction, characters, beat_index, episode, previous_beats, lineage=None):
                    captured.append([beat.get("subepisode_id") for beat in previous_beats])
                    return original_generate(instruction, characters, beat_index, episode, previous_beats, lineage)

                service._generate_beat_payload = fake_generate
                ep = service.initialize_episode(
                    user_id="user123",
                    saga_id="saga_branch_context_test",
                    episode_title="Warehouse",
                    world_name="Revision Warehouse",
                    oc_names=["Alice", "Viktor"],
                    outline="Alice investigates missing goods.",
                )
                beat1 = service.initialize_sub_episode(
                    "saga_branch_context_test",
                    ep["episode_id"],
                    "Beat one.",
                    ["Alice"],
                )
                beat2 = service.initialize_sub_episode(
                    "saga_branch_context_test",
                    ep["episode_id"],
                    "Beat two.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat1["subepisode_id"],
                )
                beat3 = service.initialize_sub_episode(
                    "saga_branch_context_test",
                    ep["episode_id"],
                    "Beat three.",
                    ["Alice"],
                    parent_beat_id=beat2["subepisode_id"],
                )
                service.initialize_sub_episode(
                    "saga_branch_context_test",
                    ep["episode_id"],
                    "Alternative from beat two.",
                    ["Alice", "Viktor"],
                    parent_beat_id=beat2["subepisode_id"],
                    is_branch=True,
                )

                branch_context = captured[-1]
                self.assertIn(beat1["subepisode_id"], branch_context)
                self.assertIn(beat2["subepisode_id"], branch_context)
                self.assertNotIn(beat3["subepisode_id"], branch_context)
            finally:
                service._generate_beat_payload = original_generate
                service.SESS_ROOT = original_root


if __name__ == "__main__":
    unittest.main()
