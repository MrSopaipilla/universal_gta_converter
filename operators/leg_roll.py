"""Operador para controlar el roll de las piernas en modo edición."""

import bpy  # type: ignore
from bpy.types import Operator  # type: ignore


class UNIVERSALGTA_OT_apply_leg_roll(Operator):
    """Aplicar ángulo de roll a las piernas en modo edición"""
    bl_idname = "universalgta.apply_leg_roll"
    bl_label = "Apply Leg Roll"
    bl_description = "Aplicar ángulo de roll a L Thigh y R Thigh en modo edición"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        settings = context.scene.universal_gta_settings
        armature = settings.target_armature

        if not armature or armature.type != 'ARMATURE':
            self.report({'WARNING'}, "No se ha asignado un armature objetivo.")
            return {'CANCELLED'}

        bpy.context.view_layer.objects.active = armature
        original_mode = armature.mode
        bpy.ops.object.mode_set(mode='EDIT')

        edit_bones = armature.data.edit_bones
        l_thigh = edit_bones.get(' L Thigh')
        r_thigh = edit_bones.get(' R Thigh')

        if not (l_thigh and r_thigh):
            self.report({'WARNING'}, "No se encontraron los huesos de las piernas")
            bpy.ops.object.mode_set(mode=original_mode)
            return {'CANCELLED'}

        scene = context.scene
        if not getattr(scene, 'gta_leg_roll_has_base', False):
            scene.gta_leg_roll_base_left = l_thigh.roll
            scene.gta_leg_roll_base_right = r_thigh.roll
            scene.gta_leg_roll_has_base = True

        angle = scene.gta_leg_roll_angle

        l_thigh.roll = scene.gta_leg_roll_base_left + angle
        r_thigh.roll = scene.gta_leg_roll_base_right - angle

        if armature.data:
            armature.data.show_axes = True

        bpy.ops.object.mode_set(mode='OBJECT')

        self.report({'INFO'}, "Roll angle aplicado a 2 huesos")
        return {'FINISHED'}

def register():
    bpy.utils.register_class(UNIVERSALGTA_OT_apply_leg_roll)

def unregister():
    bpy.utils.unregister_class(UNIVERSALGTA_OT_apply_leg_roll)

if __name__ == "__main__":
    register()
