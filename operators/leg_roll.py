"""Leg roll operator (L/R Thigh)."""

import bpy  # type: ignore
from bpy.types import Operator  # type: ignore

from ..utils.bone_roll import run_roll_operator


class UNIVERSALGTA_OT_apply_leg_roll(Operator):
    """Aplicar ángulo de roll a las piernas en modo edición"""
    bl_idname = "universalgta.apply_leg_roll"
    bl_label = "Apply Leg Roll"
    bl_description = "Aplicar ángulo de roll a L Thigh y R Thigh en modo edición"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        return run_roll_operator(self, context, "Leg roll", " L Thigh", " R Thigh",
                                 context.scene.gta_leg_roll_angle)


def register():
    bpy.utils.register_class(UNIVERSALGTA_OT_apply_leg_roll)


def unregister():
    bpy.utils.unregister_class(UNIVERSALGTA_OT_apply_leg_roll)
