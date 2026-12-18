"""
Viewport card for Universal GTA SA Converter.

Drawn over the 3D view with `gpu` + `blf`, the same way the Smart Remesh
card works: a rounded, dark card anchored to the right of the viewport,
left of the sidebar, shown while the "Universal GTA" sidebar tab is open.
A modal operator hit-tests pointer events so only clicks on the card are
swallowed and everything else passes through to the viewport.

Contents mirror the classic panels: armature pickers, the two-step
workflow, the full bone-mapping editor, conversion options, quick
actions, character name/author and texture utilities.
"""

import math
import os
import time

import blf
import bpy
import gpu
from gpu_extras.batch import batch_for_shader

# Neon green accent
ACCENT = (0.224, 1.0, 0.078, 1.0)
ACCENT_HOVER = (0.42, 1.0, 0.25, 1.0)
ON_ACCENT = (0.02, 0.10, 0.02, 1.0)
CARD = (0.086, 0.086, 0.086, 0.97)
EDGE = (0.02, 0.02, 0.02, 1.0)
CONTROL = (0.16, 0.16, 0.16, 1.0)
CONTROL_HOVER = (0.21, 0.21, 0.21, 1.0)
TEXT = (0.93, 0.93, 0.93, 1.0)
TEXT_DIM = (0.55, 0.55, 0.55, 1.0)
TRACK = (0.25, 0.25, 0.25, 1.0)
KNOB = (0.85, 0.85, 0.85, 1.0)
RULE = (0.22, 0.22, 0.22, 1.0)
PICKED = (0.10, 0.22, 0.07, 1.0)
ERR = (0.95, 0.4, 0.4, 1.0)

R_CARD = 14.0
R_CTL = 8.0
R_BOX = 6.0

CARD_W = 330.0
TAB_STRIP = 26.0          # the sidebar collapsed to its tabs alone
CARD_MIN_W = 260.0
CARD_MAX_W = 520.0
PAD = 14.0
GAP = 8.0
ROW = 30.0
TAB = "Universal GTA"
MAX_MAP_ROWS = 8
MAP_ROW_H = 20.0

_CARD_HANDLE = "universalgta_neon_card_draw_handle"
YOUTUBE_URL = "https://www.youtube.com/@YoshiMaincra"

_state = {
    "handle": None,
    "modal": False,
    "quit": False,
    "widgets": [],
    "card": None,
    "hover": None,
    "note": None,
    "beat": 0.0,
    "was_up": False,
    "regions": {},
    "hot": None,
    "hot_area": None,
    "tex": None,
    "tex_size": None,
    "tex_failed": False,
    "img_failed": False,
    "draw_failed": False,
    "icons": {},
    "icons_failed": set(),
    "open": {"workflow", "armatures", "mappings", "options"},
    "scroll": 0.0,
    "over": 0.0,
    "map_rows": MAX_MAP_ROWS,
    "map_scroll": 0,
    "map_scroll_drag": None,
    "map_sel": None,
    "map_filter": "",
    "pick": None,
    "map_zone": None,
    "map_drag": None,
    "typing": None,
    "width": CARD_W,
    "drag": None,
    "resize": None,
    "mouse": (0.0, 0.0),
    "hover_since": 0.0,
}


# -- drawing primitives ------------------------------------------------------

def _round_rect(x, y, w, h, r, steps=5):
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    pts = []
    corners = ((x + w - r, y + h - r, 0.0),
               (x + r, y + h - r, math.pi * 0.5),
               (x + r, y + r, math.pi),
               (x + w - r, y + r, math.pi * 1.5))
    for cx, cy, a0 in corners:
        for i in range(steps + 1):
            a = a0 + (math.pi * 0.5) * (i / steps)
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    mid = (x + w * 0.5, y + h * 0.5)
    tris = []
    for i in range(len(pts)):
        tris.extend((mid, pts[i], pts[(i + 1) % len(pts)]))
    return tris


def _fill(shader, x, y, w, h, r, color):
    if w <= 0.0 or h <= 0.0:
        return
    batch = batch_for_shader(shader, "TRIS",
                             {"pos": _round_rect(x, y, w, h, r)})
    shader.uniform_float("color", color)
    batch.draw(shader)


def _text(s, x, y, size, color, scale, right=None, mid=None, bold=False,
          clip=None):
    blf.size(0, size * scale)
    blf.color(0, *color)
    if clip is not None:
        s = _ellipsize(s, clip, size * scale)
    if right is not None or mid is not None:
        tw, _ = blf.dimensions(0, s)
        x = (right - tw) if right is not None else (mid - tw * 0.5)
    blf.position(0, x, y, 0)
    blf.draw(0, s)
    if bold:
        blf.position(0, x + max(0.6, 0.5 * scale), y, 0)
        blf.draw(0, s)


def _ellipsize(s, max_w, size_px):
    """Trim s so it fits max_w device px, ending with '…' when cut."""
    blf.size(0, size_px)
    if blf.dimensions(0, s)[0] <= max_w:
        return s
    while s and blf.dimensions(0, s + "…")[0] > max_w:
        s = s[:-1]
    return s + "…" if s else ""


def _logo_texture():
    """Load avatars/page/universal.png into a GPUTexture once.

    Failure is cached too - retrying a load every frame tanks the viewport.
    """
    if _state["tex"] is not None or _state.get("tex_failed"):
        return _state["tex"]
    addon_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(addon_dir, "avatars", "page", "universal.png")
    if not os.path.exists(path):
        _state["tex_failed"] = True
        return None
    try:
        img = bpy.data.images.load(path, check_existing=True)
        w, h = img.size
        if w == 0 or h == 0:
            _state["tex_failed"] = True
            return None
        try:
            tex = gpu.texture.from_image(img)
        except Exception:
            import numpy as np
            data = np.clip(np.asarray(img.pixels[:], dtype=np.float32)
                           * 255.0 + 0.5, 0, 255).astype(np.uint8)
            buf = gpu.types.Buffer('UBYTE', w * h * 4, data)
            tex = gpu.types.GPUTexture((w, h), format='RGBA8', data=buf)
        _state["tex"] = tex
        _state["tex_size"] = (w, h)
        return tex
    except Exception as e:
        print(f"[CARD] No se pudo cargar el logo: {e}")
        _state["tex_failed"] = True
        return None


def _icon_tex(name):
    """Small neon icons from avatars/page/icons/, cached per name."""
    icons = _state["icons"]
    if name in icons:
        return icons[name]
    if name in _state["icons_failed"]:
        return None
    addon_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(addon_dir, "avatars", "page", "icons", name + ".png")
    try:
        img = bpy.data.images.load(path, check_existing=True)
        w, h = img.size
        if w == 0 or h == 0:
            raise RuntimeError("empty image")
        tex = gpu.texture.from_image(img)
    except Exception:
        _state["icons_failed"].add(name)
        return None
    icons[name] = tex
    return tex


# fold section -> icon, operator -> icon
FOLD_ICONS = {"workflow": "play", "armatures": "bone", "mappings": "list",
              "options": "gear", "actions": "bolt", "character": "user",
              "utilities": "image"}
OP_ICONS = {
    "smart_auto_detect": "wand", "execute_conversion": "play",
    "load_mapping": "folder", "save_mapping": "save",
    "heuristic_detect": "wand", "consolidate_bone_mappings": "refresh",
    "validate_mappings_and_disable_invalid": "check",
    "enable_only_valid_mappings": "check",
    "clear_mappings": "trash", "add_custom_entry": "add",
    "move_mapping_up": "up", "move_mapping_down": "down",
    "duplicate_mapping": "dup", "remove_mapping_entry": "trash",
    "set_arm_angles": "check", "apply_leg_roll": "check",
    "adjust_skin_height": "check", "apply_custom_pose": "person",
    "reset_pose": "refresh", "apply_custom_names": "check",
    "export_textures_with_browser": "folder", "quick_texture_export": "bolt",
}


def _op_icon(op_id):
    return OP_ICONS.get(op_id.rpartition(".")[2])


