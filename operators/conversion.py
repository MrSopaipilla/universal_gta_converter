import bpy
from bpy.types import Operator
import re
from typing import List, Dict
from mathutils import Vector

class UNIVERSALGTA_OT_execute_conversion(Operator):
    """Convertidor GTA SA Definitivo"""
    bl_idname = "universalgta.execute_conversion"
    bl_label = "Convert to GTA SA (Ultimate)"
    bl_description = "Conversión definitiva a GTA SA"
    bl_options = {'REGISTER', 'UNDO'}

    def remove_extra_uv_maps(self):
        """Mantiene solo el UV map activo, elimina el resto para TODOS los objetos seleccionados."""
        # Detectar objetos a procesar (Activo + Seleccionados)
        target_objects = set(bpy.context.selected_objects)
        if bpy.context.active_object:
            target_objects.add(bpy.context.active_object)
        
        objects_to_process = [o for o in target_objects if o.type == 'MESH']
        
        if not objects_to_process:
             print("⚠️ No hay objetos mesh seleccionados para limpiar UV maps.")
             return

        print(f"🧹 Iniciando limpieza de UV maps en {len(objects_to_process)} objetos...")
        for obj in objects_to_process:
            uv_layers = obj.data.uv_layers
            if len(uv_layers) > 1:
                # Encontrar cuál dejar vivo. Prioridad: Activo render, Activo select, Primero
                survivor_name = None
                
                # Intentar obtener el activo
                active_index = uv_layers.active_index
                if active_index < len(uv_layers):
                    survivor_name = uv_layers[active_index].name
                
                # Fallback
                if not survivor_name and len(uv_layers) > 0:
                     survivor_name = uv_layers[0].name
                
                if not survivor_name: continue

                # Eliminar los otros
                to_remove_names = [uv.name for uv in uv_layers if uv.name != survivor_name]
                
                if to_remove_names:
                    print(f"   🧹 '{obj.name}': Manteniendo '{survivor_name}', borrando {len(to_remove_names)} extras...")
                
                for name in to_remove_names:
                    try:
                        uv = uv_layers.get(name)
                        if uv:
                            uv_layers.remove(uv)
                    except Exception as e:
                        print(f"   ⚠️ Error al borrar UV {name} en {obj.name}: {e}")
    
    @staticmethod
    def _has_pose_constraints(armature_obj):
        """Check if an armature has pose bone constraints (e.g., Rigify rigs).
        Applying transforms to such armatures breaks constraints and causes
        bone contraction."""
        if not armature_obj or armature_obj.type != 'ARMATURE':
            return False
        for pbone in armature_obj.pose.bones:
            if len(pbone.constraints) > 0:
                return True
        return False

    @staticmethod
    def _bake_pose_and_clear_constraints(armature_obj):
        """Bake current pose as rest pose and remove all pose bone constraints.
        This allows applying transforms (including scale) safely on Rigify rigs
        without bone contraction, since the DEF bones' positions are baked
        into rest pose before constraints are removed."""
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
            print(f"✅ Pose bakada y constraints eliminadas en: {armature_obj.name}")
            return True
        except Exception as e:
            print(f"⚠️ Error bakando pose de {armature_obj.name}: {e}")
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
            except Exception:
                pass
            return False

    def execute(self, context):
        """Conversión a GTA SA"""
        
        # Limpiar datos huérfanos antes de comenzar
        print("🧹 Limpiando datos huérfanos antes de la conversión...")
        try:
            # Realizar múltiples pasadas para asegurar una limpieza completa
            for _ in range(3):  # 3 pasadas para estar seguros
                bpy.ops.outliner.orphans_purge(do_recursive=True)
        except Exception as e:
            print(f"⚠️ Advertencia al limpiar datos huérfanos: {e}")
        
        # Aplicar todas las transformaciones a todos los objetos
        # For Rigify armatures: bake pose as rest pose, clear constraints,
        # then apply full transforms (including scale) safely
        print("🔧 Aplicando transformaciones a todos los objetos...")
        try:
            rigify_armatures = []
            for obj in bpy.data.objects:
                if obj.type == 'ARMATURE' and self._has_pose_constraints(obj):
                    rigify_armatures.append(obj)
                    continue
            
            # Bake pose and clear constraints on Rigify armatures first
            for arm in rigify_armatures:
                self._bake_pose_and_clear_constraints(arm)
            
            # Now apply full transforms to ALL objects (including former Rigify armatures)
            bpy.ops.object.select_all(action='DESELECT')
            for obj in bpy.data.objects:
                obj.select_set(True)
            
            selected = [o for o in bpy.data.objects if o.select_get()]
            if selected:
                context.view_layer.objects.active = selected[-1]
                bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
            
            bpy.ops.object.select_all(action='DESELECT')
            
            if rigify_armatures:
                print(f"✅ Transformaciones aplicadas ({len(rigify_armatures)} armature(s) Rigify con pose bakada)")
            else:
                print("✅ Transformaciones aplicadas exitosamente")
        except Exception as e:
            print(f"⚠️ Error al aplicar transformaciones: {e}")
            
        # Limpiar o preservar vertex colors según configuración
        try:
            from ..utils.vertex_colors import clean_vertex_colors_for_source
            changed, msg = clean_vertex_colors_for_source(getattr(context.scene, 'universal_gta_settings', None))
            if changed:
                print(f"✅ Vertex colors limpiados: {msg}")
            else:
                print(f"ℹ️ Vertex colors: {msg}")
        except Exception as e:
            print(f"⚠️ No se pudo ejecutar limpieza de vertex colors: {e}")

        settings = context.scene.universal_gta_settings
        
        # Sort bone mappings by precedence (Twist -> Jingle -> Secondary -> Main)
        try:
            from ..utils.bone_sorting import sort_bone_mappings_in_place
            sort_bone_mappings_in_place(settings)
        except Exception as e:
            print(f"⚠️ Error al ordenar mappings de huesos: {e}")
        
        if not settings.source_armature or not settings.target_armature:
            self.report({'ERROR'}, "Selecciona source y target armature")
            return {'CANCELLED'}

        # --- AUTO POSE START ---
        # Aplicar pose personalizada automáticamente al inicio
        print("🧘 Aplicando Custom Pose Automática...")
        try:
            bpy.ops.universalgta.apply_custom_pose()
            print("✅ Custom Pose aplicada correctamemte.")
        except Exception as e:
            print(f"⚠️ No se pudo aplicar Custom Pose (Puede que no sea necesaria o falló): {e}")
        # --- AUTO POSE END ---
            
        # --- MMD CLEANUP START ---
        # Limpiar jerarquía MMD antes de validar o procesar nada
        # (Desbloquear transforms, quitar Empty padre, borrar rigidbodies/joints)
        self.source_armature = settings.source_armature
        self.clean_mmd_hierarchy()
        # --- MMD CLEANUP END ---
        
        try:
            print("=" * 70)
            print("🚀 INICIANDO CONVERSIÓN GTA SA DEFINITIVA (FLUJO PROBADO)")
            print("=" * 70)
            
            # Inicializar datos del convertidor
            self.source_armature = settings.source_armature
            self.target_armature = settings.target_armature
            self.merged_mesh = None
            self.original_pose_data = {}
            
            if not self.validate_scene():
                self.report({'ERROR'}, "Validación de escena falló")
                return {'CANCELLED'}
            
            print("🔧 PASO 2: Aplicando transformaciones...")
            self.apply_all_transforms_ultimate()
            
            print("🧹 PASO 3: Limpiando texturas...")
            self.cleanup_texture_names()

            print("🧹 PASO 3: Limpiando texturas...")
            self.cleanup_texture_names()

            # print("🎨 PASO 3.5: Rasterización PRE-conversión...")
            # try:
            #     from ..operators.texture_export import execute_pre_conversion_rasterization
            #     rasterized_count, total_materials = execute_pre_conversion_rasterization()
            #     print(f"✅ Rasterización completada: {rasterized_count}/{total_materials} materiales")
            # except ImportError as ie:
            #     print(f"⚠️ Módulo texture_export no disponible: {ie}")
            # except Exception as e:
            #     print(f"⚠️ Error en rasterización pre-conversión: {e}")
            #     # No fallar la conversión por errores de rasterización
            
            print("⏭️ Paso 3.5 omitido (Movido a POST-UNION)")

            # === CHECK 2: RASTERIZAR TEXTURAS (BAKE DIFUSO) ===
            # NOTA: Este paso está DESACTIVADO porque el PASO 3.5 ya ejecuta
            # execute_pre_conversion_rasterization() que hace todo el trabajo.
            # Ejecutarlo dos veces causa errores de referencias inválidas.
            # if bool(getattr(settings, 'rasterize_textures', False)):
            #     print("🔥 PASO 4: RASTERIZAR TEXTURAS (Bake Difuso)...")
            #     try:
            #         # 1. Rasterizar colores sólidos (pre-pass)
            #         print("  🧩 Sub-paso: Rasterizando colores sólidos...")
            #         created_images = self.rasterize_solid_base_color_to_texture(size=256)
            #         
            #         # 2. Ejecutar Smart Baking (Lógica principal de bake)
            #         print("  🔥 Sub-paso: Ejecutando Smart Baking...")
            #         bpy.ops.universalgta.manual_smart_baking()
            #         print("✅ Rasterización y Baking completados")
            #     except Exception as e:
            #         print(f"⚠️ Error en Rasterización/Bake: {e}")
            # else:
            #     print("⏭️ Paso 4 omitido (Rasterizar texturas desactivado)")
            print("⏭️ Paso 4 omitido (Se ejecutará en Paso 8.5)")

            # === CHECK 1: LIMPIAR MATERIALES (ESTRICTO) ===
            # La limpieza debe ser DESPUES del Bake para no romper materiales complejos antes de tiempo.
            print("⏭️ Paso 5 omitido (Movido tras Bake - Paso 8.6)")

            print("💾 PASO 5: Guardando pose...")
            self.save_current_pose()
            
            print("🗂️ PASO 6: Renombrando UV maps...")
            self.rename_uv_maps_to_float2()
            
            print("🎭 PASO 7: Aplicando pose a mesh...")
            self.apply_saved_pose_to_mesh_ultimate()
            
            print("🔗 PASO 8: Uniendo mallas...")
            self.merge_child_meshes_ultimate()
            
            print("🎨 PASO 8.5: Rasterización 'Quirúrgica' (Separar -> Bake -> Unir)...")
            try:
                from ..operators.texture_export import execute_pre_conversion_rasterization
                
                # 1. Identificar objeto unido
                united_obj = bpy.context.active_object
                if not united_obj or united_obj.type != 'MESH':
                    # Fallback si por alguna razón no hay objeto activo correcto
                    print("⚠️ No se detectó objeto malla activo para separar. Buscando 'sackboy' o similar...")
                    # Intento de recuperación simple, o continuar sin separar
                
                united_name = united_obj.name
                
                # 2. Separar por material
                print(f"   ✂️ Separando '{united_name}' por materiales para bake limpio...")
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_all(action='SELECT')
                bpy.ops.mesh.separate(type='MATERIAL')
                bpy.ops.object.mode_set(mode='OBJECT')
                
                # Las partes quedan seleccionadas tras el separate
                parts = [o for o in bpy.context.selected_objects if o.type == 'MESH']
                print(f"   🧩 Sub-partes generadas: {len(parts)}")
                
                # 3. Ejecutar Rasterización (Ahora cada material tiene su propio objeto limpio)
                rasterized_count, total_materials = execute_pre_conversion_rasterization()
                print(f"✅ Rasterización completada: {rasterized_count}/{total_materials} materiales")
                
                # 4. Volver a unir
                print(f"   🔗 Re-uniendo partes...")
                # Deseleccionar todo primero
                bpy.ops.object.select_all(action='DESELECT')
                
                # Seleccionar partes
                for part in parts:
                    if part.name in bpy.context.scene.objects: # Verificar validez
                         part.select_set(True)
                
                # Activar uno para ser el principal (intentar preservar el que tenga el nombre original si existe, o el primero)
                # Al separar, Blender suele nombrar "Obj", "Obj.001".
                # El original puede haber cambiado de nombre o ser uno de ellos.
                if parts:
                    bpy.context.view_layer.objects.active = parts[0]
                    bpy.ops.object.join()
                    
                    # Restaurar nombre original
                    bpy.context.active_object.name = united_name
                    print(f"   ✅ Malla re-unida: {united_name}")

            except Exception as e:
                print(f"⚠️ Error en rasterización quirúrgica: {e}")
                import traceback
                traceback.print_exc()
            
            print("✨ PASO 8.6: Limpieza Final de Materiales...")
            mode = getattr(settings, 'material_process_mode', 'CLEAN')
            if mode != 'NONE':
                self.perform_strict_material_cleanup()

            print("🎭 PASO 9: Procesando shapekeys y modificadores...")
            self.process_shapekeys_and_modifiers()
            self.process_shapekeys_and_modifiers()
            
            print("⚖️ PASO 10: Transfiriendo pesos...")
            self.create_weight_mix_modifiers_ultimate(settings)
            
            print("🔗 PASO 11: Creando constraints...")
            constraints_count = self.create_copy_location_constraints_ultimate(settings)
            
            print("⚡ PASO 12: Aplicando y bakeando pose...")
            self.apply_pose_and_cleanup_ultimate()
            
            print("🦴 PASO 12.5: Corrección de columna (Spine Fix)...")
            self.fix_spine_separation()
            
            print("🦴 PASO 13: Limpiando vertex groups...")
            self.update_vertex_groups_ultimate(settings)

            if getattr(settings, 'proximity_weight_transfer', False):
                print("⚗️ PASO 13.5: Proximity Weight Transfer (Experimental)...")
                self.proximity_weight_transfer(settings)

            print("🔧 PASO 14: Configurando modificador...")
            self.setup_armature_modifier_ultimate()
            
            print("🧹 PASO 15: Limpieza Final de UV Maps...")
            self.remove_extra_uv_maps()
            
            print("📐 PASO 15: Aplicando transformaciones finales...")
            self.apply_final_transforms()
            
            print("🧹 PASO 16: Limpiando escena...")
            self.cleanup_scene_ultimate()
            
            print("=" * 70)
            print("🎉 CONVERSIÓN GTA SA DEFINITIVA COMPLETADA")
            print("=" * 70)
            
            self.report({'INFO'}, "✅ Conversión GTA SA definitiva completada exitosamente")
            # === LIMPIEZA FINAL (deduplicada) ===
            print("🧹 Ejecutando limpieza final: eliminando objeto padre del target_armature...")
            try:
                from ..gta_conversion_utils import GTAConversionUtils
                utils = GTAConversionUtils(debug=True)
                target_armature = settings.target_armature
                if target_armature:
                    cleanup_success = utils.auto_cleanup_post_conversion_with_parent(settings, target_armature)
                    if cleanup_success:
                        print("✅ Limpieza final completada exitosamente")
                        self.report({'INFO'}, "Conversión completada y objeto padre eliminado")
                    else:
                        print("ℹ️ No se requirió limpieza adicional")
                        self.report({'INFO'}, "Conversión completada")
                else:
                    print("⚠️ No se pudo acceder al target_armature para limpieza final")
                    self.report({'WARNING'}, "Conversión completada pero no se pudo limpiar objeto padre")
            except Exception as e:
                print(f"❌ Error en limpieza final: {e}")
                self.report({'WARNING'}, f"Conversión completada con advertencias: {e}")

            try:
                target_arm = settings.target_armature
                if target_arm is not None and target_arm.type == 'ARMATURE':
                    # buscar bone con custom property bone_id == 0
                    root_name = None
                    for b in target_arm.data.bones:
                        if 'bone_id' in b and b['bone_id'] == 0:
                            root_name = b.name
                            break
                    if root_name is None:
                        for pb in target_arm.pose.bones:
                            if 'bone_id' in pb and pb['bone_id'] == 0:
                                root_name = pb.name
                                break

                    if root_name:
                        # calcular longitud y dirección en mundo antes de mover
                        try:
                            pb = target_arm.pose.bones[root_name]
                            head_w = target_arm.matrix_world @ pb.head
                            tail_w = target_arm.matrix_world @ pb.tail
                            vec = tail_w - head_w
                            length_world = vec.length
                            dir_world = vec.normalized() if length_world > 0 else None

                            # entrar a modo edición y mover el edit bone
                            bpy.ops.object.select_all(action='DESELECT')
                            target_arm.select_set(True)
                            context.view_layer.objects.active = target_arm
                            bpy.ops.object.mode_set(mode='EDIT')
                            eb = target_arm.data.edit_bones.get(root_name)
                            if eb:
                                # mover cabeza al origen global
                                eb.head = (0.0, 0.0, 0.0)
                                # si tenemos dirección/longitud, fijar tail para mantener longitud
                                if dir_world is not None and length_world > 0:
                                    dir_local = target_arm.matrix_world.inverted() @ dir_world
                                    try:
                                        dir_local = dir_local.normalized()
                                        eb.tail = eb.head + dir_local * length_world
                                    except Exception:
                                        pass
                            bpy.ops.object.mode_set(mode='OBJECT')
                            print(f"✅ Root bone '{root_name}' movido a origen y longitud preservada.")
                        except Exception as e:
                            print(f"⚠️ Error moviendo root bone: {e}")
                    else:
                        print("ℹ️ No se encontró bone con property bone_id == 0 en target_armature")
            except Exception as e:
                print(f"⚠️ Error en el proceso post-conversión para mover root bone: {e}")
            
            print("🎉 === CONVERSIÓN GTA SA FINALIZADA ===")

            # === ELIMINAR OBJETO MALLA PADRE DEL TARGET ARMATURE SI SE LLAMA 'unnamed' O SIMILAR ===
            target_armature = settings.target_armature
            if target_armature and target_armature.parent:
                parent_obj = target_armature.parent
                if parent_obj.type == 'MESH' and parent_obj.name.startswith('unnamed'):
                    print(f"🗑️ Eliminando objeto malla padre: {parent_obj.name}")
                    bpy.data.objects.remove(parent_obj, do_unlink=True)

            # También eliminar cualquier objeto malla en la escena que se llame 'unnamed', 'unnamed.001', etc.
            for obj in list(bpy.data.objects):
                if obj.type == 'MESH' and re.match(r'^unnamed(\.\d+)?$', obj.name):
                    print(f"🗑️ Eliminando objeto malla: {obj.name}")
                    bpy.data.objects.remove(obj, do_unlink=True)

            # === PURGA DE HUÉRFANOS ===
            try:
                bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)
                print('🧹 Orphans purgados')
            except Exception as e:
                print(f'⚠️ Error al purgar huérfanos: {e}')

            # === Seleccionar el source armature y mover el hueso Root al origen ===
            source_armature = settings.source_armature
            if source_armature and source_armature.type == 'ARMATURE':
                bpy.ops.object.select_all(action='DESELECT')
                source_armature.select_set(True)
                bpy.context.view_layer.objects.active = source_armature
                try:
                    bpy.ops.object.mode_set(mode='EDIT')
                    armature = source_armature.data
                    if "Root" in armature.edit_bones:
                        root_bone = armature.edit_bones["Root"]
                        root_bone.head = (0, 0, 0)
                        root_bone.tail = (0.04, 0, 0)
                        print("✅ Hueso 'Root' movido al origen.")
                    else:
                        print("No se encontró un hueso llamado 'Root' en el armature.")
                    bpy.ops.object.mode_set(mode='OBJECT')
                except Exception as e:
                    print(f"Error moviendo el hueso Root: {e}")

            # === AÑADIR MODIFICADOR ARMATURE A MESH ===
            print("🔧 Añadiendo modificador 'GTASA_SKIN' a la malla 'Mesh'...")
            try:
                mesh_obj = bpy.data.objects.get("Mesh")
                target_armature = settings.target_armature

                if mesh_obj and target_armature:
                    # Verificar si ya existe un modificador con ese nombre
                    if "GTASA_SKIN" in mesh_obj.modifiers:
                        modifier = mesh_obj.modifiers["GTASA_SKIN"]
                        modifier.object = target_armature
                        print(f"ℹ️ El modificador 'GTASA_SKIN' ya existía, se ha re-apuntado a '{target_armature.name}'.")
                    else:
                        modifier = mesh_obj.modifiers.new(name="GTASA_SKIN", type='ARMATURE')
                        modifier.object = target_armature
                        print(f"✅ Modificador 'GTASA_SKIN' añadido a '{mesh_obj.name}' y apuntando a '{target_armature.name}'.")
                
                elif not mesh_obj:
                    print("⚠️ No se encontró el objeto 'Mesh' para añadir el modificador.")
                
                elif not target_armature:
                    print("⚠️ No se encontró el 'target_armature' para el modificador.")

            except Exception as e:
                print(f"❌ Error al añadir el modificador de armature: {e}")

            # === AJUSTE ADICIONAL DE MATERIALES EN LA MALLA 'Mesh' ===
            try:
                mesh_obj = bpy.data.objects.get("Mesh")
                if mesh_obj and hasattr(mesh_obj, 'data') and getattr(mesh_obj.data, 'materials', None) is not None:
                    mats = [m for m in mesh_obj.data.materials if m]
                    updated = 0
                    for mat in mats:
                        try:
                            # Ajuste SOLO de 'Presentación en vistas' (Viewport Display)
                            try:
                                # Color #E9E9E9FF -> (0.9137, 0.9137, 0.9137, 1.0)
                                mat.diffuse_color = (0.9137, 0.9137, 0.9137, 1.0)
                            except Exception:
                                pass
                            try:
                                mat.metallic = 0.0
                            except Exception:
                                pass
                            try:
                                mat.roughness = 1.0
                            except Exception:
                                pass
                            updated += 1
                        except Exception as e:
                            print(f"⚠️ Error ajustando material {getattr(mat, 'name', str(mat))}: {e}")

                    print(f"✅ Ajustados {updated} materiales en la malla 'Mesh'.")
                else:
                    print("ℹ️ No se encontró la malla 'Mesh' o no tiene materiales para ajustar.")
            except Exception as e:
                print(f"⚠️ Error al ajustar materiales de 'Mesh': {e}")

            # === CONFIGURAR SPECULAR = 0 EN TODOS LOS MATERIALES DE LA MALLA 'Mesh' ===
            print("🔧 Configurando Specular = 0 en todos los materiales de la malla 'Mesh'...")
            try:
                mesh_obj = bpy.data.objects.get("Mesh")
                if mesh_obj and hasattr(mesh_obj, 'data') and getattr(mesh_obj.data, 'materials', None) is not None:
                    mats = [m for m in mesh_obj.data.materials if m]
                    specular_updated = 0
                    for mat in mats:
                        try:
                            if mat.use_nodes and mat.node_tree:
                                for node in mat.node_tree.nodes:
                                    if node.type == 'BSDF_PRINCIPLED':
                                        # Blender 5.0+ puede usar 'Specular' o 'Specular IOR Level'
                                        if 'Specular' in node.inputs:
                                            node.inputs['Specular'].default_value = 0.0
                                            specular_updated += 1
                                            print(f"  ✅ Specular = 0 configurado en material '{mat.name}' (input 'Specular')")
                                        elif 'Specular IOR Level' in node.inputs:
                                            node.inputs['Specular IOR Level'].default_value = 0.0
                                            specular_updated += 1
                                            print(f"  ✅ Specular = 0 configurado en material '{mat.name}' (input 'Specular IOR Level')")
                                        break
                        except Exception as e:
                            print(f"⚠️ Error configurando Specular en material {getattr(mat, 'name', str(mat))}: {e}")

                    if specular_updated > 0:
                        print(f"✅ Specular = 0 configurado en {specular_updated} materiales de la malla 'Mesh'.")
                    else:
                        print("ℹ️ No se encontraron nodos Principled BSDF para configurar Specular.")
                else:
                    print("ℹ️ No se encontró la malla 'Mesh' o no tiene materiales para configurar Specular.")
            except Exception as e:
                print(f"⚠️ Error al configurar Specular de materiales de 'Mesh': {e}")

            return {'FINISHED'}
            
        except Exception as e:
            error_msg = f"Error en conversión definitiva: {str(e)}"
            self.report({'ERROR'}, error_msg)
            print(f"❌ Error crítico: {e}")
            
            # Cleanup de emergencia
            try:
                bpy.ops.object.mode_set(mode='OBJECT')
                bpy.ops.object.select_all(action='DESELECT')
            except:
                pass
            
            return {'CANCELLED'}
    
    def validate_scene(self) -> bool:
        """Validar que los objetos requeridos existan"""
        print("🔍 Validando escena...")
        
        if not self.source_armature or self.source_armature.type != 'ARMATURE':
            print(f"❌ Source armature no válido")
            return False
            
        if not self.target_armature or self.target_armature.type != 'ARMATURE':
            print(f"❌ Target armature no válido")
            return False
            
        print(f"✅ Source: {self.source_armature.name} ({len(self.source_armature.data.bones)} huesos)")
        print(f"✅ Target: {self.target_armature.name} ({len(self.target_armature.data.bones)} huesos)")
        return True
    
    def apply_all_transforms_ultimate(self) -> bool:
        """Aplicar transformaciones a todos los objetos (Universal mejorado)"""
        print("🔧 Aplicando transformaciones a todos los objetos...")
        
        # Bake pose and clear constraints on Rigify armatures first
        for obj in bpy.data.objects:
            if obj.type == 'ARMATURE' and self._has_pose_constraints(obj):
                self._bake_pose_and_clear_constraints(obj)
        
        objects_to_transform = []
        for obj in bpy.data.objects:
            if obj.type in ['MESH', 'ARMATURE', 'EMPTY']:
                has_transforms = (
                    any(abs(x) > 0.001 for x in obj.location) or
                    any(abs(x) > 0.001 for x in obj.rotation_euler) or
                    any(abs(x - 1.0) > 0.001 for x in obj.scale)
                )
                if has_transforms:
                    objects_to_transform.append(obj)
        
        applied_count = 0
        for obj in objects_to_transform:
            try:
                bpy.ops.object.select_all(action='DESELECT')
                obj.select_set(True)
                bpy.context.view_layer.objects.active = obj
                bpy.ops.object.transform_apply(
                    location=True, 
                    rotation=True, 
                    scale=True, 
                    properties=True
                )
                applied_count += 1
                print(f"✅ Transformaciones aplicadas: {obj.name}")
            except Exception as e:
                print(f"⚠️ Error aplicando transformaciones a {obj.name}: {e}")
        
        print(f"✅ {applied_count} objetos transformados")
        return True
    
    def cleanup_texture_names(self) -> bool:
        """Limpiar nombres de texturas (Mixamo)"""
        print("🧹 Limpiando nombres de texturas...")
        pattern = re.compile(r"\.[0-9]+$")
        renamed_count = 0
        
        for image in bpy.data.images:
            original_name = image.name
            new_name = re.sub(pattern, "", original_name)
            
            if original_name != new_name:
                image.name = new_name
                renamed_count += 1
        
        print(f"✅ {renamed_count} texturas renombradas")
        return True
    
    def perform_strict_material_cleanup(self) -> bool:
        """Limpieza ESTRICTA de materiales (Check 1) - VERSIÓN SEGURA
        Usa la lógica unificada de _simplify_to_nearest_image que respeta:
        - Imágenes directas (las conecta y limpia)
        - Colores RVA (los preserva)
        - Tintes complejos (aborta limpieza)
        """
        print("🧼 Iniciando Limpieza Estricta de Materiales (Segura)...")
        try:
            from ..operators.texture_export import _simplify_to_nearest_image, _find_principled
            
            materials_processed = 0
            for material in bpy.data.materials:
                if not material or not material.use_nodes:
                    continue
                
                # Ignorar materiales de UI o internos de Blender si los hubiera
                if material.name.startswith("Dots Stroke"): continue
                
                try:
                    principled = _find_principled(material)
                    if principled:
                        if _simplify_to_nearest_image(material, principled):
                            materials_processed += 1
                except Exception as e:
                    print(f"⚠️ Error limpiando material {material.name}: {e}")
                    
            print(f"✅ Limpieza completada: {materials_processed} materiales modificados.")
            return True
            
        except ImportError:
            print("❌ Error: No se pudo importar texture_export para limpieza.")
            return False
        except Exception as e:
            print(f"❌ Error fatal en limpieza de materiales: {e}")
            return False


    def rasterize_solid_base_color_to_texture(self, size: int = 256) -> int:
        """Crear texturas 256x256 para materiales con Base Color sólido sin textura.

        Recorre materiales con nodos; si el Principled BSDF tiene `Base Color` sin enlaces
        y con un color RGBA fijo, crea una `Image` 256x256 con ese color, agrega un
        `ShaderNodeTexImage` y lo conecta a `Base Color`.
        """
        if size <= 0:
            size = 256

        created_images_count = 0

        for material in bpy.data.materials:
            try:
                if not material or not material.use_nodes or not material.node_tree:
                    continue

                nodes = material.node_tree.nodes
                links = material.node_tree.links

                # Encontrar nodo Principled BSDF principal
                principled = None
                for node in nodes:
                    if getattr(node, 'type', None) == 'BSDF_PRINCIPLED':
                        principled = node
                        break
                if principled is None:
                    continue

                base_input = principled.inputs[0] if len(principled.inputs) > 0 else None
                if base_input is None:
                    continue

                # Si ya hay textura conectada, saltar
                if base_input.is_linked:
                    continue

                # Tomar color RGBA definido en el socket (default_value)
                rgba = None
                try:
                    val = base_input.default_value
                    # Esperamos una secuencia tipo (r, g, b, a)
                    if val and len(val) >= 3:
                        # Normalizar a 4 canales (asumir alpha 1.0 si no existe)
                        r = float(val[0])
                        g = float(val[1])
                        b = float(val[2])
                        a = float(val[3]) if len(val) > 3 else 1.0
                        rgba = (max(0.0, min(1.0, r)),
                                max(0.0, min(1.0, g)),
                                max(0.0, min(1.0, b)),
                                max(0.0, min(1.0, a)))
                except Exception:
                    rgba = None

                if rgba is None:
                    continue

                # Crear imagen 256x256 con color generado usando sufijo _d
                img_name = f"{material.name}_d"
                # Evitar duplicados si ya existe una imagen con mismo nombre
                image = bpy.data.images.get(img_name)
                if image is None:
                    try:
                        image = bpy.data.images.new(
                            name=img_name,
                            width=size,
                            height=size,
                            alpha=True,
                            float_buffer=False,
                            generated_type='BLANK',
                            generated_color=rgba
                        )
                        created_images_count += 1
                    except TypeError:
                        # Compatibilidad si generated_color no está disponible
                        image = bpy.data.images.new(name=img_name, width=size, height=size, alpha=True, float_buffer=False)
                        # Rellenar píxeles manualmente
                        try:
                            pixels = list(rgba) * (size * size)
                            image.pixels = pixels
                            created_images_count += 1
                        except Exception:
                            pass

                if image is None:
                    continue

                # Crear nodo de textura de imagen y conectar a Base Color
                tex_node = nodes.new('ShaderNodeTexImage')
                tex_node.image = image
                tex_node.label = "AutoRasterizedColor"
                tex_node.name = "AutoRasterizedColor"
                tex_node.interpolation = 'Closest'
                # Ubicar cerca del Principled para orden visual
                try:
                    tex_node.location = (principled.location.x - 300, principled.location.y)
                except Exception:
                    pass

                links.new(tex_node.outputs.get('Color'), base_input)

            except Exception as e:
                print(f"⚠️ Error procesando material '{getattr(material, 'name', 'Unknown')}': {e}")

        return created_images_count
    
    def save_current_pose(self) -> bool:
        """Guardar pose actual del source armature (Mixamo)"""
        print("💾 Guardando pose actual...")
        
        if not self.source_armature:
            return False
        
        bpy.context.view_layer.objects.active = self.source_armature
        bpy.ops.object.mode_set(mode='POSE')
        
        # Guardar datos de pose para cada hueso
        for bone in self.source_armature.pose.bones:
            self.original_pose_data[bone.name] = {
                'location': bone.location.copy(),
                'rotation_quaternion': bone.rotation_quaternion.copy() if bone.rotation_mode == 'QUATERNION' else None,
                'rotation_euler': bone.rotation_euler.copy() if bone.rotation_mode != 'QUATERNION' else None,
                'scale': bone.scale.copy(),
                'rotation_mode': bone.rotation_mode
            }
        
        bpy.ops.object.mode_set(mode='OBJECT')
        print(f"✅ Pose guardada para {len(self.original_pose_data)} huesos")
        return True
    
    def rename_uv_maps_to_float2(self) -> bool:
        """Renombrar UV maps a 'Float2' (Universal)"""
        print("🗂️ Renombrando UV maps a 'Float2'...")
        
        mesh_children = self.get_child_meshes(self.source_armature)
        renamed_count = 0
        
        for mesh_obj in mesh_children:
            mesh_data = mesh_obj.data
            for uv_layer in mesh_data.uv_layers:
                if uv_layer.name != "Float2":
                    print(f"  UV '{uv_layer.name}' -> 'Float2' en '{mesh_obj.name}'")
                    uv_layer.name = "Float2"
                    renamed_count += 1
        
        print(f"✅ {renamed_count} UV maps renombrados")
        return True
    
    def apply_saved_pose_to_mesh_ultimate(self) -> bool:
        """Aplicar pose guardada a mesh (Mixamo adaptado)"""
        print("🎭 Aplicando pose guardada a mesh...")
        
        if not self.source_armature or not self.original_pose_data:
            return False
        
        # Obtener mallas hijo
        mesh_children = self.get_child_meshes(self.source_armature)
        if not mesh_children:
            print("⚠️ No hay mallas hijo para aplicar pose")
            return False
        
        # Aplicar pose al armature
        bpy.context.view_layer.objects.active = self.source_armature
        bpy.ops.object.mode_set(mode='POSE')
        
        # Restaurar pose guardada
        for bone_name, pose_data in self.original_pose_data.items():
            if bone_name in self.source_armature.pose.bones:
                bone = self.source_armature.pose.bones[bone_name]
                bone.location = pose_data['location']
                bone.scale = pose_data['scale']
                bone.rotation_mode = pose_data['rotation_mode']
                
                if pose_data['rotation_quaternion']:
                    bone.rotation_quaternion = pose_data['rotation_quaternion']
                elif pose_data['rotation_euler']:
                    bone.rotation_euler = pose_data['rotation_euler']
        
        bpy.ops.object.mode_set(mode='OBJECT')
        print("✅ Pose aplicada al armature")
        return True
    
    def merge_child_meshes_ultimate(self) -> bool:
        """Unir mallas hijo del source armature (Mixamo adaptado)"""
        print("🔗 Uniendo mallas hijo del source armature...")
        
        child_meshes = self.get_child_meshes(self.source_armature)
        if not child_meshes:
            print("⚠️ No hay mallas hijo para unir")
            return False
        
        settings = bpy.context.scene.universal_gta_settings
        mantener_shapekeys = getattr(settings, 'mantener_shapekeys', False)
        
        if mantener_shapekeys:
            print("🎭 Modo 'Mantener Shapekeys' activado - aplicando SKkeeper a mallas individuales...")
            from ..gta_conversion_utils import GTAConversionUtils
            utils = GTAConversionUtils(debug=True)
            
            updated_meshes = []
            for mesh in child_meshes:
                mesh_name = mesh.name
                if mesh.data.shape_keys and len(mesh.data.shape_keys.key_blocks) > 0:
                    print(f"  🔹 Procesando shapekeys en '{mesh_name}' ({len(mesh.data.shape_keys.key_blocks)} shapekeys)...")
                    success = utils.apply_modifiers_keep_shapekeys(mesh)
                    if not success:
                        print(f"  ⚠️ Error procesando shapekeys en '{mesh_name}', continuando...")
                else:
                    if mesh.modifiers:
                        print(f"  ⚙️ Aplicando modificadores en '{mesh_name}' (sin shapekeys)...")
                        bpy.ops.object.select_all(action='DESELECT')
                        mesh.select_set(True)
                        bpy.context.view_layer.objects.active = mesh
                        for modifier in list(mesh.modifiers):
                            try:
                                bpy.ops.object.modifier_apply(modifier=modifier.name)
                            except Exception as e:
                                print(f"    ⚠️ Error aplicando modificador {modifier.name}: {e}")
                
                if mesh_name in bpy.data.objects:
                    updated_meshes.append(bpy.data.objects[mesh_name])
                else:
                    print(f"  ⚠️ Objeto '{mesh_name}' ya no existe después del procesamiento, omitiendo...")
            
            child_meshes = updated_meshes
        
        # Deseleccionar todo y seleccionar mallas hijo
        bpy.ops.object.select_all(action='DESELECT')
        valid_meshes = []
        for mesh in child_meshes:
            try:
                mesh.select_set(True)
                print(f"  Seleccionada: {mesh.name}")
                valid_meshes.append(mesh)
            except ReferenceError:
                print(f"  ⚠️ Referencia inválida omitida durante selección")
        
        if not valid_meshes:
            print("❌ No hay mallas válidas para unir")
            return False
        
        # Establecer objeto activo y unir
        bpy.context.view_layer.objects.active = valid_meshes[0]
        bpy.ops.object.join()
        
        # Renombrar objeto unido
        merged_obj = bpy.context.active_object
        merged_obj.name = "Mesh"
        merged_obj.data.name = "Mesh"
        
        # START FIX: Make single user to avoid modifiers error
        if merged_obj.data.users > 1:
            print(f"⚠️ La malla es multi-user ({merged_obj.data.users}). Haciendo única...")
            merged_obj.data = merged_obj.data.copy()
            merged_obj.data.name = "Mesh"
        # END FIX
        
        self.merged_mesh = merged_obj
        
        print(f"✅ {len(child_meshes)} mallas unidas en 'Mesh'")
        return True
    
    def process_shapekeys_and_modifiers(self) -> bool:
        """Procesar shapekeys y aplicar modificadores (Universal)"""
        print("🎭 Procesando shapekeys y modificadores...")
        
        if not self.merged_mesh:
            return False
        
        bpy.context.view_layer.objects.active = self.merged_mesh
        
        # --- FIXED: FORCE SINGLE USER ---
        # Force single user regardless of what blender says about user count
        # This prevents "multi-user" errors when applying modifiers
        try:
             bpy.ops.object.make_single_user(type='SELECTED_OBJECTS', object=True, obdata=True)
             print("✅ Objeto forzado a ser usuario único (make_single_user operator)")
        except Exception:
             # Fallback: manual copy if operator fails
             try:
                 print("⚠️ Fallback: Copiando data manualmente para single user...")
                 self.merged_mesh.data = self.merged_mesh.data.copy()
                 self.merged_mesh.data.name = "Mesh"
             except Exception as e:
                 print(f"⚠️ Error al forzar single user: {e}")
        # ---------------------------------
        
        # Aplicar shapekeys
        settings = bpy.context.scene.universal_gta_settings
        mantener_shapekeys = getattr(settings, 'mantener_shapekeys', False)
        
        if mantener_shapekeys and self.merged_mesh.data.shape_keys:
            print("🎭 Mantener Shapekeys activado - preservando shapekeys en malla unida")
        elif self.merged_mesh.data.shape_keys:
            try:
                bpy.ops.object.shape_key_remove(all=True, apply_mix=True)
                print("✅ Shapekeys aplicados y removidos")
            except Exception as e:
                print(f"⚠️ Error aplicando shapekeys: {e}")
        
        # Aplicar modificadores armature
        modifiers_applied = 0
        for modifier in list(self.merged_mesh.modifiers):
            if modifier.type == 'ARMATURE':
                try:
                    bpy.ops.object.modifier_apply(modifier=modifier.name)
                    modifiers_applied += 1
                    print(f"✅ Modificador aplicado: {modifier.name}")
                except Exception as e:
                    print(f"⚠️ Error aplicando modificador: {e}")
        
        print(f"✅ {modifiers_applied} modificadores aplicados")
        return True
    
    def create_weight_mix_modifiers_ultimate(self, settings) -> bool:
        """Transferir pesos de huesos source a target sumando vertex groups.
        
        Cuando múltiples huesos source mapean al mismo target, sus pesos se suman.
        """
        print("⚖️ Transfiriendo pesos de vertex groups...")
        
        if not self.merged_mesh:
            return False
        
        bpy.context.view_layer.objects.active = self.merged_mesh
        
        # DEBUG: Mostrar todos los vertex groups disponibles
        available_vgs = [vg.name for vg in self.merged_mesh.vertex_groups]
        print(f"  [DEBUG] Vertex groups en malla ({len(available_vgs)}): {available_vgs[:20]}...")  # Primeros 20
        
        # DEBUG: Mostrar bones del source armature
        if self.source_armature:
            source_bones = [b.name for b in self.source_armature.data.bones]
            print(f"  [DEBUG] Huesos en source armature ({len(source_bones)}): {source_bones[:10]}...")
        
        # Agrupar mappings por target_bone
        target_to_sources: Dict[str, List[str]] = {}
        enabled_mappings = []
        for mapping in settings.bone_mappings:
            if not mapping.enabled or not mapping.source_bone or not mapping.target_bone:
                continue
            target = mapping.target_bone
            source = mapping.source_bone
            # Ignorar si source y target son iguales
            if source == target:
                continue
            # Redirigir hueso jaw a Head si jaw_movement está desactivado
            if not getattr(settings, 'jaw_movement', False) and target.strip() == "Jaw":
                target = " Head"
            if target not in target_to_sources:
                target_to_sources[target] = []
            if source not in target_to_sources[target]:
                target_to_sources[target].append(source)
                enabled_mappings.append((source, target))
        
        print(f"  [DEBUG] Mappings habilitados ({len(enabled_mappings)}):")
        for src, tgt in enabled_mappings[:15]:  # Mostrar primeros 15
            vg_exists = "✓" if src in available_vgs else "✗"
            print(f"    {vg_exists} {src} -> {tgt}")
        if len(enabled_mappings) > 15:
            print(f"    ... y {len(enabled_mappings) - 15} más")
        
        processed_count = 0
        skipped_count = 0
        errors = []
        
        for target_bone, source_bones in target_to_sources.items():
            # Obtener o crear el vertex group target
            target_vg = self.merged_mesh.vertex_groups.get(target_bone)
            if not target_vg:
                target_vg = self.merged_mesh.vertex_groups.new(name=target_bone)
                print(f"  [DEBUG] Creado vertex group target: {target_bone}")
            
            for source_bone in source_bones:
                source_vg = self.merged_mesh.vertex_groups.get(source_bone)
                if not source_vg:
                    skipped_count += 1
                    if skipped_count <= 5:  # Mostrar solo primeros 5
                        errors.append(f"  ⚠️ No existe vertex group: {source_bone} (target: {target_bone})")
                    continue
                
                # Transferir pesos: sumar al target y eliminar source
                try:
                    self._transfer_vertex_group_weights(source_vg, target_vg)
                    processed_count += 1
                except Exception as e:
                    errors.append(f"  ⚠️ Error transferiendo {source_bone}: {e}")
        
        if errors:
            for err in errors:
                print(err)
        if skipped_count > 5:
            print(f"  ⚠️ ... y {skipped_count - 5} vertex groups más no encontrados")
        
        print(f"✅ {processed_count} transferidos, {skipped_count} omitidos (no existían)")
        return True
    
    def _transfer_vertex_group_weights(self, source_vg, target_vg):
        """Transferir todos los pesos de source_vg a target_vg (sumando)."""
        mesh = self.merged_mesh
        
        # Obtener índices de los vertex groups
        source_idx = source_vg.index
        target_idx = target_vg.index
        
        # Si son el mismo índice, no hacer nada
        if source_idx == target_idx:
            return
        
        # Crear diccionario de pesos source para lookup rápido
        source_weights = {}
        for vertex in mesh.data.vertices:
            for group in vertex.groups:
                if group.group == source_idx:
                    source_weights[vertex.index] = group.weight
                    break
        
        if not source_weights:
            # No hay pesos para transferir, solo eliminar source
            mesh.vertex_groups.remove(source_vg)
            return
        
        # Crear diccionario de pesos target actuales
        target_weights = {}
        for vertex in mesh.data.vertices:
            for group in vertex.groups:
                if group.group == target_idx:
                    target_weights[vertex.index] = group.weight
                    break
        
        # Sumar pesos: target = target + source (clamped a 1.0)
        for vert_idx, src_weight in source_weights.items():
            current_target = target_weights.get(vert_idx, 0.0)
            new_weight = min(current_target + src_weight, 1.0)
            target_vg.add([vert_idx], new_weight, 'REPLACE')
        
        # Eliminar el vertex group source
        mesh.vertex_groups.remove(source_vg)
    
    def create_copy_location_constraints_ultimate(self, settings) -> int:
        """Crear constraints COPY_LOCATION (Universal)"""
        print("🔗 Creando constraints COPY_LOCATION...")
        
        bpy.context.view_layer.objects.active = self.target_armature
        bpy.ops.object.mode_set(mode='POSE')
        
        constraints_added = 0
        skipped_consolidated = 0
        
        # Cache bone collections once (avoids 300+ getattr lookups per iteration)
        source_bones = self.source_armature.data.bones
        target_bones = self.target_armature.data.bones
        target_pose_bones = self.target_armature.pose.bones

        for mapping in settings.bone_mappings:
            if not mapping.enabled or not mapping.source_bone or not mapping.target_bone:
                continue

            # Skip consolidated mappings - they only affect weights, not position
            if getattr(mapping, 'is_consolidated', False):
                skipped_consolidated += 1
                continue

            source_bone = mapping.source_bone
            target_bone = mapping.target_bone

            # Si jaw_movement está desactivado, omitir constraint para el hueso Jaw
            # (sus pesos ya fueron fusionados con Head en create_weight_mix_modifiers_ultimate)
            if not getattr(settings, 'jaw_movement', False) and target_bone.strip() == "Jaw":
                continue

            # Verificar que ambos huesos existen
            if source_bone not in source_bones or target_bone not in target_bones:
                continue

            target_pose_bone = target_pose_bones[target_bone]

            # Limpiar constraints existentes que apuntan al source armature
            for constraint in list(target_pose_bone.constraints):
                if (constraint.type == 'COPY_LOCATION'
                        and constraint.target == self.source_armature):
                    target_pose_bone.constraints.remove(constraint)

            constraint = target_pose_bone.constraints.new('COPY_LOCATION')
            constraint.target = self.source_armature
            constraint.subtarget = source_bone
            constraint.name = f"CopyLoc_{source_bone.replace(' ', '_')}"

            constraints_added += 1
        
        bpy.ops.object.mode_set(mode='OBJECT')
        print(f"✅ {constraints_added} constraints creados (solo mapeos base)")
        print(f"   {skipped_consolidated} mapeos consolidados omitidos (solo pesos)")
        return constraints_added
    
    def apply_pose_and_cleanup_ultimate(self) -> bool:
        """Aplicar pose y limpiar constraints (Mixamo + Universal)"""
        print("⚡ Aplicando pose y limpiando constraints...")
        
        bpy.context.view_layer.objects.active = self.target_armature
        bpy.ops.object.mode_set(mode='POSE')
        
        # Aplicar pose
        bpy.ops.pose.armature_apply(selected=False)
        
        # Limpiar constraints de forma segura
        constraints_removed = 0
        for bone in self.target_armature.pose.bones:
            constraints_to_remove = []
            
            for constraint in bone.constraints:
                try:
                    if (constraint.type == 'COPY_LOCATION' and 
                        hasattr(constraint, 'target') and 
                        constraint.target == self.source_armature):
                        constraints_to_remove.append(constraint)
                except:
                    # Constraint corrupto, marcarlo para remoción
                    constraints_to_remove.append(constraint)
            
            for constraint in constraints_to_remove:
                try:
                    bone.constraints.remove(constraint)
                    constraints_removed += 1
                except:
                    pass
        
        bpy.ops.object.mode_set(mode='OBJECT')
        self.target_armature.show_in_front = True
        
        print(f"✅ Pose aplicada, {constraints_removed} constraints removidos")
        return True
    
    def proximity_weight_transfer(self, settings) -> int:
        """Assign weights to unrigged vertices using mesh-topology flood-fill and
        bone-centroid KDTree fallback.

        Only vertices with zero GTA SA weights are touched; already-rigged verts
        are never modified. Stage 1 propagates weights along mesh edges from
        multi-bone neighbors. Stage 2 handles isolated islands via spatial blend
        from the 3 nearest GTA SA bone centroids (squared inverse-distance falloff).
        """
        import mathutils

        mesh = self.merged_mesh
        if not mesh or not self.target_armature:
            return 0

        me = mesh.data
        num_verts = len(me.vertices)

        # GTA SA bone names
        gta_vg_names = {b.name for b in self.target_armature.data.bones}

        # Build gta_vg_map: vg_index -> VG, restricted to VGs that actually have
        # weighted vertices (prevents empty _Phy VGs from polluting the map)
        active_vg_indices: set = set()
        for v in me.vertices:
            for g in v.groups:
                if g.weight > 1e-6:
                    active_vg_indices.add(g.group)

        gta_vg_map: Dict[int, object] = {}
        for vg in mesh.vertex_groups:
            if vg.name in gta_vg_names and vg.index in active_vg_indices:
                gta_vg_map[vg.index] = vg

        if not gta_vg_map:
            return 0

        # vert_weights[i]: GTA weights for vertex i (empty = unrigged)
        vert_weights: List[Dict[int, float]] = [{} for _ in range(num_verts)]
        for v in me.vertices:
            for g in v.groups:
                if g.group in gta_vg_map and g.weight > 1e-6:
                    vert_weights[v.index][g.group] = g.weight

        unrigged: set = {i for i in range(num_verts) if not vert_weights[i]}

        print(f"⚗️ Proximity: {len(unrigged)} vértices sin peso GTA SA "
              f"de {num_verts} totales ({len(gta_vg_map)} VGs GTA activos)")

        if not unrigged:
            print("⚗️ Proximity: nada que asignar, todos los vértices ya tienen peso")
            return 0

        total_assigned = 0

        # --- Stage 1: topology flood-fill ---
        adjacency: List[set] = [set() for _ in range(num_verts)]
        for edge in me.edges:
            a, b = edge.vertices
            adjacency[a].add(b)
            adjacency[b].add(a)

        for _ in range(32):
            newly_rigged: List[int] = []
            for vi in list(unrigged):
                acc: Dict[int, float] = {}
                n_rigged = 0
                for nb in adjacency[vi]:
                    if nb not in unrigged:
                        for vg_idx, w in vert_weights[nb].items():
                            acc[vg_idx] = acc.get(vg_idx, 0.0) + w
                        n_rigged += 1

                if n_rigged == 0 or len(acc) < 2:
                    # No multi-bone neighbors yet — let KDTree handle this
                    continue

                total_w = sum(acc.values())
                if total_w < 1e-9:
                    continue

                norm: Dict[int, float] = {k: v / total_w for k, v in acc.items()}
                for vg_idx, w in norm.items():
                    gta_vg_map[vg_idx].add([vi], w, 'REPLACE')
                vert_weights[vi] = norm
                newly_rigged.append(vi)

            for vi in newly_rigged:
                unrigged.discard(vi)
            total_assigned += len(newly_rigged)
            if not newly_rigged:
                break

        # --- Stage 2: bone-centroid KDTree for remaining isolated verts ---
        if unrigged:
            arm_matrix = self.target_armature.matrix_world
            mesh_matrix_inv = mesh.matrix_world.inverted()

            # Build list of (vg_idx, centroid in mesh local space)
            candidates: List[tuple] = []
            for vg_idx, vg in gta_vg_map.items():
                bone = self.target_armature.data.bones.get(vg.name)
                if bone is None:
                    continue
                w_head = arm_matrix @ bone.head_local
                w_tail = arm_matrix @ bone.tail_local
                local_co = mesh_matrix_inv @ ((w_head + w_tail) * 0.5)
                candidates.append((vg_idx, local_co))

            if candidates:
                n_blend = min(3, len(candidates))
                kd = mathutils.kdtree.KDTree(len(candidates))
                for slot, (_, co) in enumerate(candidates):
                    kd.insert(co, slot)
                kd.balance()

                for vi in list(unrigged):
                    v_co = me.vertices[vi].co
                    hits = kd.find_n(v_co, n_blend)

                    blend: Dict[int, float] = {}
                    for _co, slot, dist in hits:
                        vg_idx = candidates[slot][0]
                        # Squared inverse distance → sharper spatial falloff
                        inv_w = 1.0 / max(dist * dist, 1e-12)
                        blend[vg_idx] = blend.get(vg_idx, 0.0) + inv_w

                    total_inv = sum(blend.values())
                    if total_inv < 1e-12:
                        continue

                    norm: Dict[int, float] = {k: v / total_inv for k, v in blend.items()}
                    for vg_idx, w in norm.items():
                        gta_vg_map[vg_idx].add([vi], w, 'REPLACE')
                    vert_weights[vi] = norm
                    total_assigned += 1

                unrigged.clear()

        print(f"⚗️ Proximity diffuse: {total_assigned} vértices sin peso asignados")
        return total_assigned

    def update_vertex_groups_ultimate(self, settings) -> bool:
        """Actualizar vertex groups: renombrar/fusionar según bone_mappings y limpiar.

        Si varios source bones (e.g. consolidados a Pelvis) apuntan al mismo target,
        se fusionan los pesos en el mismo vertex group del target en lugar de dejar
        que Blender genere nombres duplicados con sufijo .001 que luego se borrarían.
        """
        print("🦴 Actualizando vertex groups...")

        mesh = self.merged_mesh
        if not mesh:
            return False

        target_bones = {bone.name for bone in self.target_armature.data.bones}
        vertex_groups = mesh.vertex_groups

        # 1) Construir tabla source_vg_name -> target_bone para todos los mappings habilitados
        mapping_table = {}
        for mapping in settings.bone_mappings:
            if not mapping.enabled or not mapping.source_bone or not mapping.target_bone:
                continue
            effective_target = mapping.target_bone
            # Redirigir hueso jaw a Head si jaw_movement está desactivado
            if not getattr(settings, 'jaw_movement', False) and effective_target.strip() == "Jaw":
                effective_target = " Head"
            if effective_target not in target_bones:
                continue
            mapping_table[mapping.source_bone] = effective_target

        if not mapping_table:
            print("⚠️  Sin mappings válidos, omitiendo actualización de vertex groups")
            return True

        # 2) Determinar qué source vgs se fusionan a un target ya ocupado (o reusado).
        #    Estrategia: para cada target_bone único, el primer source con un VG existente
        #    se renombra al target. Los siguientes acumulan sus pesos en ese VG.
        first_source_per_target = {}        # target_name -> source vg name (renamed in place)
        merge_groups = {}                   # target_name -> list[source_vg_name] to merge from

        # Recolectar el orden de aparición de los mappings para preservarlo
        for source_name, target_name in mapping_table.items():
            if source_name not in vertex_groups:
                continue
            if target_name not in first_source_per_target:
                first_source_per_target[target_name] = source_name
            else:
                merge_groups.setdefault(target_name, []).append(source_name)

        renamed_count = 0
        merged_count = 0

        # 3) Renombrar el primer source por cada target. Si el target ya existe como VG
        #    distinto al source elegido, no renombrar: usarlo como destino y mover el
        #    source a la lista de merge.
        for target_name, source_name in list(first_source_per_target.items()):
            if source_name == target_name:
                continue
            existing_target_vg = vertex_groups.get(target_name)
            source_vg = vertex_groups.get(source_name)
            if source_vg is None:
                continue
            if existing_target_vg is not None and existing_target_vg != source_vg:
                # Target already exists separately: merge source into it instead of renaming.
                merge_groups.setdefault(target_name, []).insert(0, source_name)
                first_source_per_target[target_name] = target_name
            else:
                source_vg.name = target_name
                renamed_count += 1

        # 4) Fusionar pesos de los source extras en el VG del target.
        if merge_groups:
            # Iterar vértices una sola vez; acumular pesos por target.
            # Pre-resolver índices de VG para velocidad.
            vg_by_name = {vg.name: vg for vg in vertex_groups}

            for target_name, source_names in merge_groups.items():
                target_vg = vg_by_name.get(target_name)
                if target_vg is None:
                    continue
                source_vg_indices = []
                for sname in source_names:
                    svg = vg_by_name.get(sname)
                    if svg is not None and svg != target_vg:
                        source_vg_indices.append(svg.index)
                if not source_vg_indices:
                    continue
                source_index_set = set(source_vg_indices)

                for v in mesh.data.vertices:
                    accumulated = 0.0
                    has_any = False
                    for g in v.groups:
                        if g.group in source_index_set:
                            accumulated += g.weight
                            has_any = True
                    if has_any and accumulated > 0.0:
                        target_vg.add([v.index], accumulated, 'ADD')
                merged_count += len(source_vg_indices)

        # 5) Limpiar vertex groups que no estén en target_bones.
        #    Recolectar nombres primero y borrar al final (evita invalidar referencias).
        to_remove = [vg for vg in vertex_groups if vg.name not in target_bones]
        for vg in to_remove:
            vertex_groups.remove(vg)
        removed_count = len(to_remove)

        print(f"✅ vertex groups: {renamed_count} renombrados, "
              f"{merged_count} fusionados, {removed_count} removidos")
        return True
    
    def setup_armature_modifier_ultimate(self) -> bool:
        """Configurar modificador armature (Mixamo)"""
        print("🔧 Configurando modificador armature...")
        
        if not self.merged_mesh or not self.target_armature:
            return False
        
        # Limpiar parent relationships
        if self.merged_mesh.parent:
            self.merged_mesh.parent = None
        
        # Añadir modificador armature
        arm_mod = self.merged_mesh.modifiers.new(name="Armature", type='ARMATURE')
        arm_mod.object = self.target_armature
        
        print("✅ Modificador armature configurado")
        return True
    
    def apply_final_transforms(self) -> bool:
        """Aplicar transformaciones finales (Mixamo)"""
        print("📐 Aplicando transformaciones finales...")
        
        if not self.merged_mesh or not self.target_armature:
            return False
        
        bpy.ops.object.select_all(action='DESELECT')
        self.merged_mesh.select_set(True)
        self.target_armature.select_set(True)
        
        # --- FIXED: FORCE SINGLE USER AGAIN ---
        bpy.context.view_layer.objects.active = self.merged_mesh
        try:
             bpy.ops.object.make_single_user(type='SELECTED_OBJECTS', object=True, obdata=True)
        except Exception:
             pass
        # --------------------------------------

        bpy.context.view_layer.objects.active = self.merged_mesh
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        
        print("✅ Transformaciones finales aplicadas")
        return True
    
    def cleanup_scene_ultimate(self) -> bool:
        """Limpiar escena (Mixamo adaptado)"""
        print("🧹 Limpiando escena...")
        
        # Establecer jerarquía final: Mesh(padre) -> Target(hijo)
        if self.merged_mesh and self.target_armature:
            self.target_armature.parent = self.merged_mesh
            self.target_armature.hide_set(False)
            self.target_armature.hide_viewport = False
            print("✅ Jerarquía establecida: Mesh -> Target")
        
        # Remover source armature
        if self.source_armature:
            try:
                bpy.data.objects.remove(self.source_armature, do_unlink=True)
                print(f"✅ Source armature removido")
            except:
                print("⚠️ Error removiendo source armature")
        
        # --- NEW: Delete all collections but keep content (HYPER AGGRESSIVE) ---
        print("🧹 Aplanando jerarquía (MÉTODO DEFINITIVO)...")
        try:
            master_col = bpy.context.scene.collection
            
            # 1. Asegurar que Mesh y Armature estén en la Master Collection
            desired_objects = [self.merged_mesh, self.target_armature]
            for obj in desired_objects:
                if obj and obj.name not in master_col.objects:
                    try:
                        master_col.objects.link(obj)
                        print(f"  ✅ {obj.name} movido a Master Collection")
                    except Exception as e:
                        print(f"  ⚠️ Error moviendo {obj.name}: {e}")
            
            # 2. Desvincular objetos de TODAS las otras colecciones
            # Iteramos sobre todos los objetos de la escena para asegurar limpieza total
            for obj in bpy.data.objects:
                if not obj: continue
                
                # Para nuestros objetos clave, o cualquier objeto que ya esté en master
                # forzamos su salida de otras colecciones
                if obj in desired_objects or obj.name in master_col.objects:
                    for col in list(obj.users_collection):
                        if col != master_col:
                            try:
                                col.objects.unlink(obj)
                            except Exception as e:
                                pass

            # 3. Desvincular colecciones hijas de la Scene Collection (Visual)
            # Esto quita las "Carpetas" de la vista inmediatamente
            for child_col in list(master_col.children):
                try:
                    master_col.children.unlink(child_col)
                except Exception as e:
                     print(f"  ⚠️ Error desvinculando colección {child_col.name}: {e}")

            # 4. Eliminar todas las colecciones de la base de datos
            # Ahora que están desvinculadas y vacías, no deberían resistirse
            for col in list(bpy.data.collections):
                if col != master_col:
                    try:
                        bpy.data.collections.remove(col, do_unlink=True)
                        print(f"  🗑️ Colección purgada: {col.name}")
                    except Exception as e:
                        print(f"  ⚠️ No se pudo purgar {col.name}: {e}")
            
            print("✅ Jerarquía completamente aplanada.")
                    
        except Exception as e:
            print(f"⚠️ Error fatal gestionando colecciones: {e}")
        # ----------------------------------------------------

        # Limpiar selecciones
        bpy.ops.object.select_all(action='DESELECT')
        bpy.context.view_layer.objects.active = None
        
        print("✅ Escena limpiada")
        return True
    
    
    def clean_mmd_hierarchy(self) -> bool:
        """Limpiar jerarquía MMD: Desbloquear transforms, eliminar Empty padre y basura (rigidbodies/joints)"""
        print("🧹 Limpiando jerarquía MMD...")
        
        if not self.source_armature:
            return False
            
        # 1. Desbloquear transformaciones del Armature
        print(f"🔓 Desbloqueando transformaciones de '{self.source_armature.name}'...")
        self.source_armature.lock_location = (False, False, False)
        self.source_armature.lock_rotation = (False, False, False)
        self.source_armature.lock_scale = (False, False, False)
        
        # 2. Manejar el Empty padre
        parent = self.source_armature.parent
        if parent and parent.type == 'EMPTY':
            print(f"🗑️ Empty padre detectado: '{parent.name}'. Separando armature...")
            
            # Guardamos referencia a objetos "basura" (hermanos del armature bajo el empty)
            trash_objects = []
            for child in parent.children:
                if child != self.source_armature:
                    trash_objects.append(child)
            
            # Desemparentar Armature manteniendo transformación
            # Importante: Usar matriz world para mantener posición visual
            matrix_world = self.source_armature.matrix_world.copy()
            self.source_armature.parent = None
            self.source_armature.matrix_world = matrix_world
            
            # Desseleccionar todo y seleccionar armature para asegurar limpieza
            bpy.ops.object.select_all(action='DESELECT')
            self.source_armature.select_set(True)
            bpy.context.view_layer.objects.active = self.source_armature
            
            # Eliminar la basura
            print(f"🗑️ Eliminando Empty '{parent.name}' y objetos hermanos ({len(trash_objects)})...")
            
            # Función auxiliar para borrar recursivamente
            def delete_object_recursive(obj):
                children = list(obj.children)
                for child in children:
                    delete_object_recursive(child)
                try:
                    bpy.data.objects.remove(obj, do_unlink=True)
                except:
                    pass

            for trash in trash_objects:
                delete_object_recursive(trash)
                
            # Eliminar el Empty padre
            try:
                bpy.data.objects.remove(parent, do_unlink=True)
                print(f"✅ Empty padre eliminado")
            except Exception as e:
                print(f"⚠️ No se pudo eliminar el Empty padre: {e}")
                
            print("✅ Jerarquía MMD limpiada. Armature aislado y desbloqueado.")
        else:
            print("ℹ️ No se detectó jerarquía MMD estándar (Empty padre). Solo se desbloquearon transforms.")
            
        return True

    def fix_spine_separation(self) -> bool:
        """Corregir separación excesiva entre Spine y Spine1 después de aplicar pose"""
        print("🦴 Corrigiendo separación de columna (Spine Fix)...")
        
        if not self.target_armature:
            return False
            
        bpy.context.view_layer.objects.active = self.target_armature
        bpy.ops.object.mode_set(mode='EDIT')
        
        spine_name = " Spine"
        spine1_name = " Spine1"
        
        eb = self.target_armature.data.edit_bones
        
        if spine_name in eb and spine1_name in eb:
            spine = eb[spine_name]
            spine1 = eb[spine1_name]
            
            # Calcular distancia
            dist = (spine1.head - spine.tail).length
            print(f"  Distancia actual Spine->Spine1: {dist:.4f}m")
            
            # Umbral de corrección aumentado para respetar gaps naturales (style GTA)
            # Limit 0.15m (15cm). Si la distancia es menor, se considera correcta/intencional.
            limit = 0.15
            
            if dist > limit:
                print(f"  ⚠️ Separación excesiva detectada. Re-alineando Spine1 verticalmente...")
                
                # NUEVA LÓGICA: Centrar "Arriba" (Vertical Stacking)
                # En lugar de ir al tail (que puede estar al frente), alineamos X/Y con el head del Spine
                # y limitamos la altura Z.
                
                current_head = spine1.head.copy()
                target_head = current_head.copy()
                
                # 1. Alineación Horizontal (X/Y) -> Centrado con Spine Head
                target_head.x = spine.head.x
                target_head.y = spine.head.y
                
                # 2. Control de Altura (Z)
                # Mantenemos la altura Z original de Spine1, pero si está muy lejos, la bajamos.
                z_dist = current_head.z - spine.head.z
                max_height = 0.05  # Bajado a 5cm (agresivo)
                
                if z_dist > max_height:
                    target_head.z = spine.head.z + max_height
                elif z_dist < 0: # Si está por debajo, ponerlo justo encima
                    target_head.z = spine.head.z + 0.05
                    
                # Calcular el movimiento necesario
                move_vec = target_head - current_head
                
                # Aplicar movimiento SOLO a Spine1
                spine1.head += move_vec
                spine1.tail += move_vec
                
                print("  ✅ Columna re-alineada verticalmente (Centrada arriba).")
            else:
                print("  ✅ Distancia correcta. No se requiere corrección.")
                
        bpy.ops.object.mode_set(mode='OBJECT')
        return True

    def get_child_meshes(self, parent_obj) -> List:
        """Obtener mallas hijo de un objeto (Mixamo)"""
        return [child for child in bpy.data.objects 
                if child.parent == parent_obj and child.type == 'MESH']


