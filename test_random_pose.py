"""Pose composition tests; no ComfyUI installation required."""

import json
import importlib.util
import random
import re
import sys
from types import SimpleNamespace
import pytest

import nodes


@pytest.mark.parametrize(
    "pose_id, prose, compact",
    [
        (
            "yoga_warrior_ii",
            "Warrior II (Virabhadrasana II). Standing in a wide lunge, chest and hips facing the viewer. Front knee bent at ninety degrees over the ankle, front toes pointing sideways; back leg straight, back foot flat and parallel to the rear edge. Spine neutral; torso upright, centered between the legs. Arms extended straight out to the sides at shoulder height, palms down, in one line. Head turned to look along the front arm. Weight evenly split between the feet.",
            "warrior ii (virabhadrasana ii), standing in a wide lunge, chest and hips facing the viewer, arms extended straight out to the sides at shoulder height, palms down, in one line, front knee bent at ninety degrees over the ankle, front toes pointing sideways; back leg straight, back foot flat and parallel to the rear edge",
        ),
        (
            "box_orthodox_guard",
            "Orthodox boxing guard. Bladed stance, left side leading, body angled forty-five degrees to the viewer. Lead foot forward pointing at the target, rear foot a shoulder-width back and to the side, rear heel raised, knees bent about twenty degrees. Spine neutral, torso leaning slightly forward, lead shoulder raised. Both fists at cheek height, lead fist slightly forward, rear fist touching the rear cheek, elbows bent about ninety degrees and tucked to the ribs. Chin tucked down behind the lead shoulder, eyes looking up from under the brow. Weight split evenly, on the balls of both feet.",
            "orthodox boxing guard, bladed stance, left side leading, body angled forty-five degrees to the viewer, both fists at cheek height, lead fist slightly forward, rear fist touching the rear cheek, elbows bent about ninety degrees and tucked to the ribs, lead foot forward pointing at the target, rear foot a shoulder-width back and to the side, rear heel raised, knees bent about twenty degrees",
        ),
        (
            "portrait_three_quarter_hand_face",
            "Three-quarter turn, hand on the face. Torso three-quarter to the viewer. Spine neutral. One elbow bent and raised, fingertips touching the jaw; other arm relaxed below the frame. Head turned toward the viewer, cheek resting lightly on the fingers. Shoulders relaxed.",
            "three-quarter turn, hand on the face, torso three-quarter to the viewer, one elbow bent and raised, fingertips touching the jaw; other arm relaxed below the frame",
        ),
    ],
)
def test_spec_examples(pose_id, prose, compact):
    categories, _ = nodes.load_data()
    pose = next(p for category in categories for p in category["poses"] if p["id"] == pose_id)
    assert nodes.compose(pose, True) == (prose, compact)
    without_name = nodes.compose(pose, False)
    assert without_name[0] == prose.split(". ", 1)[1]
    assert compact == pose["name"].lower() + ", " + without_name[1]


def test_gesture_example_and_skip_rules():
    categories, gestures = nodes.load_data()
    poses = {p["id"]: (category["id"], p) for category in categories for p in category["poses"]}
    gesture = next(g for g in gestures if g["id"] == "g_peace_v")
    category, pose = poses["portrait_direct_gaze"]
    assert nodes.layer_gesture(category, pose, gesture)["arms_hands"] == gesture["text"]
    assert nodes.compose(nodes.layer_gesture(category, pose, gesture), True)[0] == (
        "Direct gaze, square on. Head and shoulders square to the viewer. Spine neutral, shoulders level and relaxed. Right hand raised, palm facing the viewer, index and middle fingers extended and spread in a V, ring and little fingers curled, thumb holding them down. Head level, eyes on the viewer, soft closed-mouth smile. Shoulders even."
    )
    for pose_id in ("yoga_warrior_ii",):
        cat, entry = poses[pose_id]
        assert nodes.layer_gesture(cat, entry, {**gesture, "framings": ["hands"]}) is entry
    cat, entry = next((c, p) for c in categories for p in c["poses"] if p["props"])
    assert nodes.layer_gesture(cat["id"], entry, gesture) is entry
    for category_id in ("gestures_friendly", "gestures_rude", "hands"):
        cat = next(c for c in categories if c["id"] == category_id)
        assert nodes.layer_gesture(category_id, cat["poses"][0], gesture) is cat["poses"][0]