# tooltips por clave (tail del bl_idname, propiedad o widget), por idioma.
# EN es el default; si falta una entrada en otro idioma se usa la inglesa.
_TIPS = {
    "en": {
        "smart_auto_detect": "Detects the rig type and fills the bone mappings automatically",
        "execute_conversion": "Converts the character to the GTA SA skeleton",
        "load_mapping": "Load a bone-mapping preset from a file",
        "save_mapping": "Save the current bone mappings to a file",
        "heuristic_detect": "Detect mappings by comparing bone names",
        "consolidate_bone_mappings": "Fill in missing mappings using the skeleton hierarchy",
        "validate_mappings_and_disable_invalid": "Disable mappings whose bones don't exist in the armatures",
        "enable_only_valid_mappings": "Keep only the valid mappings enabled",
        "clear_mappings": "Delete all bone mappings",
        "add_custom_entry": "Add an empty bone mapping to edit by hand",
        "move_mapping_up": "Move the selected mapping up in the list",
        "move_mapping_down": "Move the selected mapping down in the list",
        "duplicate_mapping": "Duplicate the selected mapping",
        "remove_mapping_entry": "Delete the selected mapping",
        "set_arm_angles": "Applies the roll angle to L UpperArm and R UpperArm",
        "apply_leg_roll": "Applies the roll angle to L Thigh and R Thigh",
        "adjust_skin_height": "Scales mesh and armature to set the skin height in meters",
        "apply_custom_pose": "Applies the custom pose to the base model",
        "reset_pose": "Resets the armature pose to rest position",
        "apply_custom_names": "Applies your custom character name and author",
        "export_textures_with_browser": "Exports textures choosing a destination folder",
        "quick_texture_export": "Exports textures quickly to the last used folder",
        "filter": "Filter mappings by bone name",
        "pickarm": "Click to pick an armature from the scene",
        "setarm": "Use the object selected in the viewport",
        "src": "Character bone that carries the weights",
        "tgt": "GTA SA bone that receives those weights",
        "maphandle": "Drag to resize the list",
        "preserve_vertex_data": "Keep vertex colors and geometry attributes during conversion",
        "mantener_shapekeys": "Apply modifiers while keeping shape keys (SKkeeper)",
        "jaw_movement": "Assign jaw/mouth bones to the GTA SA Jaw bone",
        "mat_none": "Leave the materials untouched — no processing",
        "mat_clean": "Rebuild each material: diffuse texture > Principled (specular 0) > Output",
        "mat_bake": "Bake each material to a flat image texture at the chosen resolution",
        "bake_res": "Resolution of the baked texture, in pixels",
        "gta_arm_angle": "Roll applied to both UpperArms. Positive spreads the arms apart, negative brings them together",
        "gta_leg_roll_angle": "Roll applied to both Thighs. Negative spreads the legs apart, positive brings them together",
        "gta_skin_height": "Target skin height in meters",
        "done_op": "{label} · done",
        "done_arm": "Arm roll applied ±{deg}°",
        "done_leg": "Leg roll applied ±{deg}°",
    },
    "es": {
        "smart_auto_detect": "Detecta el tipo de rig y rellena los bone mappings automáticamente",
        "execute_conversion": "Convierte el personaje al esqueleto de GTA SA",
        "load_mapping": "Carga un preset de bone mappings desde un archivo",
        "save_mapping": "Guarda los bone mappings actuales en un archivo",
        "heuristic_detect": "Detecta mappings comparando nombres de huesos",
        "consolidate_bone_mappings": "Completa los mappings que faltan usando la jerarquía del esqueleto",
        "validate_mappings_and_disable_invalid": "Desactiva mappings con huesos que no existen en los armatures",
        "enable_only_valid_mappings": "Deja activos solo los mappings válidos",
        "clear_mappings": "Elimina todos los bone mappings",
        "add_custom_entry": "Añade un bone mapping vacío para editarlo a mano",
        "move_mapping_up": "Sube el mapping seleccionado en la lista",
        "move_mapping_down": "Baja el mapping seleccionado en la lista",
        "duplicate_mapping": "Duplica el mapping seleccionado",
        "remove_mapping_entry": "Elimina el mapping seleccionado",
        "set_arm_angles": "Aplica el ángulo de roll a L UpperArm y R UpperArm",
        "apply_leg_roll": "Aplica el ángulo de roll a L Thigh y R Thigh",
        "adjust_skin_height": "Escala la malla y el armature para ajustar la altura del skin en metros",
        "apply_custom_pose": "Aplica la pose personalizada al modelo base",
        "reset_pose": "Restaura la pose del armature a la posición rest",
        "apply_custom_names": "Aplica tu nombre de personaje y autor personalizados",
        "export_textures_with_browser": "Exporta las texturas eligiendo la carpeta de destino",
        "quick_texture_export": "Exporta las texturas rápido a la última carpeta usada",
        "filter": "Filtra los mappings por nombre de hueso",
        "pickarm": "Click para elegir un armature de la escena",
        "setarm": "Usa el objeto seleccionado en el viewport",
        "src": "Hueso del personaje que lleva los pesos",
        "tgt": "Hueso GTA SA que recibe esos pesos",
        "maphandle": "Arrastra para redimensionar la lista",
        "preserve_vertex_data": "Conserva vertex colors y atributos de geometría en la conversión",
        "mantener_shapekeys": "Aplica modificadores manteniendo los shape keys (SKkeeper)",
        "jaw_movement": "Asigna los huesos de mandíbula al hueso Jaw de GTA SA",
        "mat_none": "Deja los materiales tal cual — sin procesar",
        "mat_clean": "Reconstruye cada material: textura difusa > Principled (specular 0) > Output",
        "mat_bake": "Hornea cada material a una textura plana con la resolución elegida",
        "bake_res": "Resolución de la textura horneada, en píxeles",
        "gta_arm_angle": "Roll aplicado a ambos UpperArms. Positivo separa los brazos, negativo los junta",
        "gta_leg_roll_angle": "Roll aplicado a ambas Thighs. Negativo separa las piernas, positivo las junta",
        "gta_skin_height": "Altura del skin objetivo en metros",
        "done_op": "{label} · hecho",
        "done_arm": "Arm roll aplicado ±{deg}°",
        "done_leg": "Leg roll aplicado ±{deg}°",
    },
    "pt": {
        "smart_auto_detect": "Detecta o tipo de rig e preenche os bone mappings automaticamente",
        "execute_conversion": "Converte o personagem para o esqueleto do GTA SA",
        "load_mapping": "Carrega um preset de bone mappings de um arquivo",
        "save_mapping": "Salva os bone mappings atuais em um arquivo",
        "heuristic_detect": "Detecta mappings comparando nomes de bones",
        "consolidate_bone_mappings": "Completa os mappings que faltam usando a hierarquia do esqueleto",
        "validate_mappings_and_disable_invalid": "Desativa mappings com bones inexistentes nos armatures",
        "enable_only_valid_mappings": "Deixa ativos apenas os mappings válidos",
        "clear_mappings": "Remove todos os bone mappings",
        "add_custom_entry": "Adiciona um bone mapping vazio para editar manualmente",
        "move_mapping_up": "Move o mapping selecionado para cima na lista",
        "move_mapping_down": "Move o mapping selecionado para baixo na lista",
        "duplicate_mapping": "Duplica o mapping selecionado",
        "remove_mapping_entry": "Remove o mapping selecionado",
        "set_arm_angles": "Aplica o ângulo de roll a L UpperArm e R UpperArm",
        "apply_leg_roll": "Aplica o ângulo de roll a L Thigh e R Thigh",
        "adjust_skin_height": "Escala a malha e o armature para definir a altura do skin em metros",
        "apply_custom_pose": "Aplica a pose personalizada ao modelo base",
        "reset_pose": "Restaura a pose do armature para a posição rest",
        "apply_custom_names": "Aplica seu nome de personagem e autor personalizados",
        "export_textures_with_browser": "Exporta as texturas escolhendo a pasta de destino",
        "quick_texture_export": "Exporta as texturas rapidamente para a última pasta usada",
        "filter": "Filtra os mappings por nome de bone",
        "pickarm": "Clique para escolher um armature da cena",
        "setarm": "Usa o objeto selecionado no viewport",
        "src": "Bone do personagem que carrega os pesos",
        "tgt": "Bone do GTA SA que recebe esses pesos",
        "maphandle": "Arraste para redimensionar a lista",
        "preserve_vertex_data": "Mantém vertex colors e atributos de geometria na conversão",
        "mantener_shapekeys": "Aplica modificadores mantendo os shape keys (SKkeeper)",
        "jaw_movement": "Atribui os bones de mandíbula ao bone Jaw do GTA SA",
        "mat_none": "Deixa os materiais como estão — sem processamento",
        "mat_clean": "Reconstrói cada material: textura difusa > Principled (specular 0) > Output",
        "mat_bake": "Faz bake de cada material para uma textura plana na resolução escolhida",
        "bake_res": "Resolução da textura do bake, em pixels",
        "gta_arm_angle": "Roll aplicado aos dois UpperArms. Positivo afasta os braços, negativo aproxima-os",
        "gta_leg_roll_angle": "Roll aplicado às duas Thighs. Negativo afasta as pernas, positivo aproxima-as",
        "gta_skin_height": "Altura do skin alvo em metros",
        "done_op": "{label} · feito",
        "done_arm": "Arm roll aplicado ±{deg}°",
        "done_leg": "Leg roll aplicado ±{deg}°",
    },
    "ru": {
        "smart_auto_detect": "Авто-определение типа рига и заполнение bone mappings",
        "execute_conversion": "Конвертирует персонажа в скелет GTA SA",
        "load_mapping": "Загружает пресет bone mappings из файла",
        "save_mapping": "Сохраняет текущие bone mappings в файл",
        "heuristic_detect": "Определяет mappings по именам костей",
        "consolidate_bone_mappings": "Заполняет недостающие mappings по иерархии скелета",
        "validate_mappings_and_disable_invalid": "Отключает mappings с несуществующими костями",
        "enable_only_valid_mappings": "Оставляет включёнными только валидные mappings",
        "clear_mappings": "Удаляет все bone mappings",
        "add_custom_entry": "Добавляет пустой bone mapping для ручного редактирования",
        "move_mapping_up": "Поднимает выбранный mapping в списке",
        "move_mapping_down": "Опускает выбранный mapping в списке",
        "duplicate_mapping": "Дублирует выбранный mapping",
        "remove_mapping_entry": "Удаляет выбранный mapping",
        "set_arm_angles": "Применяет угол roll к L UpperArm и R UpperArm",
        "apply_leg_roll": "Применяет угол roll к L Thigh и R Thigh",
        "adjust_skin_height": "Масштабирует меш и арматуру под высоту скина в метрах",
        "apply_custom_pose": "Применяет пользовательскую позу к базовой модели",
        "reset_pose": "Сбрасывает позу арматуры в rest-позицию",
        "apply_custom_names": "Применяет ваше имя персонажа и автора",
        "export_textures_with_browser": "Экспортирует текстуры с выбором папки",
        "quick_texture_export": "Быстро экспортирует текстуры в последнюю папку",
        "filter": "Фильтрует mappings по имени кости",
        "pickarm": "Нажмите, чтобы выбрать арматуру из сцены",
        "setarm": "Использует выделенный объект во вьюпорте",
        "src": "Кость персонажа, несущая веса",
        "tgt": "Кость GTA SA, принимающая эти веса",
        "maphandle": "Потяните, чтобы изменить высоту списка",
        "preserve_vertex_data": "Сохраняет vertex colors и атрибуты геометрии при конверсии",
        "mantener_shapekeys": "Применяет модификаторы, сохраняя shape keys (SKkeeper)",
        "jaw_movement": "Назначает кости челюсти на кость Jaw из GTA SA",
        "mat_none": "Не трогает материалы — без обработки",
        "mat_clean": "Перестраивает каждый материал: диффузная текстура > Principled (specular 0) > Output",
        "mat_bake": "Запекает каждый материал в плоскую текстуру с выбранным разрешением",
        "bake_res": "Разрешение запечённой текстуры в пикселях",
        "gta_arm_angle": "Угол roll для обоих UpperArms: + разводит руки, - сближает",
        "gta_leg_roll_angle": "Угол roll для обеих Thighs: - разводит ноги, + сближает",
        "gta_skin_height": "Целевая высота скина в метрах",
        "done_op": "{label} · готово",
        "done_arm": "Arm roll применен ±{deg}°",
        "done_leg": "Leg roll применен ±{deg}°",
    },
}


