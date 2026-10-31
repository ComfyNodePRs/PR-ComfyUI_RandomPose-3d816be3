"""Compose a pose prompt from the bundled pose and gesture library."""

import json
import importlib
import random
from functools import lru_cache
from pathlib import Path


DATA_DIR = Path(__file__).parent / "data"
GROUPS = ("mood", "sports", "cinematic", "music", "activities", "work", "vehicles", "performance", "everyday")
FRAMINGS = {"full_body", "upper_body", "arms_hands", "hands", "legs_feet"}
POSE_TEXT_FIELDS = ("orientation", "legs_feet", "torso", "arms_hands", "head", "balance")
POSE_MODES = ("random", "allow_list", "fixed")
GESTURE_MODES = ("off", "random", "allow_list", "fixed")
TIPS = {
    "seed": "64-bit seed. The same seed and settings reproduce the same pose.",
    "category": "Category for random pose mode. Choose random, a group, or one category.",
    "pose_mode": "Choose a random pose, an allow-list subset, or one fixed pose.",
    "pose_allow_list": "Comma-separated pose IDs. Blank means all poses. Category is ignored.",
    "pose_fixed": "Exact pose ID to use. Category is ignored.",
    "include_name": "Include the pose name at the start of both text outputs.",
    "gesture_mode": "Off, random gesture, allow-list subset, or one fixed gesture.",
    "gesture_allow_list": "Comma-separated gesture IDs. Blank means all allowed gestures.",
    "gesture_fixed": "Exact gesture ID to use when gesture_mode is fixed.",
    "allow_rude": "Allow rude gestures and include gestures_rude in random category selection.",
}


def _read_json(path):
    try:
        with path.open(encoding="utf-8") as file:
            return json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}") from exc


def _field(item, field, kind, path):
    if not isinstance(item.get(field), kind) or (kind is str and not item[field]):
        raise ValueError(f"{path}: {item.get('id', '<unknown>')}.{field} must be {kind.__name__}")


@lru_cache(maxsize=None)
def load_data(data_dir=DATA_DIR):
    """Load and validate once per directory; restart ComfyUI after editing data."""
    data_dir = Path(data_dir)
    paths = sorted((data_dir / "poses").glob("*.json"))
    if not paths:
        raise ValueError(f"{data_dir / 'poses'}: no pose categories found")
    categories, pose_ids = [], set()
    for path in paths:
        category = _read_json(path)
        if not isinstance(category, dict):
            raise ValueError(f"{path}: expected a category object")
        for field in ("id", "name"):
            _field(category, field, str, path)
        if category["id"] != path.stem:
            raise ValueError(f"{path}: category id must match filename")
        if "group" in category and category["group"] not in GROUPS:
            raise ValueError(f"{path}: unknown group {category['group']!r}")
        poses = category.get("poses")
        if not isinstance(poses, list) or not poses:
            raise ValueError(f"{path}: poses must be a non-empty list")
        for pose in poses:
            if not isinstance(pose, dict):
                raise ValueError(f"{path}: pose must be an object")
            for field in ("id", "name", "framing"):
                _field(pose, field, str, path)
            for field in POSE_TEXT_FIELDS:
                if not isinstance(pose.get(field), str):
                    raise ValueError(f"{path}: {pose['id']}.{field} must be str")
            if pose["framing"] not in FRAMINGS:
                raise ValueError(f"{path}: {pose['id']}.framing is invalid")
            if not isinstance(pose.get("props"), list) or any(not isinstance(prop, str) or not prop for prop in pose["props"]):
                raise ValueError(f"{path}: {pose['id']}.props must be a list of strings")
            if pose["id"] in pose_ids:
                raise ValueError(f"{path}: duplicate pose id {pose['id']}")
            pose_ids.add(pose["id"])
        categories.append(category)

    path = data_dir / "gestures.json"
    gestures = _read_json(path)
    if not isinstance(gestures, list):
        raise ValueError(f"{path}: expected a gesture list")
    gesture_ids = set()
    for gesture in gestures:
        if not isinstance(gesture, dict):
            raise ValueError(f"{path}: gesture must be an object")
        for field in ("id", "name", "tone", "hand", "text"):
            _field(gesture, field, str, path)
        if gesture["id"] in gesture_ids or gesture["id"] in pose_ids:
            raise ValueError(f"{path}: duplicate gesture id {gesture['id']}")
        gesture_ids.add(gesture["id"])
        if gesture["tone"] not in ("friendly", "neutral", "rude") or gesture["hand"] not in ("right", "both"):
            raise ValueError(f"{path}: {gesture['id']} has invalid tone or hand")
        if not isinstance(gesture.get("framings"), list) or not gesture["framings"] or any(f not in FRAMINGS for f in gesture["framings"]):
            raise ValueError(f"{path}: {gesture['id']}.framings is invalid")
    return categories, gestures


def pick_category(selection, allow_rude, seed):
    categories, _ = load_data()
    if selection == "random":
        choices = [c for c in categories if allow_rude or c["id"] != "gestures_rude"]
    elif selection.startswith("group:"):
        group = selection.removeprefix("group:")
        choices = [c for c in categories if c.get("group") == group]
    else:
        choices = [c for c in categories if c["id"] == selection]
    if not choices:
        raise ValueError(f"Unknown pose category: {selection}")
    return random.Random(seed).choice(choices)


