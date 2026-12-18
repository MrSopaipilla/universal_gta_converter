"""
Advanced Humanoid Bone Structure Autodetection
Universal GTA SA Converter

Heuristic-based system that analyzes armature bones and maps them to GTA SA
target slots using name normalization, alias matching, hierarchy validation,
and confidence scoring.
"""

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Set


# ============================================================================
# GTA SA Target Slot Definitions
# ============================================================================

GTA_SA_SLOTS = {
    "pelvis":       " Pelvis",
    "spine":        " Spine",
    "spine1":       " Spine1",
    "neck":         " Neck",
    "head":         " Head",
    "l_clavicle":   "Bip01 L Clavicle",
    "l_upperarm":   " L UpperArm",
    "l_forearm":    " L ForeArm",
    "l_hand":       " L Hand",
    "l_finger":     " L Finger",
    "l_finger01":   "L Finger01",
    "r_clavicle":   "Bip01 R Clavicle",
    "r_upperarm":   " R UpperArm",
    "r_forearm":    " R ForeArm",
    "r_hand":       " R Hand",
    "r_finger":     " R Finger",
    "r_finger01":   "R Finger01",
    "l_thigh":      " L Thigh",
    "l_calf":       " L Calf",
    "l_foot":       " L Foot",
    "l_toe":        " L Toe0",
    "r_thigh":      " R Thigh",
    "r_calf":       " R Calf",
    "r_foot":       " R Foot",
    "r_toe":        " R Toe0",
}

# Minimum required slots for humanoid validation
REQUIRED_SLOTS = {
    "pelvis", "spine", "head",
    "l_upperarm", "l_forearm",
    "r_upperarm", "r_forearm",
    "l_thigh", "l_calf",
    "r_thigh", "r_calf",
}

# Expected parent→child hierarchy chains for validation
HIERARCHY_CHAINS = [
    ("pelvis", "spine", "spine1", "neck", "head"),
    ("l_clavicle", "l_upperarm", "l_forearm", "l_hand", "l_finger", "l_finger01"),
    ("r_clavicle", "r_upperarm", "r_forearm", "r_hand", "r_finger", "r_finger01"),
    ("l_thigh", "l_calf", "l_foot", "l_toe"),
    ("r_thigh", "r_calf", "r_foot", "r_toe"),
]


# ============================================================================
# Exclusion Patterns
# ============================================================================

EXCLUDED_KEYWORDS = frozenset({
    "twist", "roll", "jiggle", "jingle", "helper", "hlp",
    "ctrl", "control", "ik", "pole", "target", "end",
    "weapon", "attach", "prop", "tag", "slot", "socket",
    "eyelid", "eyebrow", "brow", "lip", "lips", "tongue",
    "cheek", "nose", "ear", "teeth", "gum", "gums", "jaw_end",
    "mouth", "chin", "jaw", "face", "iris", "pupil", "eyeball",
    "breast", "pec", "latt", "lattice", "custom",
    "mch", "org", "wgt", "def_", "corrective",
    "cloth", "hair", "ponytail", "ribbon", "skirt",
    "belt", "cape", "chain", "strap", "bag", "hat",
    "wing", "tail", "antenna",
    "sleeve", "sling", "hem",
    "physic", "dynamic", "sim", "collider", "phy",
    "camera", "light", "root_motion",
    "bendy", "b_bone", "stretch",
    "proxy", "driver", "action",
})

# Helper severity when an excluded bone is the only candidate for a slot.
# Lower = more likely to be the real deform bone (stretch > twist > rest).
HELPER_TOKEN_LEVEL = {
    "stretch": 1, "bendy": 1, "b_bone": 1,
    "twist": 2, "roll": 2,
}

# DAZ Studio bones prefixed with these substrings are structural garbage and
# must never participate in detection or mapping.
_DAZ_UNUSED_PREFIXES = ("unused", "sin usar", "sin_usar")

# These keywords are noise ONLY if they appear alone or as the entire semantic
# meaning; bones like "upperarm_twist" should be excluded, but "upperarm" alone is fine.
EXCLUDED_SUFFIXES = frozenset({
    "_twist", "_roll", "_helper", "_hlp", "_ik", "_pole",
    "_target", "_end", "_ctrl", "_control", "_jiggle",
    "_corrective", "_bendy", "_stretch", "_proxy", "_phy",
    "twist", "roll",
})

# Prefixes stripped during normalization
STRIP_PREFIXES = [
    "def_", "def-", "deform_", "deform-",
    "org_", "org-", "org.", "mch_", "mch-", "mch.",
    "bn_", "bn-", "bone_", "bone-",
    "jnt_", "jnt-", "joint_", "joint-",
    "sk_", "sk-", "skel_", "skel-",
    "chr_", "chr-", "char_", "char-",
    "rig_", "rig-", "rig.",
    "armature_",
    "c_",
]

# Suffixes stripped during normalization
STRIP_SUFFIXES = [
    "_end", ".end", "-end",
    "_tip", ".tip", "-tip",
    "_nub", ".nub", "-nub",
    ".001", ".002", ".003", ".004", ".005",
    "_001", "_002", "_003", "_004", "_005",
]

# Token-level synonyms applied after splitting on separators.
# Unifies left/right naming and singularizes common plurals.
TOKEN_SYNONYMS = {
    "left": "l",
    "right": "r",
    "lft": "l",
    "rgt": "r",
    "toes": "toe",
    "fingers": "finger",
    "hands": "hand",
    "feet": "foot",
    "arms": "arm",
    "legs": "leg",
}

# Region prefix tokens. When a bone name starts with one of these AND has
# additional tokens, the region token by itself is too generic and should
# match its slot only with a strong penalty (it's likely a sub-bone of that region).
REGION_PREFIX_TOKENS = frozenset({
    "head", "leg", "arm", "hand", "foot", "body", "torso",
})


# ============================================================================
# Alias Database - Maps normalized name tokens to GTA SA slots
# ============================================================================

# Each slot has a list of (pattern, priority) tuples.
# Priority: higher = more specific match = preferred.