def _lang():
    prefs = _prefs()
    code = getattr(prefs, "language", "EN") if prefs is not None else "EN"
    return {"EN": "en", "ES": "es", "PT": "pt", "RU": "ru"}.get(code, "en")


def _tip(key):
    return _TIPS[_lang()].get(key) or _TIPS["en"].get(key)


def _wrap_text(s, width=42):
    words, lines, cur = s.split(), [], ""
    for w in words:
        if cur and len(cur) + len(w) + 1 > width:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return lines


def _draw_image(tex, x, y, w, h, uv=(0.0, 0.0, 1.0, 1.0)):
    if _state.get("img_failed"):
        return
    try:
        u0, v0, u1, v1 = uv
        shader = gpu.shader.from_builtin('IMAGE')
        batch = batch_for_shader(
            shader, 'TRI_FAN',
            {"pos": ((x, y), (x + w, y), (x + w, y + h), (x, y + h)),
             "texCoord": ((u0, v0), (u1, v0), (u1, v1), (u0, v1))})
        shader.bind()
        shader.uniform_sampler("image", tex)
        batch.draw(shader)
    except Exception as e:
        _state["img_failed"] = True
        print(f"[CARD] Error dibujando logo: {e}")


# -- visibility ---------------------------------------------------------------

def _prefs():
    try:
        return bpy.context.preferences.addons[
            "yoshimaincra_universal_gta_converter"].preferences
    except Exception:
        return None


def _visible(context, area=None):
    """Show the card while our sidebar tab is open, like the N panel."""
    prefs = _prefs()
    if prefs is not None and getattr(prefs, "classic_panel", False):
        return False        # the old side panel has the floor
    if area is None:
        area = getattr(context, "area", None)
    if area is None or area.type != "VIEW_3D":
        return False
    space = area.spaces.active
    if not getattr(space, "show_region_ui", False):
        return False
    for region in area.regions:
        if region.type == "UI":
            if region.width < 60:
                return False
            return getattr(region, "active_panel_category", "") == TAB
    return False



# -- layout ---------------------------------------------------------------------

def _settings(context):
    return getattr(context.scene, "universal_gta_settings", None)


def _map_filter():
    t = _state.get("typing")
    if t is not None and t.get("kind") == "filter":
        return t["text"]
    return _state["map_filter"]


def _pick_items(context, p):
    st = _settings(context)
    if st is None:
        return []
    if p.get("map_idx") is not None:
        arm = getattr(st, p["arm"], None)
        if arm is None:
            return []
        return [b.name for b in arm.pose.bones]
    return sorted(o.name for o in context.scene.objects
                  if o.type == 'ARMATURE')


def _pick_filtered(context):
    p = _state.get("pick")
    t = _state.get("typing")
    q = t["text"] if t is not None and t.get("kind") == "pick" else ""
    return [n for n in _pick_items(context, p)
            if q.lower() in n.lower()]


def _push_undo():
    """Register an undo step so card edits are Ctrl+Z-able."""
    try:
        bpy.ops.ed.undo_push()
    except Exception:
        pass


def _apply_pick(context, name):
    p = _state.get("pick")
    st = _settings(context)
    if p is None or st is None:
        return
    if p["map_idx"] is not None:
        item = st.bone_mappings[p["map_idx"]]
        setattr(item, p["prop"], name)
    else:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            setattr(st, p["prop"], obj)


