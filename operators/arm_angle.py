"""Arm roll operator (L/R UpperArm)."""

import math

import bpy  # type: ignore
from bpy.types import Operator  # type: ignore

from ..utils.bone_roll import run_roll_operator

# The slider value is scaled down so the full slider range gives fine-grained arm roll
ARM_ROLL_SCALE = 8.0


class UNIVERSALGTA_OT_set_arm_angles(Operator):
    bl_idname = "universalgta.set_arm_angles"
    bl_label = "Set Arm Angles"
    bl_description = "Aplica el ángulo de roll a L UpperArm y R UpperArm"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        offset = math.radians(context.scene.gta_arm_angle * ARM_ROLL_SCALE)
        return run_roll_operator(self, context, "Arm roll", " L UpperArm", " R UpperArm", offset)


classes = (UNIVERSALGTA_OT_set_arm_angles,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
