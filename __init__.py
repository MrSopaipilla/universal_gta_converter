"""
Universal GTA SA Converter v1.5

Third-party algorithms:
- SKkeeper by Johannes Rauch (https://github.com/smokejohn/SKkeeper)
"""

bl_info = {
    "name": "Universal to GTA SA Converter",
    "author": "YoshiMaincra + Devin (SKkeeper algorithm by Johannes Rauch)",
    "version": (1, 5, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Sidebar > Tool > Universal GTA",
    "description": "Convierte armatures personalizados a GTA SA con Smart Auto-Detect inteligente (Mixamo, Source/SFM, etc.), sistema de auto-corrección mejorado y herramientas avanzadas. Compatible con Blender 5.0 y 5.0.1 (Recomendada)",
    "category": "Rigging",
}

import bpy
from bpy.props import PointerProperty, FloatProperty, BoolProperty, EnumProperty

CUSTOM_SCENE_PROPERTIES = ("gta_arm_angle", "gta_leg_roll_angle", "gta_skin_height")

ADDON_ID = __package__ or "yoshimaincra_universal_gta_converter"


def _redraw_view3d(self, context):
    screen = getattr(context, "screen", None)
    if screen is None:
        return
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.tag_redraw()


class UniversalGTAPreferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID

    classic_panel: BoolProperty(
        name="Classic Panel",
        default=False,
        description="Use the sidebar panel instead of the viewport card",
        update=_redraw_view3d,
    )
    language: EnumProperty(
        name="Language",
        default='EN',
        description="Language used for the viewport card tooltips",
        items=(
            ('ES', "Spanish", "Español"),
            ('EN', "English", "English"),
            ('PT', "Portuguese", "Português"),
            ('RU', "Russian", "Русский"),
        ),
        update=_redraw_view3d,
    )

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "language")
        layout.prop(self, "classic_panel")


class UNIVERSALGTA_OT_ui_switch(bpy.types.Operator):
    """Move between the viewport card and the classic side panel."""

    bl_idname = "universalgta.ui_switch"
    bl_label = "Switch Interface"
    bl_options = {"INTERNAL"}

    classic: BoolProperty(default=False)

    def execute(self, context):
        try:
            prefs = context.preferences.addons[ADDON_ID].preferences
        except Exception:
            return {"CANCELLED"}
        prefs.classic_panel = self.classic
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()
        return {"FINISHED"}


def register_custom_properties():
    bpy.types.Scene.gta_arm_angle = FloatProperty(
        name="Arm Angle",
        description="Valores positivos separan los brazos — valores negativos los juntan",
        default=0.0,
        min=-360.0,
        max=360.0,
        step=10,
        precision=1,
        subtype='ANGLE',
        unit='ROTATION'
    )
    bpy.types.Scene.gta_leg_roll_angle = FloatProperty(
        name="Leg Roll Angle",
        description="Valores negativos separan las piernas — valores positivos las juntan",
        default=0.0,
        min=-360.0,
        max=360.0,
        step=10,
        precision=1,
        subtype='ANGLE',
        unit='ROTATION'
    )
    bpy.types.Scene.gta_skin_height = FloatProperty(
        name="Skin Height (m)",
        description="Altura del skin en metros (medida en eje Z)",
        default=1.8,
        min=0.1,
        max=10.0,
        precision=3,
        unit='LENGTH'
    )


def unregister_custom_properties():
    for name in CUSTOM_SCENE_PROPERTIES:
        if hasattr(bpy.types.Scene, name):
            delattr(bpy.types.Scene, name)

# === PASO 1: IMPORTAR CONFIGURACIÓN (CRÍTICO) ===
try:
    from .config import UniversalGTASettings, BoneMappingItem, register_validation
    CONFIG_AVAILABLE = True
except ImportError as e:
    print(f"[ADDON] [ERROR] ERROR CRÍTICO - config.py: {e}")
    CONFIG_AVAILABLE = False

if not CONFIG_AVAILABLE:
    def register():
        print("[ADDON] [ERROR] No se puede cargar el addon sin config.py")
        return
        
    def unregister():
        print("[ADDON] [ERROR] No se puede descargar el addon sin config.py")