def _build(context, region):
    st = _settings(context)
    if st is None:
        return [], (0.0, 0.0, 0.0, 0.0)

    scale = context.preferences.system.ui_scale or 1.0
    area = getattr(context, "area", None)
    heads = 0.0
    if area is not None:
        for r in area.regions:
            if r.type in {"HEADER", "TOOL_HEADER"}:
                heads += r.height

    card_w = _state["width"]
    # Against the tab strip, not the sidebar's outer edge: with the panel
    # empty the card IS the panel and takes that room, like Smart Remesh.
    x = region.width / scale - TAB_STRIP - card_w
    top = (region.height - heads) / scale - 6.0

    widgets = []
    inner = card_w - PAD * 2.0
    left = x + PAD
    y = [top - PAD + _state["scroll"]]

    def put(kind, h, gap=GAP, **kw):
        kw["kind"] = kind
        kw["rect"] = (left, y[0] - h, inner, h)
        widgets.append(kw)
        y[0] -= h + gap
        return kw

    def fold(key, text):
        open_ = key in _state["open"]
        put("fold", 26.0, text=text, on=open_, act=("fold", key),
            icon=FOLD_ICONS.get(key))
        return open_

    def section(text):
        put("section", 16.0, gap=4.0, text=text)

    def switch(text, owner, prop):
        if hasattr(owner, prop):
            put("switch", 30.0, gap=0.0, text=text,
                on=bool(getattr(owner, prop)), act=("prop", (owner, prop)),
                tip=_tip(prop))

    def row_of(names_ops, h=26.0):
        n = len(names_ops)
        cw = (inner - 6.0 * (n - 1)) / n
        for k, (name, op) in enumerate(names_ops):
            widgets.append({"kind": "tool",
                            "rect": (left + k * (cw + 6.0), y[0] - h, cw, h),
                            "text": name, "act": ("op", op),
                            "icon": _op_icon(op),
                            "tip": _tip(op.rpartition(".")[2])})
        y[0] -= h + GAP

    def enum_row(owner, prop, items, h=26.0, tips=None):
        n = len(items)
        cw = (inner - 6.0 * (n - 1)) / n
        cur = getattr(owner, prop)
        for k, (name, code) in enumerate(items):
            widgets.append({"kind": "chip",
                            "rect": (left + k * (cw + 6.0), y[0] - h, cw, h),
                            "text": name, "on": cur == code,
                            "act": ("enum", (owner, prop, code)),
                            "tip": _tip(tips[k]) if tips else None})
        y[0] -= h + GAP

    def text_field(label, owner, prop):
        val = str(getattr(owner, prop, "") or "")
        put("label", 12.0, gap=2.0, text=label, size=10, color=TEXT_DIM)
        put("field", 26.0, text="", shown=val,
            act=("type", (owner, prop, False)))

    def slider_row(label, owner, prop, vmin, vmax, unit=""):
        val = float(getattr(owner, prop, 0.0))
        shown = (f"{math.degrees(val):.0f}°" if unit == "deg"
                 else f"{val:g}")
        put("slider", 34.0, label=label, shown=shown, val=val,
            act=("slider", (owner, prop, vmin, vmax, unit)),
            tip=_tip(prop))

    def emit_pick(slot):
        """Inline dropdown with a search box, like prop_search."""
        p = _state.get("pick")
        if p is None or p["slot"] != slot:
            return
        t = _state.get("typing")
        q = t["text"] if t is not None and t.get("kind") == "pick" else ""
        items = _pick_items(context, p)
        filt = [n for n in items if q.lower() in n.lower()][:8]
        put("field", 26.0, gap=4.0, text="", icon="search",
            shown=q or "Search...",
            dim_empty=not q, act=("pickq", None))
        if not items:
            put("note", 14.0, gap=4.0, text="No armature set")
        elif not filt:
            put("note", 14.0, gap=4.0, text="No matches")
        for n in filt:
            put("pickrow", MAP_ROW_H, gap=2.0, text=n,
                act=("pickbone", n))
        y[0] -= 4.0

    def armature_row(label, prop):
        obj = getattr(st, prop, None)
        name = obj.name if obj is not None else "-"
        put("label", 12.0, gap=2.0, text=label, size=10, color=TEXT_DIM)
        cw = (inner - 6.0) * 0.62
        widgets.append({"kind": "value",
                        "rect": (left, y[0] - 26.0, cw, 26.0),
                        "text": name, "act": ("pickarm", prop),
                        "tip": _tip("pickarm")})
        widgets.append({"kind": "chip",
                        "rect": (left + cw + 6.0, y[0] - 26.0,
                                 inner - cw - 6.0, 26.0),
                        "text": "Use Active",
                        "on": False, "act": ("setarm", prop),
                        "tip": _tip("setarm")})
        y[0] -= 26.0 + GAP
        emit_pick(prop)

    # ---- header: big centered logo + title --------------------------------
    logo_h = min(inner * 0.66, 210.0)
    put("logo", logo_h, gap=4.0)
    put("title", 18.0, gap=0.0, text="Universal GTA")
    put("subtitle", 14.0, gap=6.0, text="SA Converter · v1.5")

    # ---- workflow ----------------------------------------------------------
    if fold("workflow", "WORKFLOW"):
        put("ghost", ROW, text="1. Smart Auto-Detect",
            act=("op", "universalgta.smart_auto_detect"), icon="wand",
            tip=_tip("smart_auto_detect"))
        put("run", ROW + 4.0, text="2. Convert to GTA SA",
            act=("op", "universalgta.execute_conversion"),
            tip=_tip("execute_conversion"))

    # ---- armatures ---------------------------------------------------------
    if fold("armatures", "ARMATURES"):
        armature_row("Your Character Armature", "source_armature")
        armature_row("GTA SA (Root)", "target_armature")

    # ---- bone mappings -------------------------------------------------------
    if fold("mappings", f"BONE MAPPINGS ({len(st.bone_mappings)})"):
        row_of([("Load", "universalgta.load_mapping"),
                ("Save", "universalgta.save_mapping")])
        row_of([("Heuristic", "universalgta.heuristic_detect"),
                ("Consolidate", "universalgta.consolidate_bone_mappings")])
        row_of([("Validate", "universalgta.validate_mappings_and_disable_invalid"),
                ("Valid Only", "universalgta.enable_only_valid_mappings")])
        row_of([("Clear", "universalgta.clear_mappings"),
                ("Add", "universalgta.add_custom_entry")])

        # filter box, like the search field of the classic UIList
        put("field", 26.0, gap=6.0, text="",
            shown=_map_filter() or "Filter...",
            dim_empty=True, icon="search",
            act=("filter", None),
            tip=_tip("filter"))

        filt = _map_filter().lower()
        shown_idx = [i for i, m in enumerate(st.bone_mappings)
                     if not filt
                     or filt in m.source_bone.lower()
                     or filt in m.target_bone.lower()]

        idx = st.bone_mappings_index
        rows = _state["map_rows"]
        total = len(shown_idx)
        off = min(_state["map_scroll"], max(0, total - rows))
        # reveal the selection only when it changes, not on every frame
        if idx != _state.get("map_sel"):
            _state["map_sel"] = idx
            if idx in shown_idx:
                pos = shown_idx.index(idx)
                if pos < off:
                    off = pos
                elif pos >= off + rows:
                    off = pos - rows + 1
        _state["map_scroll"] = off

        zone_top = y[0]
        sb = 12.0 if total > rows else 0.0
        for i in shown_idx[off:off + rows]:
            m = st.bone_mappings[i]
            row_y = y[0] - MAP_ROW_H
            widgets.append({"kind": "mapcheck",
                            "rect": (left, row_y, 20.0, MAP_ROW_H),
                            "on": m.enabled, "act": ("maptoggle", i)})
            widgets.append({"kind": "maprow",
                            "rect": (left + 22.0, row_y,
                                     inner - 22.0 - sb, MAP_ROW_H),
                            "src": m.source_bone or "?",
                            "tgt": m.target_bone or "?",
                            "sel": i == idx, "act": ("select", i)})
            y[0] -= MAP_ROW_H + 2.0
        _state["map_zone"] = (left, y[0] + 2.0, inner, zone_top - y[0] - 2.0)
        # mini scrollbar on the zone's right edge
        if total > rows:
            frac = rows / total
            off_f = off / (total - rows)
            widgets.append({"kind": "mapscroll",
                            "rect": (left + inner - 10.0, y[0] + 2.0, 10.0,
                                     zone_top - y[0] - 2.0),
                            "frac": frac, "off": off_f,
                            "act": ("mapscroll", None)})
        # drag handle under the list to grow/shrink the zone
        put("maphandle", 12.0, gap=6.0, act=("maphandle", None),
            tip=_tip("maphandle"))

        # edit row for the selected mapping
        if 0 <= idx < total:
            m = st.bone_mappings[idx]
            put("label", 12.0, gap=2.0, text=f"Edit #{idx + 1}",
                size=10, color=TEXT_DIM)
            put("field", 24.0, gap=4.0, text="Src",
                shown=m.source_bone or "", icon="search",
                act=("pickmap", (idx, "source_bone")),
                tip=_tip("src"))
            emit_pick("map_source_bone")
            put("field", 24.0, gap=6.0, text="Tgt",
                shown=m.target_bone or "", icon="search",
                act=("pickmap", (idx, "target_bone")),
                tip=_tip("tgt"))
            emit_pick("map_target_bone")
            row_of([("Up", "universalgta.move_mapping_up"),
                    ("Down", "universalgta.move_mapping_down"),
                    ("Dup", "universalgta.duplicate_mapping"),
                    ("Del", "universalgta.remove_mapping_entry")], h=24.0)

    # ---- options -------------------------------------------------------------
    if fold("options", "OPTIONS"):
        switch("Preserve Vertex Colors", st, "preserve_vertex_data")
        switch("Keep Shapekeys", st, "mantener_shapekeys")
        switch("Jaw Movement", st, "jaw_movement")
        y[0] -= 4.0
        section("MATERIAL")
        enum_row(st, "material_process_mode",
                 [("None", "NONE"), ("Clean", "CLEAN"), ("Bake", "BAKE")],
                 tips=["mat_none", "mat_clean", "mat_bake"])
        if st.material_process_mode == 'BAKE':
            enum_row(st, "bake_resolution",
                     [("256", "256"), ("512", "512"),
                      ("1024", "1024"), ("2048", "2048")],
                     tips=["bake_res"] * 4)

    # ---- quick actions ---------------------------------------------------------
    if fold("actions", "ACTIONS"):
        slider_row("Arm Roll Angle", context.scene, "gta_arm_angle",
                   -math.pi, math.pi, "deg")
        row_of([("Apply Arm Roll", "universalgta.set_arm_angles")], h=24.0)
        slider_row("Leg Roll Angle", context.scene, "gta_leg_roll_angle",
                   -math.pi, math.pi, "deg")
        row_of([("Apply Leg Roll", "universalgta.apply_leg_roll")], h=24.0)
        slider_row("Skin Height (m)", context.scene, "gta_skin_height",
                   0.1, 3.0)
        row_of([("Apply Height", "universalgta.adjust_skin_height")], h=24.0)
        row_of([("Apply Pose", "universalgta.apply_custom_pose"),
                ("Reset", "universalgta.reset_pose")], h=24.0)

    # ---- character ---------------------------------------------------------------
    if fold("character", "CHARACTER"):
        text_field("Character Name", st, "skin_name")
        text_field("Author", st, "author_nickname")
        row_of([("Apply Names", "universalgta.apply_custom_names")], h=24.0)
        if st.name_validation_message:
            put("note", 14.0, gap=4.0, text=st.name_validation_message,
                ok=not st.name_validation_message.startswith("Error"))

    # ---- utilities ---------------------------------------------------------------
    if fold("utilities", "UTILITIES"):
        row_of([("Export Textures", "universalgta.export_textures_with_browser"),
                ("Quick Export", "universalgta.quick_texture_export")], h=24.0)

    put("rule", 1.0, gap=10.0)

    widgets.append({"kind": "label",
                    "rect": (left, y[0] - 14.0, 0, 0),
                    "text": "Yoshi Maincra · v1.5", "size": 10,
                    "color": TEXT_DIM})
    widgets.append({"kind": "linktext",
                    "rect": (left + inner - 70.0, y[0] - 18.0, 70.0, 18.0),
                    "text": "YouTube", "act": ("url", YOUTUBE_URL)})
    y[0] -= 20.0

    note = _state.get("note")
    if note and time.time() - note[1] < 6.0:
        put("note", 14.0, gap=4.0, text=note[0],
            ok=note[2] if len(note) > 2 else False)

    # Real content height: y_start = top - PAD + scroll, so
    # C = y_start - y_end - trailing gap, scroll-invariant.
    content_h = (top - PAD + _state["scroll"]) - y[0] - GAP + PAD
    room = (region.height - heads) / scale - 12.0
    _state["over"] = max(0.0, content_h - room + PAD)
    if _state["scroll"] > _state["over"]:
        _state["scroll"] = _state["over"]

    card = (x, top - min(content_h, room), card_w, min(content_h, room))
    return widgets, card