ALIAS_DB: Dict[str, List[Tuple[str, int]]] = {
    # ---- PELVIS / HIPS ----
    "pelvis": [
        ("pelvis", 10), ("hips", 10), ("hip", 9),
        ("root_hip", 8), ("cog", 5), ("center_of_gravity", 5),
        ("waist", 6), ("torso_base", 5),
        # Mixamo
        ("mixamorig_hips", 10), ("mixamorig9_hips", 10),
        # Unreal Mannequin
        ("pelvis", 10), ("root", 4),
        # iClone / CC
        ("cc_base_hip", 10), ("cc_base_pelvis", 10),
        # Unity Humanoid
        ("hips", 10),
        # Rokoko / Smartsuit
        ("hip", 9), ("hips_joint", 9),
        # MMD
        ("sentar", 8), ("lower_body", 8), ("lowerbody", 8),
        # RE Engine (RE2/RE3/RE7/RE8/DMC5/RE4R)
        ("hips", 10),
        # Generic
        ("bip_pelvis", 10), ("bip01_pelvis", 10), ("character1_hips", 10),
        ("cog", 5), ("gravity", 4), ("master", 3),
        ("root_bend", 8),
        # DAZ Studio
        ("hip", 9),
    ],

    # ---- SPINE ----
    "spine": [
        ("spine", 10), ("spine_0", 10), ("spine0", 10),
        ("spine_00", 10), ("torso", 7), ("torso_lower", 8),
        ("abdomen", 7), ("body", 5),
        # XPS/DOA convention
        ("spine_lower", 10), ("lower_spine", 10), ("spine_bottom", 9),
        # Mixamo
        ("mixamorig_spine", 10), ("mixamorig9_spine", 10),
        ("mixamorig_spine1", 9), ("mixamorig9_spine1", 9),
        # Unreal Mannequin
        ("spine_01", 10), ("spine_1", 10),
        # iClone / CC
        ("cc_base_waist", 10), ("cc_base_spine01", 10),
        # Rigify
        ("spine_fk", 9), ("torso_fk", 8),
        # MMD
        ("upper_body", 8), ("upperbody", 8),
        # RE Engine (all games) - Spine_0 normalizes to spine_0
        ("spine_0", 10),
        # Generic
        ("bip_spine", 10), ("bip01_spine", 10),
        ("character1_spine", 10),
        # DAZ Studio
        ("abdomen_lower", 10), ("abdomen_upper", 9),
    ],

    "spine1": [
        ("spine1", 10), ("spine_1", 10), ("spine01", 10),
        ("spine2", 9), ("spine_2", 9), ("spine02", 9),
        ("spine3", 8), ("spine_3", 8), ("spine03", 8),
        ("chest", 10), ("upper_body", 8), ("torso_upper", 8),
        ("ribcage", 7),
        # XPS/DOA convention
        ("spine_upper", 10), ("upper_spine", 10), ("spine_top", 9),
        ("chest_upper", 9), ("upper_chest", 9),
        # Mixamo
        ("mixamorig_spine2", 10), ("mixamorig9_spine2", 10),
        ("mixamorig_spine1", 9), ("mixamorig9_spine1", 9),
        # Unreal Mannequin
        ("spine_02", 10), ("spine_03", 9),
        # iClone / CC
        ("cc_base_spine02", 10),
        # Rokoko
        ("chest_joint", 9),
        # RE Engine - Spine_1/Spine_2/Chest all map here
        ("spine_1", 10), ("spine_2", 9), ("chest_1", 9),
        # Generic
        ("bip_spine1", 10), ("bip01_spine1", 10),
        ("character1_spine1", 10), ("upper_chest", 9),
        # DAZ Studio
        ("chest_lower", 10), ("chest_upper", 9),
    ],

    # ---- NECK ----
    "neck": [
        ("neck", 10), ("neck1", 10), ("neck_1", 10), ("neck01", 10),
        ("neck_01", 10), ("cervical", 7),
        # Mixamo
        ("mixamorig_neck", 10), ("mixamorig9_neck", 10),
        # Unreal Mannequin
        ("neck_01", 10),
        # iClone / CC
        ("cc_base_neck", 10),
        # Rigify
        ("neck_fk", 9),
        # RE Engine (Neck / Neck_1 both normalize to neck / neck_1)
        ("neck_1", 9),
        # Generic
        ("bip_neck", 10), ("bip01_neck", 10),
        ("character1_neck", 10), ("neckbase", 9), ("neck_base", 9),
        ("neck_x", 10),
        # MMD
        ("首", 8),
    ],

    # ---- HEAD ----
    "head": [
        ("head", 10), ("head1", 10), ("head_1", 10), ("head01", 10),
        ("bip01_head", 10),
        ("skull", 8), ("cranium", 7),
        # XPS / DOA convention
        ("head_neck_upper", 9), ("head_neck_top", 9), ("head_top", 9),
        ("head_top_end", 7),
        # Mixamo
        ("mixamorig_head", 10), ("mixamorig9_head", 10),
        # Unreal Mannequin
        ("head", 10), ("head_x", 10),
        # iClone / CC
        ("cc_base_head", 10),
        # Rigify
        ("head_fk", 9),
        # Generic
        ("bip_head", 10), ("character1_head", 10),
        # MMD
        ("頭", 8),
        # Face root bones used as a head proxy
        ("facebase", 8), ("face_base", 8), ("face_root", 8), ("face", 6),
        # Eye direction bones -> low priority
        ("lefteye_dir", 6), ("righteye_dir", 6),
        ("eye_dir", 5), ("eyedir", 5),
        ("lefteye", 5), ("righteye", 5),
        ("eye_l", 4), ("eye_r", 4), ("l_eye", 4), ("r_eye", 4),
    ],

    # ---- LEFT ARM ----
    "l_clavicle": [
        ("l_clavicle", 10), ("clavicle_l", 10),
        ("left_clavicle", 10), ("leftshoulder", 10),
        ("l_shoulder", 9), ("shoulder_l", 9),
        ("left_shoulder", 9), ("l_collar", 8), ("collar_l", 8),
        ("left_collar", 8),
        # XPS-style numbered shoulders: shoulder 1 = clavicle
        ("l_shoulder_1", 10), ("shoulder_1_l", 10),
        ("left_shoulder_1", 10),
        # Mixamo
        ("mixamorig_leftshoulder", 10), ("mixamorig9_leftshoulder", 10),
        # Unreal Mannequin
        ("clavicle_l", 10),
        # iClone / CC
        ("cc_base_l_clavicle", 10),
        # RE Engine (RE2/RE3 and RE7/RE8/DMC5/RE4R share this)
        ("clavicle_l", 10),
        # Generic
        ("bip_l_clavicle", 10), ("bip01_l_clavicle", 10),
        ("character1_leftshoulder", 10),
        # DAZ Studio
        ("l_collar", 10),
    ],
    "l_upperarm": [
        ("l_upperarm", 10), ("upperarm_l", 10),
        ("left_upperarm", 10), ("leftarm", 10),
        ("l_arm", 9), ("arm_l", 9),
        ("left_arm", 9), ("l_upper_arm", 10), ("upper_arm_l", 10),
        ("leftupleg", 5),  # very low - likely misparse
        ("l_humerus", 7), ("humerus_l", 7),
        # XPS-style: shoulder 2 = upperarm
        ("l_shoulder_2", 10), ("shoulder_2_l", 10),
        ("left_shoulder_2", 10),
        # Mixamo
        ("mixamorig_leftarm", 10), ("mixamorig9_leftarm", 10),
        # Unreal Mannequin
        ("upperarm_l", 10),
        # iClone / CC
        ("cc_base_l_upperarm", 10),
        # Rigify
        ("upper_arm_fk_l", 9), ("upper_arm_l", 10),
        # Generic
        ("bip_l_upperarm", 10), ("bip01_l_upperarm", 10),
        ("character1_leftarm", 10),
        # MMD
        ("左腕", 8),
        # RE Engine RE2/RE3: Arm_L (normalizes to arm_l) already covered above
        # RE Engine RE7/RE8/DMC5/RE4R: UpperArm_L → upper_arm_l already covered
        # DAZ Studio
        ("l_shldr_bend", 10), ("l_shldr_twist", 9),
    ],
    "l_forearm": [
        ("l_forearm", 10), ("forearm_l", 10),
        ("left_forearm", 10), ("leftforearm", 10),
        ("l_lowerarm", 9), ("lowerarm_l", 9),
        ("left_lowerarm", 9),
        ("lower_arm_l", 10), ("l_lower_arm", 10),
        ("l_elbow", 8), ("elbow_l", 8), ("left_elbow", 8),
        ("l_radius", 7), ("radius_l", 7),
        # Mixamo
        ("mixamorig_leftforearm", 10), ("mixamorig9_leftforearm", 10),
        # Unreal Mannequin
        ("lowerarm_l", 10),
        # iClone / CC
        ("cc_base_l_forearm", 10),
        # Rigify
        ("forearm_fk_l", 9), ("lower_arm_fk_l", 9),
        # Generic
        ("bip_l_forearm", 10), ("bip01_l_forearm", 10),
        ("character1_leftforearm", 10),
        # MMD
        ("左ひじ", 8),
        # RE Engine RE2/RE3: ForeArm_L → forearm_l already covered
        # RE Engine RE7/RE8/DMC5/RE4R: LowerArm_L → lower_arm_l already covered
        # DAZ Studio
        ("l_forearm_bend", 10), ("l_forearm_twist", 9),
    ],
    "l_hand": [
        ("l_hand", 10), ("hand_l", 10),
        ("left_hand", 10), ("lefthand", 10),
        ("bip01_l_hand", 10),
        ("l_wrist", 10), ("wrist_l", 10), ("left_wrist", 10),
        ("l_palm", 7), ("palm_l", 7),
        # Bip01: finger0 is thumb -> maps to Hand
        ("l_finger0", 10), ("finger0_l", 10), ("bip01_l_finger0", 10),
        # VRM: thumb proximal
        ("thumb_proximal_l", 10), ("l_thumb_proximal", 10),
        # RE Engine: Finger0_L_0 (thumb base) → finger0_l_0
        ("finger0_l_0", 10),
        # Mixamo
        ("mixamorig_lefthand", 10), ("mixamorig9_lefthand", 10),
        # Unreal Mannequin
        ("hand_l", 10),
        # iClone / CC
        ("cc_base_l_hand", 10),
        # Rigify
        ("hand_fk_l", 9),
        # Generic
        ("bip_l_hand", 10), ("character1_lefthand", 10),
        # MMD
        ("左手首", 8),
    ],
    "l_finger": [
        # Ring finger (primary target for GTA SA)
        ("l_finger3", 10), ("finger3_l", 10),
        ("l_ring_0", 10), ("l_ring_1", 9), ("l_ring0", 10),
        ("lefthandring1", 10), ("l_ring", 9), ("ring_l", 9),
        ("bip01_l_finger3", 10),
        # VRM: ring proximal
        ("ring_proximal_l", 10), ("l_ring_proximal", 10),
        # RE Engine: Finger3_L_0 (ring base) → finger3_l_0
        ("finger3_l_0", 10),
        # Middle finger (fallback)
        ("l_finger2", 8), ("finger2_l", 8),
        ("l_middle_0", 8), ("l_middle_1", 7), ("l_middle0", 8),
        ("lefthandmiddle1", 8), ("l_middle", 7), ("middle_l", 7),
        ("bip01_l_finger2", 8),
        # VRM: middle proximal
        ("middle_proximal_l", 8), ("l_middle_proximal", 8),
        # RE Engine: Finger2_L_0 (middle base) → finger2_l_0
        ("finger2_l_0", 8),
        # Index (low priority)
        ("l_index_0", 5), ("l_index_1", 4),
        ("lefthandindex1", 5),
        # VRM: index proximal
        ("index_proximal_l", 5), ("l_index_proximal", 5),
        # RE Engine: Finger1_L_0 (index base) → finger1_l_0
        ("finger1_l_0", 5),
        # Pinky/little (low priority)
        ("l_finger4", 6), ("finger4_l", 6),
        ("bip01_l_finger4", 6),
        # VRM: little proximal
        ("little_proximal_l", 6), ("l_little_proximal", 6),
        # RE Engine: Finger4_L_0 (pinky base) → finger4_l_0
        ("finger4_l_0", 6),
    ],
    "l_finger01": [
        # Ring finger tip (primary target for GTA SA)
        ("l_finger31", 10), ("finger31_l", 10),
        ("l_ring_2", 10), ("l_ring_3", 9), ("l_ring1", 10),
        ("lefthandring2", 10), ("lefthandring3", 9),
        ("bip01_l_finger31", 10),
        # VRM: ring intermediate/distal
        ("ring_intermediate_l", 10), ("ring_distal_l", 9),
        ("l_ring_intermediate", 10), ("l_ring_distal", 9),
        # RE Engine: Finger3_L_1 / Finger3_L_2 → finger3_l_1 / finger3_l_2
        ("finger3_l_1", 10), ("finger3_l_2", 9),
        # Middle finger tip (fallback)
        ("l_finger21", 8), ("finger21_l", 8),
        ("l_middle_2", 8), ("l_middle_3", 7), ("l_middle1", 8),
        ("lefthandmiddle2", 8), ("lefthandmiddle3", 7),
        ("bip01_l_finger21", 8),
        # VRM: middle intermediate/distal
        ("middle_intermediate_l", 8), ("middle_distal_l", 7),
        ("l_middle_intermediate", 8), ("l_middle_distal", 7),
        # RE Engine: Finger2_L_1 / Finger2_L_2
        ("finger2_l_1", 8), ("finger2_l_2", 7),
        # Index tip (low priority)
        ("l_index_2", 5), ("l_index_3", 4),
        ("lefthandindex2", 5),
        # VRM: index intermediate/distal
        ("index_intermediate_l", 5), ("index_distal_l", 4),
        ("l_index_intermediate", 5), ("l_index_distal", 4),
        # RE Engine: Finger1_L_1 / Finger1_L_2
        ("finger1_l_1", 5), ("finger1_l_2", 4),
        # Pinky/little tip (low priority)
        ("l_finger41", 6), ("finger41_l", 6),
        ("bip01_l_finger41", 6),
        # VRM: little intermediate/distal
        ("little_intermediate_l", 6), ("little_distal_l", 5),
        ("l_little_intermediate", 6), ("l_little_distal", 5),
        # RE Engine: Finger4_L_1 / Finger4_L_2
        ("finger4_l_1", 6), ("finger4_l_2", 5),
    ],

    # ---- RIGHT ARM ----
    "r_clavicle": [
        ("r_clavicle", 10), ("clavicle_r", 10),
        ("right_clavicle", 10), ("rightshoulder", 10),
        ("r_shoulder", 9), ("shoulder_r", 9),
        ("right_shoulder", 9), ("r_collar", 8), ("collar_r", 8),
        ("right_collar", 8),
        # XPS-style numbered shoulders: shoulder 1 = clavicle
        ("r_shoulder_1", 10), ("shoulder_1_r", 10),
        ("right_shoulder_1", 10),
        # Mixamo
        ("mixamorig_rightshoulder", 10), ("mixamorig9_rightshoulder", 10),
        # Unreal Mannequin
        ("clavicle_r", 10),
        # iClone / CC
        ("cc_base_r_clavicle", 10),
        # RE Engine (RE2/RE3 and RE7/RE8/DMC5/RE4R share this)
        ("clavicle_r", 10),
        # Generic
        ("bip_r_clavicle", 10), ("bip01_r_clavicle", 10),
        ("character1_rightshoulder", 10),
        # DAZ Studio
        ("r_collar", 10),
    ],
    "r_upperarm": [
        ("r_upperarm", 10), ("upperarm_r", 10),
        ("right_upperarm", 10), ("rightarm", 10),
        ("r_arm", 9), ("arm_r", 9),
        ("right_arm", 9), ("r_upper_arm", 10), ("upper_arm_r", 10),
        ("r_humerus", 7), ("humerus_r", 7),
        # XPS-style: shoulder 2 = upperarm
        ("r_shoulder_2", 10), ("shoulder_2_r", 10),
        ("right_shoulder_2", 10),
        # Mixamo
        ("mixamorig_rightarm", 10), ("mixamorig9_rightarm", 10),
        # Unreal Mannequin
        ("upperarm_r", 10),
        # iClone / CC
        ("cc_base_r_upperarm", 10),
        # Rigify
        ("upper_arm_fk_r", 9), ("upper_arm_r", 10),
        # Generic
        ("bip_r_upperarm", 10), ("bip01_r_upperarm", 10),
        ("character1_rightarm", 10),
        # MMD
        ("右腕", 8),
        # RE Engine RE2/RE3: Arm_R → arm_r already covered
        # RE Engine RE7/RE8/DMC5/RE4R: UpperArm_R → upper_arm_r already covered
        # DAZ Studio
        ("r_shldr_bend", 10), ("r_shldr_twist", 9),
    ],
    "r_forearm": [
        ("r_forearm", 10), ("forearm_r", 10),
        ("right_forearm", 10), ("rightforearm", 10),
        ("r_lowerarm", 9), ("lowerarm_r", 9),
        ("right_lowerarm", 9),
        ("lower_arm_r", 10), ("r_lower_arm", 10),
        ("r_elbow", 8), ("elbow_r", 8), ("right_elbow", 8),
        ("r_radius", 7), ("radius_r", 7),
        # Mixamo
        ("mixamorig_rightforearm", 10), ("mixamorig9_rightforearm", 10),
        # Unreal Mannequin
        ("lowerarm_r", 10),
        # iClone / CC
        ("cc_base_r_forearm", 10),
        # Rigify
        ("forearm_fk_r", 9), ("lower_arm_fk_r", 9),
        # Generic
        ("bip_r_forearm", 10), ("bip01_r_forearm", 10),
        ("character1_rightforearm", 10),
        # MMD
        ("右ひじ", 8),
        # RE Engine RE2/RE3: ForeArm_R → forearm_r already covered
        # RE Engine RE7/RE8/DMC5/RE4R: LowerArm_R → lower_arm_r already covered
        # DAZ Studio
        ("r_forearm_bend", 10), ("r_forearm_twist", 9),
    ],
    "r_hand": [
        ("r_hand", 10), ("hand_r", 10),
        ("right_hand", 10), ("righthand", 10),
        ("bip01_r_hand", 10),
        ("r_wrist", 10), ("wrist_r", 10), ("right_wrist", 10),
        ("r_palm", 7), ("palm_r", 7),
        # Bip01: finger0 is thumb -> maps to Hand
        ("r_finger0", 10), ("finger0_r", 10), ("bip01_r_finger0", 10),
        # VRM: thumb proximal
        ("thumb_proximal_r", 10), ("r_thumb_proximal", 10),
        # RE Engine: Finger0_R_0 (thumb base) → finger0_r_0
        ("finger0_r_0", 10),
        # Mixamo
        ("mixamorig_righthand", 10), ("mixamorig9_righthand", 10),
        # Unreal Mannequin
        ("hand_r", 10),
        # iClone / CC
        ("cc_base_r_hand", 10),
        # Rigify
        ("hand_fk_r", 9),
        # Generic
        ("bip_r_hand", 10), ("character1_righthand", 10),
        # MMD
        ("右手首", 8),
    ],
    "r_finger": [
        # Ring finger (primary target for GTA SA)
        ("r_finger3", 10), ("finger3_r", 10),
        ("r_ring_0", 10), ("r_ring_1", 9), ("r_ring0", 10),
        ("righthandring1", 10), ("r_ring", 9), ("ring_r", 9),
        ("bip01_r_finger3", 10),
        # VRM: ring proximal
        ("ring_proximal_r", 10), ("r_ring_proximal", 10),
        # RE Engine: Finger3_R_0 (ring base) → finger3_r_0
        ("finger3_r_0", 10),
        # Middle finger (fallback)
        ("r_finger2", 8), ("finger2_r", 8),
        ("r_middle_0", 8), ("r_middle_1", 7), ("r_middle0", 8),
        ("righthandmiddle1", 8), ("r_middle", 7), ("middle_r", 7),
        ("bip01_r_finger2", 8),
        # VRM: middle proximal
        ("middle_proximal_r", 8), ("r_middle_proximal", 8),
        # RE Engine: Finger2_R_0 (middle base) → finger2_r_0
        ("finger2_r_0", 8),
        # Index (low priority)
        ("r_index_0", 5), ("r_index_1", 4),
        ("righthandindex1", 5),
        # VRM: index proximal
        ("index_proximal_r", 5), ("r_index_proximal", 5),
        # RE Engine: Finger1_R_0 (index base) → finger1_r_0
        ("finger1_r_0", 5),
        # Pinky/little (low priority)
        ("r_finger4", 6), ("finger4_r", 6),
        ("bip01_r_finger4", 6),
        # VRM: little proximal
        ("little_proximal_r", 6), ("r_little_proximal", 6),
        # RE Engine: Finger4_R_0 (pinky base) → finger4_r_0
        ("finger4_r_0", 6),
    ],
    "r_finger01": [
        # Ring finger tip (primary target for GTA SA)
        ("r_finger31", 10), ("finger31_r", 10),
        ("r_ring_2", 10), ("r_ring_3", 9), ("r_ring1", 10),
        ("righthandring2", 10), ("righthandring3", 9),
        ("bip01_r_finger31", 10),
        # VRM: ring intermediate/distal
        ("ring_intermediate_r", 10), ("ring_distal_r", 9),
        ("r_ring_intermediate", 10), ("r_ring_distal", 9),
        # RE Engine: Finger3_R_1 / Finger3_R_2
        ("finger3_r_1", 10), ("finger3_r_2", 9),
        # Middle finger tip (fallback)
        ("r_finger21", 8), ("finger21_r", 8),
        ("r_middle_2", 8), ("r_middle_3", 7), ("r_middle1", 8),
        ("righthandmiddle2", 8), ("righthandmiddle3", 7),
        ("bip01_r_finger21", 8),
        # VRM: middle intermediate/distal
        ("middle_intermediate_r", 8), ("middle_distal_r", 7),
        ("r_middle_intermediate", 8), ("r_middle_distal", 7),
        # RE Engine: Finger2_R_1 / Finger2_R_2
        ("finger2_r_1", 8), ("finger2_r_2", 7),
        # Index tip (low priority)
        ("r_index_2", 5), ("r_index_3", 4),
        ("righthandindex2", 5),
        # VRM: index intermediate/distal
        ("index_intermediate_r", 5), ("index_distal_r", 4),
        ("r_index_intermediate", 5), ("r_index_distal", 4),
        # RE Engine: Finger1_R_1 / Finger1_R_2
        ("finger1_r_1", 5), ("finger1_r_2", 4),
        # Pinky/little tip (low priority)
        ("r_finger41", 6), ("finger41_r", 6),
        ("bip01_r_finger41", 6),
        # VRM: little intermediate/distal
        ("little_intermediate_r", 6), ("little_distal_r", 5),
        ("r_little_intermediate", 6), ("r_little_distal", 5),
        # RE Engine: Finger4_R_1 / Finger4_R_2
        ("finger4_r_1", 6), ("finger4_r_2", 5),
    ],

    # ---- LEFT LEG ----
    "l_thigh": [
        ("l_thigh", 10), ("thigh_l", 10),
        ("left_thigh", 10), ("leftupleg", 10),
        ("l_upperleg", 9), ("upperleg_l", 9),
        ("left_upperleg", 9), ("l_upper_leg", 10),
        ("upper_leg_l", 10),
        ("l_hip", 7), ("hip_l", 7),
        ("l_femur", 7), ("femur_l", 7),
        # Mixamo
        ("mixamorig_leftupleg", 10), ("mixamorig9_leftupleg", 10),
        # Unreal Mannequin
        ("thigh_l", 10),
        # iClone / CC
        ("cc_base_l_thigh", 10),
        # Rigify
        ("upper_leg_fk_l", 9), ("thigh_fk_l", 9),
        # Generic
        ("bip_l_thigh", 10), ("bip01_l_thigh", 10),
        ("character1_leftupleg", 10),
        # MMD
        ("左足", 8),
        # RE Engine: Thigh_L → thigh_l already covered above
        # DAZ Studio
        ("l_thigh_bend", 10), ("l_thigh_twist", 9),
    ],
    "l_calf": [
        ("l_calf", 10), ("calf_l", 10),
        ("left_calf", 10), ("leftleg", 10),
        ("l_shin", 9), ("shin_l", 9),
        ("left_shin", 9), ("l_lowerleg", 9), ("lowerleg_l", 9),
        ("left_lowerleg", 9), ("l_lower_leg", 10),
        ("lower_leg_l", 10), ("l_lowerleg", 10),
        ("l_knee", 8), ("knee_l", 8), ("left_knee", 8),
        ("l_tibia", 7), ("tibia_l", 7),
        # Mixamo
        ("mixamorig_leftleg", 10), ("mixamorig9_leftleg", 10),
        # Unreal Mannequin
        ("calf_l", 10),
        # iClone / CC
        ("cc_base_l_calf", 10),
        # Rigify
        ("lower_leg_fk_l", 9), ("shin_fk_l", 9),
        # RE Engine RE2/RE3: Leg_L → leg_l
        ("leg_l", 10),
        # Generic foreleg naming
        ("foreleg_l", 10), ("l_foreleg", 10), ("left_foreleg", 10),
        # RE Engine RE7/RE8/DMC5: Shin_L → shin_l already covered above
        # Generic
        ("bip_l_calf", 10), ("bip01_l_calf", 10),
        ("character1_leftleg", 10),
        # MMD
        ("左ひざ", 8),
        # DAZ Studio
        ("l_shin", 10),
    ],
    "l_foot": [
        ("l_foot", 10), ("foot_l", 10),
        ("left_foot", 10), ("leftfoot", 10),
        ("l_ankle", 9), ("ankle_l", 9), ("left_ankle", 9),
        # Mixamo
        ("mixamorig_leftfoot", 10), ("mixamorig9_leftfoot", 10),
        # Unreal Mannequin
        ("foot_l", 10),
        # iClone / CC
        ("cc_base_l_foot", 10),
        # Rigify
        ("foot_fk_l", 9),
        # Generic
        ("bip_l_foot", 10), ("bip01_l_foot", 10),
        ("character1_leftfoot", 10),
        # MMD
        ("左足首", 8),
    ],
    "l_toe": [
        ("l_toe", 10), ("toe_l", 10), ("l_toe0", 10), ("toe0_l", 10),
        ("toe_01_l", 9),
        ("left_toe", 10), ("lefttoebase", 10), ("lefttoe", 10),
        ("l_ball", 7), ("ball_l", 7),
        # Mixamo
        ("mixamorig_lefttoebase", 10), ("mixamorig9_lefttoebase", 10),
        # Unreal Mannequin
        ("ball_l", 8),
        # iClone / CC
        ("cc_base_l_toes", 10),
        # Generic
        ("bip_l_toe0", 10), ("bip01_l_toe0", 10),
        ("character1_lefttoebase", 10),
        # MMD
        ("左つま先", 8),
        # DAZ Studio
        ("l_metatarsals", 10), ("l_big_toe", 8),
    ],

    # ---- RIGHT LEG ----
    "r_thigh": [
        ("r_thigh", 10), ("thigh_r", 10),
        ("right_thigh", 10), ("rightupleg", 10),
        ("r_upperleg", 9), ("upperleg_r", 9),
        ("right_upperleg", 9), ("r_upper_leg", 10),
        ("upper_leg_r", 10),
        ("r_hip", 7), ("hip_r", 7),
        ("r_femur", 7), ("femur_r", 7),
        # Mixamo
        ("mixamorig_rightupleg", 10), ("mixamorig9_rightupleg", 10),
        # Unreal Mannequin
        ("thigh_r", 10),
        # iClone / CC
        ("cc_base_r_thigh", 10),
        # Rigify
        ("upper_leg_fk_r", 9), ("thigh_fk_r", 9),
        # Generic
        ("bip_r_thigh", 10), ("bip01_r_thigh", 10),
        ("character1_rightupleg", 10),
        # MMD
        ("右足", 8),
        # DAZ Studio
        ("r_thigh_bend", 10), ("r_thigh_twist", 9),
    ],
    "r_calf": [
        ("r_calf", 10), ("calf_r", 10),
        ("right_calf", 10), ("rightleg", 10),
        ("r_shin", 9), ("shin_r", 9),
        ("right_shin", 9), ("r_lowerleg", 9), ("lowerleg_r", 9),
        ("right_lowerleg", 9), ("r_lower_leg", 10),
        ("lower_leg_r", 10), ("r_lowerleg", 10),
        ("r_knee", 8), ("knee_r", 8), ("right_knee", 8),
        ("r_tibia", 7), ("tibia_r", 7),
        # Mixamo
        ("mixamorig_rightleg", 10), ("mixamorig9_rightleg", 10),
        # Unreal Mannequin
        ("calf_r", 10),
        # iClone / CC
        ("cc_base_r_calf", 10),
        # Rigify
        ("lower_leg_fk_r", 9), ("shin_fk_r", 9),
        # RE Engine RE2/RE3: Leg_R → leg_r
        ("leg_r", 10),
        # Generic foreleg naming
        ("foreleg_r", 10), ("r_foreleg", 10), ("right_foreleg", 10),
        # RE Engine RE7/RE8/DMC5: Shin_R → shin_r already covered above
        # Generic
        ("bip_r_calf", 10), ("bip01_r_calf", 10),
        ("character1_rightleg", 10),
        # MMD
        ("右ひざ", 8),
        # DAZ Studio
        ("r_shin", 10),
    ],
    "r_foot": [
        ("r_foot", 10), ("foot_r", 10),
        ("right_foot", 10), ("rightfoot", 10),
        ("r_ankle", 9), ("ankle_r", 9), ("right_ankle", 9),
        # Mixamo
        ("mixamorig_rightfoot", 10), ("mixamorig9_rightfoot", 10),
        # Unreal Mannequin
        ("foot_r", 10),
        # iClone / CC
        ("cc_base_r_foot", 10),
        # Rigify
        ("foot_fk_r", 9),
        # Generic
        ("bip_r_foot", 10), ("bip01_r_foot", 10),
        ("character1_rightfoot", 10),
        # MMD
        ("右足首", 8),
    ],
    "r_toe": [
        ("r_toe", 10), ("toe_r", 10), ("r_toe0", 10), ("toe0_r", 10),
        ("toe_01_r", 9),
        ("right_toe", 10), ("righttoebase", 10), ("righttoe", 10),
        ("r_ball", 7), ("ball_r", 7),
        # Mixamo
        ("mixamorig_righttoebase", 10), ("mixamorig9_righttoebase", 10),
        # Unreal Mannequin
        ("ball_r", 8),
        # iClone / CC
        ("cc_base_r_toes", 10),
        # Generic
        ("bip_r_toe0", 10), ("bip01_r_toe0", 10),
        ("character1_righttoebase", 10),
        # MMD
        ("右つま先", 8),
        # DAZ Studio
        ("r_metatarsals", 10), ("r_big_toe", 8),
    ],
}


