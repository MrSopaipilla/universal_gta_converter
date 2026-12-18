"""
Bone sorting utilities for Universal GTA SA Converter.
Sorts bone mappings to ensure correct constraint evaluation precedence in Blender.
"""

def sort_bone_mappings_in_place(settings):
    """Sorts settings.bone_mappings in place.
    
    Order:
    1. Twist bones (Category 0)
    2. Jingle / Accessory bones (Category 1)
    3. Secondary / Duplicate / Consolidated bones (Category 2)
    4. Main / Primary bones (Category 3)
    5. Disabled / Empty mappings (Category 4)

    Within each category, mappings follow the official GTA SA bone
    hierarchy (parents before children) for readability.
    """
    if not hasattr(settings, "bone_mappings") or len(settings.bone_mappings) == 0:
        return

    # 1. Convert CollectionProperty items to a list of dicts for sorting
    mappings = []
    for i, m in enumerate(settings.bone_mappings):
        mappings.append({
            "source_bone": m.source_bone,
            "target_bone": m.target_bone,
            "enabled": m.enabled,
            "detection_method": m.detection_method,
            "confidence": m.confidence,
            "is_consolidated": m.is_consolidated,
            "orig_index": i
        })

    # 2. Group enabled mappings by target bone to identify duplicate mappings
    target_to_mappings = {}
    for item in mappings:
        if item["enabled"] and item["source_bone"] and item["target_bone"]:
            target_to_mappings.setdefault(item["target_bone"], []).append(item)

    # 3. Classify and score each mapping to identify the "Main" bone for each target
    main_bones = {}
    for target, group in target_to_mappings.items():
        # Filter out obvious twist/jingle bones from main bone candidates
        candidates = []
        for item in group:
            src = item["source_bone"].lower()
            is_twist = "twist" in src or "roll" in src
            is_jingle = any(k in src for k in (
                "breast", "pectoral", "pec", "hair", "skirt", "tail", "wing",
                "jiggle", "jingle", "cloth", "cape", "ribbon", "ponytail", "dress", "accessory"
            ))
            if not is_twist and not is_jingle:
                candidates.append(item)
        
        # If all mapped bones are twist/jingle, use all of them as candidates
        if not candidates:
            candidates = group

        if not candidates:
            continue

        # Score candidates to find the primary bone
        best_candidate = None
        best_score = -999.0

        for item in candidates:
            src = item["source_bone"].lower()
            method = item["detection_method"]
            score = item["confidence"] * 10.0

            # Method bonuses
            if method == "Manual":
                score += 5.0
            elif "Auto-Detect" in method or "Heuristic" in method:
                score += 4.0
            elif method == "Loaded":
                score += 3.0
            elif method == "Merge":
                score -= 2.0
            elif "Consolidate" in method:
                score -= 3.0

            # Target-specific name heuristic scoring
            tgt_clean = target.strip()
            if tgt_clean == "Pelvis":
                if src == "hip":
                    score += 10.0
                elif src == "pelvis":
                    score += 5.0
                elif "pelvis" in src:
                    score += 3.0
                if "butt" in src:
                    score -= 5.0
            elif tgt_clean == "Spine":
                if "lower" in src:
                    score += 8.0
                if "upper" in src:
                    score -= 5.0
                if src == "abdomenlower":
                    score += 10.0
                if src == "abdomenupper":
                    score -= 2.0
            elif tgt_clean == "Spine1":
                if "lower" in src:
                    score += 5.0
                if "upper" in src:
                    score -= 2.0
                if src == "chestlower":
                    score += 10.0
                if src == "chestupper":
                    score -= 2.0
                if "spine2" in src:
                    score += 10.0
                if src in ("spine", "spine4", "spine1"):
                    score -= 5.0
            elif tgt_clean == "Neck":
                if "lower" in src:
                    score += 5.0
                if "upper" in src:
                    score -= 2.0
                if src == "necklower":
                    score += 10.0
                if src == "neckupper":
                    score -= 2.0
            elif tgt_clean == "Head":
                if "head" in src and "hair" not in src:
                    score += 10.0
                if "hair" in src:
                    score -= 5.0
                if "eye" in src:
                    score -= 5.0
            elif tgt_clean in ("L UpperArm", "R UpperArm"):
                if "bend" in src:
                    score += 10.0
                if "twist" in src:
                    score -= 10.0
                if src in ("lshldrbend", "rshldrbend"):
                    score += 12.0
                if src in ("lshldrtwist", "rshldrtwist"):
                    score -= 5.0
            elif tgt_clean in ("L ForeArm", "R ForeArm"):
                if "bend" in src:
                    score += 10.0
                if "twist" in src:
                    score -= 10.0
            elif tgt_clean in ("L Thigh", "R Thigh"):
                if "bend" in src:
                    score += 10.0
                if "twist" in src:
                    score -= 10.0
            elif tgt_clean in ("L Hand", "R Hand"):
                if src.endswith("hand"):
                    score += 10.0
                if "thumb" in src:
                    score -= 5.0
            elif tgt_clean in ("L Toe0", "R Toe0"):
                if "metatarsals" in src:
                    score += 10.0
                if "bigtoe" in src:
                    score -= 2.0

            if score > best_score:
                best_score = score
                best_candidate = item

        if best_candidate:
            main_bones[target] = best_candidate["source_bone"]

    # 4. Assign Category to each item
    for item in mappings:
        if not item["enabled"] or not item["source_bone"] or not item["target_bone"]:
            item["category"] = 4
            continue

        src = item["source_bone"].lower()
        is_twist = "twist" in src or "roll" in src
        is_jingle = any(k in src for k in (
            "breast", "pectoral", "pec", "hair", "skirt", "tail", "wing",
            "jiggle", "jingle", "cloth", "cape", "ribbon", "ponytail", "dress", "accessory"
        ))

        if main_bones.get(item["target_bone"]) == item["source_bone"]:
            item["category"] = 3
        elif is_twist:
            item["category"] = 0
        elif is_jingle:
            item["category"] = 1
        else:
            item["category"] = 2

    # 5. Sort mappings list
    # Category order (0 to 4) first; within each category, parents before
    # children following the official GTA SA hierarchy, then original order.
    try:
        from ..gta_sa_bones import GTASABones
        hierarchy_index = {name: i for i, name in enumerate(GTASABones.OFFICIAL_BONES)}
    except Exception:
        hierarchy_index = {}
    fallback_index = len(hierarchy_index)

    def sort_key(item):
        return (
            item["category"],
            hierarchy_index.get(item["target_bone"], fallback_index),
            item["orig_index"],
        )

    mappings.sort(key=sort_key)

    # 6. Apply sorted order to the CollectionProperty using move operator
    # A standard bubble/insertion sort using .move() to reorder CollectionProperty.
    # Since CollectionProperty only supports move(from, to), we can reconstruct
    # the list order by mapping current indices to targets.
    for target_idx in range(len(mappings)):
        source_orig_index = mappings[target_idx]["orig_index"]
        # Find where this item currently is in settings.bone_mappings
        current_idx = -1
        for idx, m in enumerate(settings.bone_mappings):
            # Find matching item using target_bone and source_bone
            # (Note: we also check description/confidence to be completely sure if duplicates exist)
            if (m.source_bone == mappings[target_idx]["source_bone"] and 
                m.target_bone == mappings[target_idx]["target_bone"] and
                m.enabled == mappings[target_idx]["enabled"]):
                # If there are duplicates, check if we already moved it
                # Since we move items to their final target_idx, anything >= target_idx is unmoved
                if idx >= target_idx:
                    current_idx = idx
                    break
        
        if current_idx != -1 and current_idx != target_idx:
            settings.bone_mappings.move(current_idx, target_idx)
            
    print(f"[BONE_SORT] Sorted {len(settings.bone_mappings)} bone mappings by precedence.")