def _hit(widgets, mx, my):
    for i, it in enumerate(widgets):
        if it["kind"] in {"label", "logo", "title", "subtitle",
                          "section", "rule", "note"}:
            continue
        x, y, w, h = it["rect"]
        if x <= mx <= x + w and y <= my <= y + h:
            return i
    return None


# -- draw ---------------------------------------------------------------------

def _draw():
    if _state.get("draw_failed"):
        return
    try:
        _draw_inner()
    except Exception as e:
        # Un error por frame tumba el viewport a base de excepciones:
        # reportar una vez y dejar de dibujar hasta el siguiente registro.
        _state["draw_failed"] = True
        print(f"[CARD] Error en draw (card desactivada): {e}")
        import traceback
        traceback.print_exc()


def _draw_inner():
    context = bpy.context
    region = context.region
    if region is None or not _visible(context):
        return
    widgets, card = _build(context, region)
    if not widgets:
        return
    key = region.as_pointer()
    _state.setdefault("regions", {})[key] = (widgets, card)
    if _state.get("hot") in (None, key) or _state.get("hot") not in _state["regions"]:
        _state["hot"] = key
        _state["widgets"] = widgets
        _state["card"] = card

    scale = context.preferences.system.ui_scale or 1.0
    hover = _state["hover"] if _state.get("hot") == key else None
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    gpu.state.blend_set("ALPHA")
    shader.bind()

    def box(rect, r, color):
        x, y, w, h = rect
        _fill(shader, x * scale, y * scale, w * scale, h * scale,
              r * scale, color)

    def ring(rect, r, color, t=1.0, inside=None):
        x, y, w, h = rect
        _fill(shader, x * scale, y * scale, w * scale, h * scale,
              r * scale, color)
        _fill(shader, (x + t) * scale, (y + t) * scale,
              (w - t * 2) * scale, (h - t * 2) * scale,
              max(0.0, r - t) * scale,
              inside if inside is not None else CARD)

    cx, cy, cw, ch = card
    _fill(shader, (cx - 1.0) * scale, (cy - 1.0) * scale,
          (cw + 2.0) * scale, (ch + 2.0) * scale,
          (R_CARD + 1.0) * scale, EDGE)
    _fill(shader, cx * scale, cy * scale, cw * scale, ch * scale,
          R_CARD * scale, CARD)

    clipped = _state["over"] > 0.0
    if clipped:
        gpu.state.scissor_test_set(True)
        gpu.state.scissor_set(int(cx * scale) - 2, int(cy * scale) - 2,
                              int(cw * scale) + 4, int(ch * scale) + 4)

    for i, it in enumerate(widgets):
        k = it["kind"]
        lit = (i == hover)
        if k == "chip":
            if it["on"]:
                ring(it["rect"], R_CTL, ACCENT, 1.0, inside=PICKED)
            else:
                box(it["rect"], R_CTL, CONTROL_HOVER if lit else CONTROL)
        elif k == "mapcheck":
            x, y, w, h = it["rect"]
            ring(it["rect"], R_BOX, ACCENT if it["on"] else TRACK, 1.0,
                 inside=CONTROL_HOVER if lit else CARD)
            if it["on"]:
                _fill(shader, (x + 5.0) * scale, (y + h * 0.5 - 3.5) * scale,
                      (w - 10.0) * scale, 7.0 * scale, 3.5 * scale, ACCENT)
        elif k == "pickrow":
            if lit:
                box(it["rect"], R_BOX, CONTROL_HOVER)
        elif k == "maprow":
            if it.get("sel"):
                ring(it["rect"], R_BOX, ACCENT, 1.0,
                     inside=CONTROL_HOVER if lit else PICKED)
            elif lit:
                box(it["rect"], R_BOX, CONTROL_HOVER)
        elif k == "slider":
            x, y, w, h = it["rect"]
            _, _, vmin, vmax, _ = it["act"][1]
            frac = 0.0
            if vmax > vmin:
                frac = min(1.0, max(0.0, (it["val"] - vmin) / (vmax - vmin)))
            ty = (y + 3.0) * scale
            _fill(shader, x * scale, ty, w * scale, 6.0 * scale,
                  3.0 * scale, TRACK)
            _fill(shader, x * scale, ty, w * frac * scale, 6.0 * scale,
                  3.0 * scale, ACCENT)
            _fill(shader, (x + w * frac - 5.0) * scale, ty - 3.0 * scale,
                  10.0 * scale, 12.0 * scale, 5.0 * scale,
                  ACCENT_HOVER if lit else KNOB)
        elif k == "value" or k == "field":
            x, y, w, h = it["rect"]
            typing = _state.get("typing")
            editing = (typing is not None and typing.get("rect") == it["rect"])
            if editing:
                ring(it["rect"], R_BOX, ACCENT, 1.5, inside=CARD)
            else:
                box(it["rect"], R_BOX, CONTROL_HOVER if lit else CONTROL)
        elif k == "switch":
            x, y, w, h = it["rect"]
            _fill(shader, x * scale, y * scale, w * scale, 1.0 * scale,
                  0.0, RULE)
            kx = (x + w - 30.0) * scale
            ky = (y + (h - 17.0) * 0.5) * scale
            _fill(shader, kx, ky, 30.0 * scale, 17.0 * scale, 8.5 * scale,
                  ACCENT if it["on"] else TRACK)
            knob = kx + (14.5 if it["on"] else 2.0) * scale
            _fill(shader, knob, ky + 2.0 * scale, 13.0 * scale,
                  13.0 * scale, 6.5 * scale,
                  ON_ACCENT if it["on"] else KNOB)
        elif k == "mapscroll":
            x, y, w, h = it["rect"]
            bx = x + w - 4.0
            _fill(shader, bx * scale, y * scale, 4.0 * scale, h * scale,
                  2.0 * scale, (0.18, 0.18, 0.18, 1.0))
            th = max(14.0, h * it["frac"])
            ty = y + (h - th) * (1.0 - it["off"])
            _fill(shader, bx * scale, ty * scale, 4.0 * scale, th * scale,
                  2.0 * scale, ACCENT)
        elif k == "maphandle":
            x, y, w, h = it["rect"]
            bw = min(48.0, w * 0.4)
            _fill(shader, (x + w * 0.5 - bw * 0.5) * scale,
                  (y + h * 0.5 - 1.5) * scale, bw * scale, 3.0 * scale,
                  1.5 * scale, ACCENT if lit else TRACK)
        elif k == "rule":
            x, y, w, h = it["rect"]
            _fill(shader, x * scale, y * scale, w * scale, 1.0 * scale,
                  0.0, RULE)
        elif k == "run":
            box(it["rect"], R_CTL, ACCENT_HOVER if lit else ACCENT)
        elif k == "ghost":
            ring(it["rect"], R_CTL, ACCENT, 1.0,
                 inside=CONTROL_HOVER if lit else CARD)
        elif k == "fold":
            box(it["rect"], R_CTL, CONTROL_HOVER if lit else CONTROL)
        elif k in {"btn", "tool"}:
            box(it["rect"], R_CTL, CONTROL_HOVER if lit else CONTROL)

    # Big centered logo, cropped to the glyph block of the square image
    for it in widgets:
        if it["kind"] == "logo":
            tex = _logo_texture()
            if tex is not None:
                x, y, w, h = it["rect"]
                side = min(w, h)
                _draw_image(tex, (x + (w - side) * 0.5) * scale, y * scale,
                            side * scale, side * scale,
                            uv=(0.02, 0.02, 0.98, 0.98))
            shader.bind()
            break

    # small icons on folds and buttons
    for it in widgets:
        name = it.get("icon")
        if not name or it["kind"] == "run":
            continue
        tex = _icon_tex(name)
        if tex is None:
            continue
        x, y, w, h = it["rect"]
        s = 14.0 if it["kind"] != "tool" else 12.0
        ix = x + (20.0 if it["kind"] == "fold" else 8.0)
        _draw_image(tex, ix * scale, (y + (h - s) * 0.5) * scale,
                    s * scale, s * scale)
        shader.bind()

    for i, it in enumerate(widgets):
        k = it["kind"]
        x, y, w, h = it["rect"]
        lit = (i == hover)
        if k == "title":
            _text(it["text"], 0, (y + 4.0) * scale, 15, TEXT, scale,
                  mid=(x + w * 0.5) * scale, bold=True)
        elif k == "subtitle":
            _text(it["text"], 0, (y + 2.0) * scale, 11, ACCENT, scale,
                  mid=(x + w * 0.5) * scale)
        elif k == "label":
            _text(it["text"], x * scale, y * scale, it["size"],
                  it["color"], scale)
        elif k == "section":
            _text(it["text"], x * scale, (y + 3.0) * scale, 10, TEXT_DIM,
                  scale)
        elif k == "fold":
            _text("v" if it["on"] else ">", (x + 6.0) * scale,
                  (y + (h - 11.0) * 0.5) * scale, 11, TEXT_DIM, scale)
            tx = x + (40.0 if it.get("icon") and it["icon"] not in
                      _state["icons_failed"] else 24.0)
            _text(it["text"], tx * scale,
                  (y + (h - 11.0) * 0.5) * scale, 12,
                  TEXT if it["on"] else TEXT_DIM, scale)
        elif k == "chip":
            _text(it["text"], 0, (y + (h - 11.0) * 0.5) * scale, 12,
                  TEXT if it["on"] else TEXT_DIM, scale,
                  mid=(x + w * 0.5) * scale, clip=w - 8.0)
        elif k == "pickrow":
            _text(it["text"], (x + 8.0) * scale,
                  (y + (h - 10.0) * 0.5) * scale, 11,
                  TEXT if lit else TEXT_DIM, scale, clip=w - 16.0)
        elif k == "maprow":
            col = TEXT if it.get("sel") else TEXT_DIM
            ty = (y + (h - 10.0) * 0.5) * scale
            mid_x = (x + w * 0.52) * scale
            _text(it["src"], (x + 6.0) * scale, ty, 11, col, scale,
                  clip=w * 0.52 - 10.0)
            _text("→", mid_x - 4.0 * scale, ty, 10,
                  ACCENT if it.get("sel") else TEXT_DIM, scale)
            _text(it["tgt"], mid_x + 8.0 * scale, ty, 11,
                  TEXT if it.get("sel") else col, scale,
                  clip=w * 0.48 - 14.0)
        elif k == "value":
            _text(it["text"], (x + 10.0) * scale,
                  (y + (h - 11.0) * 0.5) * scale, 12, TEXT, scale,
                  clip=w - 16.0)
        elif k == "field":
            typing = _state.get("typing")
            editing = (typing is not None and
                       (typing.get("rect") == it["rect"]
                        or (typing.get("kind") == "pick"
                            and it.get("act")
                            and it["act"][0] == "pickq")))
            label = it["text"]
            shown = it["shown"]
            fx = x + (30.0 if it.get("icon") else 8.0)
            if editing:
                caret = "|" if int(time.time() * 2) % 2 else " "
                shown = typing["text"] + caret
            if label:
                lx = x + (26.0 if it.get("icon") else 8.0)
                _text(label, lx * scale, (y + (h - 11.0) * 0.5) * scale,
                      11, TEXT_DIM, scale)
                _text(shown, 0, (y + (h - 11.0) * 0.5) * scale, 12,
                      ACCENT if editing else TEXT, scale,
                      right=(x + w - 8.0) * scale, clip=w - 60.0)
            else:
                col = (ACCENT if editing
                       else TEXT_DIM if it.get("dim_empty") and
                       not _map_filter() else TEXT)
                _text(shown, fx * scale, (y + (h - 11.0) * 0.5) * scale,
                      12, col, scale, clip=w - fx + x - 10.0)
        elif k == "switch":
            _text(it["text"], x * scale, (y + (h - 11.0) * 0.5) * scale,
                  12, TEXT if it["on"] else TEXT_DIM, scale)
        elif k == "run":
            _text(it["text"], 0, (y + (h - 12.0) * 0.5) * scale, 13,
                  ON_ACCENT, scale, mid=(x + w * 0.5) * scale, bold=True)
        elif k == "ghost":
            _text(it["text"], 0, (y + (h - 11.0) * 0.5) * scale, 12,
                  ACCENT, scale, mid=(x + w * 0.5) * scale)
        elif k == "linktext":
            _text(it["text"], 0, (y + (h - 11.0) * 0.5) * scale, 11,
                  ACCENT if lit else TEXT_DIM, scale,
                  mid=(x + w * 0.5) * scale)
        elif k == "slider":
            _text(it["label"], x * scale, (y + h - 13.0) * scale, 11,
                  TEXT_DIM, scale)
            _text(it["shown"], 0, (y + h - 14.0) * scale, 12, ACCENT,
                  scale, right=(x + w) * scale)
        elif k == "note":
            _text(it["text"], x * scale, (y + 2.0) * scale, 10,
                  ACCENT if it.get("ok") else ERR, scale)
        elif k in {"btn", "tool"}:
            tx = x + (26.0 if it.get("icon") else 0.0)
            _text(it["text"], (tx if it.get("icon") else 0) * scale,
                  (y + (h - 11.0) * 0.5) * scale, 12, TEXT, scale,
                  mid=None if it.get("icon") else (x + w * 0.5) * scale,
                  clip=w - 30.0 if it.get("icon") else w - 8.0)

    if clipped:
        gpu.state.scissor_test_set(False)
        # a hint that there is more below
        _fill(shader, (cx + cw * 0.5 - 14.0) * scale, (cy + 3.0) * scale,
              28.0 * scale, 3.0 * scale, 1.5 * scale,
              (ACCENT[0], ACCENT[1], ACCENT[2], 0.55))

    # tooltip del widget bajo el cursor (delay corto tipo Blender)
    if (hover is not None and 0 <= hover < len(widgets)
            and time.time() - _state.get("hover_since", 0.0) > 0.45):
        tip = widgets[hover].get("tip")
        if tip:
            lines = _wrap_text(tip, 42)
            tmx, tmy = _state.get("mouse", (0.0, 0.0))
            pad_t, lh = 6.0, 13.0
            blf.size(0, 11.0 * scale)
            tw = max(blf.dimensions(0, ln)[0] for ln in lines) / scale
            bw = tw + pad_t * 2.0
            bh = lh * len(lines) + pad_t * 2.0
            tx = tmx + 16.0
            ty = tmy - bh - 8.0
            max_x = region.width / scale - bw - 4.0
            if tx > max_x:
                tx = tmx - bw - 16.0
            if ty < 4.0:
                ty = tmy + 16.0
            _fill(shader, (tx - 1.0) * scale, (ty - 1.0) * scale,
                  (bw + 2.0) * scale, (bh + 2.0) * scale,
                  6.0 * scale, EDGE)
            _fill(shader, tx * scale, ty * scale, bw * scale, bh * scale,
                  5.0 * scale, (0.13, 0.13, 0.13, 0.98))
            for li, ln in enumerate(lines):
                _text(ln, (tx + pad_t) * scale,
                      (ty + bh - pad_t - 11.0 - li * lh) * scale,
                      11, TEXT, scale)

    # toast de confirmación fijo en la base de la card (notas ok=True)
    note = _state.get("note")
    if (note and len(note) > 2 and note[2]
            and time.time() - note[1] < 4.5):
        txt = note[0]
        blf.size(0, 12.0 * scale)
        tw = blf.dimensions(0, txt)[0] / scale
        pad_t, bh = 14.0, 28.0
        bw = min(tw + pad_t * 2.0, cw - 20.0)
        tx = cx + cw * 0.5 - bw * 0.5
        ty = cy + 10.0
        _fill(shader, (tx - 1.0) * scale, (ty - 1.0) * scale,
              (bw + 2.0) * scale, (bh + 2.0) * scale,
              15.0 * scale, ACCENT)
        _fill(shader, tx * scale, ty * scale, bw * scale, bh * scale,
              14.0 * scale, (0.04, 0.13, 0.03, 0.97))
        _text(txt, (tx + pad_t) * scale, (ty + bh - 17.0) * scale,
              12, ACCENT, scale)

    gpu.state.blend_set("NONE")


