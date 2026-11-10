"""Placement of the GTA SA Finger bones from the bone mapping.

GTA SA has a single Finger/Finger01 chain per hand, so its position is taken
from the midpoint between the mapped middle and ring fingers of the source rig.
"""

import re
import unicodedata
from typing import Dict, Iterable, Optional

from mathutils import Vector

GTA_FINGER_TARGETS = (" L Finger", "L Finger01", " R Finger", "R Finger01")

MIDDLE_FINGER = "middle"
RING_FINGER = "ring"

# Names are normalized to lowercase tokens joined by "_" before matching, e.g.
#   "mixamorig:LeftHandMiddle1"   -> "mixamorig_left_hand_middle_1"
#   "ValveBiped.Bip01_L_Finger21" -> "valve_biped_bip_01_l_finger_21"
#   "中指１.L"                     -> "中指_1_l"
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
_ALPHA_DIGIT_BOUNDARY = re.compile(r"(?<=[^\W\d_])(?=\d)|(?<=\d)(?=[^\W\d_])")
_SEPARATORS = re.compile(r"[\W_]+")


def _token(alternatives: str) -> str:
    return rf"(?:^|_)(?:{alternatives})(?:_|$)"


# Other fingers, toes and non-hand chains win over middle/ring ("MidToe1", "CHAIN_MID", "ring_to_pinky")
_NOT_MIDDLE_OR_RING = re.compile(
    _token(r"thumb|index|pinky|little|pinkie|pollex|toe|foot|metatarsals?|chain|eye|mouth|lip|brow|jaw")
    + r"|親指|人指|小指|足")

# Mixamo, AvatarSDK, AccuRig/CC (Mid1), DAZ (lMid1), Rigify (f_middle), SFM (bip_middle_0),
# VRM/Unity (middle_proximal), MMD (中指), plus common Spanish/French/German aliases
_NAMED_FINGERS = (
    (MIDDLE_FINGER, re.compile(_token(r"middle|mid|medio|corazon|majeur|mittel") + r"|中指")),
    (RING_FINGER, re.compile(_token(r"ring|anular|annulaire|annular") + r"|薬指")),
)

# XPS/DOA: "finger 1a".."finger 5c", 1-based (1 thumb, 2 index, 3 middle, 4 ring, 5 pinky).
# Segment letters are a-e, so RE Engine side letters ("finger_2_r_0") never match.
_XPS_FINGER = re.compile(r"(?:^|_)finger_([1-5])_[a-e](?:_|$)")
_XPS_FINGER_KINDS = {"3": MIDDLE_FINGER, "4": RING_FINGER}

# Bip01/Valve/GoldSrc/RE Engine: "Finger2", "Finger21", "Finger2_R_0", 0-based
# (0 thumb, 1 index, 2 middle, 3 ring, 4 pinky); the first digit is the finger
_NUMBERED_FINGER = re.compile(r"(?:^|_)finger_([0-4])")
_NUMBERED_FINGER_KINDS = {"2": MIDDLE_FINGER, "3": RING_FINGER}


def normalize_bone_name(bone_name: str) -> str:
    """Split camelCase, letter/digit groups and separators into lowercase '_' tokens."""
    name = unicodedata.normalize("NFKC", bone_name)
    name = _CAMEL_BOUNDARY.sub("_", name)
    name = _ALPHA_DIGIT_BOUNDARY.sub("_", name)
    return _SEPARATORS.sub("_", name).strip("_").lower()


def classify_finger(bone_name: str) -> Optional[str]:
    """Return MIDDLE_FINGER, RING_FINGER or None for a source bone name."""
    normalized = normalize_bone_name(bone_name)
    if _NOT_MIDDLE_OR_RING.search(normalized):
        return None
    for kind, pattern in _NAMED_FINGERS:
        if pattern.search(normalized):
            return kind
    xps_match = _XPS_FINGER.search(normalized)
    if xps_match:
        return _XPS_FINGER_KINDS.get(xps_match.group(1))
    numbered_match = _NUMBERED_FINGER.search(normalized)
    return _NUMBERED_FINGER_KINDS.get(numbered_match.group(1)) if numbered_match else None


def _hierarchy_depth(bone) -> int:
    depth = 0
    while bone.parent:
        depth += 1
        bone = bone.parent
    return depth


def collect_finger_sources(bone_mappings: Iterable, source_bones) -> Dict[str, Dict[str, str]]:
    """Map each GTA finger target to its most proximal mapped middle/ring source bones.

    Consolidated (weight-only) mappings are included on purpose: they still
    describe which source fingers belong to the GTA finger slot.
    """
    selected: Dict[str, Dict[str, object]] = {}
    for mapping in bone_mappings:
        if not (mapping.enabled and mapping.source_bone and mapping.target_bone in GTA_FINGER_TARGETS):
            continue
        bone = source_bones.get(mapping.source_bone)
        kind = classify_finger(mapping.source_bone)
        if bone is None or kind is None:
            continue
        kinds = selected.setdefault(mapping.target_bone, {})
        current = kinds.get(kind)
        if current is None or _hierarchy_depth(bone) < _hierarchy_depth(current):
            kinds[kind] = bone
    return {target: {kind: bone.name for kind, bone in kinds.items()} for target, kinds in selected.items()}


def compute_finger_anchors(source_armature, finger_sources: Dict[str, Dict[str, str]]) -> Dict[str, Vector]:
    """World-space anchor per target: midpoint of the posed middle/ring heads."""
    anchors = {}
    pose_bones = source_armature.pose.bones
    for target, kinds in finger_sources.items():
        heads = [source_armature.matrix_world @ pose_bones[name].head for name in kinds.values() if name in pose_bones]
        if heads:
            anchors[target] = sum(heads, Vector()) / len(heads)
    return anchors


def place_finger_bones(target_armature, anchors: Dict[str, Vector]) -> int:
    """Translate target finger edit bones onto their anchors, keeping direction and length.

    Must be called with the target armature in Edit Mode.
    """
    edit_bones = target_armature.data.edit_bones
    finger_bones = {name: edit_bones.get(name) for name in anchors}
    finger_bones = {name: bone for name, bone in finger_bones.items() if bone is not None}

    # Connected bones would drag their parent's tail (or their children's heads) when moved.
    for bone in finger_bones.values():
        bone.use_connect = False
        for child in bone.children:
            child.use_connect = False

    to_local = target_armature.matrix_world.inverted()
    for name, bone in finger_bones.items():
        offset = (to_local @ anchors[name]) - bone.head
        bone.head += offset
        bone.tail += offset
    return len(finger_bones)