def test_seed_group_and_rude_filter():
    assert nodes.generate_pose(42) == nodes.generate_pose(42)
    assert nodes.generate_pose(42) != nodes.generate_pose(43)
    assert {c.get("group") for c in nodes.load_data()[0] if c.get("group")} == set(nodes.GROUPS)
    for seed in range(200):
        assert nodes.pick_category("random", False, seed)["id"] != "gestures_rude"
        assert nodes.pick_category("group:sports", False, seed).get("group") == "sports"
        assert nodes.pick_gesture("random", False, seed)["tone"] != "rude"
    assert nodes.pick_category("gestures_rude", False, 1)["id"] == "gestures_rude"
    assert any(nodes.pick_category("random", True, seed)["id"] == "gestures_rude" for seed in range(1000))
    rude = next(g for g in nodes.load_data()[1] if g["tone"] == "rude")
    assert nodes.pick_gesture(rude["id"], False, 1) is None
    assert nodes.pick_gesture(rude["id"], True, 1) == rude
    assert "group:sports" in nodes.RandomPoseNode.INPUT_TYPES()["required"]["category"][0]


def test_gesture_output_reports_only_applied_text():
    gesture = next(g for g in nodes.load_data()[1] if g["id"] == "g_peace_v")
    applied = nodes.generate_pose(42, "portrait_upper_body", gesture_mode="fixed", gesture_fixed=gesture["id"])
    assert nodes.RandomPoseNode.RETURN_NAMES == ("pose_text", "pose_compact", "framing", "props", "gesture", "seed")
    assert nodes.RandomPoseNode.RETURN_TYPES == ("STRING",) * 5 + ("INT",)
    assert applied[4] == gesture["text"]
    assert gesture["text"] in applied[0]
    assert nodes.generate_pose(42, "hands", gesture_mode="fixed", gesture_fixed=gesture["id"])[4] == ""
    assert nodes.generate_pose(42, "portrait_upper_body", gesture_mode="off")[4] == ""


def test_fixed_and_allow_list_pose_selection():
    fixed = nodes.generate_pose(17, "boxing", pose_mode="fixed", pose_fixed="yoga_warrior_ii")
    assert fixed[0].startswith("Warrior II (Virabhadrasana II).")
    assert fixed[-1] == 17
    choices = {"Warrior II (Virabhadrasana II).", "Orthodox boxing guard."}
    for seed in range(20):
        output = nodes.generate_pose(seed, "hands", pose_mode="allow_list",
                                     pose_allow_list="yoga_warrior_ii, box_orthodox_guard")
        assert any(output[0].startswith(name) for name in choices)
        assert output[-1] == seed
        assert output == nodes.generate_pose(seed, "hands", pose_mode="allow_list",
                                             pose_allow_list="yoga_warrior_ii, box_orthodox_guard")
    with pytest.raises(ValueError, match="Unknown pose id.*missing_pose"):
        nodes.generate_pose(1, pose_mode="allow_list", pose_allow_list="yoga_warrior_ii, missing_pose")


def test_random_mode_keeps_previous_draw_order():
    for seed in (0, 42, 999):
        category = nodes.pick_category("random", False, seed)
        pose = random.Random(seed).choice(category["poses"])
        prose, compact = nodes.compose(pose)
        assert nodes.generate_pose(seed) == (prose, compact, pose["framing"],
                                            ", ".join(pose["props"]), "", seed)


def test_gesture_modes_and_rude_filter():
    gesture = next(g for g in nodes.load_data()[1] if g["id"] == "g_peace_v")
    rude = next(g for g in nodes.load_data()[1] if g["tone"] == "rude")
    base = dict(seed=42, pose_mode="fixed", pose_fixed="portrait_direct_gaze")
    assert nodes.generate_pose(**base, gesture_mode="allow_list", gesture_allow_list=gesture["id"])[4] == gesture["text"]
    assert nodes.generate_pose(**base, gesture_mode="fixed", gesture_fixed=rude["id"])[4] == ""
    assert nodes.generate_pose(**base, gesture_mode="fixed", gesture_fixed=rude["id"], allow_rude=True)[4] == rude["text"]
    assert nodes.generate_pose(**base, gesture_mode="allow_list", gesture_allow_list=rude["id"])[4] == ""
    hands_pose = next(c["poses"][0]["id"] for c in nodes.load_data()[0] if c["id"] == "hands")
    assert nodes.generate_pose(42, "boxing", pose_mode="fixed", pose_fixed=hands_pose,
                               gesture_mode="fixed", gesture_fixed=gesture["id"])[4] == ""
    with pytest.raises(ValueError, match="Unknown gesture id.*missing_gesture"):
        nodes.generate_pose(**base, gesture_mode="allow_list", gesture_allow_list="missing_gesture")


