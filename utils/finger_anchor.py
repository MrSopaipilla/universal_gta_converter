"""Placement of the GTA SA Finger bones from the bone mapping.

GTA SA has a single Finger/Finger01 chain per hand, so its position is taken
from the midpoint between the mapped middle and ring fingers of the source rig.
"""

import re
from typing import Dict, Iterable, Optional

from mathutils import Vector

GTA_FINGER_TARGETS = (" L Finger", "L Finger01", " R Finger", "R Finger01")

MIDDLE_FINGER = "middle"
RING_FINGER = "ring"

_FINGER_KEYWORDS = (
    (MIDDLE_FINGER, ("middle", "mid", "中指")),
    (RING_FINGER, ("ring", "薬指")),
)

# Bip01/Valve/RE Engine numbering: 0 thumb, 1 index, 2 middle, 3 ring, 4 pinky
_NUMBERED_FINGER_PATTERN = re.compile(r"finger_?([0-4])")
_NUMBERED_FINGER_KINDS = {"2": MIDDLE_FINGER, "3": RING_FINGER}


def classify_finger(bone_name: str) -> Optional[str]:
    """Return MIDDLE_FINGER, RING_FINGER or None for a source bone name."""
    lowered = bone_name.lower()
    for kind, keywords in _FINGER_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return kind
    match = _NUMBERED_FINGER_PATTERN.search(lowered)
    return _NUMBERED_FINGER_KINDS.get(match.group(1)) if match else None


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
