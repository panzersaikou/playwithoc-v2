import ast
from copy import deepcopy
from pathlib import Path
import typing
import unittest

from storygraph.engine import analyze, baseline_scope, build_graph, materialize
from storygraph.fixtures import event, fact, get_scenario, information_story, references_story, scenarios
from storygraph.model import ValidationError, validate_story, validate_weights


class EngineTests(unittest.TestCase):
    def test_hand_authored_expected_impact_sets(self):
        for case in scenarios():
            with self.subTest(case=case["id"]):
                result=analyze(case["story"],case["target_id"],case["patch"])
                self.assertEqual({r["event_id"] for r in result["impacts"] if r["mandatory"]},set(case["expected_rewrite"]))

    def test_no_shared_person_still_propagates(self):
        case=get_scenario("cross_character")
        out=analyze(case["story"],case["target_id"],case["patch"])
        row=next(r for r in out["impacts"] if r["event_id"]=="e4")
        self.assertEqual(row["baseline"],"preserve")
        self.assertEqual(row["decision"],"rewrite")
        self.assertEqual([p["to"] for p in row["path"]],["e2","e4"])

    def test_independent_source_stops_mandatory_cascade(self):
        case=get_scenario("alternative_source")
        out=analyze(case["story"],case["target_id"],case["patch"])
        row=next(r for r in out["impacts"] if r["event_id"]=="e4")
        self.assertFalse(row["mandatory"])
        self.assertEqual(row["remaining_support"][0]["alternatives"][0]["sources"],["e3"])

    def test_truth_belief_and_speech_are_separate(self):
        s=information_story()
        s["events"][0]["effects"]=[]
        state=materialize(validate_story(s))
        self.assertFalse(state["events"]["e2"]["valid"])
        self.assertTrue(any(f["scope"]=="world" and f["key"]=="entrance" for f in state["state"]))
        self.assertFalse(any(f["scope"]=="viktor" for f in state["state"]))

    def test_zero_weights_cannot_hide_hard_dependencies(self):
        case=get_scenario("cross_character")
        out=analyze(case["story"],case["target_id"],case["patch"],
                    {"depends_on":0,"references":0,"shared_character":0,"shared_location":0})
        self.assertEqual({r["event_id"] for r in out["impacts"] if r["mandatory"]},{"e2","e4"})

    def test_shared_character_only_is_not_mandatory(self):
        case=get_scenario("cross_character")
        out=analyze(case["story"],case["target_id"],case["patch"])
        e5=next(r for r in out["impacts"] if r["event_id"]=="e5")
        self.assertEqual(e5["baseline"],"candidate")
        self.assertEqual(e5["decision"],"preserve")

    def test_weights_change_priority_not_contract(self):
        case=get_scenario("cross_character")
        a=analyze(case["story"],case["target_id"],case["patch"])
        b=analyze(case["story"],case["target_id"],case["patch"],{"shared_character":.9})
        a5=next(r for r in a["impacts"] if r["event_id"]=="e5")
        b5=next(r for r in b["impacts"] if r["event_id"]=="e5")
        self.assertLess(a5["score"],b5["score"])
        self.assertEqual(b5["decision"],"review")
        self.assertFalse(b5["mandatory"])

    def test_field_specific_reference(self):
        s=references_story()
        out=analyze(s,"e2",{"text":"Viktor 悄悄在码头偷走了档案。"})
        self.assertFalse(any(r["mandatory"] for r in out["impacts"]))

    def test_forward_mode_reports_earlier_conflict(self):
        case=get_scenario("event_references")
        out=analyze(case["story"],case["target_id"],case["patch"],mode="forward")
        self.assertIn({"event_id":"e0","reason":"outside_forward_scope"},out["conflicts"])

    def test_and_or_preconditions(self):
        s=information_story(True)
        target=next(e for e in s["events"] if e["id"]=="e4")
        target["requires"]=[[fact("mira","entrance","tower"),fact("viktor","entrance","tower")],
                            [fact("world","door_open",True)]]
        self.assertFalse(materialize(validate_story(s))["events"]["e4"]["valid"])
        s["initial_facts"].append(fact("world","door_open",True))
        s["events"][0]["status"]="cancelled"
        self.assertTrue(materialize(validate_story(s))["events"]["e4"]["valid"])

    def test_overwrite_then_removal_restores_previous_supported_value(self):
        s=information_story()
        s["events"].insert(1,event("new_info", 0,"纠正位置",["alice"],"workshop","Alice 纠正位置。",
                                  effects=[fact("alice","entrance","dock")]))
        s=validate_story(s)
        self.assertFalse(materialize(s)["events"]["e1"]["valid"])
        s["events"][0]["status"]="cancelled"
        self.assertTrue(materialize(s)["events"]["e1"]["valid"])

    def test_duplicate_ids_and_bad_references_rejected(self):
        for mutate in (lambda s:s["events"].append(deepcopy(s["events"][0])),
                       lambda s:s["events"][0]["references"].append({"event_id":"missing","kind":"recalls","fields":["status"],"required":True})):
            s=information_story();mutate(s)
            with self.assertRaises(ValidationError):validate_story(s)

    def test_nan_and_unknown_weights_rejected(self):
        for w in ({"decay":float('nan')},{"decay":1},{"bogus":.5}):
            with self.assertRaises(ValidationError):validate_weights(w)

    def test_revision_does_not_mutate_input(self):
        case=get_scenario("cross_character");original=deepcopy(case["story"])
        analyze(case["story"],case["target_id"],case["patch"])
        self.assertEqual(original,case["story"])

    def test_locked_target_and_invalid_patch_rejected(self):
        s=information_story();s["events"][0]["locked"]=True
        with self.assertRaises(ValidationError):analyze(s,"e1",{"text":"change"})
        with self.assertRaises(ValidationError):analyze(information_story(),"e1",{"order":9})

    def test_soft_cycles_terminate_and_do_not_force_rewrites(self):
        s=information_story()
        for e in s["events"]:e["participants"]=["alice"];e["location_id"]="workshop"
        out=analyze(validate_story(s),"e1",{"text":"另一种措辞"},{"shared_character":1,"shared_location":1,"decay":.99})
        self.assertFalse(any(r["mandatory"] for r in out["impacts"]))
        self.assertTrue(all(r["score"] <= 1 for r in out["impacts"]))

    def test_baseline_gate_matches_original_code_without_calling_a_model(self):
        path=Path(__file__).resolve().parents[1]/"baseline/original/backend_new/story_client/demo_workspace_service.py"
        tree=ast.parse(path.read_text())
        functions={"_revision_scope","_normalize_scope_items","_enforce_character_overlap_scope"}
        module=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in functions],type_ignores=[])
        import json
        env={"Dict":typing.Dict,"List":typing.List,"json":json,
             "_call_llm_json":lambda system,user,fallback,**kwargs:deepcopy(fallback)}
        exec(compile(module,str(path),'exec'),env)
        s=information_story();events=s["events"]
        beats=[{"subepisode_id":e["id"],"characters":e["participants"],"title":e["title"]} for e in events]
        actual=env["_revision_scope"]("withhold information",beats[0],beats[1:])
        actual_ids={r["beat_id"] for r in actual["reconsider"]}
        modeled_ids={r["event_id"] for r in baseline_scope(s,"e1") if r["decision"]=="candidate"}
        self.assertEqual(actual_ids,modeled_ids)


if __name__ == '__main__':unittest.main()
