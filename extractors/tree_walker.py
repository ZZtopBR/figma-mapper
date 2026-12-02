"""Tree Walker — Single-pass extraction from cached Figma tree."""
import json
import os
import re
import logging
from datetime import datetime, timezone

from config import APP_VERSION

log = logging.getLogger("tree_walker")

# Semantic classification heuristics
BOILERPLATE = {"Termos de Uso", "Politica de Privacidade", "Voltar", "Pular",
               "Termos de uso", "Termos e Condições", "Terms of Use"}

BUTTON_PARENTS = {"button", "btn", "cta", "action", "fab", "chip"}
INPUT_PARENTS = {"input", "textfield", "text-field", "textarea", "search", "field"}
NAV_PARENTS = {"navbar", "nav-bar", "tabbar", "tab-bar", "bottomnav", "bottom-nav",
               "breadcrumb", "header", "topbar", "sidebar"}

# Screen detection: mobile screen dimensions
# Width: 340-450 (360 Android, 375/390/393 iPhone)
# Height: 680+ (no ceiling — scrollable screens can be 1500-3000+)
SCREEN_WIDTH_RANGE = (340, 450)
SCREEN_HEIGHT_MIN = 680

def spec_table():
    """Page name -> spec sections, from the "spec_mapping" key of mapper_config.json.

    Example: {"Sign-up": {"primary": ["2.1", "2.2"], "secondary": ["5.3"]}}
    Each page whose name contains a key gets that entry in rtm_context.spec_mapping,
    so the AI reading the JSON knows which spec sections to compare it with.
    Empty by default.
    """
    from config import load_config
    table = load_config().get("spec_mapping", {})
    return table if isinstance(table, dict) else {}



def is_screen(width, height):
    """Detect if a frame is a mobile screen based on dimensions.
    Width must be mobile range. Height must be at least 680 (no ceiling for scrollable)."""
    return (SCREEN_WIDTH_RANGE[0] <= width <= SCREEN_WIDTH_RANGE[1] and
            height >= SCREEN_HEIGHT_MIN)


def classify_text(node, parent_chain):
    """Classify a TEXT node semantically based on style and context."""
    value = node.get("characters", "").strip()
    if not value:
        return None

    style = node.get("style", {})
    font_size = style.get("fontSize", 14)
    font_weight = style.get("fontWeight", 400)
    opacity = node.get("opacity", 1.0)

    # Check parent names for context
    parent_names = " ".join(p.get("name", "").lower() for p in parent_chain)

    is_boilerplate = value in BOILERPLATE

    # Classification rules
    if any(kw in parent_names for kw in NAV_PARENTS):
        cls = "NAVIGATION"
    elif any(kw in parent_names for kw in BUTTON_PARENTS) or (
        font_weight >= 600 and font_size <= 16 and len(value.split()) <= 5
    ):
        cls = "BUTTON"
    elif font_weight >= 600 and font_size >= 18:
        cls = "LABEL"
    elif opacity < 0.6 or any(kw in parent_names for kw in INPUT_PARENTS):
        cls = "PLACEHOLDER"
    elif re.search(r'(obrigat|inv[aá]lid|erro|required|falha|incorret)', value, re.I):
        cls = "VALIDATION"
    else:
        cls = "TEXT"

    fills = node.get("fills", [])
    color = None
    if fills and fills[0].get("type") == "SOLID":
        c = fills[0].get("color", {})
        r, g, b = int(c.get("r", 0) * 255), int(c.get("g", 0) * 255), int(c.get("b", 0) * 255)
        color = f"#{r:02x}{g:02x}{b:02x}"
        if r > 200 and g < 100 and b < 100:
            cls = "VALIDATION"

    return {
        "id": node.get("id", ""),
        "value": value,
        "classification": cls,
        "is_boilerplate": is_boilerplate,
        "style": {
            "fontFamily": style.get("fontFamily", ""),
            "fontSize": font_size,
            "fontWeight": font_weight,
            "lineHeight": style.get("lineHeightPx", 0),
            "color": color,
        },
        "position": {
            "x": round(node.get("absoluteBoundingBox", {}).get("x", 0)),
            "y": round(node.get("absoluteBoundingBox", {}).get("y", 0)),
        },
    }