else:
    # === PASO 1.5: IMPORTAR SISTEMAS DE MAPEO AVANZADOS ===
    try:
        from . import improved_bone_mapping_system
        IMPROVED_MAPPING_AVAILABLE = True
    except ImportError:
        IMPROVED_MAPPING_AVAILABLE = False
    
    try:
        from . import hierarchical_bone_consolidator
        HIERARCHICAL_CONSOLIDATOR_AVAILABLE = True
    except ImportError:
        HIERARCHICAL_CONSOLIDATOR_AVAILABLE = False
    # === PASO 2: IMPORTAR SISTEMA DE PERFILES ===
    try:
        from .rig_profiles import RigProfileSystem
        RIG_PROFILES_AVAILABLE = True
    except ImportError:
        RIG_PROFILES_AVAILABLE = False

    # === PASO 3: IMPORTAR CONVERSOR PRINCIPAL ===
    try:
        from .converter import UniversalGTAConverter
        CONVERTER_AVAILABLE = True
    except ImportError:
        CONVERTER_AVAILABLE = False

    # === PASO 4: IMPORTAR EXTERNAL POSE CALLER ===
    try:
        from . import external_pose_caller
        EXTERNAL_POSE_AVAILABLE = True
    except ImportError:
        EXTERNAL_POSE_AVAILABLE = False

    # === PASO 5: IMPORTAR OPERADORES (CRÍTICO) ===
    
    # Operadores de conversión (OBLIGATORIOS) - SINTAXIS CORREGIDA
    CONVERSION_OPERATORS = []
    
    # Importar operadores de conversión básicos
    try:
        from .operators.conversion import (
            UNIVERSALGTA_OT_execute_conversion,
            UNIVERSALGTA_OT_smart_auto_detect,
            UNIVERSALGTA_OT_execute_conversion_no_autofix,
            UNIVERSALGTA_OT_auto_detect_bones,
        )
        CONVERSION_OPERATORS.extend([
            UNIVERSALGTA_OT_execute_conversion,
            UNIVERSALGTA_OT_smart_auto_detect,
            UNIVERSALGTA_OT_execute_conversion_no_autofix,
            UNIVERSALGTA_OT_auto_detect_bones,
        ])
    except ImportError:
        pass

    # Heuristic bone detection operator
    try:
        from .operators.heuristic_detect import UNIVERSALGTA_OT_heuristic_detect
        CONVERSION_OPERATORS.append(UNIVERSALGTA_OT_heuristic_detect)
    except ImportError:
        pass

    # Importar operador de conversión completa
    try:
        from .operators.gta_complete_conversion import UNIVERSALGTA_OT_complete_gta_conversion
        CONVERSION_OPERATORS.append(UNIVERSALGTA_OT_complete_gta_conversion)
    except ImportError:
        pass

    # Operadores de mapeo (IMPORTANTES)
    try:
        from .operators.mapping import (
            UNIVERSALGTA_OT_add_custom_entry,
            UNIVERSALGTA_OT_remove_mapping_entry,
            UNIVERSALGTA_OT_move_mapping_up,
            UNIVERSALGTA_OT_move_mapping_down,
            UNIVERSALGTA_OT_clear_mappings,
            UNIVERSALGTA_OT_add_target_bones,
            UNIVERSALGTA_OT_auto_detect_mappings,
            UNIVERSALGTA_OT_load_mapping,
            UNIVERSALGTA_OT_save_mapping,
            UNIVERSALGTA_OT_validate_mappings,
            UNIVERSALGTA_OT_duplicate_mapping,
            UNIVERSALGTA_OT_invert_mapping,
            UNIVERSALGTA_OT_enable_all_mappings,
            UNIVERSALGTA_OT_disable_all_mappings,
            UNIVERSALGTA_OT_enable_high_confidence,
            UNIVERSALGTA_OT_enable_only_valid_mappings,
        )
        MAPPING_OPERATORS = [
            UNIVERSALGTA_OT_add_custom_entry,
            UNIVERSALGTA_OT_remove_mapping_entry,
            UNIVERSALGTA_OT_move_mapping_up,
            UNIVERSALGTA_OT_move_mapping_down,
            UNIVERSALGTA_OT_clear_mappings,
            UNIVERSALGTA_OT_add_target_bones,
            UNIVERSALGTA_OT_auto_detect_mappings,
            UNIVERSALGTA_OT_load_mapping,
            UNIVERSALGTA_OT_save_mapping,
            UNIVERSALGTA_OT_validate_mappings,
            UNIVERSALGTA_OT_duplicate_mapping,
            UNIVERSALGTA_OT_invert_mapping,
            UNIVERSALGTA_OT_enable_all_mappings,
            UNIVERSALGTA_OT_disable_all_mappings,
            UNIVERSALGTA_OT_enable_high_confidence,
            UNIVERSALGTA_OT_enable_only_valid_mappings,
        ]
    except ImportError:
        MAPPING_OPERATORS = []

    # Operadores de validación (IMPORTANTES)
    try:
        from .operators.validation_fixed import (
            UNIVERSALGTA_OT_validate_mappings_fixed,
            UNIVERSALGTA_OT_fix_mappings_automatically,
            UNIVERSALGTA_OT_ignore_naming_warnings,
            UNIVERSALGTA_OT_validate_mappings_and_disable_invalid,
        )
        VALIDATION_OPERATORS = [
            UNIVERSALGTA_OT_validate_mappings_fixed,
            UNIVERSALGTA_OT_fix_mappings_automatically,
            UNIVERSALGTA_OT_ignore_naming_warnings,
            UNIVERSALGTA_OT_validate_mappings_and_disable_invalid,
        ]
    except ImportError:
        VALIDATION_OPERATORS = []

    # Operadores de materiales
    try:
        from .operators.materials import (
            UNIVERSALGTA_OT_configure_materials_gta,
            UNIVERSALGTA_OT_apply_gta_color_all,
            UNIVERSALGTA_OT_verify_materials_gta,
        )
        MATERIAL_OPERATORS = [
            UNIVERSALGTA_OT_configure_materials_gta,
            UNIVERSALGTA_OT_apply_gta_color_all,
            UNIVERSALGTA_OT_verify_materials_gta,
        ]
    except ImportError:
        MATERIAL_OPERATORS = []
        
    # === OPERADORES DE TEXTURAS ===
    try:
        from .operators.texture_export import (
            UNIVERSALGTA_OT_pre_conversion_rasterization,
            UNIVERSALGTA_OT_quick_texture_export,
            UNIVERSALGTA_OT_export_textures_enhanced,
            UNIVERSALGTA_OT_export_textures_with_browser,
            UNIVERSALGTA_OT_quick_material_rgb_fix,
            UNIVERSALGTA_OT_manual_smart_baking,
            TextureExporterProperties,
        )
        TEXTURE_EXPORT_OPERATORS = [
            UNIVERSALGTA_OT_pre_conversion_rasterization,
            UNIVERSALGTA_OT_quick_texture_export,
            UNIVERSALGTA_OT_export_textures_enhanced,
            UNIVERSALGTA_OT_export_textures_with_browser,
            UNIVERSALGTA_OT_quick_material_rgb_fix,
            UNIVERSALGTA_OT_manual_smart_baking,
        ]
    except ImportError:
        TEXTURE_EXPORT_OPERATORS = []

    # Operadores de pose
    try:
        from .operators.pose import (
            UNIVERSALGTA_OT_apply_custom_pose,
            UNIVERSALGTA_OT_reset_pose,
            UNIVERSALGTA_OT_copy_pose,
            UNIVERSALGTA_OT_apply_constraints,
        )
        POSE_OPERATORS = [
            UNIVERSALGTA_OT_apply_custom_pose,
            UNIVERSALGTA_OT_reset_pose,
            UNIVERSALGTA_OT_copy_pose,
            UNIVERSALGTA_OT_apply_constraints,
        ]
    except ImportError:
        POSE_OPERATORS = []

    # Operadores opcionales (resto)
    OPTIONAL_OPERATORS = []
    
    # Cleanup (clean_model y clean_armatures removidos - eran redundantes)
    try:
        from .operators.cleanup import (
            UNIVERSALGTA_OT_purge_unused_data,
            UNIVERSALGTA_OT_purge_scene,
            UNIVERSALGTA_OT_clean_empty_vertex_groups,
            UNIVERSALGTA_OT_fix_modifiers,
            UNIVERSALGTA_OT_remove_duplicates,
            UNIVERSALGTA_OT_optimize_mesh
        )
        OPTIONAL_OPERATORS.extend([
            UNIVERSALGTA_OT_purge_unused_data,
            UNIVERSALGTA_OT_purge_scene,
            UNIVERSALGTA_OT_clean_empty_vertex_groups,
            UNIVERSALGTA_OT_fix_modifiers,
            UNIVERSALGTA_OT_remove_duplicates,
            UNIVERSALGTA_OT_optimize_mesh
        ])
    except ImportError:
        pass

    # Normals
    try:
        from .operators.normals import (
            UNIVERSALGTA_OT_fix_normals,
            UNIVERSALGTA_OT_auto_fix_normals_post_conversion,
            UNIVERSALGTA_OT_flip_normals,
            UNIVERSALGTA_OT_check_normals_consistency
        )
        OPTIONAL_OPERATORS.extend([
            UNIVERSALGTA_OT_fix_normals,
            UNIVERSALGTA_OT_auto_fix_normals_post_conversion,
            UNIVERSALGTA_OT_flip_normals,
            UNIVERSALGTA_OT_check_normals_consistency
        ])
    except ImportError:
        pass

    # Naming
    try:
        from .operators.naming import (
            UNIVERSALGTA_OT_apply_custom_names,
            UNIVERSALGTA_OT_reset_names,
            UNIVERSALGTA_OT_validate_names,
            UNIVERSALGTA_OT_auto_generate_names
        )
        OPTIONAL_OPERATORS.extend([
            UNIVERSALGTA_OT_apply_custom_names,
            UNIVERSALGTA_OT_reset_names,
            UNIVERSALGTA_OT_validate_names,
            UNIVERSALGTA_OT_auto_generate_names
        ])
    except ImportError:
        pass

    # Export y Spacing
    try:
        from .operators.export import UNIVERSALGTA_OT_export_textures
        OPTIONAL_OPERATORS.append(UNIVERSALGTA_OT_export_textures)
    except ImportError:
        pass

    try:
        from .operators.spacing import UNIVERSALGTA_OT_apply_spacing
        OPTIONAL_OPERATORS.append(UNIVERSALGTA_OT_apply_spacing)
    except ImportError:
        pass

    # === PASO 6: IMPORTAR UI LIST ===
    class UNIVERSALGTA_UL_BoneMappingList(bpy.types.UIList):
        def filter_items(self, context, data, propname):
            # Solo filtra, NO ordena, así el orden visual respeta la colección
            items = getattr(data, propname)
            filter_name = self.filter_name
            flt_flags = []
            if filter_name:
                filter_name = filter_name.lower()
                for item in items:
                    src = getattr(item, 'source_bone', '').lower()
                    tgt = getattr(item, 'target_bone', '').lower()
                    if filter_name in src or filter_name in tgt:
                        flt_flags.append(self.bitflag_filter_item)
                    else:
                        flt_flags.append(0)
            else:
                flt_flags = [self.bitflag_filter_item] * len(items)
            # NO ordenar: dejar flt_neworder vacío para respetar el orden real
            flt_neworder = []
            return flt_flags, flt_neworder
        
        
        def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
            """Dibuja cada elemento de la lista con info de Smart Auto-Detect"""
            
            if self.layout_type in {'DEFAULT', 'COMPACT'}:
                row = layout.row(align=True)
                row.alignment = 'LEFT'
                
                # Checkbox
                checkbox_col = row.column()
                checkbox_col.scale_x = 0.8
                checkbox_col.prop(item, "enabled", text="")
                
                # Icono especial para Smart Auto-Detect
                if "Smart Auto" in item.detection_method:
                    icon_col = row.column()
                    icon_col.scale_x = 0.6
                    icon_col.label(text="[BRAIN]", icon='AUTO')
                
                # Source bone
                source_col = row.column()
                source_col.scale_x = 2.0
                if item.source_bone:
                    source_col.label(text=item.source_bone)
                else:
                    source_col.label(text="<None>")
                
                # Flecha
                arrow_col = row.column()
                arrow_col.scale_x = 0.6
                arrow_col.label(text="→")
                
                # Target bone
                target_col = row.column()
                target_col.scale_x = 2.0
                if item.target_bone:
                    target_col.label(text=item.target_bone)
                else:
                    target_col.label(text="<None>")
                
                # Confidence para Smart Auto-Detect
                if "Smart Auto" in item.detection_method and item.confidence > 0.6:
                    conf_col = row.column()
                    conf_col.scale_x = 0.7
                    conf_col.label(text=f"{item.confidence:.1%}")
            
            elif self.layout_type == 'GRID':
                layout.alignment = 'CENTER'
                layout.scale_y = 0.8
                if "Smart Auto" in item.detection_method:
                    layout.label(text="[BRAIN]")
                elif item.enabled:
                    layout.label(text="✓")
                else:
                    layout.label(text="[ERROR]")

    # === PASO 7: IMPORTAR PANELES ===
    try:
        from .panels.main_panel import (
            UNIVERSALGTA_PT_MainPanel,           
            UNIVERSALGTA_PT_AdvancedMappingPanel,
            UNIVERSALGTA_PT_QuickActionsPanel,   
            UNIVERSALGTA_PT_UtilitiesPanel,      
            UNIVERSALGTA_PT_InfoPanel,
            UNIVERSALGTA_PT_NameAuthorPanel,    
        )
        MAIN_PANELS = [
            UNIVERSALGTA_PT_MainPanel,           # 1. Principal
            UNIVERSALGTA_PT_NameAuthorPanel,     # 2. Name/Author
            UNIVERSALGTA_PT_AdvancedMappingPanel,# 3. Advanced (CORRECTO)  
            UNIVERSALGTA_PT_QuickActionsPanel,   # 4. Quick Actions (CORRECTO)
            UNIVERSALGTA_PT_UtilitiesPanel,      # 5. Utilities
            UNIVERSALGTA_PT_InfoPanel,           # 6. Info
        ]
    except ImportError:
        MAIN_PANELS = []


    try:
        from .panels.credits import (
            UNIVERSALGTA_OT_open_yoshi_channel,
        )
        CREDITS_PANELS = [
            UNIVERSALGTA_OT_open_yoshi_channel,
        ]
    except ImportError:
        CREDITS_PANELS = []

    # === CONSTRUIR LISTA FINAL DE CLASES ===
    
    # ORDEN CRÍTICO: PropertyGroups primero
    all_classes = [
        UniversalGTAPreferences,
        UNIVERSALGTA_OT_ui_switch,
        BoneMappingItem,
        UniversalGTASettings,
        TextureExporterProperties,
        UNIVERSALGTA_UL_BoneMappingList,
    ]
    
    # Luego operadores (orden específico)
    all_classes.extend(CONVERSION_OPERATORS)      # Conversión PRIMERO (incluye complete_gta_conversion)
    all_classes.extend(POSE_OPERATORS)            # Pose SEGUNDO
    all_classes.extend(MAPPING_OPERATORS)         # Mapeo TERCERO
    all_classes.extend(VALIDATION_OPERATORS)      # Validación CUARTO
    all_classes.extend(TEXTURE_EXPORT_OPERATORS)  # Texturas QUINTO
    all_classes.extend(MATERIAL_OPERATORS)        # Materiales SEXTO
    all_classes.extend(OPTIONAL_OPERATORS)        # Opcionales ÚLTIMO
    
    # Finalmente paneles (padre primero)
    all_classes.extend(MAIN_PANELS)               # Main panels PRIMERO
    all_classes.extend(CREDITS_PANELS)            # Paneles de créditos

    try:
        from .operators.arm_angle import UNIVERSALGTA_OT_set_arm_angles
        from .operators.leg_roll import UNIVERSALGTA_OT_apply_leg_roll
        all_classes.extend([UNIVERSALGTA_OT_set_arm_angles, UNIVERSALGTA_OT_apply_leg_roll])
    except Exception as e:
        print(f"[ADDON] [ERROR] Operadores de roll no disponibles: {e}")

    try:
        from .operators.adjust_skin_height import UNIVERSALGTA_OT_adjust_skin_height
        all_classes.append(UNIVERSALGTA_OT_adjust_skin_height)
    except Exception:
        pass
    
    # Importar operadores de sistemas avanzados de mapping
    if IMPROVED_MAPPING_AVAILABLE:
        try:
            from .improved_bone_mapping_system import (
                UNIVERSALGTA_OT_load_cached_mapping,
                UNIVERSALGTA_OT_save_current_mapping_to_cache
            )
            all_classes.extend([
                UNIVERSALGTA_OT_load_cached_mapping,
                UNIVERSALGTA_OT_save_current_mapping_to_cache
            ])
        except Exception:
            pass
    
    if HIERARCHICAL_CONSOLIDATOR_AVAILABLE:
        try:
            from .hierarchical_bone_consolidator import UNIVERSALGTA_OT_consolidate_bone_mappings
            all_classes.append(UNIVERSALGTA_OT_consolidate_bone_mappings)
        except Exception:
            pass

    # Eliminar duplicados de clases
    seen = set()
    all_classes = [cls for cls in all_classes if not (cls in seen or seen.add(cls))]

    # === FUNCIONES DE REGISTRO ===
    def register():
        """Registra todas las clases del addon EN ORDEN CORRECTO"""
        if not CONVERSION_OPERATORS:
            print("[ADDON] [ERROR] ERROR CRÍTICO: No hay operadores de conversión cargados.")
            return

        register_custom_properties()

        registered_count = 0
        for cls in all_classes:
            try:
                bpy.utils.register_class(cls)
                registered_count += 1
            except Exception as e:
                print(f"[ADDON] [ERROR] Error registrando {cls.__name__}: {e}")
        
        # Registrar la propiedad principal en la escena
        if not hasattr(bpy.types.Scene, 'universal_gta_settings'):
            try:
                bpy.types.Scene.universal_gta_settings = PointerProperty(type=UniversalGTASettings)
            except Exception:
                pass
        
        # Registrar validadores
        try:
            register_validation()
        except Exception:
            pass
        
        # Registrar sistemas avanzados de mapping
        if IMPROVED_MAPPING_AVAILABLE:
            try:
                improved_bone_mapping_system.register()
            except Exception:
                pass
        
        if HIERARCHICAL_CONSOLIDATOR_AVAILABLE:
            try:
                hierarchical_bone_consolidator.register()
            except Exception:
                pass
        
        # Registrar la propiedad de exportación de texturas
        if not hasattr(bpy.types.Scene, 'texture_exporter_props'):
            try:
                bpy.types.Scene.texture_exporter_props = PointerProperty(type=TextureExporterProperties)
            except Exception as e:
                print(f"[ADDON] [ERROR] No se pudo registrar texture_exporter_props: {e}")

        # Viewport card (overlay UI estilo Smart Remesh, acento verde neon)
        try:
            from .utils import neon_card
            neon_card.register()
        except Exception as e:
            print(f"[ADDON] [WARN] Neon card no disponible: {e}")

        if registered_count > 0:
            print("[ADDON] Universal GTA Converter v1.5 cargado correctamente.")


    def unregister():
        """Desregistra todas las clases del addon EN ORDEN INVERSO"""
        print("[ADDON] Desregistrando Universal GTA Converter v1.5...")

        # Bajar la card del viewport antes de tocar clases o timers
        try:
            from .utils import neon_card
            neon_card.unregister()
        except Exception:
            pass

        # Desregistrar previews de avatares
        try:
            from .panels.credits import unregister as credits_unregister
            credits_unregister()
        except Exception:
            pass
        try:
            from .panels.main_panel import release_previews
            release_previews()
        except Exception:
            pass
        
        unregister_custom_properties()

        # Eliminar la propiedad de la escena PRIMERO
        try:
            if hasattr(bpy.types.Scene, 'universal_gta_settings'):
                del bpy.types.Scene.universal_gta_settings
            print("[ADDON] [OK] Propiedad universal_gta_settings eliminada")
        except Exception as e:
            print(f"[ADDON] [ERROR] Error eliminando propiedad: {e}")
        
        try:
            if hasattr(bpy.types.Scene, 'texture_exporter_props'):
                del bpy.types.Scene.texture_exporter_props
            print("[ADDON] [OK] Propiedad texture_exporter_props eliminada")
        except Exception as e:
            print(f"[ADDON] [ERROR] Error eliminando propiedad texture_exporter_props: {e}")
        
        # Desregistrar clases EN ORDEN INVERSO
        failed_count = 0
        for cls in reversed(all_classes):
            try:
                bpy.utils.unregister_class(cls)
            except Exception as e:
                if "missing bl_rna" not in str(e):
                    print(f"[ADDON] [ERROR] Error desregistrando {cls.__name__}: {e}")
                    failed_count += 1
        
        # Desregistrar sistemas avanzados de mapping
        if HIERARCHICAL_CONSOLIDATOR_AVAILABLE:
            try:
                hierarchical_bone_consolidator.unregister()
            except Exception:
                pass
        
        if IMPROVED_MAPPING_AVAILABLE:
            try:
                improved_bone_mapping_system.unregister()
            except Exception:
                pass
        
        if failed_count == 0:
            print("[ADDON] [OK] Universal GTA Converter v1.5 desregistrado correctamente")
        else:
            print(f"[ADDON] [WARNING] Desregistrado con {failed_count} errores menores")


if __name__ == "__main__":
    register()