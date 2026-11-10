"""
Heuristic bone detection operator for Blender.
Wraps HumanoidBoneDetector and integrates with settings.bone_mappings.
"""

import bpy
from bpy.types import Operator


class UNIVERSALGTA_OT_heuristic_detect(Operator):
    bl_idname = "universalgta.heuristic_detect"
    bl_label = "Heuristic Bone Detect"
    bl_description = (
        "Analyze armature bone names using heuristic matching to automatically "
        "map them to GTA SA bone slots. Works with any humanoid rig"
    )
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from ..humanoid_bone_detector import HumanoidBoneDetector, GTA_SA_SLOTS

        settings = context.scene.universal_gta_settings

        if not settings.source_armature:
            self.report({'ERROR'}, "No source armature selected")
            return {'CANCELLED'}

        if settings.source_armature.type != 'ARMATURE':
            self.report({'ERROR'}, "Selected object is not an armature")
            return {'CANCELLED'}

        detector = HumanoidBoneDetector()
        result = detector.detect(settings.source_armature)

        print(f"[HEURISTIC] Analyzed {result.total_bones} bones")
        print(f"[HEURISTIC] Matched: {result.matched_bones}, "
              f"Ignored: {len(result.ignored_bones)}")
        print(f"[HEURISTIC] Humanoid: {result.is_humanoid} "
              f"(confidence: {result.humanoid_confidence:.1%})")

        if result.missing_slots:
            print(f"[HEURISTIC] Missing slots: {', '.join(result.missing_slots)}")

        # Generate and apply bone mappings (with hand consolidation)
        mappings = detector.generate_bone_mappings(result, settings.source_armature)

        settings.bone_mappings.clear()
        for entry in mappings:
            m = settings.bone_mappings.add()
            m.source_bone = entry["source_bone"]
            m.target_bone = entry["target_bone"]
            m.enabled = entry["enabled"]
            m.detection_method = entry["detection_method"]
            m.confidence = entry["confidence"]

        # Correct source bone case to match actual armature naming
        self._correct_source_bone_case(settings)

        # Sort bone mappings by precedence (Twist -> Jingle -> Secondary -> Main)
        try:
            from ..utils.bone_sorting import sort_bone_mappings_in_place
            sort_bone_mappings_in_place(settings)
        except Exception as e:
            print(f"[WARN] Error al ordenar mappings de huesos: {e}")

        enabled_count = sum(1 for m in settings.bone_mappings if m.enabled)

        if result.is_humanoid:
            self.report(
                {'INFO'},
                f"Heuristic Detect: {enabled_count}/{len(GTA_SA_SLOTS)} bones mapped "
                f"({result.humanoid_confidence:.0%} confidence)"
            )
        else:
            self.report(
                {'WARNING'},
                f"Rig may not be humanoid ({result.humanoid_confidence:.0%}). "
                f"Mapped {enabled_count} bones — review manually."
            )

        return {'FINISHED'}

    @staticmethod
    def _correct_source_bone_case(settings) -> int:
        """Fix source bone name casing to match actual armature bones."""
        if not settings.source_armature:
            return 0

        bone_name_map = {
            bone.name.lower(): bone.name
            for bone in settings.source_armature.data.bones
        }

        corrected = 0
        for mapping in settings.bone_mappings:
            if not mapping.source_bone:
                continue
            real = bone_name_map.get(mapping.source_bone.lower())
            if real and real != mapping.source_bone:
                mapping.source_bone = real
                corrected += 1

        if corrected:
            print(f"[HEURISTIC] Corrected case for {corrected} source bones")

        return corrected


def register():
    bpy.utils.register_class(UNIVERSALGTA_OT_heuristic_detect)


def unregister():
    bpy.utils.unregister_class(UNIVERSALGTA_OT_heuristic_detect)