def test_fixed_gesture_ignores_framing_but_not_props():
    gesture = next(g for g in nodes.load_data()[1] if g["id"] == "g_finger_gun")
    assert "full_body" not in gesture["framings"]
    output = nodes.generate_pose(42, pose_mode="fixed", pose_fixed="yoga_warrior_ii",
                                 gesture_mode="fixed", gesture_fixed=gesture["id"])
    assert output[4] == gesture["text"]
    assert gesture["text"] in output[0]
    assert nodes.generate_pose(42, pose_mode="fixed", pose_fixed="biz_laptop_hold",
                               gesture_mode="fixed", gesture_fixed=gesture["id"])[4] == ""


def test_random_and_allow_list_filter_before_selection():
    gestures = nodes.load_data()[1]
    by_text = {gesture["text"]: gesture for gesture in gestures}
    for seed in range(100):
        output = nodes.generate_pose(seed, pose_mode="fixed", pose_fixed="yoga_warrior_ii",
                                     gesture_mode="random")
        assert output[4]
        assert "full_body" in by_text[output[4]]["framings"]

    finger_gun = next(g for g in gestures if g["id"] == "g_finger_gun")
    peace = next(g for g in gestures if g["id"] == "g_peace_v")
    output = nodes.generate_pose(42, pose_mode="fixed", pose_fixed="yoga_warrior_ii",
                                 gesture_mode="allow_list",
                                 gesture_allow_list=f"{finger_gun['id']}, {peace['id']}")
    assert output[4] == peace["text"]
    legs_pose = next(c["poses"][0]["id"] for c in nodes.load_data()[0] if c["id"] == "legs_feet")
    for mode in ("random", "allow_list"):
        assert nodes.generate_pose(42, pose_mode="fixed", pose_fixed=legs_pose,
                                   gesture_mode=mode, gesture_allow_list=finger_gun["id"])[4] == ""


def test_input_order_and_tooltips():
    required = nodes.RandomPoseNode.INPUT_TYPES()["required"]
    assert list(required) == ["seed", "category", "pose_mode", "pose_allow_list", "pose_fixed",
                              "include_name", "gesture_mode", "gesture_allow_list", "gesture_fixed", "allow_rude"]
    assert all(spec[1].get("tooltip") for spec in required.values())
    assert "yoga_warrior_ii" in required["pose_fixed"][0]
    assert sum(required["pose_fixed"][1]["pose_counts"].values()) == len(required["pose_fixed"][0])
    offset = 0
    for category in nodes.load_data()[0]:
        count = required["pose_fixed"][1]["pose_counts"][category["id"]]
        assert required["pose_fixed"][0][offset:offset + count] == [pose["id"] for pose in category["poses"]]
        offset += count
    assert nodes.RandomPoseNode().generate(17, "boxing", "fixed", "", "yoga_warrior_ii",
                                           True, "off", "", "g_peace_v", False) == nodes.generate_pose(
                                               17, "boxing", "fixed", "", "yoga_warrior_ii")


def test_loader_validates_required_fields_and_duplicate_ids(tmp_path):
    poses = tmp_path / "poses"
    poses.mkdir()
    (tmp_path / "gestures.json").write_text("[]")
    (poses / "one.json").write_text(json.dumps({"id": "one", "name": "One", "poses": [{"id": "x", "name": "X"}]}))
    with pytest.raises(ValueError, match=r"one.json.*framing"):
        nodes.load_data(tmp_path)
    pose = next(p for c in nodes.load_data()[0] for p in c["poses"])
    for name in ("one", "two"):
        (poses / f"{name}.json").write_text(json.dumps({"id": name, "name": name, "poses": [pose]}))
    with pytest.raises(ValueError, match="duplicate pose id"):
        nodes.load_data(tmp_path)