# -- typing -----------------------------------------------------------------

def _stop_typing(context, apply):
    t = _state["typing"]
    _state["typing"] = None
    if t is None:
        return
    if t["kind"] == "pick":
        if apply:
            items = _pick_filtered(context)
            if items:
                _apply_pick(context, items[0])
                _push_undo()
        _state["pick"] = None
    elif t["kind"] == "filter":
        _state["map_filter"] = t["text"] if apply else t["old"]
        _state["map_scroll"] = 0
    elif apply:
        try:
            if t["kind"] == "map":
                idx, prop = t["target"]
                item = _settings(context).bone_mappings[idx]
                setattr(item, prop, t["text"])
            elif t["is_number"]:
                owner, prop = t["target"]
                try:
                    setattr(owner, prop, float(t["text"]))
                except ValueError:
                    pass
            else:
                owner, prop = t["target"]
                setattr(owner, prop, t["text"])
            _push_undo()
        except Exception as e:
            _state["note"] = (str(e)[:44], time.time())
    _redraw(context, getattr(context, "area", None))


# -- interaction -----------------------------------------------------------------

def _redraw(context, area=None):
    hot = _state.get("hot_area")
    if hot is not None:
        for win in bpy.context.window_manager.windows:
            for a in win.screen.areas:
                if a.as_pointer() == hot:
                    a.tag_redraw()
                    return
    if area is not None:
        area.tag_redraw()
        return
    for a in context.screen.areas:
        if a.type == "VIEW_3D":
            a.tag_redraw()