def extract_connections(node):
    """Extract interactions (connections) from a node."""
    connections = []
    interactions = node.get("interactions", [])
    for interaction in interactions:
        if not interaction or not isinstance(interaction, dict):
            continue
        trigger = interaction.get("trigger", {})
        actions = interaction.get("actions", []) if "actions" in interaction else [interaction]
        for action in actions:
            if not action or not isinstance(action, dict):
                continue
            inner = action.get("action", {}) or {}
            action_type = action.get("type", inner.get("type", ""))
            nav = action.get("navigation", inner.get("navigation", ""))
            dest_id = action.get("destinationId", inner.get("destinationId"))
            transition = action.get("transition", inner.get("transition", {}))

            if nav in ("NAVIGATE", "OVERLAY", "SWAP", "SCROLL_TO") or action_type in ("NAVIGATE", "OVERLAY"):
                conn = {
                    "trigger": trigger.get("type", "ON_CLICK") if isinstance(trigger, dict) else str(trigger),
                    "action": nav or action_type,
                    "destination": {
                        "frameId": dest_id,
                        "frameName": None,
                    },
                }
                if transition:
                    conn["transition"] = {
                        "type": transition.get("type", ""),
                        "duration": transition.get("duration", 0),
                    }
                connections.append(conn)
    return connections


def extract_frame(node, parent_chain):
    """Extract all data from a FRAME node."""
    bbox = node.get("absoluteBoundingBox", {})
    frame = {
        "id": node.get("id", ""),
        "name": node.get("name", ""),
        "type": node.get("type", "FRAME"),
        "dimensions": {
            "width": round(bbox.get("width", 0)),
            "height": round(bbox.get("height", 0)),
        },
    }

    # Auto-layout
    layout_mode = node.get("layoutMode")
    if layout_mode:
        frame["auto_layout"] = {
            "mode": layout_mode,
            "padding": node.get("paddingTop", 0),
            "spacing": node.get("itemSpacing", 0),
            "align": node.get("primaryAxisAlignItems", ""),
            "counter_align": node.get("counterAxisAlignItems", ""),
        }

    # Fills, strokes, effects
    frame["fills"] = []
    for fill in node.get("fills", []):
        if fill.get("visible", True):
            f = {"type": fill.get("type", "SOLID")}
            if fill.get("type") == "SOLID" and "color" in fill:
                c = fill["color"]
                r, g, b = int(c.get("r", 0)*255), int(c.get("g", 0)*255), int(c.get("b", 0)*255)
                f["color"] = f"#{r:02x}{g:02x}{b:02x}"
                f["opacity"] = round(fill.get("opacity", c.get("a", 1)), 2)
            frame["fills"].append(f)

    frame["strokes"] = [{"type": s.get("type", ""), "weight": node.get("strokeWeight", 1)}
                        for s in node.get("strokes", []) if s.get("visible", True)]

    frame["effects"] = [{"type": e.get("type", ""), "radius": e.get("radius", 0)}
                        for e in node.get("effects", []) if e.get("visible", True)]

    # Screen detection
    w = frame["dimensions"]["width"]
    h = frame["dimensions"]["height"]
    frame["is_screen"] = is_screen(w, h)

    # Corner radius
    cr = node.get("cornerRadius")
    if cr:
        frame["corner_radius"] = cr

    # Constraints
    constraints = node.get("constraints")
    if constraints:
        frame["constraints"] = constraints

    return frame


def extract_component_info(node):
    """Extract component/instance information."""
    info = {
        "id": node.get("id", ""),
        "name": node.get("name", ""),
        "type": node.get("type", ""),
    }
    if node.get("type") == "INSTANCE":
        info["mainComponentId"] = node.get("componentId", "")
    comp_props = node.get("componentProperties", {})
    if comp_props:
        info["properties"] = {}
        for key, val in comp_props.items():
            info["properties"][key] = {
                "type": val.get("type", ""),
                "value": val.get("value", ""),
            }
    overrides = node.get("overrides", [])
    if overrides:
        info["overrides"] = overrides
    return info