def pick_gesture(selection, allow_rude, seed, framing=None):
    if selection == "off":
        return None
    _, gestures = load_data()
    if selection == "random":
        choices = [g for g in gestures if (allow_rude or g["tone"] != "rude")
                   and (framing is None or framing in g["framings"])]
        return random.Random(seed).choice(choices) if choices else None
    matches = [g for g in gestures if g["id"] == selection]
    if not matches:
        raise ValueError(f"Unknown gesture: {selection}")
    return matches[0] if allow_rude or matches[0]["tone"] != "rude" else None


@lru_cache(maxsize=1)
def pose_index():
    return {pose["id"]: (category, pose)
            for category in load_data()[0] for pose in category["poses"]}


def _allowed_ids(value, entries, kind):
    ids = [item.strip() for item in value.split(",") if item.strip()]
    unknown = [item for item in ids if item not in entries]
    if unknown:
        raise ValueError(f"Unknown {kind} id(s): {', '.join(unknown)}")
    return ids or list(entries)


def layer_gesture(category_id, pose, gesture, check_framing=True):
    if (gesture is None or (check_framing and pose["framing"] not in gesture["framings"]) or pose["props"]
            or category_id.startswith("gestures_") or category_id == "hands"):
        return pose
    return {**pose, "arms_hands": gesture["text"]}


def compose(pose, include_name=True):
    parts = ([pose["name"] + "."] if include_name else []) + [pose[field] for field in POSE_TEXT_FIELDS if pose[field]]
    prose = " ".join(parts)
    compact_fields = ([pose["name"]] if include_name else []) + [pose[field] for field in ("orientation", "arms_hands", "legs_feet") if pose[field]]
    compact = ", ".join(field.rstrip(".").replace(". ", ", ").lower() for field in compact_fields)
    return prose, compact


def generate_pose(seed=0, category="random", pose_mode="random", pose_allow_list="", pose_fixed="",
                  include_name=True, gesture_mode="off", gesture_allow_list="", gesture_fixed="",
                  allow_rude=False):
    rng = random.Random(seed)
    if pose_mode == "random":
        selected = pick_category(category, allow_rude, seed)
        pose = rng.choice(selected["poses"])
    elif pose_mode == "allow_list":
        selected, pose = pose_index()[rng.choice(_allowed_ids(pose_allow_list, pose_index(), "pose"))]
    elif pose_mode == "fixed":
        if pose_fixed not in pose_index():
            raise ValueError(f"Unknown pose id: {pose_fixed}")
        selected, pose = pose_index()[pose_fixed]
    else:
        raise ValueError(f"Unknown pose mode: {pose_mode}")

    if gesture_mode not in GESTURE_MODES:
        raise ValueError(f"Unknown gesture mode: {gesture_mode}")
    if pose["props"] or selected["id"].startswith("gestures_") or selected["id"] == "hands":
        chosen_gesture = None
    elif gesture_mode in ("off", "random"):
        chosen_gesture = pick_gesture(gesture_mode, allow_rude, rng.getrandbits(64), pose["framing"])
    elif gesture_mode == "fixed":
        chosen_gesture = pick_gesture(gesture_fixed, allow_rude, rng.getrandbits(64))
    elif gesture_mode == "allow_list":
        gestures = {item["id"]: item for item in load_data()[1]}
        ids = _allowed_ids(gesture_allow_list, gestures, "gesture")
        choices = [gestures[item] for item in ids
                   if (allow_rude or gestures[item]["tone"] != "rude")
                   and pose["framing"] in gestures[item]["framings"]]
        chosen_gesture = rng.choice(choices) if choices else None
    layered_pose = layer_gesture(selected["id"], pose, chosen_gesture, check_framing=gesture_mode != "fixed")
    prose, compact = compose(layered_pose, include_name)
    gesture_text = chosen_gesture["text"] if layered_pose is not pose else ""
    return prose, compact, pose["framing"], ", ".join(pose["props"]), gesture_text, seed


