"""Multimodal embedding service using OpenCLIP ViT-B-32 with deterministic local fallback."""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image

from app.config import ENABLE_OPENCLIP, OPENCLIP_MODEL, OPENCLIP_PRETRAINED

logger = logging.getLogger(__name__)

_EMBED_DIM = 512

_COLOR_PALETTE: dict[str, tuple[int, int, int]] = {
    "black": (25, 25, 30),
    "charcoal": (45, 50, 58),
    "white": (240, 240, 245),
    "silver": (190, 198, 210),
    "grey": (130, 136, 145),
    "gray": (130, 136, 145),
    "blue": (40, 100, 200),
    "navy": (25, 55, 115),
    "teal": (20, 150, 155),
    "cyan": (35, 175, 210),
    "red": (200, 45, 50),
    "maroon": (125, 30, 45),
    "pink": (225, 115, 160),
    "green": (40, 145, 75),
    "yellow": (235, 195, 45),
    "gold": (210, 170, 55),
    "orange": (230, 115, 35),
    "brown": (125, 78, 45),
    "leather": (120, 72, 42),
    "purple": (130, 65, 180),
}


class MultimodalEmbedder:
    """Lazy-loading OpenCLIP ViT-B-32 embedder with deterministic fallback."""

    def __init__(self) -> None:
        self._initialized = False
        self._mode = "uninitialized"
        self._model = None
        self._preprocess = None
        self._tokenizer = None
        self._device = "cpu"

    def _ensure_loaded(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        if not ENABLE_OPENCLIP:
            self._mode = "local-fallback"
            logger.info("ENABLE_OPENCLIP=false; using local multimodal fallback embeddings.")
            return
        try:
            import os
            import socket
            import threading
            import open_clip  # type: ignore
            import torch

            self._device = "cuda" if torch.cuda.is_available() else "cpu"
            # Avoid multi-minute DNS/huggingface_hub retry hangs when running offline
            hf_base = os.getenv("HF_HOME") or os.path.expanduser("~/.cache/huggingface")
            hf_cache = os.path.join(hf_base, "hub")
            has_cached_clip = os.path.isdir(hf_cache) and any(
                "open_clip" in name.lower() or "clip" in name.lower()
                for name in os.listdir(hf_cache)
            )
            if not has_cached_clip:
                reachable = {"ok": False}

                def _probe() -> None:
                    try:
                        with socket.create_connection(("huggingface.co", 443), timeout=1.5):
                            reachable["ok"] = True
                    except OSError:
                        pass

                t = threading.Thread(target=_probe, daemon=True)
                t.start()
                t.join(timeout=2.0)
                if not reachable["ok"]:
                    raise RuntimeError("Offline and OpenCLIP weights not cached locally")

            model, _, preprocess = open_clip.create_model_and_transforms(
                OPENCLIP_MODEL,
                pretrained=OPENCLIP_PRETRAINED,
                device=self._device,
            )
            model.eval()
            self._model = model
            self._preprocess = preprocess
            self._tokenizer = open_clip.get_tokenizer(OPENCLIP_MODEL)
            self._mode = f"openclip-{OPENCLIP_MODEL}"
            logger.info("Loaded OpenCLIP %s (%s) on %s", OPENCLIP_MODEL, OPENCLIP_PRETRAINED, self._device)
        except Exception as exc:
            self._mode = "local-fallback"
            logger.warning("OpenCLIP unavailable (%s); using local multimodal fallback embeddings.", exc)

    @property
    def mode(self) -> str:
        if not self._initialized:
            return "uninitialized"
        return self._mode

    def embed_image(self, image_path: Path, hint_text: str = "") -> list[float]:
        """Generate a normalized 512-d embedding for an image."""
        self._ensure_loaded()
        if self._model is not None and self._preprocess is not None:
            try:
                import torch

                with Image.open(image_path) as img:
                    tensor = self._preprocess(img.convert("RGB")).unsqueeze(0).to(self._device)
                with torch.no_grad():
                    feat = self._model.encode_image(tensor)
                    feat = feat / feat.norm(dim=-1, keepdim=True)
                return feat.squeeze(0).cpu().numpy().astype(np.float32).tolist()
            except Exception as exc:
                logger.warning("OpenCLIP image encode failed (%s); falling back.", exc)

        return self._fallback_embed_image(image_path, hint_text=hint_text)

    def embed_text(self, text: str) -> list[float]:
        """Generate a normalized 512-d embedding for a text query."""
        self._ensure_loaded()
        if self._model is not None and self._tokenizer is not None:
            try:
                import torch

                tokens = self._tokenizer([text]).to(self._device)
                with torch.no_grad():
                    feat = self._model.encode_text(tokens)
                    feat = feat / feat.norm(dim=-1, keepdim=True)
                return feat.squeeze(0).cpu().numpy().astype(np.float32).tolist()
            except Exception as exc:
                logger.warning("OpenCLIP text encode failed (%s); falling back.", exc)

        return self._fallback_embed_text(text)

    def _fallback_embed_image(self, image_path: Path, hint_text: str = "") -> list[float]:
        """Create a deterministic 512-d vector combining color/spatial cues and semantic hint tokens."""
        vec = np.zeros(_EMBED_DIM, dtype=np.float32)

        # First 128 dims: coarse 4x4 RGB + global color histogram from center crop
        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
            w, h = rgb.size
            crop = rgb.crop((w // 6, h // 6, (5 * w) // 6, (5 * h) // 6))
            small = crop.resize((4, 4), Image.Resampling.BILINEAR)
            arr = np.asarray(small, dtype=np.float32) / 255.0  # (4, 4, 3) -> 48 vals
            vec[:48] = arr.flatten()

            # Center dominant RGB (dims 48..51) and color palette similarity (dims 64..84)
            mean_rgb = arr.mean(axis=(0, 1)) * 255.0
            vec[48:51] = mean_rgb / 255.0
            for idx, (_, ref_rgb) in enumerate(_COLOR_PALETTE.items()):
                if 64 + idx < 128:
                    dist = float(np.linalg.norm(mean_rgb - np.asarray(ref_rgb, dtype=np.float32)))
                    vec[64 + idx] = max(0.0, 1.0 - dist / 260.0)

        # Remaining 384 dims: hashed semantic n-grams from hint_text (aligns text & image queries in fallback mode)
        if hint_text:
            self._accumulate_text_features(vec, hint_text, weight=3.0)

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec = vec / norm
        return vec.tolist()

    def _fallback_embed_text(self, text: str) -> list[float]:
        vec = np.zeros(_EMBED_DIM, dtype=np.float32)
        lowered = (text or "").lower()

        # Activate color palette dimensions if color words appear in text
        for idx, (cname, _) in enumerate(_COLOR_PALETTE.items()):
            if cname in lowered and 64 + idx < 128:
                vec[64 + idx] = 1.0

        self._accumulate_text_features(vec, text, weight=3.0)
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec = vec / norm
        return vec.tolist()

    @staticmethod
    def _accumulate_text_features(vec: np.ndarray, text: str, weight: float = 1.0) -> None:
        stop = {
            "the", "and", "with", "near", "found", "lost", "campus", "item", "standard",
            "private", "redacted", "pending", "verification", "general", "exterior",
            "matches", "styling", "identifying", "marks", "are", "for", "from",
        }
        tokens = [t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if t not in stop]
        bigrams = [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
        for tok in tokens + bigrams:
            h = int(hashlib.sha256(tok.encode("utf-8")).hexdigest(), 16)
            slot = 128 + (h % (_EMBED_DIM - 128))
            sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
            vec[slot] += sign * weight


embedder = MultimodalEmbedder()
