# Universal GTA Converter

<p align="center">
  <img src="avatars/page/universal.png" alt="Universal GTA SA Converter" width="300"/>
</p>

**Convierte cualquier personaje 3D a GTA San Andreas en 2 clics.**  
Addon para Blender 5.x. Detecta automáticamente el tipo de rig, mapea los huesos y transfiere los pesos al esqueleto de GTA SA.

[![Discord](https://img.shields.io/badge/Discord-Únete_al_servidor-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.com/invite/GsXEpgdtmg)
[![Website](https://img.shields.io/badge/Website-koshipan--os-ff69b4?style=for-the-badge&logo=firefox-browser&logoColor=white)](https://koshipan-os.nekoweb.org/)
[![YouTube](https://img.shields.io/badge/YouTube-Suscríbete-FF0000?style=for-the-badge&logo=youtube&logoColor=white)](https://www.youtube.com/@YoshiMaincra)

---

## ✨ ¿Qué puede hacer?

- **Auto-detecta el armature** — al presionar Smart Auto-Detect, detecta automáticamente cuál es tu personaje y cuál es el esqueleto GTA SA (prioriza nombres como `Root`, `YoshiMaincra`, `Normal`, `Ripped`, `Fat`)
- **Reconoce 11 tipos de rig de forma automática** — Mixamo, ValveBiped, SFM, Rigify, AccuRig, AvatarSDK, MMD, GoldSrc, L4D, DAZ Studio y más
- **Detección heurística universal** — si el rig no coincide con ningún perfil conocido, analiza los nombres de huesos directamente para mapearlos. Soporta: Unreal Mannequin, iClone/CC, Unity Humanoid, Rokoko, VRM, Metahuman, RE Engine (RE2/RE3/RE7/RE8/DMC5/RE4R), anime genérico y más
- **Consolidación jerárquica automática** — mapea automáticamente los huesos restantes (twist, jinglebones, accesorios) analizando la estructura del esqueleto, sin importar el idioma ni el nombre de los huesos
- **Merge de influencias** — múltiples huesos fuente (como todos los dedos) se fusionan correctamente en los slots limitados de GTA SA
- **Ordenamiento automático** — los mappings se ordenan solos en el orden correcto (twist primero, principales al final) para que los constraints se apliquen bien
- **Corrección de case automática** — normaliza los nombres de huesos para que coincidan exactamente con el armature real
- **Soporte de dedos completo** — consolida los 5 dedos (con todos sus segmentos) en los 2 slots de dedo de GTA SA usando Merge
- **Mappings manuales** — panel Advanced Mapping para editar, reordenar, agregar o guardar mapeos personalizados
- **Preserva vertex colors y atributos** — opción para no perder datos de geometría durante la conversión
- **Mantener Shapekeys** — aplica modificadores preservando los shapekeys intactos usando el algoritmo SKkeeper
- **Soporte de mandíbula** — opción para mapear el hueso de mandíbula a `Jaw` o fusionarlo con `Head`
- **Smart Bake (Rasterize)** — bake de materiales integrado directo al proceso de conversión

---

## 🚀 Uso básico

1. Presiona **🧠 1. Smart Auto-Detect** — detecta armatures, identifica el tipo de rig y carga todos los mappings automáticamente
2. *(Opcional)* Revisa o ajusta en **Advanced Mapping**
3. Presiona **🚀 2. Convert to GTA SA**

---

## 📋 Perfiles de rig soportados (detección automática)

| Perfil | Prefijo / Característica |
|---|---|
| Mixamo | `mixamorig:` |
| Mixamo Clean | `Hips`, `Spine`, sin prefijo |
| ValveBiped | `ValveBiped.Bip01_` |
| Source / SFM | `bip_`, `Jaw`, `Tongue` |
| Valve L4D | `ValveBiped.hlp_` (helper bones) |
| Rigify | `DEF-` |
| AccuRig / CC | `CC_Base_` |
| AvatarSDK | nombres simples, sin prefijo |
| MMD | nombres en japonés (腰, 上半身...) |
| GoldSrc (HL1/CS 1.6) | `Bip01 ` con espacios |
| DAZ Studio | `thighbend`, `lcollar`, camelCase |

Si ningún perfil coincide, el detector heurístico toma el control y mapea directamente por nombre de hueso.

---

## 🎭 Mantener Shapekeys

El addon incluye la opción **"Mantener Shapekeys"** que preserva los shapekeys (blend shapes/morph targets) al aplicar modificadores durante la conversión.

### ¿Cómo funciona?
Utiliza el algoritmo **SKkeeper** para:
1. Crear copias temporales de la malla para cada shapekey
2. Aplicar modificadores a cada copia de forma individual
3. Transferir los shapekeys procesados de vuelta a la malla final
4. Preservar drivers y animaciones de shapekeys

### ¿Cuándo usar esta opción?
- Tu modelo tiene **expresiones faciales** en shapekeys
- Tienes **correcciones de forma** para poses específicas
- Necesitas mantener **morph targets** para animación

### Limitaciones
- No funciona con modificadores que cambian el conteo de vértices de forma impredecible (Decimate, Weld con thresholds altos)
- Requiere que todos los shapekeys tengan el mismo número de vértices después de aplicar modificadores

---

## ⚠️ Regla de orden de mappings

Los constraints se aplican **de arriba hacia abajo** — el último en la lista "gana" la posición final del hueso target. El addon ordena automáticamente, pero si ajustas a mano:

1. **Twist bones** — primero
2. **Jinglebones / accesorios** — segundo
3. **Huesos duplicados** (Spine2 → Spine1, etc.) — tercero
4. **Huesos principales** — al final (Pelvis → Spine → Spine1 → Neck → Head)

---

## 📚 Créditos

- **Desarrollador**: Yoshi Maincra
- **Beta testers**: LenX, NyxxyGirl
- **Algoritmo SKkeeper**: Johannes Rauch ([GitHub](https://github.com/smokejohn/SKkeeper))

### Agradecimientos especiales
- **Johannes Rauch** por el algoritmo SKkeeper (preservación de shapekeys)
- **GTA SA Modding Community**
- **Todos los suscriptores y usuarios del addon**

**Versión**: 1.3 · **Compatibilidad**: Blender 5.0+

Para bugs, sugerencias o tutoriales del addon, suscríbete al canal de YouTube 👉 **[Yoshi Maincra](https://www.youtube.com/@YoshiMaincra)**

