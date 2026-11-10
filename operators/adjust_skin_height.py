import bpy
from bpy.props import FloatProperty
from mathutils import Vector, Matrix


def _has_pose_constraints(armature_obj):
    if not armature_obj or armature_obj.type != 'ARMATURE':
        return False
    for pbone in armature_obj.pose.bones:
        if len(pbone.constraints) > 0:
            return True
    return False


def _bake_pose_and_clear_constraints(armature_obj):
    if not armature_obj or armature_obj.type != 'ARMATURE':
        return False
    try:
        bpy.ops.object.select_all(action='DESELECT')
        armature_obj.select_set(True)
        bpy.context.view_layer.objects.active = armature_obj
        bpy.ops.object.mode_set(mode='POSE')
        bpy.ops.pose.select_all(action='SELECT')
        bpy.ops.pose.armature_apply(selected=False)
        for pbone in armature_obj.pose.bones:
            for con in list(pbone.constraints):
                pbone.constraints.remove(con)
        bpy.ops.object.mode_set(mode='OBJECT')
        print(f"[OK] Pose bakada y constraints eliminadas en: {armature_obj.name}")
        return True
    except Exception as e:
        print(f"[WARN] Error bakando pose de {armature_obj.name}: {e}")
        try:
            bpy.ops.object.mode_set(mode='OBJECT')
        except Exception:
            pass
        return False