def walk_page(page_node, progress_cb=None):
    """Walk a page node and extract everything."""
    result = {
        "texts": [],
        "texts_by_screen": {},
        "connections": {},
        "frames": [],
        "components": [],
        "frame_count": 0,
        "screen_count": 0,
    }
    total_nodes = _count_nodes(page_node)
    processed = [0]

    def _walk(node, parent_chain, depth=0, current_screen_id=None):
        if not node or not isinstance(node, dict):
            return
        processed[0] += 1
        if progress_cb and processed[0] % 500 == 0:
            pct = min(99, int(processed[0] / max(1, total_nodes) * 100))
            progress_cb(pct, processed[0], total_nodes)

        try:
            ntype = node.get("type", "")

            # Text extraction
            if ntype == "TEXT":
                text_data = classify_text(node, parent_chain)
                if text_data:
                    result["texts"].append(text_data)
                    if current_screen_id and current_screen_id in result["texts_by_screen"]:
                        result["texts_by_screen"][current_screen_id].append(text_data)

            # Frame extraction
            if ntype == "FRAME":
                frame_data = extract_frame(node, parent_chain)
                result["frames"].append(frame_data)
                result["frame_count"] += 1
                if frame_data.get("is_screen"):
                    result["screen_count"] += 1
                    if current_screen_id is None:
                        current_screen_id = node.get("id", "")
                        result["texts_by_screen"][current_screen_id] = []

                conns = extract_connections(node)
                if conns:
                    result["connections"][node.get("id", "")] = conns

            # Component info
            if ntype in ("COMPONENT", "COMPONENT_SET", "INSTANCE"):
                comp_data = extract_component_info(node)
                result["components"].append(comp_data)

                conns = extract_connections(node)
                if conns:
                    result["connections"][node.get("id", "")] = conns
        except Exception as e:
            log.warning(f"Node {node.get('id','?')} error: {e}")

        # Recurse into children
        new_chain = parent_chain + [node]
        for child in node.get("children", []):
            _walk(child, new_chain, depth + 1, current_screen_id)

    _walk(page_node, [], 0)
    if progress_cb:
        progress_cb(100, total_nodes, total_nodes)
    return result


def _count_nodes(node):
    """Count total nodes for progress estimation."""
    count = 1
    for child in node.get("children", []):
        count += _count_nodes(child)
    return count


def build_page_json(file_meta, page_node, page_result, spec_mapping_table=None):
    """Build the final JSON structure for a page.

    spec_mapping_table: page name -> spec sections; defaults to spec_table() (from the config)."""
    classifications = {}
    for t in page_result["texts"]:
        cls = t["classification"]
        classifications[cls] = classifications.get(cls, 0) + 1

    screens = [f for f in page_result["frames"] if f.get("is_screen")]
    page_name = page_node.get("name", "")

    # Find RTM spec mapping for this page
    spec_mapping = {}
    table = spec_table() if spec_mapping_table is None else spec_mapping_table
    for key, mapping in table.items():
        if key.lower() in page_name.lower():
            spec_mapping = mapping
            break

    return {
        "file": {
            "key": file_meta.get("key", ""),
            "name": file_meta.get("name", ""),
            "lastModified": file_meta.get("lastModified", ""),
            "version": file_meta.get("version", ""),
        },
        "page": {
            "id": page_node.get("id", ""),
            "name": page_name,
            "totalFrames": page_result["frame_count"],
            "totalScreens": len(screens),
        },
        "extraction": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "mapper_version": APP_VERSION,
        },
        "rtm_context": {
            "purpose": "Full extraction of this Figma page. Compare it with the spec sections listed in spec_mapping (requirements traceability).",
            "spec_mapping": spec_mapping,
            "analysis_instructions": {
                "compare": [
                    "Form fields: every input/placeholder must have a match in the spec",
                    "Choice options: lists, radio buttons, checkboxes; compare item by item",
                    "Navigation flow: the sequence of screens (connections) must follow the spec",
                    "Screen states: error, success, loading, empty",
                    "Labels and texts: wording consistent with the spec",
                    "Validations: error messages and rules as the spec says",
                ],
                "severity_scale": {
                    "CRITICAL": "Behaviour differs from what the spec defines",
                    "HIGH": "Field, option or state missing or extra",
                    "MEDIUM": "Different label or wording, same behaviour",
                    "LOW": "Cosmetic difference with no functional impact",
                },
            },
            "screens": [{"id": s["id"], "name": s["name"],
                         "width": s["dimensions"]["width"],
                         "height": s["dimensions"]["height"]} for s in screens],
            "navigation_flow": {
                "total_connections": sum(len(v) for v in page_result["connections"].values()),
                "frames_with_connections": len(page_result["connections"]),
            },
            "fields_inventory": [t for t in page_result["texts"]
                                 if t["classification"] in ("PLACEHOLDER", "VALIDATION")
                                 and not t.get("is_boilerplate")],
            "boilerplate_filter": list(BOILERPLATE),
        },
        "texts": page_result["texts"],
        "texts_by_screen": page_result.get("texts_by_screen", {}),
        "connections_map": page_result["connections"],
        "frames": page_result["frames"],
        "components": page_result["components"],
        "summary": {
            "total_frames": page_result["frame_count"],
            "total_screens": len(screens),
            "total_texts": len(page_result["texts"]),
            "total_connections": sum(len(v) for v in page_result["connections"].values()),
            "total_components": len(page_result["components"]),
            "classifications": classifications,
        },
    }


