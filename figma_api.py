"""Figma REST API client with batching and rate limiting."""
import asyncio
import json
import re
import time
from urllib.parse import urlparse

import httpx

from config import FIGMA_API_BASE, FIGMA_BATCH_SIZE, FIGMA_DEPTH, FIGMA_RATE_LIMIT


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class FigmaAPIError(Exception):
    """Custom error for Figma API failures."""
    pass


class FigmaAPI:
    """Async Figma REST API client."""

    def __init__(self, token: str):
        self.token = token
        self.headers = {"X-Figma-Token": token}
        self._request_times: list[float] = []
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                headers=self.headers,
                timeout=httpx.Timeout(30.0, connect=10.0),
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    async def _rate_limit(self):
        """Enforce rate limit: max FIGMA_RATE_LIMIT requests per minute."""
        now = time.time()
        self._request_times = [t for t in self._request_times if now - t < 60]
        if len(self._request_times) >= FIGMA_RATE_LIMIT:
            wait = 60 - (now - self._request_times[0]) + 0.5
            if wait > 0:
                await asyncio.sleep(wait)

    async def _get(self, url: str, params: dict | None = None) -> dict:
        """GET request with rate limiting and error handling."""
        await self._rate_limit()
        client = await self._get_client()
        self._request_times.append(time.time())
        try:
            resp = await client.get(url, params=params)
            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", "5"))
                await asyncio.sleep(retry_after)
                return await self._get(url, params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            raise FigmaAPIError(f"HTTP {e.response.status_code}: {e.response.text[:200]}")
        except httpx.RequestError as e:
            raise FigmaAPIError(f"Request failed: {e}")

    @staticmethod
    def extract_file_key(url_or_key: str) -> str:
        """Extract file key from Figma URL or return as-is if already a key."""
        if "/" in url_or_key:
            parsed = urlparse(url_or_key)
            parts = parsed.path.strip("/").split("/")
            for i, part in enumerate(parts):
                if part in ("file", "design", "proto", "board") and i + 1 < len(parts):
                    return parts[i + 1]
            if len(parts) >= 2:
                return parts[1]
        return url_or_key

    async def validate_token(self) -> dict:
        """Validate token via GET /v1/me. Returns user info."""
        data = await self._get(f"{FIGMA_API_BASE}/me")
        return data

    async def get_file(self, file_key: str) -> dict:
        """Get full file tree (no depth limit)."""
        data = await self._get(f"{FIGMA_API_BASE}/files/{file_key}")
        return data

    async def get_file_pages(self, file_key: str) -> list[dict]:
        """Extract page list with child counts from file metadata."""
        data = await self.get_file(file_key)
        document = data.get("document", {})
        pages = []
        for child in document.get("children", []):
            page = {
                "id": child["id"],
                "name": child["name"],
                "type": child.get("type", "CANVAS"),
                "child_count": len(child.get("children", [])),
                "children": [],
            }
            for section in child.get("children", []):
                page["children"].append({
                    "id": section["id"],
                    "name": section["name"],
                    "type": section.get("type", "FRAME"),
                    "child_count": len(section.get("children", [])),
                })
            pages.append(page)
        return pages

    async def get_nodes(self, file_key: str, node_ids: list[str],
                        depth: int = FIGMA_DEPTH) -> dict:
        """Get detailed node data for specific node IDs."""
        ids_str = ",".join(node_ids)
        data = await self._get(
            f"{FIGMA_API_BASE}/files/{file_key}/nodes",
            params={"ids": ids_str, "depth": depth},
        )
        return data.get("nodes", {})

    async def get_nodes_batched(self, file_key: str, node_ids: list[str],
                                depth: int = FIGMA_DEPTH,
                                batch_size: int = FIGMA_BATCH_SIZE,
                                progress_callback=None) -> dict:
        """Get nodes in batches respecting rate limits."""
        all_nodes = {}
        total = len(node_ids)
        for i in range(0, total, batch_size):
            batch = node_ids[i:i + batch_size]
            batch_num = i // batch_size + 1
            total_batches = (total + batch_size - 1) // batch_size
            nodes = await self.get_nodes(file_key, batch, depth)
            all_nodes.update(nodes)
            if progress_callback:
                progress_callback(batch_num, total_batches, len(batch), len(all_nodes))
        return all_nodes

    async def get_styles(self, file_key: str) -> dict:
        """Get published styles."""
        try:
            data = await self._get(f"{FIGMA_API_BASE}/files/{file_key}/styles")
            return data
        except FigmaAPIError:
            return {"meta": {"styles": []}}

    async def get_components(self, file_key: str) -> dict:
        """Get published components."""
        try:
            data = await self._get(f"{FIGMA_API_BASE}/files/{file_key}/components")
            return data
        except FigmaAPIError:
            return {"meta": {"components": []}}

    async def get_variables(self, file_key: str) -> dict:
        """Get local variables (requires Pro/Enterprise plan)."""
        try:
            data = await self._get(f"{FIGMA_API_BASE}/files/{file_key}/variables/local")
            return data
        except FigmaAPIError:
            return {"meta": {"variables": {}, "variableCollections": {}}}



    # ---- Image Export ----

    def export_images_sync(self, file_key: str, node_ids: list[str],
                           fmt: str = "png", scale: float = 1,
                           progress_callback=None) -> dict[str, bytes]:
        """Export screen images via Figma REST API.
        Returns {node_id: image_bytes}. Batches requests in groups of 50."""
        import logging
        log = logging.getLogger("figma_api")
        all_images: dict[str, bytes] = {}
        batch_size = 50
        total = len(node_ids)

        with httpx.Client(headers=self.headers, timeout=60.0) as client:
            for i in range(0, total, batch_size):
                batch = node_ids[i:i + batch_size]
                ids_str = ",".join(batch)
                log.info(f"Requesting images batch {i // batch_size + 1} ({len(batch)} screens)...")

                resp = client.get(
                    f"{FIGMA_API_BASE}/images/{file_key}",
                    params={"ids": ids_str, "format": fmt, "scale": scale},
                )
                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", "10"))
                    log.warning(f"Rate limited. Waiting {retry_after}s...")
                    time.sleep(retry_after)
                    resp = client.get(
                        f"{FIGMA_API_BASE}/images/{file_key}",
                        params={"ids": ids_str, "format": fmt, "scale": scale},
                    )
                resp.raise_for_status()
                data = resp.json()
                urls = data.get("images", {})

                for j, (nid, url) in enumerate(urls.items()):
                    if url:
                        try:
                            img_resp = client.get(url, timeout=30.0)
                            img_resp.raise_for_status()
                            all_images[nid] = img_resp.content
                        except Exception as e:
                            log.warning(f"Failed to download image for {nid}: {e}")
                    if progress_callback:
                        done = len(all_images)
                        progress_callback(done, total)

        log.info(f"Exported {len(all_images)}/{total} images")
        return all_images

    # ---- Sync wrappers for QThreads ----

    @staticmethod
    def _count_frames(node) -> int:
        """Recursively count FRAME-type descendants only.
        Excludes COMPONENT, COMPONENT_SET, INSTANCE, GROUP, SECTION
        (those are UI elements or containers, not screens)."""
        count = 0
        for child in node.get("children", []):
            if child.get("type") == "FRAME":
                count += 1
            # Always recurse into children regardless of type
            # (screens can be inside GROUPs, SECTIONs, etc.)
            count += FigmaAPI._count_frames(child)
        return count

    def validate_token_sync(self) -> dict:
        """Sync: validate token via GET /v1/me."""
        with httpx.Client(headers=self.headers, timeout=15.0) as client:
            resp = client.get(f"{FIGMA_API_BASE}/me")
            resp.raise_for_status()
            return resp.json()

    def check_version_sync(self, file_key: str) -> dict:
        """Sync: lightweight call to get file version without full tree."""
        with httpx.Client(headers=self.headers, timeout=15.0) as client:
            resp = client.get(
                f"{FIGMA_API_BASE}/files/{file_key}",
                params={"depth": 1},
            )
            resp.raise_for_status()
            data = resp.json()
        return {
            "version": data.get("version", ""),
            "lastModified": data.get("lastModified", ""),
            "name": data.get("name", ""),
        }

    def get_file_full_sync(self, file_key: str) -> tuple:
        """Sync: fetch full tree with cache-first logic.
        Returns (data_dict, status_str) where status is 'cached', 'updated', or 'fresh'."""
        import json, os, logging
        log = logging.getLogger("figma_api")

        from config import APP_DIR
        cache_dir = os.path.join(APP_DIR, "_cache")
        os.makedirs(cache_dir, exist_ok=True)
        cache_path = os.path.join(cache_dir, f"{file_key}.json")
        meta_path = os.path.join(cache_dir, f"{file_key}_meta.json")

        # Check if cache exists
        if os.path.exists(cache_path) and os.path.exists(meta_path):
            cached_meta = _load_json(meta_path)
            cached_version = cached_meta.get("version", "")
            log.info(f"Cache found (v{cached_version[:8]}). Checking for updates...")

            # Lightweight version check
            try:
                current = self.check_version_sync(file_key)
                current_version = current.get("version", "")

                if current_version == cached_version:
                    log.info(f"No changes detected. Loading from cache...")
                    data = _load_json(cache_path)
                    cache_size = os.path.getsize(cache_path) / (1024 * 1024)
                    log.info(f"Cache loaded: {cache_size:.1f} MB (unchanged)")
                    return data, "cached"
                else:
                    log.info(f"File changed! v{cached_version[:8]} -> v{current_version[:8]}. Re-downloading...")
            except Exception as e:
                log.warning(f"Version check failed ({e}). Loading from cache...")
                data = _load_json(cache_path)
                return data, "cached"

        # Full download (fresh or updated)
        status = "updated" if os.path.exists(cache_path) else "fresh"
        log.info(f"Downloading full file tree for {file_key}...")
        with httpx.Client(headers=self.headers, timeout=120.0) as client:
            resp = client.get(f"{FIGMA_API_BASE}/files/{file_key}")
            resp.raise_for_status()
            data = resp.json()

        size_mb = len(resp.content) / (1024 * 1024)
        log.info(f"File tree received: {size_mb:.1f} MB")

        # Save cache + metadata
        try:
            with open(cache_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            meta = {
                "version": data.get("version", ""),
                "lastModified": data.get("lastModified", ""),
                "name": data.get("name", ""),
                "cached_at": __import__("datetime").datetime.now().isoformat(),
                "size_mb": round(size_mb, 1),
            }
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2, ensure_ascii=False)
            log.info(f"Cached: {cache_path} ({size_mb:.1f} MB)")
        except Exception as e:
            log.warning(f"Cache save failed: {e}")

        return data, status

    def get_file_pages_sync(self, file_key: str) -> tuple:
        """Sync: returns (file_meta, pages_list) with recursive frame counts."""
        import logging
        log = logging.getLogger("figma_api")

        data, cache_status = self.get_file_full_sync(file_key)
        log.info(f"Load status: {cache_status}")
        document = data.get("document", {})
        pages = []

        for child in document.get("children", []):
            # Page level: count direct children (sections/top-level frames)
            direct_children = child.get("children", [])
            page = {
                "id": child["id"],
                "name": child["name"],
                "type": child.get("type", "CANVAS"),
                "child_count": len(direct_children),
                "children": [],
            }
            # Section level: count direct FRAME children only (screens, not nested UI elements)
            total_screens = 0
            for section in direct_children:
                sec_screens = self._count_frames(section)
                page["children"].append({
                    "id": section["id"],
                    "name": section["name"],
                    "type": section.get("type", "FRAME"),
                    "child_count": sec_screens,
                })
                total_screens += sec_screens
            # Update page count to sum of section screen counts
            page["child_count"] = total_screens
            pages.append(page)
            log.debug(f"  Page '{child['name']}': {len(direct_children)} sections, {total_screens} screens")

        file_meta = {
            "name": data.get("name", "Unknown"),
            "version": data.get("version", ""),
            "lastModified": data.get("lastModified", ""),
        }

        total = sum(p["child_count"] for p in pages)
        log.info(f"Parsed {len(pages)} pages, {total} total frames")
        file_meta["cache_status"] = cache_status
        return file_meta, pages