class UNIVERSALGTA_OT_adjust_skin_height(bpy.types.Operator):
    bl_idname = "universalgta.adjust_skin_height"
    bl_label = "Aplicar Altura"
    bl_description = "Escala la malla y armature para ajustar la altura del skin en metros"

    def execute(self, context):
        if context.object and context.object.mode != 'OBJECT':
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
                
        if context.mode != 'OBJECT':
            try:
                if context.view_layer.objects.active:
                    bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass

        scene = context.scene
        height = getattr(scene, 'gta_skin_height', 1.8)

        sel_objs = [o for o in context.selected_objects if o.type in {'MESH', 'ARMATURE'}]
        if not sel_objs:
            objs = [o for o in context.scene.objects if o.type in {'MESH', 'ARMATURE'}]
            if not objs:
                self.report({'ERROR'}, "No se encontraron objetos MESH o ARMATURE en la escena")
                return {'CANCELLED'}
            sel_objs = objs

        extra = []
        for a in [o for o in sel_objs if o.type == 'ARMATURE']:
            for child in a.children:
                if child.type == 'MESH' and child not in sel_objs:
                    extra.append(child)
            for m in [o for o in context.scene.objects if o.type == 'MESH']:
                for mod in m.modifiers:
                    try:
                        if mod.type == 'ARMATURE' and mod.object == a and m not in sel_objs:
                            extra.append(m)
                    except Exception:
                        pass
        if extra:
            sel_objs.extend(extra)

        def find_bone_by_id(arm_obj, target_id=0):
            """Buscar un bone por custom property 'bone_id' en un armature.
            Intenta varias formas de acceso y hace fallback a nombres comunes.
            """
            if arm_obj is None:
                return None

            def matches(val):
                try:
                    return float(val) == float(target_id)
                except Exception:
                    return False

            print(f"\nBuscando bone con bone_id={target_id} en armature {arm_obj.name}:")

            try:
                for b in arm_obj.data.bones:
                    try:
                        v = None
                        try:
                            v = b['bone_id']
                            print(f"  - {b.name}: tiene bone_id={v} (acceso directo)")
                        except Exception:
                            try:
                                v = b.get('bone_id', None)
                                if v is not None:
                                    print(f"  - {b.name}: tiene bone_id={v} (via get)")
                            except Exception:
                                v = None
                        if v is not None and matches(v):
                            print(f"  [OK] Encontrado bone_id={target_id} en: {b.name}")
                            return b.name
                    except Exception as e:
                        print(f"  ! Error accediendo bone {b.name}: {str(e)}")
            except Exception as e:
                print(f"  ! Error accediendo data.bones: {str(e)}")

            try:
                for pb in arm_obj.pose.bones:
                    try:
                        v = None
                        try:
                            v = pb['bone_id']
                        except Exception:
                            try:
                                v = pb.get('bone_id', None)
                            except Exception:
                                v = None
                        if v is not None and matches(v):
                            return pb.name
                    except Exception:
                        pass
                    try:
                        # algunos addons guardan la prop en pb.bone
                        if hasattr(pb, 'bone'):
                            v2 = None
                            try:
                                v2 = pb.bone['bone_id']
                            except Exception:
                                try:
                                    v2 = pb.bone.get('bone_id', None)
                                except Exception:
                                    v2 = None
                            if v2 is not None and matches(v2):
                                return pb.name
                    except Exception:
                        pass
            except Exception:
                pass

            try:
                for candidate in ('Root', 'root'):
                    if candidate in arm_obj.data.bones:
                        return candidate
            except Exception:
                pass

            return None

        def debug_list_bone_ids(arm_obj):
            try:
                lines = []
                for b in arm_obj.data.bones:
                    try:
                        vid = b.get('bone_id', None)
                    except Exception:
                        try:
                            vid = b['bone_id'] if 'bone_id' in b else None
                        except Exception:
                            vid = None
                    lines.append(f"DATA_BONE: {b.name} -> bone_id={vid}")
                for pb in arm_obj.pose.bones:
                    try:
                        vid = pb.get('bone_id', None)
                    except Exception:
                        vid = None
                    lines.append(f"POSE_BONE: {pb.name} -> bone_id={vid}")
                for l in lines:
                    print(l)
                try:
                    if len(lines) > 0:
                        bpy.ops.wm.console_toggle() if False else None
                except Exception:
                    pass
            except Exception:
                pass

        root_bone_name = None
        root_dir_world = None
        root_length_world = None
        root_head_world = None
        root_tail_world = None
        ref_armature = next((o for o in sel_objs if o.type == 'ARMATURE'), None)
        if ref_armature is None:
            ref_armature = next((o for o in context.scene.objects if o.type == 'ARMATURE'), None)
        if ref_armature is not None:
            root_bone_name = find_bone_by_id(ref_armature, 0)
            if root_bone_name is not None:
                try:
                    pb = ref_armature.pose.bones[root_bone_name]
                    head_w = ref_armature.matrix_world @ pb.head
                    tail_w = ref_armature.matrix_world @ pb.tail
                    vec = tail_w - head_w
                    root_length_world = vec.length
                    if root_length_world > 0.0:
                        root_dir_world = vec.normalized()
                        root_head_world = head_w.copy()
                        root_tail_world = tail_w.copy()
                        try:
                            msg = f"root bone found: {root_bone_name}, head_world={root_head_world}, tail_world={root_tail_world}, length={root_length_world:.6f}"
                            print(msg)
                            self.report({'INFO'}, msg)
                        except Exception:
                            pass
                except Exception:
                    root_bone_name = None

        ref_mesh = next((o for o in sel_objs if o.type == 'MESH'), None)
        if ref_mesh is None:
            ref_mesh = next((o for o in context.scene.objects if o.type == 'MESH'), None)
        if ref_mesh is None:
            self.report({'ERROR'}, "No se encontró ninguna malla para medir la altura")
            return {'CANCELLED'}

        cursor = context.scene.cursor
        cursor.location = (0.0, 0.0, -1.0)

        bbox_world = [ref_mesh.matrix_world @ Vector(corner) for corner in ref_mesh.bound_box]
        z_values = [v.z for v in bbox_world]
        current_height = max(z_values) - min(z_values)
        if current_height == 0:
            self.report({'ERROR'}, "Altura actual del mesh es cero; no se puede escalar")
            return {'CANCELLED'}

        # 1.75m (NPC promedio) equivale a 1.8 unidades RenderWare en GTA SA
        gta_target_height = height * (1.8 / 1.75)
        scale_factor = gta_target_height / current_height

        objs_to_scale = []
        sel_set = set(sel_objs)
        for o in sel_objs:
            p = o.parent
            skip = False
            while p:
                if p in sel_set:
                    skip = True
                    break
                p = p.parent
            if not skip:
                objs_to_scale.append(o)

        parent_map = {}
        for o in sel_objs:
            if o.parent is not None and o.parent not in sel_set:
                parent_map[o] = o.parent
                wm = o.matrix_world.copy()
                o.parent = None
                o.matrix_world = wm

        prev_active = context.view_layer.objects.active
        prev_selected = [o for o in context.selected_objects]

        try:
            try:
                if bpy.ops.object.select_all.poll():
                    bpy.ops.object.select_all(action='DESELECT')
                else:
                    self.report({'WARNING'}, "No se pudo deseleccionar objetos (contexto incorrecto)")
            except Exception as e:
                self.report({'WARNING'}, f"Fallo al deseleccionar inicial: {e}")

            ref_armature = next((o for o in sel_objs if o.type == 'ARMATURE'), None)
            if ref_armature is None:
                ref_armature = next((o for o in context.scene.objects if o.type == 'ARMATURE'), None)

            cursor_loc = context.scene.cursor.location.copy()
            scale_mat = Matrix.Translation(cursor_loc) @ Matrix.Scale(scale_factor, 4) @ Matrix.Translation(-cursor_loc)

            for obj in objs_to_scale:
                obj.matrix_world = scale_mat @ obj.matrix_world

            # Bake pose and clear constraints on Rigify armatures before transforms
            for obj in objs_to_scale:
                if obj.type == 'ARMATURE' and _has_pose_constraints(obj):
                    _bake_pose_and_clear_constraints(obj)

            for obj in objs_to_scale:
                try:
                    context.view_layer.objects.active = obj
                    obj.select_set(True)
                    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
                    obj.select_set(False)
                except Exception as e:
                    self.report({'WARNING'}, f"No se pudo aplicar transform a {obj.name}: {e}")

            try:
                if context.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
                
            try:
                bpy.ops.object.select_all(action='DESELECT')
                for obj in bpy.data.objects:
                    obj.select_set(True)
                selected = [o for o in bpy.data.objects if o.select_get()]
                if selected:
                    context.view_layer.objects.active = selected[-1]
                    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            except Exception as e:
                self.report({'WARNING'}, f"Warning en transform_apply global: {e}")
                
            try:
                bpy.ops.object.select_all(action='DESELECT')
            except Exception:
                pass

            root_bone_name = find_bone_by_id(ref_armature, 0) if ref_armature is not None else None
            if root_bone_name is None:
                pass
            else:
                try:
                    bpy.ops.object.select_all(action='DESELECT')
                    ref_armature.select_set(True)
                    context.view_layer.objects.active = ref_armature
                    bpy.ops.object.mode_set(mode='EDIT')
                    
                    eb = ref_armature.data.edit_bones.get(root_bone_name)
                    if eb:
                        eb.use_connect = False
                        eb.parent = None
                        eb.head = Vector((0.0, 0.0, 0.0))
                        eb.tail = Vector((0.04, 0.0, 0.0))
                        self.report({'INFO'}, "Root bone movido al origen")
                        
                    bpy.ops.object.mode_set(mode='OBJECT')
                except Exception as e:
                    self.report({'WARNING'}, f"Error ajustando root bone: {e}")
                    if context.mode != 'OBJECT':
                        bpy.ops.object.mode_set(mode='OBJECT')

            for o, p in parent_map.items():
                try:
                    if p is not None:
                        wm = o.matrix_world.copy()
                        o.parent = p
                        o.matrix_world = wm
                except Exception:
                    pass

        except Exception as e:
            self.report({'ERROR'}, f"Error crítico aplicando altura: {e}")
            return {'CANCELLED'}

        finally:
            try:
                if context.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
                
                bpy.ops.object.select_all(action='DESELECT')
                
                safe_select = []
                for o in prev_selected:
                    try:
                        if o and o.name in context.scene.objects:
                            safe_select.append(o)
                    except Exception:
                        pass
                        
                for o in safe_select:
                    o.select_set(True)
                    
                if prev_active and prev_active.name in context.scene.objects:
                    context.view_layer.objects.active = prev_active
                    
            except Exception as e:
                print(f"Error restaurando selección: {e}")

        self.report({'INFO'}, f"Altura aplicada: factor {scale_factor:.4f}")
        return {'FINISHED'}


def register():
    bpy.utils.register_class(UNIVERSALGTA_OT_adjust_skin_height)


def unregister():
    bpy.utils.unregister_class(UNIVERSALGTA_OT_adjust_skin_height)