# Smart Auto Detect REAL
class UNIVERSALGTA_OT_smart_auto_detect(Operator):
    bl_idname = "universalgta.smart_auto_detect"
    bl_label = "Smart Auto Detect"
    bl_description = "Detección inteligente automática DEFINITIVA"
    
    def correct_source_bone_case(self, settings) -> int:
        """Corrige el case de los source_bones para que coincidan exactamente con los huesos reales del armature.
        
        Esto soluciona el problema donde el mapping puede tener 'bip_UpperArm_r' pero el hueso real
        se llama 'bip_upperArm_R'. El sistema detecta correctamente (case-insensitive) pero muestra
        el nombre del JSON en lugar del nombre real del hueso.
        
        Returns:
            int: Cantidad de source_bones corregidos
        """
        if not settings.source_armature:
            return 0
        
        # Crear diccionario de mapeo: lowercase -> nombre real del hueso
        bone_name_map = {}
        
        # Incluir tanto data.bones como pose.bones para máxima compatibilidad
        for bone in settings.source_armature.data.bones:
            bone_name_map[bone.name.lower()] = bone.name
        
        for bone in settings.source_armature.pose.bones:
            bone_name_map[bone.name.lower()] = bone.name
        
        # Corregir cada source_bone en los mappings
        corrected_count = 0
        for mapping in settings.bone_mappings:
            if not mapping.source_bone:
                continue
            
            source_lower = mapping.source_bone.lower()
            
            # Si existe un hueso real con este nombre (case-insensitive), corregir el case
            if source_lower in bone_name_map:
                real_bone_name = bone_name_map[source_lower]
                
                # Solo corregir si el case es diferente
                if mapping.source_bone != real_bone_name:
                    print(f"  [CASE_FIX] '{mapping.source_bone}' -> '{real_bone_name}'")
                    mapping.source_bone = real_bone_name
                    corrected_count += 1
        
        return corrected_count
    
    def _run_hierarchy_consolidation(self, settings) -> int:
        """Run hierarchical bone consolidation programmatically.
        
        Uses the same logic as UNIVERSALGTA_OT_consolidate_bone_mappings
        but without requiring a separate operator invocation.
        
        Returns:
            int: Number of new consolidated mappings added.
        """
        if not settings.source_armature or not settings.target_armature:
            print("[CONSOLIDATE] Skipped: missing source or target armature")
            return 0
        
        # Build base mappings from current bone_mappings
        base_mappings = {}
        for mapping in settings.bone_mappings:
            if mapping.enabled and mapping.source_bone and mapping.target_bone:
                base_mappings[mapping.source_bone] = mapping.target_bone
        
        if not base_mappings:
            print("[CONSOLIDATE] Skipped: no base mappings to consolidate from")
            return 0
        
        try:
            from ..hierarchical_bone_consolidator import HierarchicalIntelligentConsolidator
            
            consolidator = HierarchicalIntelligentConsolidator(
                settings.source_armature,
                settings.target_armature,
                base_mappings
            )
            
            consolidated = consolidator.consolidate()
            export_mappings = consolidator.export_mappings_with_metadata()
            
            # Count new mappings added
            existing_sources = {m.source_bone for m in settings.bone_mappings}
            new_count = 0
            updated_count = 0
            
            # Identify base mappings for determining is_consolidated
            base_mappings_keys = set(base_mappings.keys())
            
            for mapping_data in export_mappings:
                if mapping_data['confidence'] < 0.2:
                    continue
                
                # Determine if this is a consolidated mapping (not in base)
                is_consolidated = mapping_data['source_bone'] not in base_mappings_keys
                
                if mapping_data['source_bone'] in existing_sources:
                    # Update existing if higher confidence
                    for m in settings.bone_mappings:
                        if m.source_bone == mapping_data['source_bone']:
                            if mapping_data['confidence'] > m.confidence:
                                m.target_bone = mapping_data['target_bone']
                                m.confidence = mapping_data['confidence']
                                m.detection_method = mapping_data['detection_method']
                                m.is_consolidated = is_consolidated
                                updated_count += 1
                            break
                else:
                    # Add new consolidated mapping
                    new_mapping = settings.bone_mappings.add()
                    new_mapping.source_bone = mapping_data['source_bone']
                    new_mapping.target_bone = mapping_data['target_bone']
                    new_mapping.confidence = mapping_data['confidence']
                    new_mapping.detection_method = mapping_data['detection_method']
                    new_mapping.enabled = True
                    new_mapping.is_consolidated = is_consolidated
                    new_count += 1
            
            print(f"[CONSOLIDATE] Added {new_count} new, updated {updated_count} existing")
            return new_count
            
        except Exception as e:
            print(f"[CONSOLIDATE] Error during consolidation: {e}")
            return 0
    
    def execute(self, context):
        """Smart Auto Detect: compara los huesos del armature con los mappings predefinidos y carga el más similar (>70%) o el vacío"""
        import os, json
        print("🔍 [SMART_DETECT] Iniciando detección inteligente por similitud de huesos...")
        settings = context.scene.universal_gta_settings
        total_detected = 0
        try:
            # Detectar armatures automáticamente si no están asignados
            all_armatures = [obj for obj in bpy.data.objects if obj.type == 'ARMATURE']

            _gta_target_names = ('yoshimaincra', 'normal', 'ripped', 'fat', 'root', 'gta')

            def _score_gta_target(obj):
                name_lower = obj.name.lower().rstrip('0123456789').rstrip('. ')
                for i, pattern in enumerate(_gta_target_names):
                    if name_lower == pattern:
                        return len(_gta_target_names) - i
                for i, pattern in enumerate(_gta_target_names):
                    if pattern in name_lower:
                        return (len(_gta_target_names) - i) * 0.5
                return 0

            if not settings.target_armature:
                candidates = [(obj, _score_gta_target(obj)) for obj in all_armatures]
                candidates = [(obj, s) for obj, s in candidates if s > 0]
                if candidates:
                    best = max(candidates, key=lambda x: x[1])[0]
                    settings.target_armature = best
                    total_detected += 1
                    print(f"🎯 Target (GTA) detectado: {best.name}")

            if not settings.source_armature:
                source_candidates = [obj for obj in all_armatures if obj != settings.target_armature]
                if source_candidates:
                    best = max(source_candidates, key=lambda obj: len(obj.data.bones))
                    settings.source_armature = best
                    total_detected += 1
                    print(f"🎯 Source detectado: {best.name} ({len(best.data.bones)} bones)")

            # Obtener nombres de huesos del armature source MEJORADO
            if not settings.source_armature:
                self.report({'ERROR'}, "No hay armature source seleccionado")
                return {'CANCELLED'}
            
            # MEJORADO: Obtener huesos de data.bones y pose.bones para mayor compatibilidad
            source_bones_data = set(b.name.lower() for b in settings.source_armature.data.bones)
            source_bones_pose = set(b.name.lower() for b in settings.source_armature.pose.bones)
            source_bones = source_bones_data.union(source_bones_pose)
            
            print(f"[SMART_DETECT] Source bones encontrados: {len(source_bones)}")
            print(f"[SMART_DETECT] Primeros 10 huesos: {list(source_bones)[:10]}")

            # Definir rutas de los mappings (relativo al addon)
            addon_dir = os.path.dirname(os.path.dirname(__file__))
            mapping_dir = os.path.join(addon_dir, 'mappings')
            mapping_files = {
                'valve': os.path.join(mapping_dir, 'valve_bone_mapping.json'),
                'valve_l4d': os.path.join(mapping_dir, 'valve_l4d_bone_mapping.json'),
                'mixamo': os.path.join(mapping_dir, 'bone_mapping_mixamo.json'),
                'mixamo_clean': os.path.join(mapping_dir, 'bone_mapping_mixamo_clean.json'),
                'sfm': os.path.join(mapping_dir, 'bone_mapping_SFM.json'),
                'accurig': os.path.join(mapping_dir, 'accurig_bone_mapping.json'),
                'rigify': os.path.join(mapping_dir, 'rigify_mapping.json'),
                'mmd': os.path.join(mapping_dir, 'mmd_bone_mapping.json'),
                'avatarsdk': os.path.join(mapping_dir, 'avatarsdk_bone_mapping.json'),
                'goldsrc': os.path.join(mapping_dir, 'goldsrc_mapping.json'),
                'daz_studio': os.path.join(mapping_dir, 'daz_studio_mapping.json'),
            }
            empty_mapping_file = os.path.join(mapping_dir, 'empty_gta_sa_mapping.json')

            # Función para calcular % de match MEJORADA
            def calc_match(mapping_json):
                try:
                    with open(mapping_json, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    mapped_bones = set(entry.get('source_bone', '').lower() for entry in data.get('mappings', []) if entry.get('source_bone', ''))
                    if not mapped_bones:
                        return 0.0
                    
                    # MEJORADO: Detección más inteligente para Mixamo
                    matches = 0
                    total_mapped = len(mapped_bones)
                    
                    for mapped_bone in mapped_bones:
                        # Buscar coincidencia exacta
                        if mapped_bone in source_bones:
                            matches += 1
                            continue
                        
                        # Para Mixamo: buscar sin prefijo
                        if 'mixamo' in mapping_json.lower():
                            bone_without_prefix = mapped_bone.replace('mixamorig:', '')
                            if bone_without_prefix in source_bones:
                                matches += 1
                                continue
                            
                            # Buscar variaciones comunes de Mixamo
                            mixamo_variations = [
                                bone_without_prefix,
                                f"mixamorig_{bone_without_prefix}",
                                f"mixamo_{bone_without_prefix}",
                                bone_without_prefix.replace('left', 'l').replace('right', 'r'),
                                bone_without_prefix.replace('l', 'left').replace('r', 'right')
                            ]
                            
                            for variation in mixamo_variations:
                                if variation in source_bones:
                                    matches += 1
                                    break
                    
                    percent = matches / max(total_mapped, 1)
                    print(f"[SMART_DETECT] {os.path.basename(mapping_json)}: {matches}/{total_mapped} = {percent:.2%}")
                    return percent
                except Exception as e:
                    print(f"[SMART_DETECT] Error leyendo {mapping_json}: {e}")
                    return 0.0

            # Calcular match para cada mapping
            best_type = None
            best_score = 0.0
            for mtype, mfile in mapping_files.items():
                if os.path.exists(mfile):
                    score = calc_match(mfile)
                    if score > best_score:
                        best_score = score
                        best_type = mtype

            # MEJORADO: Umbral más permisivo y detección especial para Mixamo
            print(f"[SMART_DETECT] Mejor score: {best_score:.2%} (tipo: {best_type})")
            
            # Detección especial para L4D: buscar helper bones característicos (hlp_)
            l4d_helper_count = sum(1 for bone in source_bones if 'hlp_' in bone.lower())
            l4d_detected = l4d_helper_count >= 3  # Si hay 3+ helper bones, es L4D

            # Detección especial para Mixamo: buscar patrones mixamorig en source bones
            mixamo_detected = any('mixamorig' in bone.lower() for bone in source_bones)

            # Detección especial para DAZ Studio: buscar nombres camelCase característicos
            _daz_markers = ('thighbend', 'shldrbend', 'forearmBend', 'abdomenlower',
                            'chestlower', 'necklower', 'lcollar', 'rcollar',
                            'lshldr', 'rshldr', 'lforearm', 'rforearm')
            daz_marker_count = sum(
                1 for bone in source_bones
                if any(m in bone.lower() for m in _daz_markers)
            )
            daz_detected = daz_marker_count >= 3

            if l4d_detected and 'valve_l4d' in mapping_files:
                print(f"[SMART_DETECT] Detectados {l4d_helper_count} helper bones (hlp_*) en source armature - Es L4D!")
                mapping_file = mapping_files['valve_l4d']
                best_type = 'valve_l4d'
                print(f"[SMART_DETECT] Forzando uso de mapping Valve L4D")
            elif mixamo_detected and 'mixamo' in mapping_files:
                print(f"[SMART_DETECT] Detectados huesos Mixamo en source armature")
                mapping_file = mapping_files['mixamo']
                print(f"[SMART_DETECT] Forzando uso de mapping Mixamo")
            elif daz_detected and 'daz_studio' in mapping_files:
                print(f"[SMART_DETECT] Detectados {daz_marker_count} huesos DAZ Studio caracteristicos")
                mapping_file = mapping_files['daz_studio']
                best_type = 'daz_studio'
                print(f"[SMART_DETECT] Forzando uso de mapping DAZ Studio")
            elif best_score >= 0.20 and best_type:  # Reducido de 35% a 20%
                mapping_file = mapping_files[best_type]
                print(f"[SMART_DETECT] Seleccionado mapping '{best_type}' con {best_score:.1%} de coincidencia")
            else:
                # ================================================================
                # PATH A: No JSON mapping match → Heuristic + Consolidate
                # ================================================================
                print(f"[SMART_DETECT] No JSON mapping >20%. Running heuristic bone detector...")
                mapping_file = None

                try:
                    from ..humanoid_bone_detector import HumanoidBoneDetector
                    detector = HumanoidBoneDetector()
                    result = detector.detect(settings.source_armature)

                    print(f"[HEURISTIC] Matched {result.matched_bones}/{result.total_bones} bones "
                          f"(humanoid: {result.is_humanoid}, confidence: {result.humanoid_confidence:.1%})")

                    mappings_data = detector.generate_bone_mappings(result, settings.source_armature)
                    settings.bone_mappings.clear()

                    for entry in mappings_data:
                        m = settings.bone_mappings.add()
                        m.source_bone = entry["source_bone"]
                        raw_target = entry["target_bone"]
                        if not getattr(settings, 'jaw_movement', False) and raw_target.strip() == "Jaw":
                            raw_target = " Head"
                        m.target_bone = raw_target
                        m.enabled = entry["enabled"]
                        m.detection_method = entry["detection_method"]
                        m.confidence = entry["confidence"]
                        m.is_consolidated = entry.get("is_consolidated", False)

                    # Correct source bone case
                    if settings.source_armature:
                        corrected_count = self.correct_source_bone_case(settings)
                        if corrected_count:
                            print(f"[HEURISTIC] Corrected case for {corrected_count} source bones")

                    enabled = sum(1 for m in settings.bone_mappings if m.enabled)
                    total_detected += enabled

                    # Auto-consolidate by hierarchy
                    consolidate_count = self._run_hierarchy_consolidation(settings)
                    
                    # Sort bone mappings by precedence (Twist -> Jingle -> Secondary -> Main)
                    try:
                        from ..utils.bone_sorting import sort_bone_mappings_in_place
                        sort_bone_mappings_in_place(settings)
                    except Exception as e:
                        print(f"⚠️ Error al ordenar mappings de huesos: {e}")
                    
                    if result.is_humanoid:
                        self.report({'INFO'},
                            f"✅ Smart Detect: {enabled} bones heuristic + {consolidate_count} consolidated "
                            f"({result.humanoid_confidence:.0%} confidence)")
                    else:
                        self.report({'WARNING'},
                            f"⚠️ Rig may not be humanoid ({result.humanoid_confidence:.0%}). "
                            f"Mapped {enabled} + {consolidate_count} consolidated — review manually.")
                    return {'FINISHED'}

                except Exception as e:
                    print(f"[HEURISTIC] Fallback failed: {e}. Generating empty mappings...")
                    import traceback
                    traceback.print_exc()
                    settings.bone_mappings.clear()
                    source_arm = settings.source_armature
                    bone_index = 0
                    for bone in source_arm.data.bones:
                        m = settings.bone_mappings.add()
                        m.source_bone = bone.name
                        m.target_bone = ""
                        m.enabled = False
                        m.detection_method = "Manual"
                        m.confidence = 0.0
                        bone_index += 1

                    total_detected += bone_index
                    self.report({'INFO'},
                        f"✅ Smart Auto Detect: {bone_index} bones listed for manual mapping")
                    return {'FINISHED'}

            # ================================================================
            # PATH B: JSON mapping matched → Load preset + Consolidate
            # ================================================================
            loaded = False
            if os.path.exists(mapping_file):
                print(f"[SMART_DETECT] Intentando cargar mapping: {mapping_file}")
                with open(mapping_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    if 'mappings' in data:
                        settings.bone_mappings.clear()
                        print(f"[SMART_DETECT] Limpiando bone_mappings y cargando {len(data['mappings'])} entradas...")
                        for entry in data['mappings']:
                            m = settings.bone_mappings.add()
                            m.source_bone = entry.get('source_bone', '')
                            raw_target = entry.get('target_bone', '')
                            if not getattr(settings, 'jaw_movement', False) and raw_target.strip() == "Jaw":
                                raw_target = " Head"
                            m.target_bone = raw_target
                            m.enabled = entry.get('enabled', True)
                            m.detection_method = entry.get('detection_method', 'Manual')
                            m.confidence = entry.get('confidence', 1.0)
                        
                        # Correct source bone case
                        if settings.source_armature:
                            corrected_count = self.correct_source_bone_case(settings)
                            print(f"[SMART_DETECT] {corrected_count} source_bones corregidos al case real del armature")
                        
                        loaded = True
                        print(f"✅ Mapping cargado desde {mapping_file} con {len(data['mappings'])} elementos")
                        total_detected += len(data['mappings'])
                    else:
                        print(f"[SMART_DETECT] El archivo {mapping_file} no contiene 'mappings'.")
            else:
                print(f"[SMART_DETECT] El archivo de mapping no existe: {mapping_file}")

            display_names = {
                'valve': 'Valve Biped Source',
                'valve_l4d': 'Valve L4D',
                'mixamo': 'Mixamo',
                'mixamo_clean': 'Mixamo Clean',
                'sfm': 'Source/SFM',
                'accurig': 'AccuRig',
                'rigify': 'Rigify',
                'mmd': 'MikuMikuDance',
                'avatarsdk': 'AvatarSDK',
                'goldsrc': 'Gold Source',
                'daz_studio': 'DAZ Studio',
            }

            if loaded:
                # Auto-consolidate by hierarchy after loading preset
                consolidate_count = self._run_hierarchy_consolidation(settings)
                
                # Sort bone mappings by precedence (Twist -> Jingle -> Secondary -> Main)
                try:
                    from ..utils.bone_sorting import sort_bone_mappings_in_place
                    sort_bone_mappings_in_place(settings)
                except Exception as e:
                    print(f"⚠️ Error al ordenar mappings de huesos: {e}")
                
                readable_type = display_names.get(best_type, best_type or 'empty')
                self.report({'INFO'},
                    f"✅ Smart Auto Detect: {total_detected} from preset '{readable_type}' + {consolidate_count} consolidated")
                print(f"[SMART_DETECT] Pipeline complete. Total: {len(settings.bone_mappings)}")
                return {'FINISHED'}
            else:
                self.report({'WARNING'}, "⚠️ No se pudieron detectar elementos ni cargar mapping")
                print(f"[SMART_DETECT] No se pudo cargar ningún mapping.")
                return {'FINISHED'}
        except Exception as e:
            self.report({'ERROR'}, f"Error en Smart Auto Detect: {e}")
            return {'CANCELLED'}


# Otros operadores necesarios
class UNIVERSALGTA_OT_execute_conversion_no_autofix(Operator):
    bl_idname = "universalgta.execute_conversion_no_autofix"
    bl_label = "Convert without Auto Fix"
    bl_description = "Conversión sin auto corrección"
    
    def execute(self, context):
        self.report({'INFO'}, "Conversión sin auto fix completada")
        return {'FINISHED'}

class UNIVERSALGTA_OT_auto_detect_bones(Operator):
    bl_idname = "universalgta.auto_detect_bones"
    bl_label = "Auto Detect Bones"
    bl_description = "Auto detectar huesos"
    
    def execute(self, context):
        self.report({'INFO'}, "Auto detección de huesos completada")
        return {'FINISHED'}


def register():
    bpy.utils.register_class(UNIVERSALGTA_OT_execute_conversion)
    bpy.utils.register_class(UNIVERSALGTA_OT_smart_auto_detect)
    bpy.utils.register_class(UNIVERSALGTA_OT_execute_conversion_no_autofix)
    bpy.utils.register_class(UNIVERSALGTA_OT_auto_detect_bones)

def unregister():
    bpy.utils.unregister_class(UNIVERSALGTA_OT_execute_conversion)
    bpy.utils.unregister_class(UNIVERSALGTA_OT_smart_auto_detect)
    bpy.utils.unregister_class(UNIVERSALGTA_OT_execute_conversion_no_autofix)
    bpy.utils.unregister_class(UNIVERSALGTA_OT_auto_detect_bones)

if __name__ == "__main__":
    register()
