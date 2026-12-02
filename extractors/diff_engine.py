"""Diff Engine — Compare two extractions to detect changes."""
import json
import os
import logging
from datetime import datetime, timezone


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

log = logging.getLogger("diff_engine")


def diff_extractions(old_path: str, new_path: str) -> dict:
    """Compare two extraction JSONs. Returns structured diff."""
    with open(old_path, "r", encoding="utf-8") as f:
        old = json.load(f)
    with open(new_path, "r", encoding="utf-8") as f:
        new = json.load(f)

    result = {
        "old_file": os.path.basename(old_path),
        "new_file": os.path.basename(new_path),
        "old_timestamp": old.get("extraction", {}).get("timestamp", ""),
        "new_timestamp": new.get("extraction", {}).get("timestamp", ""),
        "page": new.get("page", {}).get("name", ""),
        "screens": _diff_screens(old, new),
        "texts": _diff_texts(old, new),
        "connections": _diff_connections(old, new),
        "summary_delta": _diff_summary(old, new),
    }
    result["has_changes"] = (
        result["screens"]["added"] or result["screens"]["removed"] or
        result["texts"]["changed"] or result["texts"]["added"] or result["texts"]["removed"] or
        result["connections"]["added"] or result["connections"]["removed"]
    )
    return result


def _diff_screens(old, new):
    """Compare screens between extractions."""
    old_screens = {s["id"]: s for s in old.get("rtm_context", {}).get("screens", [])}
    new_screens = {s["id"]: s for s in new.get("rtm_context", {}).get("screens", [])}

    old_ids = set(old_screens.keys())
    new_ids = set(new_screens.keys())

    added = [new_screens[sid] for sid in (new_ids - old_ids)]
    removed = [old_screens[sid] for sid in (old_ids - new_ids)]

    renamed = []
    for sid in (old_ids & new_ids):
        if old_screens[sid]["name"] != new_screens[sid]["name"]:
            renamed.append({
                "id": sid,
                "old_name": old_screens[sid]["name"],
                "new_name": new_screens[sid]["name"],
            })

    return {
        "added": added,
        "removed": removed,
        "renamed": renamed,
        "old_count": len(old_ids),
        "new_count": len(new_ids),
    }


def _diff_texts(old, new):
    """Compare texts between extractions."""
    def _text_key(t):
        return (t.get("id", ""), t.get("value", ""))

    def _text_map(data):
        result = {}
        for t in data.get("texts", []):
            tid = t.get("id", "")
            if tid:
                result[tid] = t
        return result

    old_texts = _text_map(old)
    new_texts = _text_map(new)

    old_ids = set(old_texts.keys())
    new_ids = set(new_texts.keys())

    added = [new_texts[tid] for tid in (new_ids - old_ids)]
    removed = [old_texts[tid] for tid in (old_ids - new_ids)]

    changed = []
    for tid in (old_ids & new_ids):
        ov = old_texts[tid].get("value", "")
        nv = new_texts[tid].get("value", "")
        if ov != nv:
            changed.append({
                "id": tid,
                "old_value": ov,
                "new_value": nv,
                "classification": new_texts[tid].get("classification", ""),
            })

    return {
        "added": added[:50],  # Cap at 50 for display
        "removed": removed[:50],
        "changed": changed,
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
    }


def _diff_connections(old, new):
    """Compare connections between extractions."""
    def _conn_set(data):
        conns = set()
        for fid, clist in data.get("connections_map", {}).items():
            for c in clist:
                dest = c.get("destination", {}).get("frameId", "")
                conns.add((fid, dest, c.get("action", "")))
        return conns

    old_conns = _conn_set(old)
    new_conns = _conn_set(new)

    added = [{"from": c[0], "to": c[1], "action": c[2]} for c in (new_conns - old_conns)]
    removed = [{"from": c[0], "to": c[1], "action": c[2]} for c in (old_conns - new_conns)]

    return {
        "added": added[:30],
        "removed": removed[:30],
        "added_count": len(new_conns - old_conns),
        "removed_count": len(old_conns - new_conns),
        "old_count": len(old_conns),
        "new_count": len(new_conns),
    }


def _diff_summary(old, new):
    """Compare summary numbers."""
    os_ = old.get("summary", {})
    ns = new.get("summary", {})
    delta = {}
    for key in ["total_frames", "total_screens", "total_texts", "total_connections", "total_components"]:
        ov = os_.get(key, 0)
        nv = ns.get(key, 0)
        d = nv - ov
        if d != 0:
            delta[key] = {"old": ov, "new": nv, "delta": d, "direction": "+" if d > 0 else ""}
    return delta


def diff_manifests(old_dir: str, new_dir: str) -> dict:
    """Compare two manifest files to get high-level changes."""
    old_m = _load_json(os.path.join(old_dir, "_manifest.json"))
    new_m = _load_json(os.path.join(new_dir, "_manifest.json"))

    old_pages = {p["name"]: p for p in old_m.get("pages", [])}
    new_pages = {p["name"]: p for p in new_m.get("pages", [])}

    added = [p for name, p in new_pages.items() if name not in old_pages]
    removed = [p for name, p in old_pages.items() if name not in new_pages]

    changed = []
    for name in set(old_pages.keys()) & set(new_pages.keys()):
        op, np = old_pages[name], new_pages[name]
        deltas = {}
        for key in ["frames", "texts", "connections"]:
            d = np.get(key, 0) - op.get(key, 0)
            if d != 0:
                deltas[key] = d
        if deltas:
            changed.append({"name": name, "deltas": deltas})

    return {
        "old_date": old_m.get("extraction_date", ""),
        "new_date": new_m.get("extraction_date", ""),
        "pages_added": added,
        "pages_removed": removed,
        "pages_changed": changed,
        "has_changes": bool(added or removed or changed),
    }


def format_diff_report(diff: dict) -> str:
    """Format a page diff as readable text for the log/display."""
    lines = []
    lines.append(f"=== DIFF: {diff['page']} ===")
    lines.append(f"  Old: {diff['old_timestamp'][:19]}")
    lines.append(f"  New: {diff['new_timestamp'][:19]}")

    s = diff["screens"]
    if s["added"] or s["removed"] or s["renamed"]:
        lines.append(f"\n  TELAS: {s['old_count']} -> {s['new_count']}")
        for sc in s["added"][:10]:
            lines.append(f"    + {sc['name']} ({sc['width']}x{sc['height']})")
        for sc in s["removed"][:10]:
            lines.append(f"    - {sc['name']} ({sc['width']}x{sc['height']})")
        for sc in s["renamed"][:10]:
            lines.append(f"    ~ {sc['old_name']} -> {sc['new_name']}")

    t = diff["texts"]
    if t["changed"] or t["added_count"] or t["removed_count"]:
        lines.append(f"\n  TEXTOS: +{t['added_count']} -{t['removed_count']} ~{t['changed_count']}")
        for tc in t["changed"][:10]:
            lines.append(f"    ~ [{tc['classification']}] '{tc['old_value'][:40]}' -> '{tc['new_value'][:40]}'")

    c = diff["connections"]
    if c["added_count"] or c["removed_count"]:
        lines.append(f"\n  CONNECTIONS: +{c['added_count']} -{c['removed_count']}")

    sd = diff["summary_delta"]
    if sd:
        lines.append(f"\n  RESUMO:")
        for k, v in sd.items():
            lines.append(f"    {k}: {v['old']} -> {v['new']} ({v['direction']}{v['delta']})")

    if not diff["has_changes"]:
        lines.append("\n  Nenhuma mudanca detectada.")

    return "\n".join(lines)