# ============================================================================
# Laterality Normalization
# ============================================================================

# Patterns that indicate left/right in various naming conventions
_SIDE_PATTERNS_LEFT = [
    (r'\bleft\b', 'l'),
    (r'\b[Ll]eft', 'l'),
    (r'[._\-]L$', '_l'),
    (r'^L[._\-]', 'l_'),
    (r'\.L\.', '.l.'),
    (r'_L_', '_l_'),
    (r'\bL\b(?=\s|$)', 'l'),
]

_SIDE_PATTERNS_RIGHT = [
    (r'\bright\b', 'r'),
    (r'\b[Rr]ight', 'r'),
    (r'[._\-]R$', '_r'),
    (r'^R[._\-]', 'r_'),
    (r'\.R\.', '.r.'),
    (r'_R_', '_r_'),
    (r'\bR\b(?=\s|$)', 'r'),
]


# ============================================================================
# Data Classes
# ============================================================================

@dataclass
class BoneCandidate:
    """A bone that is a candidate for a specific GTA SA slot."""
    original_name: str
    normalized_name: str
    slot: str
    confidence: float
    priority: int
    depth: int = 0   # hierarchy depth from root
    helper: int = 0  # 0 clean, >0 helper bone (see HELPER_TOKEN_LEVEL)


