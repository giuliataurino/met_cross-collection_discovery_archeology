"""Text and image embeddings for ranking and checking links.

Text: BAAI/bge-small-en-v1.5, the model that did best on the Egyptian Art department's vector-space tests.
Images: CLIP (clip-ViT-B-32), which places pictures in one space, so an archive photograph and a Met object photograph
can be compared. Images are fetched small (IIIF 400 px from CONTENTdm, the Met's primaryImageSmall).
"""
from __future__ import annotations

import io
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import requests

TEXT_MODEL = "BAAI/bge-small-en-v1.5"
IMAGE_MODEL = "clip-ViT-B-32"
_models = {}


def model(name: str):
    if name not in _models:
        from sentence_transformers import SentenceTransformer
        _models[name] = SentenceTransformer(name)
    return _models[name]


def texts(xs: list[str]) -> np.ndarray:
    return model(TEXT_MODEL).encode([x[:1500] for x in xs], batch_size=128, normalize_embeddings=True,
                                    show_progress_bar=False, convert_to_numpy=True).astype(np.float32)


def _fetch(url: str):
    from PIL import Image
    try:
        r = requests.get(url, timeout=40, headers={"User-Agent": "met_cross-collection_discovery_archeology"})
        if not r.ok:
            return None
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        im.thumbnail((336, 336))
        return im
    except Exception:  # noqa: BLE001 - a missing image only removes one piece of evidence
        return None


def images(urls: list[str]) -> dict[str, np.ndarray]:
    """url -> unit vector, for the images that could be fetched."""
    out = {}
    urls = list(dict.fromkeys(u for u in urls if u))
    for s in range(0, len(urls), 256):
        part = urls[s:s + 256]
        with ThreadPoolExecutor(12) as ex:
            ims = list(ex.map(_fetch, part))
        ok = [(u, im) for u, im in zip(part, ims) if im is not None]
        if ok:
            v = model(IMAGE_MODEL).encode([im for _, im in ok], batch_size=64, normalize_embeddings=True,
                                          show_progress_bar=False, convert_to_numpy=True)
            out.update({u: x.astype(np.float32) for (u, _), x in zip(ok, v)})
        print(f"    images: {min(s + 256, len(urls))}/{len(urls)} fetched, {len(out)} embedded", file=sys.stderr, flush=True)
    return out