def _fire(context, it, mx):
    kind, arg = it["act"]
    st = _settings(context)
    if kind == "prop":
        owner, name = arg
        setattr(owner, name, not getattr(owner, name))
        _push_undo()
    elif kind == "enum":
        owner, name, code = arg
        setattr(owner, name, code)
        _push_undo()
    elif kind == "setarm":
        obj = context.active_object
        if obj is not None and obj.type == 'ARMATURE':
            setattr(st, arg, obj)
            _push_undo()
        else:
            _state["note"] = ("Active object is not an armature", time.time())
    elif kind == "fold":
        _state["open"].discard(arg) if arg in _state["open"] \
            else _state["open"].add(arg)
    elif kind == "select":
        st.bone_mappings_index = arg
        _push_undo()
    elif kind == "maptoggle":
        m = st.bone_mappings[arg]
        m.enabled = not m.enabled
        _push_undo()
    elif kind == "url":
        if arg:
            try:
                bpy.ops.wm.url_open(url=arg)
            except Exception:
                pass
    elif kind == "op":
        mod, _, name = arg.partition(".")
        op = getattr(getattr(bpy.ops, mod, None), name, None)
        if op is None:
            _state["note"] = (f"{arg} not available", time.time())
            return
        try:
            ready = op.poll()
        except Exception:
            ready = False
        obj = context.active_object
        if not ready and obj is not None and obj.mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
                ready = op.poll()
            except Exception:
                ready = False
        if not ready:
            _state["note"] = ("Cannot run that here", time.time())
            return
        try:
            result = op("INVOKE_DEFAULT")
            if result == {"FINISHED"}:
                if arg.endswith("set_arm_angles"):
                    d = abs((context.scene.gta_arm_angle or 0) * 8.0)
                    _state["note"] = (_tip("done_arm").format(
                        deg=round(d)), time.time(), True)
                elif arg.endswith("apply_leg_roll"):
                    d = abs(math.degrees(context.scene.gta_leg_roll_angle or 0))
                    _state["note"] = (_tip("done_leg").format(
                        deg=round(d)), time.time(), True)
                else:
                    _state["note"] = (_tip("done_op").format(
                        label=it["text"]), time.time(), True)
        except Exception as exc:
            _state["note"] = (str(exc)[:44], time.time())
            print("[CARD]", exc)


def _set_cursor(context, name):
    try:
        if name is None:
            context.window.cursor_modal_restore()
        else:
            context.window.cursor_modal_set(name)
    except Exception:
        pass


def _apply_slider(it, mx):
    x, y, w, h = it["rect"]
    owner, prop, vmin, vmax, unit = it["act"][1]
    frac = min(1.0, max(0.0, (mx - x) / w))
    val = vmin + frac * (vmax - vmin)
    if unit == "deg":
        val = math.radians(round(math.degrees(val)))
    else:
        val = round(val, 3)
    try:
        setattr(owner, prop, val)
    except Exception:
        pass


def _map_scroll_to(context, my):
    """Move the bone-mapping list offset so the thumb follows the pointer."""
    grab = _state.get("map_scroll_drag")
    zone = _state.get("map_zone")
    st = _settings(context)
    if grab is None or zone is None or st is None:
        return
    rows = _state["map_rows"]
    filt = _map_filter().lower()
    total = sum(1 for m in st.bone_mappings
                if not filt or filt in m.source_bone.lower()
                or filt in m.target_bone.lower())
    if total <= rows:
        _state["map_scroll"] = 0
        return
    track_h = zone[3]
    thumb_h = max(14.0, track_h * rows / total)
    denom = max(1.0, track_h - thumb_h)
    off_f = 1.0 - (my - grab - zone[1]) / denom
    off = int(round(off_f * (total - rows)))
    _state["map_scroll"] = min(max(0, off), total - rows)


class UNIVERSALGTA_OT_neon_card(bpy.types.Operator):
    """Give the viewport card a mouse. Started on its own, never by hand."""

    bl_idname = "universalgta.neon_card"
    bl_label = "Viewport Card"
    bl_options = {"INTERNAL"}

    def modal(self, context, event):
        if getattr(self, "_token", None) != _state.get("token"):
            return {"CANCELLED"}
        _state["beat"] = time.time()
        if _state["quit"]:
            _state["modal"] = False
            return {"CANCELLED"}

        hot_area = None
        hot_region = None
        for a in context.window.screen.areas:
            if a.type != "VIEW_3D":
                continue
            for r in a.regions:
                if r.type != "WINDOW":
                    continue
                if (r.x <= event.mouse_x < r.x + r.width
                        and r.y <= event.mouse_y < r.y + r.height):
                    hot_area, hot_region = a, r
        if hot_region is not None:
            key = hot_region.as_pointer()
            laid = _state.get("regions", {}).get(key)
            if laid is not None and key != _state.get("hot"):
                _state["hot"] = key
                _state["widgets"], _state["card"] = laid
                _state["hover"] = None
            _state["hot_area"] = hot_area.as_pointer()

        if not _visible(context, hot_area):
            if _state["hover"] is not None:
                _state["hover"] = None
            if _state["typing"] is not None:
                _stop_typing(context, False)
            if _state["was_up"]:
                _state["was_up"] = False
                _redraw(context, getattr(context, "area", None))
            return {"PASS_THROUGH"}
        if not _state["was_up"]:
            _state["was_up"] = True
            _redraw(context, getattr(context, "area", None))

        scale = context.preferences.system.ui_scale or 1.0
        if hot_region is not None:
            mx = (event.mouse_x - hot_region.x) / scale
            my = (event.mouse_y - hot_region.y) / scale
        else:
            mx = event.mouse_region_x / scale
            my = event.mouse_region_y / scale

        # An open text field owns the keyboard until Enter or Esc.
        if _state["typing"] is not None:
            if event.value != "PRESS":
                return {"RUNNING_MODAL"}
            if event.type == "LEFTMOUSE":
                t = _state["typing"]
                hit = _hit(_state["widgets"], mx, my)
                w = _state["widgets"][hit] if hit is not None else None
                if t["kind"] == "pick":
                    if w is not None and w["kind"] == "pickrow":
                        _apply_pick(context, w["act"][1])
                        _push_undo()
                        _state["typing"] = None
                        _state["pick"] = None
                        _redraw(context, context.area)
                        return {"RUNNING_MODAL"}
                    if (w is not None and w.get("act")
                            and w["act"][0] == "pickq"):
                        return {"RUNNING_MODAL"}
                    # click fuera del desplegable: cancelar y seguir al control
                    _stop_typing(context, False)
                else:
                    r = t.get("rect")
                    inside = (r is not None and r[0] <= mx <= r[0] + r[2]
                              and r[1] <= my <= r[1] + r[3])
                    if inside:
                        return {"RUNNING_MODAL"}
                    # click fuera del campo: aplicar y seguir al control
                    _stop_typing(context, True)
            elif event.type in {"RET", "NUMPAD_ENTER"}:
                _stop_typing(context, True)
                return {"RUNNING_MODAL"}
            elif event.type == "ESC":
                _stop_typing(context, False)
                return {"RUNNING_MODAL"}
            elif event.type == "BACK_SPACE":
                _state["typing"]["text"] = _state["typing"]["text"][:-1]
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            elif event.ctrl and event.type == "V":
                t = _state["typing"]
                paste = context.window_manager.clipboard or ""
                if t["is_number"]:
                    paste = "".join(
                        c for c in paste if c.isdigit() or c in "-.")
                t["text"] = (t["text"] if not t.get("fresh") else "") + paste
                t["fresh"] = False
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            elif event.ctrl and event.type == "A":
                _state["typing"]["fresh"] = True
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            elif event.ctrl and event.type == "X":
                context.window_manager.clipboard = _state["typing"]["text"]
                _state["typing"]["text"] = ""
                _state["typing"]["fresh"] = False
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            elif event.ctrl and event.type == "C":
                context.window_manager.clipboard = _state["typing"]["text"]
                return {"RUNNING_MODAL"}
            else:
                ch = event.ascii
                if ch and ch.isprintable():
                    t = _state["typing"]
                    if t.get("fresh"):
                        t["text"] = ""
                        t["fresh"] = False
                    if t["is_number"] and not (ch.isdigit() or ch in "-."):
                        return {"RUNNING_MODAL"}
                    t["text"] += ch
                    _redraw(context, context.area)
                return {"RUNNING_MODAL"}

        # drags in progress own the pointer even off the card
        if _state["drag"] is not None:
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                _state["drag"] = None
                _push_undo()
            elif event.type == "MOUSEMOVE":
                _apply_slider(_state["drag"], mx)
                _redraw(context, context.area)
            return {"RUNNING_MODAL"}
        if _state["resize"] is not None:
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                _state["resize"] = None
                _set_cursor(context, None)
            elif event.type == "MOUSEMOVE":
                start_mx, start_w = _state["resize"]
                _state["width"] = min(CARD_MAX_W,
                                      max(CARD_MIN_W, start_w + start_mx - mx))
                _redraw(context, context.area)
            return {"RUNNING_MODAL"}
        if _state["map_drag"] is not None:
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                _state["map_drag"] = None
                _set_cursor(context, None)
            elif event.type == "MOUSEMOVE":
                start_my, start_rows = _state["map_drag"]
                grow = int(round((start_my - my) / MAP_ROW_H))
                _state["map_rows"] = max(4, min(24, start_rows + grow))
                _redraw(context, context.area)
            return {"RUNNING_MODAL"}
        if _state["map_scroll_drag"] is not None:
            if event.type == "LEFTMOUSE" and event.value == "RELEASE":
                _state["map_scroll_drag"] = None
            elif event.type == "MOUSEMOVE":
                _map_scroll_to(context, my)
                _redraw(context, context.area)
            return {"RUNNING_MODAL"}

        widgets = _state["widgets"]
        over = _hit(widgets, mx, my)

        card = _state.get("card")
        over_card = (card is not None
                     and card[0] <= mx <= card[0] + card[2]
                     and card[1] <= my <= card[1] + card[3])

        # left edge resizes the card
        over_edge = (card is not None
                     and card[0] - 5.0 <= mx <= card[0] + 8.0
                     and card[1] <= my <= card[1] + card[3])
        if (over_edge and event.type == "LEFTMOUSE"
                and event.value == "PRESS"):
            _state["resize"] = (mx, _state["width"])
            _set_cursor(context, 'MOVE_X')
            return {"RUNNING_MODAL"}

        # mini scroll inside the bone-mapping list zone
        zone = _state.get("map_zone")
        over_zone = (zone is not None and zone[2] > 0.0
                     and zone[0] <= mx <= zone[0] + zone[2]
                     and zone[1] <= my <= zone[1] + zone[3])

        if event.type in {"WHEELUPMOUSE", "WHEELDOWNMOUSE"}:
            if over_zone:
                st = st_safe(context)
                total = len(st.bone_mappings) if st is not None else 0
                step = 1 if event.type == "WHEELDOWNMOUSE" else -1
                was = _state["map_scroll"]
                _state["map_scroll"] = min(
                    max(0, was + step), max(0, total - _state["map_rows"]))
                if _state["map_scroll"] != was:
                    _redraw(context, getattr(context, "area", None))
                return {"RUNNING_MODAL"}
            if _state["over"] > 0.0 and over_card:
                step = 48.0 if event.type == "WHEELDOWNMOUSE" else -48.0
                was = _state["scroll"]
                _state["scroll"] = min(max(0.0, was + step), _state["over"])
                if _state["scroll"] != was:
                    _redraw(context, getattr(context, "area", None))
                return {"RUNNING_MODAL"}
            return {"PASS_THROUGH"}

        if event.type == "MOUSEMOVE":
            _state["mouse"] = (mx, my)
            over_handle = (over is not None
                           and widgets[over]["kind"] == "maphandle")
            if over_handle:
                _set_cursor(context, 'MOVE_Y')
            elif over_edge and over is None:
                _set_cursor(context, 'MOVE_X')
            else:
                _set_cursor(context, None)
            if over != _state["hover"]:
                _state["hover"] = over
                _state["hover_since"] = time.time()
                _redraw(context, context.area)
            return {"PASS_THROUGH"} if over is None else {"RUNNING_MODAL"}

        if over is None:
            return {"PASS_THROUGH"}

        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            it = widgets[over]
            if "act" not in it:
                return {"RUNNING_MODAL"}
            kind, arg = it["act"]
            if kind == "filter":
                cur = _state["map_filter"]
                _state["typing"] = {
                    "kind": "filter", "is_number": False, "fresh": False,
                    "rect": it["rect"], "text": cur, "old": cur,
                }
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            if kind == "pickmap":
                idx, prop = arg
                _state["pick"] = {
                    "map_idx": idx, "prop": prop, "slot": f"map_{prop}",
                    "arm": "source_armature" if prop == "source_bone"
                    else "target_armature",
                }
                _state["typing"] = {"kind": "pick", "is_number": False,
                                    "fresh": True, "rect": None,
                                    "text": ""}
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            if kind == "pickarm":
                _state["pick"] = {"map_idx": None, "prop": arg, "slot": arg,
                                  "arm": None}
                _state["typing"] = {"kind": "pick", "is_number": False,
                                    "fresh": True, "rect": None,
                                    "text": ""}
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            if kind == "pickq":
                return {"RUNNING_MODAL"}
            if kind == "mapscroll":
                x0, y0, tw, track_h = it["rect"]
                thumb_h = max(14.0, track_h * it["frac"])
                thumb_y = y0 + (track_h - thumb_h) * (1.0 - it["off"])
                if thumb_y <= my <= thumb_y + thumb_h:
                    _state["map_scroll_drag"] = my - thumb_y
                else:
                    _state["map_scroll_drag"] = thumb_h * 0.5
                _map_scroll_to(context, my)
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            if kind == "maphandle":
                _state["map_drag"] = (my, _state["map_rows"])
                _set_cursor(context, 'MOVE_Y')
                return {"RUNNING_MODAL"}
            if kind == "slider":
                _state["drag"] = it
                _apply_slider(it, mx)
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            if kind == "type":
                owner, prop, is_number = arg
                val = getattr(owner, prop)
                _state["typing"] = {
                    "kind": "prop", "target": (owner, prop),
                    "is_number": is_number, "fresh": True,
                    "rect": it["rect"],
                    "text": f"{val:g}" if is_number else str(val or ""),
                }
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            if kind == "type_map":
                idx, prop = arg
                item = st_safe(context).bone_mappings[idx]
                _state["typing"] = {
                    "kind": "map", "target": (idx, prop),
                    "is_number": False, "fresh": True,
                    "rect": it["rect"],
                    "text": getattr(item, prop) or "",
                }
                _redraw(context, context.area)
                return {"RUNNING_MODAL"}
            _fire(context, it, mx)
            _redraw(context, context.area)
            return {"RUNNING_MODAL"}
        if event.type == "LEFTMOUSE":
            return {"RUNNING_MODAL"}
        return {"PASS_THROUGH"}

    def cancel(self, context):
        if getattr(self, "_token", None) == _state.get("token"):
            _state["modal"] = False

    def invoke(self, context, event):
        if _state["modal"]:
            return {"CANCELLED"}
        _state["modal"] = True
        _state["token"] = _state.get("token", 0) + 1
        self._token = _state["token"]
        _state["beat"] = time.time()
        _state["hover"] = None
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}