@dataclass
class DetectionResult:
    """Final result of humanoid bone detection."""
    is_humanoid: bool
    mapping: Dict[str, str]       # slot_key → original_bone_name
    confidence_map: Dict[str, float]
    missing_slots: List[str]
    ignored_bones: List[str]
    total_bones: int
    matched_bones: int
    humanoid_confidence: float     # overall confidence 0..1


# ============================================================================
# Core Detector
# ============================================================================

class HumanoidBoneDetector:
    """Analyzes an armature and produces a humanoid bone mapping to GTA SA."""

    def __init__(self):
        self._alias_index = self._build_alias_index()

    @staticmethod
    def _build_alias_index() -> Dict[str, List[Tuple[str, int]]]:
        """Flatten alias DB into a lookup: normalized_alias → [(slot, priority)]."""
        index: Dict[str, List[Tuple[str, int]]] = {}
        for slot, aliases in ALIAS_DB.items():
            for alias, priority in aliases:
                # Normalize alias the same way bone names are normalized so
                # token-level synonyms (left/right -> l/r, plurals, ...) apply
                # symmetrically on both sides.
                key = HumanoidBoneDetector.normalize_name(alias)
                if not key:
                    continue
                bucket = index.setdefault(key, [])
                # Keep highest priority if the same alias appears multiple times
                # for the same slot.
                replaced = False
                for i, (existing_slot, existing_priority) in enumerate(bucket):
                    if existing_slot == slot:
                        if priority > existing_priority:
                            bucket[i] = (slot, priority)
                        replaced = True
                        break
                if not replaced:
                    bucket.append((slot, priority))
        return index

    # ---- Name Normalization ----

    @staticmethod
    def normalize_name(name: str) -> str:
        """Normalize a bone name to a canonical form for matching."""
        n = name.lower().strip()

        # Strip known prefixes
        for prefix in STRIP_PREFIXES:
            if n.startswith(prefix):
                n = n[len(prefix):]
                break

        # Strip known suffixes
        for suffix in STRIP_SUFFIXES:
            if n.endswith(suffix):
                n = n[:-len(suffix)]
                break

        # Split camelCase into underscore-separated tokens so that DAZ names
        # like "lThighBend" become "l_thigh_bend" and hit the alias DB.
        n = re.sub(r'([a-z])([A-Z])', r'\1_\2', n).lower()

        # Unify separators: replace dots, dashes, spaces with underscores
        n = re.sub(r'[\.\-\s]+', '_', n)

        # Collapse multiple underscores
        n = re.sub(r'_+', '_', n)

        # Strip leading/trailing underscores
        n = n.strip('_')

        # Apply token-level synonyms (left->l, right->r, toes->toe, ...)
        if n:
            tokens = n.split('_')
            tokens = [TOKEN_SYNONYMS.get(t, t) for t in tokens]
            n = '_'.join(tokens)

        return n

    # ---- Side Detection ----

    @staticmethod
    def detect_side(name: str) -> Optional[str]:
        """Detect if a bone name indicates left or right side."""
        lower = name.lower()

        # Explicit patterns
        if re.search(r'[._\-\s]l$|^l[._\-\s]|[._\-\s]l[._\-\s]|\bleft\b', lower):
            return 'l'
        if re.search(r'[._\-\s]r$|^r[._\-\s]|[._\-\s]r[._\-\s]|\bright\b', lower):
            return 'r'

        return None

    # ---- Exclusion Filter ----

    @staticmethod
    def is_excluded(name: str) -> bool:
        """Check if a bone should be excluded based on keywords."""
        lower = name.lower()
        normalized = HumanoidBoneDetector.normalize_name(name)

        # DAZ Studio marks expendable bones with these prefixes — skip immediately.
        for prefix in _DAZ_UNUSED_PREFIXES:
            if lower.startswith(prefix):
                return True

        # Check if entire name is an excluded keyword
        if normalized in EXCLUDED_KEYWORDS:
            return True

        # Check excluded suffixes
        for suffix in EXCLUDED_SUFFIXES:
            if normalized.endswith(suffix):
                return True

        # Explicit check for weapon bones
        if 'weapon' in lower:
            return True

        # Check if any excluded keyword appears as a distinct token
        tokens = set(re.split(r'[._\-\s]+', lower))
        matched_exclusions = tokens.intersection(EXCLUDED_KEYWORDS)

        # Only exclude if the exclusion keyword IS the semantic content,
        # not just a prefix/namespace.
        if matched_exclusions:
            # Allow bones where keyword is a namespace prefix (like "bip_")
            non_prefix_matches = {kw for kw in matched_exclusions
                                  if kw not in ('def', 'org', 'mch', 'bn', 'jnt', 'sk')}
            if non_prefix_matches:
                return True

        return False

    def helper_level(self, name: str) -> int:
        """0 for normal bones; for excluded bones, how unfit they are as the
        main bone of a slot (stretch < twist < everything else)."""
        if not self.is_excluded(name):
            return 0
        tokens = set(re.split(r'[._\-\s]+', name.lower()))
        level = 0
        for t in tokens & EXCLUDED_KEYWORDS:
            level = max(level, HELPER_TOKEN_LEVEL.get(t, 3))
        normalized = self.normalize_name(name)
        for suffix in EXCLUDED_SUFFIXES:
            if normalized.endswith(suffix):
                level = max(level, HELPER_TOKEN_LEVEL.get(suffix.lstrip('_'), 3))
        return max(level, 1)

    @staticmethod
    def clean_helper_name(name: str) -> str:
        """Drop excluded tokens so c_arm_stretch.l matches like arm_l."""
        tokens = [t for t in re.split(r'[._\-\s]+', name.lower())
                  if t and t not in EXCLUDED_KEYWORDS
                  and t not in _DAZ_UNUSED_PREFIXES]
        return "_".join(tokens) if tokens else name

    # ---- Alias Matching ----

    def match_bone(self, original_name: str) -> List[BoneCandidate]:
        """Match a single bone against the alias database.

        Returns all potential slot matches sorted by priority (desc).
        """
        normalized = self.normalize_name(original_name)
        candidates: List[BoneCandidate] = []

        # 1. Exact match against alias index
        if normalized in self._alias_index:
            for slot, priority in self._alias_index[normalized]:
                candidates.append(BoneCandidate(
                    original_name=original_name,
                    normalized_name=normalized,
                    slot=slot,
                    confidence=priority / 10.0,
                    priority=priority,
                ))

        # 2. Token-boundary contiguous match.
        # An alias matches only if its token sequence appears as a contiguous
        # sub-sequence of the bone's token list. This avoids false positives
        # like "r_middle" matching inside "upper_middle".
        if not candidates:
            src_tokens = normalized.split('_')
            src_count = len(src_tokens)
            side = self.detect_side(original_name)
            leading_region = src_tokens[0] if src_count > 1 else None
            if leading_region not in REGION_PREFIX_TOKENS:
                leading_region = None

            for alias_key, slot_entries in self._alias_index.items():
                if len(alias_key) < 2:
                    continue
                alias_tokens = alias_key.split('_')
                alias_count = len(alias_tokens)
                if alias_count > src_count:
                    continue

                # Find any contiguous match position
                match_pos = -1
                for i in range(src_count - alias_count + 1):
                    if src_tokens[i:i + alias_count] == alias_tokens:
                        match_pos = i
                        break
                if match_pos < 0:
                    continue

                # Penalty grows with the number of extra tokens in the source.
                extra_tokens = src_count - alias_count
                base_penalty = 2 if extra_tokens == 0 else min(extra_tokens + 1, 5)

                for slot, priority in slot_entries:
                    # Verify laterality consistency
                    slot_side = ('l' if slot.startswith('l_')
                                 else 'r' if slot.startswith('r_') else None)
                    if slot_side and side and slot_side != side:
                        continue

                    penalty = base_penalty

                    # If the alias is a single generic region token that just
                    # happens to be the leading token of the bone (e.g. "head"
                    # in "head_mouth_upper_middle" or "head_neck_lower"), it is
                    # almost never the right slot. Heavily penalize.
                    if (alias_count == 1 and leading_region
                            and alias_tokens[0] == leading_region
                            and match_pos == 0):
                        penalty += 5

                    adj_priority = max(1, priority - penalty)
                    candidates.append(BoneCandidate(
                        original_name=original_name,
                        normalized_name=normalized,
                        slot=slot,
                        confidence=adj_priority / 10.0,
                        priority=adj_priority,
                    ))

        # Deduplicate and sort by priority
        seen_slots: Set[str] = set()
        unique: List[BoneCandidate] = []
        candidates.sort(key=lambda c: c.priority, reverse=True)
        for c in candidates:
            if c.slot not in seen_slots:
                seen_slots.add(c.slot)
                unique.append(c)

        return unique

    # ---- Hierarchy Analysis ----

    @staticmethod
    def build_depth_map(armature_obj) -> Dict[str, int]:
        """Build a map of bone_name → depth from root."""
        depth_map = {}
        for bone in armature_obj.data.bones:
            depth = 0
            parent = bone.parent
            while parent:
                depth += 1
                parent = parent.parent
            depth_map[bone.name] = depth
        return depth_map

    @staticmethod
    def build_parent_map(armature_obj) -> Dict[str, Optional[str]]:
        """Build a map of bone_name → parent_bone_name."""
        return {bone.name: (bone.parent.name if bone.parent else None)
                for bone in armature_obj.data.bones}

    def validate_hierarchy(self, mapping: Dict[str, str],
                           parent_map: Dict[str, Optional[str]]) -> float:
        """Validate that matched bones follow expected parent-child chains.

        Returns a score 0..1 indicating hierarchy consistency.
        """
        total_checks = 0
        passed_checks = 0

        for chain in HIERARCHY_CHAINS:
            for i in range(len(chain) - 1):
                parent_slot = chain[i]
                child_slot = chain[i + 1]

                if parent_slot not in mapping or child_slot not in mapping:
                    continue

                total_checks += 1
                parent_bone = mapping[parent_slot]
                child_bone = mapping[child_slot]

                # Walk up from child to see if parent appears in ancestors
                current = child_bone
                found = False
                max_walk = 10
                while current and max_walk > 0:
                    current = parent_map.get(current)
                    if current == parent_bone:
                        found = True
                        break
                    max_walk -= 1

                if found:
                    passed_checks += 1

        if total_checks == 0:
            return 0.5  # Neutral if no checks possible

        return passed_checks / total_checks

    # ---- Conflict Resolution ----

    @staticmethod
    def _is_ancestor(ancestor: str, bone: str,
                     parent_map: Dict[str, Optional[str]],
                     max_walk: int = 10) -> bool:
        """True if `ancestor` appears in `bone`'s parent chain."""
        current = parent_map.get(bone)
        steps = max_walk
        while current and steps > 0:
            if current == ancestor:
                return True
            current = parent_map.get(current)
            steps -= 1
        return False

    @staticmethod
    def resolve_conflicts(candidates_by_slot: Dict[str, List[BoneCandidate]],
                          depth_map: Dict[str, int],
                          parent_map: Optional[Dict[str, Optional[str]]] = None
                          ) -> Dict[str, BoneCandidate]:
        """When multiple bones match the same slot, pick the best one."""
        resolved: Dict[str, BoneCandidate] = {}

        for slot, candidates in candidates_by_slot.items():
            if len(candidates) == 1:
                resolved[slot] = candidates[0]
                continue

            # A candidate that is an ancestor of another candidate owns the
            # whole segment (e.g. c_thigh_twist is the real thigh spanning the
            # pelvis->knee gap; its child c_thigh_stretch is a bend helper).
            ancestor_names: Set[str] = set()
            if parent_map:
                names = {c.original_name for c in candidates}
                for c in candidates:
                    for other in names - {c.original_name}:
                        if HumanoidBoneDetector._is_ancestor(
                                c.original_name, other, parent_map):
                            ancestor_names.add(c.original_name)
                            break

            # Score each candidate: combine alias priority + hierarchy depth preference
            best = None
            best_score = float("-inf")

            for c in candidates:
                depth = depth_map.get(c.original_name, 0)
                # Prefer standard hierarchy depth for each bone type
                score = c.priority * 2.0

                # Helper bones (twist/stretch/jiggle/face...) only fill a
                # slot no clean candidate claimed: they lose hard otherwise.
                score -= c.helper * 40.0

                # Segment-owning ancestors beat their helper descendants.
                if c.original_name in ancestor_names:
                    score += 30.0
                elif ancestor_names:
                    score -= 30.0

                # Slight preference for bones closer to expected depth
                # (e.g., pelvis should be shallow, fingers should be deep)
                if slot in ("pelvis", "spine"):
                    score += max(0, 5 - depth)
                elif "finger" in slot:
                    score += min(depth, 8)
                else:
                    score += 1  # Neutral

                if score > best_score:
                    best_score = score
                    best = c

            if best:
                resolved[slot] = best

        return resolved

    # ---- Main Detection ----

    def detect(self, armature_obj) -> DetectionResult:
        """Run full detection on an armature object.

        Args:
            armature_obj: Blender armature object (must have .data.bones)

        Returns:
            DetectionResult with the mapping and metadata.
        """
        bones = armature_obj.data.bones
        total_bones = len(bones)
        depth_map = self.build_depth_map(armature_obj)
        parent_map = self.build_parent_map(armature_obj)

        # Phase 1: Filter and match
        candidates_by_slot: Dict[str, List[BoneCandidate]] = {}
        ignored_bones: List[str] = []
        processed_bones: Set[str] = set()

        for bone in bones:
            name = bone.name

            helper = self.helper_level(name)
            match_name = self.clean_helper_name(name) if helper else name

            matches = self.match_bone(match_name)
            if not matches:
                ignored_bones.append(name)
                continue

            processed_bones.add(name)
            for candidate in matches:
                candidate.original_name = name
                candidate.helper = helper
                if helper:
                    candidate.confidence *= 0.6
                candidate.depth = depth_map.get(name, 0)
                if candidate.slot not in candidates_by_slot:
                    candidates_by_slot[candidate.slot] = []
                candidates_by_slot[candidate.slot].append(candidate)

        # Phase 2: Resolve conflicts
        resolved = self.resolve_conflicts(candidates_by_slot, depth_map,
                                          parent_map)

        # Phase 3: Ensure no bone is assigned to multiple slots
        used_bones: Set[str] = set()
        final_mapping: Dict[str, str] = {}
        confidence_map: Dict[str, float] = {}

        # Process in priority order (higher confidence first)
        sorted_slots = sorted(resolved.items(), key=lambda x: x[1].confidence, reverse=True)

        for slot, candidate in sorted_slots:
            if candidate.original_name not in used_bones:
                final_mapping[slot] = candidate.original_name
                confidence_map[slot] = candidate.confidence
                used_bones.add(candidate.original_name)

        # Phase 4: Validate humanoid structure
        missing_slots = [s for s in REQUIRED_SLOTS if s not in final_mapping]
        has_minimum = len(missing_slots) <= len(REQUIRED_SLOTS) * 0.4

        # Phase 5: Hierarchy validation
        hierarchy_score = self.validate_hierarchy(final_mapping, parent_map)

        # Compute overall confidence
        slot_coverage = len(final_mapping) / len(GTA_SA_SLOTS)
        avg_confidence = (sum(confidence_map.values()) / len(confidence_map)) if confidence_map else 0.0
        humanoid_confidence = (
            slot_coverage * 0.35 +
            avg_confidence * 0.35 +
            hierarchy_score * 0.20 +
            (1.0 if has_minimum else 0.0) * 0.10
        )

        return DetectionResult(
            is_humanoid=has_minimum and humanoid_confidence > 0.3,
            mapping=final_mapping,
            confidence_map=confidence_map,
            missing_slots=missing_slots,
            ignored_bones=ignored_bones,
            total_bones=total_bones,
            matched_bones=len(final_mapping),
            humanoid_confidence=min(humanoid_confidence, 1.0),
        )

    def generate_bone_mappings(self, result: DetectionResult,
                               armature_obj=None) -> List[Dict]:
        """Convert DetectionResult into the format used by settings.bone_mappings.

        Includes hand bone consolidation: GTA SA has only 3 hand bone slots
        per side (Hand, Finger, Finger01), but source rigs may have 15+ bones.
        All detected hand/finger bones are classified and consolidated.
        """
        mappings = []

        # Build base mappings for non-hand slots
        for slot_key, gta_target in GTA_SA_SLOTS.items():
            source_bone = result.mapping.get(slot_key, "")
            confidence = result.confidence_map.get(slot_key, 0.0)

            mappings.append({
                "source_bone": source_bone,
                "target_bone": gta_target,
                "enabled": bool(source_bone),
                "detection_method": "Heuristic Auto-Detect" if source_bone else "Manual",
                "confidence": confidence,
            })

        # Hand bone consolidation
        if armature_obj:
            consolidated = self._consolidate_hand_bones(armature_obj, result)
            mappings.extend(consolidated)

            # Jiggle: deepest breast bone per side -> L/R breast
            depth_map = self.build_depth_map(armature_obj)
            best: Dict[str, Tuple[str, int]] = {}
            for bone in armature_obj.data.bones:
                if "breast" not in bone.name.lower():
                    continue
                side = self.detect_side(bone.name)
                if side not in ('l', 'r'):
                    continue
                d = depth_map.get(bone.name, 0)
                if side not in best or d > best[side][1]:
                    best[side] = (bone.name, d)
            for side, (name, _) in best.items():
                mappings.append({
                    "source_bone": name,
                    "target_bone": "L breast" if side == 'l' else "R breast",
                    "enabled": True,
                    "detection_method": "Jiggle Detect",
                    "confidence": 0.7,
                })

        return mappings

    def _consolidate_hand_bones(self, armature_obj,
                                result: DetectionResult) -> List[Dict]:
        """Detect and consolidate hand/finger bones into GTA SA's 3 slots per side.

        Classification rules (per side):
        - Thumb (all segments)           → Hand
        - Finger0/Finger00/01/02 (thumb) → Hand
        - Index1, Middle1, Ring1, Pinky1 → Finger   (knuckle bases)
        - Index2+3, Middle2+3, Ring2+3, Pinky2+3 → Finger01 (tips/mid)
        """
        consolidated: List[Dict] = []

        for side in ('l', 'r'):
            side_upper = 'L' if side == 'l' else 'R'

            # GTA SA target names for this side
            hand_target = f" {side_upper} Hand"
            finger_target = f" {side_upper} Finger"
            finger01_target = f"{side_upper} Finger01"

            # Classify source bones into hand consolidation groups
            hand_consolidate = []      # → Hand (thumb bones)
            finger_consolidate = []    # → Finger (base knuckles)
            finger01_consolidate = []  # → Finger01 (mid/tip segments)

            for bone in armature_obj.data.bones:
                name = bone.name

                # Skip excluded bones (weapon, helpers, etc.)
                if self.is_excluded(name):
                    continue

                normalized = self.normalize_name(name)
                detected_side = self.detect_side(name)

                # Must match this side
                if detected_side != side:
                    continue

                classification = self._classify_hand_bone(normalized)
                if classification == 'thumb':
                    hand_consolidate.append(name)
                elif classification == 'finger_base':
                    finger_consolidate.append(name)
                elif classification == 'finger_tip':
                    finger01_consolidate.append(name)

            # Pick position-reference bones: prefer Middle for finger slots, Hand bone for hand slot
            def _is_middle(name):
                n = name.lower()
                return 'middle' in n

            def _is_hand_bone(name):
                n = self.normalize_name(name)
                return n in (f'{side}_hand', 'hand')

            finger_position_ref = next(
                (b for b in finger_consolidate if _is_middle(b)), None
            ) or (finger_consolidate[0] if finger_consolidate else None)

            finger01_position_ref = next(
                (b for b in finger01_consolidate if _is_middle(b)), None
            ) or (finger01_consolidate[0] if finger01_consolidate else None)

            hand_position_ref = next(
                (b for b in hand_consolidate if _is_hand_bone(b)), None
            ) or (hand_consolidate[0] if hand_consolidate else None)

            # Emit consolidated entries
            for bone_name in hand_consolidate:
                is_weight_only = (bone_name != hand_position_ref)
                consolidated.append({
                    "source_bone": bone_name,
                    "target_bone": hand_target,
                    "enabled": True,
                    "detection_method": "Merge",
                    "confidence": 0.9,
                    "is_consolidated": is_weight_only,
                })

            for bone_name in finger_consolidate:
                is_weight_only = (bone_name != finger_position_ref)
                consolidated.append({
                    "source_bone": bone_name,
                    "target_bone": finger_target,
                    "enabled": True,
                    "detection_method": "Merge",
                    "confidence": 0.9,
                    "is_consolidated": is_weight_only,
                })

            for bone_name in finger01_consolidate:
                is_weight_only = (bone_name != finger01_position_ref)
                consolidated.append({
                    "source_bone": bone_name,
                    "target_bone": finger01_target,
                    "enabled": True,
                    "detection_method": "Merge",
                    "confidence": 0.9,
                    "is_consolidated": is_weight_only,
                })

        return consolidated

    @staticmethod
    def _classify_hand_bone(normalized: str) -> Optional[str]:
        """Classify a normalized hand bone into consolidation group.

        Returns:
            'thumb'       - thumb segments → consolidate to Hand
            'finger_base' - index/middle/ring/pinky knuckle 1 → Finger
            'finger_tip'  - index/middle/ring/pinky knuckle 2+ → Finger01
            None          - not a hand bone
        """
        # Thumb patterns (all segments → consolidate into Hand)
        thumb_patterns = [
            'thumb', 'finger0', 'finger_0', 'finger00',
        ]
        for pat in thumb_patterns:
            if pat in normalized:
                return 'thumb'

        # RE Engine pattern: fingerN_L_S or fingerN_R_S  (N=1..4 finger, S=0/1/2 segment)
        # e.g. finger1_l_0, finger2_r_1, finger3_l_2
        _re_engine_match = re.search(r'finger([1-4])_[lr]_([012])', normalized)
        if _re_engine_match:
            segment = int(_re_engine_match.group(2))
            return 'finger_base' if segment == 0 else 'finger_tip'

        # VRM: proximal/intermediate/distal segment naming
        vrm_finger_keywords = ['index', 'middle', 'ring', 'pinky', 'little']
        if 'proximal' in normalized:
            for kw in vrm_finger_keywords:
                if kw in normalized:
                    return 'finger_base'
        if 'intermediate' in normalized or 'distal' in normalized:
            for kw in vrm_finger_keywords:
                if kw in normalized:
                    return 'finger_tip'

        # Finger base detection: first segment of index/middle/ring/pinky
        # Pattern: fingerN or finger_N where N is 1-4, plus segment indicator 0 or 1
        # Also: index1, middle1, ring1, pinky1
        # Segment _00 of any finger = metacarpal → consolidate into Hand (same as thumb)
        metacarpal_keywords = ['index', 'middle', 'ring', 'pinky', 'little']
        for kw in metacarpal_keywords:
            if kw in normalized:
                idx = normalized.find(kw)
                after = normalized[idx + len(kw):]
                after_stripped = after.lstrip('_').lstrip('0') or '0'
                # Exactly segment 0 (bare 0, _0, 00, _00) but NOT 02/03 etc.
                if after_stripped == '0' and not any(c in after for c in ('1', '2', '3')):
                    return 'thumb'  # goes to Hand slot

        base_patterns = [
            # Explicit base segments
            ('index', '1'), ('middle', '1'), ('ring', '1'), ('pinky', '1'), ('little', '1'),
            # Bip01 style: finger1, finger2, finger3, finger4 (no sub-segment = base)
            ('finger1', ''), ('finger2', ''), ('finger3', ''), ('finger4', ''),
            ('finger_1', ''), ('finger_2', ''), ('finger_3', ''), ('finger_4', ''),
        ]

        for keyword, segment in base_patterns:
            if keyword in normalized:
                if segment:
                    # Check it's specifically segment 1 (base) e.g. "lefthandring1"
                    # and NOT segment 2/3 (those are tips)
                    idx = normalized.find(keyword)
                    after = normalized[idx + len(keyword):]
                    # Accept bare '1', '_1', '01', '_01' as base segment
                    after_stripped = after.lstrip('_').lstrip('0') or '0'
                    if after_stripped == segment or after == segment or after.startswith(segment + '_') or after == '':
                        # But reject if it looks like a tip (segment 2 or 3)
                        if not any(c in after_stripped for c in ('2', '3')):
                            return 'finger_base'
                else:
                    # No segment specified, this is a base bone like "finger3"
                    # Only if there's no additional segment number after
                    idx = normalized.find(keyword)
                    after = normalized[idx + len(keyword):]
                    # Pure base: no trailing segment digits like "1" "2"
                    if not after or after in ('_l', '_r', 'l', 'r'):
                        return 'finger_base'

        # Finger tip detection: segments 2 and 3 of any non-thumb finger
        tip_keywords = ['index', 'middle', 'ring', 'pinky', 'little',
                        'finger1', 'finger2', 'finger3', 'finger4',
                        'finger_1', 'finger_2', 'finger_3', 'finger_4']

        for keyword in tip_keywords:
            if keyword in normalized:
                idx = normalized.find(keyword)
                after = normalized[idx + len(keyword):]
                # Strip underscores and leading zeros to get the bare segment digit
                after_stripped = after.lstrip('_').lstrip('0') or '0'
                # Look for segment 2 or 3 indicators
                if any(seg in after_stripped for seg in ('2', '3')):
                    return 'finger_tip'
                # Bip01 style sub-segments: finger11, finger12, finger21, etc.
                if len(after) >= 1 and after[0] in '12' and keyword.startswith('finger'):
                    return 'finger_tip'

        return None