class RandomPoseNode:
    CATEGORY = "Random Pose"
    FUNCTION = "generate"
    OUTPUT_NODE = False
    DESCRIPTION = "Compose a seeded pose prompt from the bundled pose library."
    RETURN_TYPES = ("STRING",) * 5 + ("INT",)
    RETURN_NAMES = ("pose_text", "pose_compact", "framing", "props", "gesture", "seed")

    @classmethod
    def INPUT_TYPES(cls):
        categories, gestures = load_data()
        pose_ids = list(pose_index())
        pose_counts = {category["id"]: len(category["poses"]) for category in categories}
        return {"required": {
            "seed": ("INT", {"default": 0, "min": 0, "max": 0xFFFFFFFFFFFFFFFF, "tooltip": TIPS["seed"]}),
            "category": (["random"] + [f"group:{group}" for group in GROUPS] + [c["id"] for c in categories], {"default": "random", "tooltip": TIPS["category"]}),
            "pose_mode": (POSE_MODES, {"default": "random", "tooltip": TIPS["pose_mode"]}),
            "pose_allow_list": ("STRING", {"default": "", "multiline": False, "tooltip": TIPS["pose_allow_list"]}),
            "pose_fixed": (pose_ids, {"default": pose_ids[0], "tooltip": TIPS["pose_fixed"], "pose_counts": pose_counts}),
            "include_name": ("BOOLEAN", {"default": True, "tooltip": TIPS["include_name"]}),
            "gesture_mode": (GESTURE_MODES, {"default": "off", "tooltip": TIPS["gesture_mode"]}),
            "gesture_allow_list": ("STRING", {"default": "", "multiline": False, "tooltip": TIPS["gesture_allow_list"]}),
            "gesture_fixed": ([g["id"] for g in gestures], {"default": gestures[0]["id"], "tooltip": TIPS["gesture_fixed"]}),
            "allow_rude": ("BOOLEAN", {"default": False, "tooltip": TIPS["allow_rude"]}),
        }}

    def generate(self, seed, category, pose_mode, pose_allow_list, pose_fixed, include_name,
                 gesture_mode, gesture_allow_list, gesture_fixed, allow_rude):
        return generate_pose(seed, category, pose_mode, pose_allow_list, pose_fixed, include_name,
                             gesture_mode, gesture_allow_list, gesture_fixed, allow_rude)


NODE_CLASS_MAPPINGS = {"RandomPoseNode": RandomPoseNode}
NODE_DISPLAY_NAME_MAPPINGS = {"RandomPoseNode": "Random Pose"}


try:
    _comfy_api = importlib.import_module("comfy_api.v0_0_2")
except ModuleNotFoundError as exc:
    if exc.name not in ("comfy_api", "comfy_api.v0_0_2"):
        raise
    _comfy_api = None

if (_comfy_api is not None and hasattr(_comfy_api, "ComfyExtension")
        and hasattr(_comfy_api, "io")
        and all(hasattr(_comfy_api.io, name) for name in
                ("ComfyNode", "Schema", "NodeOutput", "Int", "Boolean", "Combo", "String"))
        and all(hasattr(getattr(_comfy_api.io, name), "Input") for name in
                ("Int", "Boolean", "Combo", "String"))
        and all(hasattr(getattr(_comfy_api.io, name), "Output") for name in ("Int", "String"))):
    io, ComfyExtension = _comfy_api.io, _comfy_api.ComfyExtension

    class RandomPoseV3(io.ComfyNode):
        @classmethod
        def define_schema(cls):
            categories, gestures = load_data()
            pose_ids = list(pose_index())
            pose_counts = {category["id"]: len(category["poses"]) for category in categories}
            return io.Schema(
                node_id="RandomPoseNode",
                display_name="Random Pose",
                category="Random Pose",
                description=RandomPoseNode.DESCRIPTION,
                inputs=[
                    io.Int.Input("seed", default=0, min=0, max=0xFFFFFFFFFFFFFFFF, tooltip=TIPS["seed"]),
                    io.Combo.Input("category", options=["random"] + [f"group:{g}" for g in GROUPS] + [c["id"] for c in categories], default="random", tooltip=TIPS["category"]),
                    io.Combo.Input("pose_mode", options=POSE_MODES, default="random", tooltip=TIPS["pose_mode"]),
                    io.String.Input("pose_allow_list", default="", multiline=False, tooltip=TIPS["pose_allow_list"]),
                    io.Combo.Input("pose_fixed", options=pose_ids, default=pose_ids[0], tooltip=TIPS["pose_fixed"], extra_dict={"pose_counts": pose_counts}),
                    io.Boolean.Input("include_name", default=True, tooltip=TIPS["include_name"]),
                    io.Combo.Input("gesture_mode", options=GESTURE_MODES, default="off", tooltip=TIPS["gesture_mode"]),
                    io.String.Input("gesture_allow_list", default="", multiline=False, tooltip=TIPS["gesture_allow_list"]),
                    io.Combo.Input("gesture_fixed", options=[g["id"] for g in gestures], default=gestures[0]["id"], tooltip=TIPS["gesture_fixed"]),
                    io.Boolean.Input("allow_rude", default=False, tooltip=TIPS["allow_rude"]),
                ],
                outputs=[io.Int.Output(id=name, display_name=name, tooltip=TIPS["seed"]) if name == "seed"
                         else io.String.Output(id=name, display_name=name) for name in RandomPoseNode.RETURN_NAMES],
            )

        @classmethod
        def execute(cls, seed, category, pose_mode, pose_allow_list, pose_fixed, include_name,
                    gesture_mode, gesture_allow_list, gesture_fixed, allow_rude):
            return io.NodeOutput(*generate_pose(seed, category, pose_mode, pose_allow_list, pose_fixed,
                                                include_name, gesture_mode, gesture_allow_list,
                                                gesture_fixed, allow_rude))

    class RandomPoseExtension(ComfyExtension):
        async def get_node_list(self):
            return [RandomPoseV3]

    async def comfy_entrypoint():
        return RandomPoseExtension()
