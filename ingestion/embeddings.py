"""Modèles d'embeddings open source (chargés une seule fois, mis en cache).

- Texte : modèle HuggingFace (BAAI/bge-m3 recommandé, multilingue, 1024 dim)
          via LlamaIndex `HuggingFaceEmbedding`.
- Images: CLIP ViT-B/32 (poids LAION-2B, 512 dim) via `open_clip`. L'encodeur
          texte de CLIP projette la requête dans le même espace que les images,
          ce qui permet la recherche texte -> image.
"""
from __future__ import annotations

from functools import lru_cache

import torch

from config import settings


def _device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"


@lru_cache(maxsize=1)
def get_text_embed_model():
    from huggingface_hub.constants import HF_HUB_CACHE
    from llama_index.embeddings.huggingface import HuggingFaceEmbedding

    return HuggingFaceEmbedding(
        model_name=settings.text_embed_model,
        cache_folder=HF_HUB_CACHE,  # cache HuggingFace standard
        device=_device(),
        normalize=True,
        embed_batch_size=8,
    )


@lru_cache(maxsize=1)
def _clip():
    import open_clip

    model, _, preprocess = open_clip.create_model_and_transforms(
        settings.clip_model, pretrained=settings.clip_pretrained, device=_device()
    )
    model.eval()
    tokenizer = open_clip.get_tokenizer(settings.clip_model)
    return model, preprocess, tokenizer


@torch.no_grad()
def clip_embed_images(paths: list[str]) -> list[list[float]]:
    from PIL import Image

    model, preprocess, _ = _clip()
    batch = torch.stack([preprocess(Image.open(p).convert("RGB")) for p in paths]).to(_device())
    feats = model.encode_image(batch)
    feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats.float().cpu().tolist()


@torch.no_grad()
def clip_embed_text(text: str) -> list[float]:
    model, _, tokenizer = _clip()
    feats = model.encode_text(tokenizer([text]).to(_device()))
    feats = feats / feats.norm(dim=-1, keepdim=True)
    return feats[0].float().cpu().tolist()
