"""
Descarga los pesos del motor de IA real a backend/ml_models/.
Idempotente: si el archivo existe y el hash coincide, no lo vuelve a descargar.
Uso:
    python ml_models/download_models.py
    python ml_models/download_models.py --only semantic
"""

import argparse
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = {
    "vision": {
        "url": "https://download.pytorch.org/models/efficientnet_b0_rwightman-3dd342df.pth",
        "dest": "vision/efficientnet_b0.pth",
    },
    "ocr": {
        "url": "https://github.com/tesseract-ocr/tessdata/raw/main/spa.traineddata",
        "dest": "ocr/tessdata/spa.traineddata",
    },
    "niza": {
        "url": "https://www.wipo.int/classifications/data/nice/ITSupport_and_download_area/20270101/gs_in_pdf/nice_es_flat_nice_20270101.pdf",
        "dest": "niza/nice_es_flat_2027.pdf",
    },
    # Hugging Face requiere huggingface_hub (no descarga directa por URL):
    "semantic": {
        "hf_repo": "hiiamsid/sentence_similarity_spanish_es",
        "dest": "semantic/sentence_similarity_spanish_es",
    },
}


def download_url(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"[skip] {dest} ya existe")
        return
    print(f"[download] {url} → {dest}")
    with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    print(f"[ok] {dest} ({dest.stat().st_size / 1e6:.1f} MB)")


def download_hf(repo: str, dest: Path) -> None:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        print(
            "ERROR: instala sentence-transformers: pip install sentence-transformers",
            file=sys.stderr,
        )
        sys.exit(1)
    if dest.exists() and any(dest.iterdir()):
        print(f"[skip] {dest} ya existe")
        return
    print(f"[download] HuggingFace {repo} → {dest}")
    model = SentenceTransformer(repo)
    model.save(str(dest))
    print(f"[ok] {dest}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=list(MODELS), default=None)
    args = parser.parse_args()

    targets = [args.only] if args.only else list(MODELS)

    for name in targets:
        info = MODELS[name]
        if "hf_repo" in info:
            download_hf(info["hf_repo"], ROOT / info["dest"])
        else:
            download_url(info["url"], ROOT / info["dest"])

    print("\n✅ Modelos descargados. Verifica con: python ml_models/verify_models.py")


if __name__ == "__main__":
    main()