def save_page_json(page_json, output_dir, page_name):
    """Save a page JSON to disk. Returns file path and size."""
    safe_name = re.sub(r'[^\w\s-]', '', page_name).strip().replace(' ', '_')
    if not safe_name:
        safe_name = f"page_{page_json['page']['id'].replace(':', '_')}"
    filepath = os.path.join(output_dir, f"{safe_name}.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(page_json, f, indent=2, ensure_ascii=False)
    size = os.path.getsize(filepath)
    log.info(f"Saved: {filepath} ({size / 1024:.1f} KB)")
    return filepath, size


def export_screen_images(api, file_key, page_json, output_dir, progress_cb=None):
    """Export screen PNGs via Figma REST API Image Export.
    Creates a subfolder {page_name}_screens/ with numbered PNGs.
    Updates page_json rtm_context with screens_dir and image filenames.
    Re-saves the JSON with image references.
    Returns dict {node_id: filename}."""
    screens = page_json.get("rtm_context", {}).get("screens", [])
    if not screens:
        log.info("No screens to export.")
        return []

    page_name = page_json.get("page", {}).get("name", "unknown")
    safe_page = re.sub(r'[^\w\s-]', '', page_name).strip().replace(' ', '_')
    if not safe_page:
        safe_page = "screens"
    screens_dir = os.path.join(output_dir, f"{safe_page}_screens")
    os.makedirs(screens_dir, exist_ok=True)

    node_ids = [s["id"] for s in screens]
    log.info(f"Exporting {len(node_ids)} screen images for '{page_name}'...")

    def api_progress(done, total):
        if progress_cb:
            pct = min(99, int(done / max(1, total) * 100))
            progress_cb(pct, done, total)

    images = api.export_images_sync(file_key, node_ids, progress_callback=api_progress)

    image_map = {}
    # Build name lookup from screens list
    id_to_screen = {s["id"]: s for s in screens}

    # Sort by screen name to get consistent numbering
    sorted_ids = sorted(images.keys(), key=lambda nid: id_to_screen.get(nid, {}).get("name", nid))

    for nid in sorted_ids:
        img_bytes = images[nid]
        screen = id_to_screen.get(nid, {})
        name = screen.get("name", nid)
        # Extract number prefix if exists (e.g., "LG.01" -> "LG01")
        num_match = re.match(r'^([A-Z]+)\.?(\d+)', name)
        if num_match:
            prefix = f"{num_match.group(1)}{num_match.group(2)}"
            rest = name[num_match.end():].strip(' —-_')
        else:
            prefix = nid.replace(':', '_')
            rest = name
        safe_rest = re.sub(r'[^\w\s-]', '', rest).strip().replace(' ', '_')[:60]
        filename = f"{prefix}_{safe_rest}.png" if safe_rest else f"{prefix}.png"

        filepath = os.path.join(screens_dir, filename)
        with open(filepath, "wb") as f:
            f.write(img_bytes)
        image_map[nid] = filename
        log.debug(f"  Saved: {filename} ({len(img_bytes) / 1024:.0f} KB)")

    if progress_cb:
        progress_cb(100, len(image_map), len(node_ids))
    log.info(f"Exported {len(image_map)}/{len(node_ids)} screen images to {screens_dir}")

    # Update page_json with image references
    screens_dir_name = os.path.basename(screens_dir)
    page_json["rtm_context"]["screens_dir"] = screens_dir_name
    for screen in page_json["rtm_context"]["screens"]:
        sid = screen["id"]
        if sid in image_map:
            screen["image"] = image_map[sid]

    # Re-save JSON with image references
    page_name = page_json.get("page", {}).get("name", "unknown")
    safe_name = re.sub(r'[^\w\s-]', '', page_name).strip().replace(' ', '_')
    if not safe_name:
        safe_name = "page"
    json_path = os.path.join(output_dir, f"{safe_name}.json")
    if os.path.exists(json_path):
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(page_json, f, indent=2, ensure_ascii=False)
        log.info(f"JSON updated with image references: {json_path}")

    return image_map


def save_manifest(file_meta, pages_info, output_dir):
    """Save _manifest.json with summary of all extracted pages."""
    manifest = {
        "file": file_meta,
        "extraction_date": datetime.now(timezone.utc).isoformat(),
        "mapper_version": APP_VERSION,
        "pages": pages_info,
        "totals": {
            "pages": len(pages_info),
            "frames": sum(p.get("frames", 0) for p in pages_info),
            "texts": sum(p.get("texts", 0) for p in pages_info),
            "connections": sum(p.get("connections", 0) for p in pages_info),
            "components": sum(p.get("components", 0) for p in pages_info),
            "size_bytes": sum(p.get("size_bytes", 0) for p in pages_info),
        },
    }
    filepath = os.path.join(output_dir, "_manifest.json")
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    log.info(f"Manifest saved: {filepath}")
    return filepath
