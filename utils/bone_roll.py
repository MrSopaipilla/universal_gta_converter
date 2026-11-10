"""Symmetric roll adjustment for left/right GTA SA bone pairs."""

import math

import bpy  # type: ignore

_BASE_ROLL_KEY_PREFIX = "gta_base_roll:"


class RollError(Exception):
    """Raised with a user-facing message when the roll cannot be applied."""


def _resolve_armature(context):
    settings = getattr(context.scene, 'universal_gta_settings', None)
    armature = getattr(settings, 'target_armature', None)
    if armature is None or armature.type != 'ARMATURE':
        raise RollError("Asigna primero el armature GTA SA (Root) en el panel")
    if armature.name not in context.view_layer.objects:
        raise RollError(f"'{armature.name}' no está en la view layer activa")
    if armature.library or armature.data.library:
        raise RollError(f"'{armature.name}' está enlazado (linked); hazlo local primero")
    return armature


def _enter_edit_mode(context, armature):
    if context.object and context.object.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    armature.hide_set(False)
    armature.hide_viewport = False
    context.view_layer.objects.active = armature
    armature.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')


def _base_roll(armature, edit_bone):
    """Roll captured the first time the bone is adjusted, stored per armature to avoid accumulation."""
    key = _BASE_ROLL_KEY_PREFIX + edit_bone.name
    if key not in armature.data:
        armature.data[key] = edit_bone.roll
    return armature.data[key]


def reset_base_rolls(armature):
    """Forget captured base rolls, e.g. after the rest pose of the armature changed."""
    for key in [k for k in armature.data.keys() if k.startswith(_BASE_ROLL_KEY_PREFIX)]:
        del armature.data[key]


def apply_symmetric_roll(context, left_name, right_name, offset):
    """Set left = base + offset and right = base - offset. Returns the final rolls in degrees."""
    armature = _resolve_armature(context)
    original_mode = armature.mode
    _enter_edit_mode(context, armature)
    try:
        edit_bones = armature.data.edit_bones
        left, right = edit_bones.get(left_name), edit_bones.get(right_name)
        missing = [name.strip() for name, bone in ((left_name, left), (right_name, right)) if bone is None]
        if missing:
            raise RollError(f"No se encontraron los huesos {', '.join(missing)} en '{armature.name}'")

        left.roll = _base_roll(armature, left) + offset
        right.roll = _base_roll(armature, right) - offset
        result = (math.degrees(left.roll), math.degrees(right.roll))
        armature.data.show_axes = True
    finally:
        bpy.ops.object.mode_set(mode=original_mode if original_mode in {'OBJECT', 'EDIT', 'POSE'} else 'OBJECT')
    return result


def run_roll_operator(operator, context, label, left_name, right_name, offset):
    """Shared execute() body for the roll operators: applies, reports and prints the result."""
    try:
        left_degrees, right_degrees = apply_symmetric_roll(context, left_name, right_name, offset)
    except RollError as error:
        operator.report({'ERROR'}, str(error))
        return {'CANCELLED'}

    message = (f"{label} aplicado: {left_name.strip()} {left_degrees:.1f}°, "
               f"{right_name.strip()} {right_degrees:.1f}° (offset ±{math.degrees(offset):.1f}°)")
    print(f"[ROLL] {message}")
    operator.report({'INFO'}, message)
    return {'FINISHED'}
