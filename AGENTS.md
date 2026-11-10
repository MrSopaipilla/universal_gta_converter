# AGENTS.md

## Verification
- Syntax check: `for f in $(git ls-files '*.py'); do python -m py_compile "$f"; done`
- Headless Blender test (Blender 5.0 build available locally):
  `"/d/PROGRAMAS/blender-5.0.0-alpha+main.368a64f3869d-windows.amd64-release/blender.exe" -b --factory-startup --python-exit-code 1 --python <script.py>`
  The script must `sys.path.insert(0, <addons dir>)`, import `yoshimaincra_universal_gta_converter` and call `register()`.
  In background mode an operator that reports `{'ERROR'}` raises `RuntimeError`.

## Conventions
- Console output: no emojis; use level tags `[OK]`, `[WARN]`, `[ERROR]`, `[INFO]`, `[SKIP]`, `[STEP n]`.
- Registration is done only from the root `__init__.py` (`all_classes`); package `__init__.py` files are empty.
- GTA Finger/Finger01 are placed by `utils/finger_anchor.py` (midpoint of mapped middle/ring fingers), not by COPY_LOCATION constraints.
- Commits are local only; do not push.