def st_safe(context):
    return _settings(context)


def _showing():
    prefs = _prefs()
    if prefs is not None and getattr(prefs, "classic_panel", False):
        return False
    try:
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type != "VIEW_3D":
                    continue
                space = area.spaces.active
                if not getattr(space, "show_region_ui", False):
                    continue
                for r in area.regions:
                    if (r.type == "UI" and r.width >= 60
                            and getattr(r, "active_panel_category", "") == TAB):
                        return True
    except Exception:
        pass
    return False


def _keep_alive():
    """Restart the card's modal if it died, repaint on tab switches."""
    if _state["quit"]:
        return None
    now = time.time()
    if (_state["modal"] and _state["handle"] is not None
            and now - _state["beat"] > 5.0 and _showing()):
        _state["modal"] = False
    # el tooltip aparece con delay: forzar un repintado mientras hay hover;
    # y mientras una nota ok siga visible, el toast debe repintarse y expirar
    hov = _state.get("hover")
    widgets = _state.get("widgets") or []
    note = _state.get("note")
    toast_alive = (note and len(note) > 2 and note[2]
                   and now - note[1] < 6.0)
    if toast_alive or (
            hov is not None and 0 <= hov < len(widgets)
            and widgets[hov].get("tip")
            and time.time() - _state.get("hover_since", 0.0) > 0.4):
        hot = _state.get("hot_area")
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.as_pointer() == hot:
                    area.tag_redraw()
    up = _showing()
    if up != _state["was_up"]:
        _state["was_up"] = up
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    if not _state["modal"]:
        for win in bpy.context.window_manager.windows:
            for area in win.screen.areas:
                if area.type != "VIEW_3D":
                    continue
                region = next((r for r in area.regions
                               if r.type == "WINDOW"), None)
                if region is None:
                    continue
                try:
                    with bpy.context.temp_override(window=win, area=area,
                                                   region=region):
                        bpy.ops.universalgta.neon_card("INVOKE_DEFAULT")
                except Exception:
                    pass
                break
            if _state["modal"]:
                break
    return 0.2


def clear():
    if _state["handle"] is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(_state["handle"],
                                                    "WINDOW")
        except Exception:
            pass
    _state["handle"] = None
    bpy.app.driver_namespace.pop(_CARD_HANDLE, None)
    _state["widgets"] = []
    _state["hover"] = None
    _state["typing"] = None
    _state["map_scroll_drag"] = None


def _drop_stale_card():
    ns = bpy.app.driver_namespace
    old = ns.pop(_CARD_HANDLE, None)
    if old is not None:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(old, "WINDOW")
        except Exception:
            pass


def register():
    bpy.utils.register_class(UNIVERSALGTA_OT_neon_card)
    _state["quit"] = False
    _state["draw_failed"] = False
    _state["img_failed"] = False
    _state["tex_failed"] = False
    _drop_stale_card()
    _state["handle"] = bpy.types.SpaceView3D.draw_handler_add(
        _draw, (), "WINDOW", "POST_PIXEL")
    bpy.app.driver_namespace[_CARD_HANDLE] = _state["handle"]
    if not bpy.app.timers.is_registered(_keep_alive):
        bpy.app.timers.register(_keep_alive, first_interval=0.5,
                                persistent=True)


def unregister():
    _state["quit"] = True
    try:
        if bpy.app.timers.is_registered(_keep_alive):
            bpy.app.timers.unregister(_keep_alive)
    except Exception:
        pass
    try:
        clear()
    except Exception:
        pass
    _state["tex"] = None
    _state["tex_size"] = None
    _state["tex_failed"] = False
    _state["img_failed"] = False
    _state["icons"].clear()
    _state["icons_failed"].clear()
    try:
        bpy.utils.unregister_class(UNIVERSALGTA_OT_neon_card)
    except Exception:
        pass