def test_v3_registration_when_api_is_available(monkeypatch):
    class Port:
        @staticmethod
        def Input(*args, **kwargs):
            return args, kwargs

        @staticmethod
        def Output(*args, **kwargs):
            return args, kwargs

    class Extension:
        pass

    class Node:
        pass

    api = SimpleNamespace(ComfyExtension=Extension, io=SimpleNamespace(
        ComfyNode=Node, Schema=lambda **kwargs: kwargs,
        NodeOutput=lambda *args: args, Int=Port, Boolean=Port, Combo=Port, String=Port,
    ))
    monkeypatch.setitem(sys.modules, "comfy_api", SimpleNamespace(v0_0_2=api))
    monkeypatch.setitem(sys.modules, "comfy_api.v0_0_2", api)
    spec = importlib.util.spec_from_file_location("random_pose_v3_test", nodes.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    schema = module.RandomPoseV3.define_schema()
    assert schema["node_id"] == "RandomPoseNode"
    assert [output[1]["id"] for output in schema["outputs"]] == list(nodes.RandomPoseNode.RETURN_NAMES)
    assert [entry[0][0] for entry in schema["inputs"]] == list(nodes.RandomPoseNode.INPUT_TYPES()["required"])
    assert schema["inputs"][4][1]["extra_dict"]["pose_counts"] == nodes.RandomPoseNode.INPUT_TYPES()["required"]["pose_fixed"][1]["pose_counts"]
    assert module.RandomPoseV3.execute(42, "yoga", "random", "", "", True, "off", "", "", False) == nodes.generate_pose(42, "yoga")


AUDITED_HEAD_IDS = {
    "act_tying_shoelaces", "af_td_spike", "af_three_point", "aff_hug_pillow",
    "ath_fosbury_flop", "ath_hurdle_clearance", "ath_sprint_set", "av_skydive_arch",
    "av_wingsuit", "ball_dip_follower", "ballet_cambre_back", "ballet_penche",
    "base_diving_catch", "base_feetfirst_slide", "base_headfirst_slide", "beach_lounger_knee_raised",
    "beach_prone_on_sand_chin_hands", "beach_side_propped_elbow", "bed_lying_on_back_pillow", "bjj_armbar",
    "bjj_bridge", "bjj_closed_guard", "bjj_dlr", "bjj_half_guard",
    "bjj_open_guard", "bjj_pull_guard", "bjj_shrimp", "bjj_side_control",
    "bjj_triangle", "bored_lying_upside_down_couch", "calm_lying_hands_on_belly", "chore_dustpan",
    "chore_scrub_floor", "cin_dive_sideways", "cin_hang_ledge", "cin_roll_to_cover",
    "cin_slide_under_gap", "circ_aerial_cartwheel", "circ_backbend", "circ_backflip",
    "circ_birds_nest", "circ_cane_handstand", "circ_chest_stand", "circ_clown_pratfall",
    "circ_front_handspring", "circ_human_flag", "circ_lyra_knee_hang", "circ_lyra_seated",
    "circ_pole_invert", "circ_silks_foot_lock", "circ_silks_split", "circ_trapeze_swing",
    "climb_bat_hang", "climb_campus", "climb_mantle", "climb_one_arm_hang",
    "com_pratfall", "com_swoon", "con_bow", "con_headbang",
    "con_stage_dive", "cont_backbend_floor_hand", "cont_contraction", "cont_floor_spiral",
    "cr_crab_walk", "cr_crawling", "crawl_army_belly", "crawl_bear",
    "crawl_crab_walk", "crawl_hands_knees", "crawl_up_slope", "crouch_balls_of_feet",
    "crouch_pick_up", "crouch_superhero_landing", "cyc_bmx_bunny_hop", "cyc_bmx_tabletop",
    "cyc_drops_tuck", "cyc_track_sprint", "cyc_tt_aero", "dive_armstand",
    "dive_free_twist", "dive_freedive", "dive_pike", "dive_scuba",
    "dive_swan", "dive_tuck", "dyn_arch_back_arms_flung", "dyn_falling_backward",
    "emo_head_in_hands", "emo_laughing_doubled", "frust_head_on_desk", "fs_biellmann",
    "fs_camel_spin", "fs_ina_bauer", "fs_layback_spin", "fs_sit_spin", "gym_bench_press_bottom",
    "gym_hanging_knee_raise", "gym_high_plank", "gym_pull_up_top", "gym_push_up_bottom",
    "gymn_bars_handstand", "gymn_bridge_kickover", "gymn_cartwheel_inverted", "gymn_handstand",
    "gymn_iron_cross", "gymn_pike_jump", "gymn_pike_sit", "gymn_rings_support",
    "gymn_round_off", "hammock_lying", "hh_baby_freeze", "hh_chair_freeze",
    "hh_headspin_prep", "hh_windmill", "hide_flat_prone", "hist_courtly_bow",
    "hist_regency_bow", "hor_crawling_away", "hunt_prone_pack", "inf_flat_lay",
    "jazz_layout", "judo_forward_roll", "judo_side_ukemi", "kneel_forward_bow",
    "kneel_hands_on_floor", "legs_up_wall", "lonely_hugging_knees_corner", "lonely_lying_staring_up",
    "ma_sprawl", "mil_prone_firing_bipod", "napping_head_on_desk", "photo_prone_shoot",
    "pilates_criss_cross", "pilates_double_leg_stretch", "pilates_hundred", "pilates_leg_pull_front",
    "pilates_open_leg_rocker", "pilates_roll_up", "pilates_rollover", "pilates_saw",
    "pilates_seal", "pilates_shoulder_bridge", "pilates_side_kick", "pilates_single_leg_stretch",
    "pilates_spine_stretch", "pilates_swan", "pilates_swimming", "pilates_teaser",
    "pinup_prone_feet_up", "pinup_reclining_knee_raised", "pk_cat_leap", "pk_climb_up",
    "pk_dash_vault", "pk_kong_vault", "pk_lazy_vault", "pk_ledge_crouch",
    "pk_roll", "pk_side_flip", "pk_speed_vault", "pk_underbar",
    "prone_chin_on_hands", "prone_feet_up", "prone_flat_arms_sides", "prone_head_turned",
    "prone_on_forearms", "prone_pushup_start", "prone_reaching_forward", "prone_reading_book",
    "relax_feet_up_desk", "relax_grass_arms_out", "relax_hammock_leg_dangle", "relax_lean_back_on_hands",
    "relax_sprawled_sofa", "ride_dismount", "ride_jockey_crouch", "ride_two_point",
    "row_erg_rest", "rug_try_dive", "sad_lying_curled", "sad_sitting_hugging_knees",
    "self_lying_overhead", "sf_push_off", "sf_tumbling", "sh_flight_fist",
    "sh_rooftop_perch", "shoot_prone_forearms_forward", "shoot_side_lying_long", "side_lying_arm_pillow",
    "side_lying_fetal", "side_lying_head_propped", "ski_jump_v", "ski_tuck",
    "soc_bicycle_kick", "soc_gk_dive", "soc_slide_tackle", "sofa_recline_head_on_armrest",
    "st_bench_lockout", "st_chin_up", "st_dip_bottom", "st_hip_thrust",
    "st_incline_db_press", "st_leg_press", "stretch_butterfly_fold", "stretch_figure_four_supine",
    "stretch_knee_to_chest", "stretch_standing_hamstring_fold", "sunbathing_on_back", "supine_hands_behind_head",
    "supine_one_knee_bent", "supine_propped_on_elbows", "supine_sprawled", "supine_starfish",
    "surf_duck_dive", "surf_pop_up", "surf_prone_paddle", "surf_wipeout",
    "swim_backstroke", "swim_breaststroke_glide", "swim_breaststroke_pull", "swim_butterfly",
    "swim_climb_out", "swim_float_back", "swim_freestyle_breathe", "swim_race_start",
    "swim_streamline", "swim_tumble_turn", "th_curtain_call", "th_ensemble_bow",
    "tired_hands_on_knees_breathing", "tired_lying_face_down_bed", "trade_creeper", "trade_under_sink",
    "vb_pancake", "wr_crossbody", "wr_elbow_drop", "wr_neck_bridge",
    "wr_pin_cover", "wr_suplex", "ws_eskimo_roll", "ws_hike_out",
    "ws_snorkel", "wu_inchworm", "yoga_bow", "yoga_bridge",
    "yoga_camel", "yoga_cat", "yoga_childs_pose", "yoga_cobra",
    "yoga_corpse", "yoga_cow", "yoga_crow", "yoga_dancer",
    "yoga_downward_dog", "yoga_half_moon", "yoga_headstand", "yoga_plow",
    "yoga_seated_forward_fold", "yoga_shoulder_stand", "yoga_side_plank", "yoga_upward_dog",
    "yoga_warrior_iii", "yoga_wheel",
}


def test_audited_head_orientation():
    poses = {pose["id"]: pose for category in nodes.load_data()[0] for pose in category["poses"]}
    assert AUDITED_HEAD_IDS <= poses.keys()
    for pose_id in AUDITED_HEAD_IDS:
        pose = poses[pose_id]
        head = pose["head"].lower()
        assert re.search(r"\b(?:crown|face)\b", head), pose_id
        assert re.search(r"\bchin\b", head), pose_id
        assert re.search(r"\bneck\b", head), pose_id
        assert re.search(r"viewer|camera|audience|profile|seen from|side view|three-quarter|front-on|front view|hidden from", head), pose_id
        assert len(" ".join(pose[field] for field in nodes.POSE_TEXT_FIELDS).split()) <= 100, pose_id

    inversion = re.compile(r"inver(?:t\w*|sion\w*)|upside[ -]down|handstand|headstand|head below", re.I)
    # An inverted V made only by the legs does not invert the head.
    body_fields = ("id", "name", "orientation", "torso", "head", "arms_hands", "balance")
    unmatched = [pose["id"] for pose in poses.values()
                 if inversion.search(" ".join(pose[field] for field in body_fields))
                 and pose["id"] not in AUDITED_HEAD_IDS]
    assert not unmatched, unmatched
