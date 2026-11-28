"""Verifica que los pesos requeridos por RealAIEngine existan."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED = {
    "vision": ROOT / "vision/efficientnet_b0.pth",
    "semantic": ROOT / "semantic/sentence_similarity_spanish_es/model.safetensors",
    "ocr": ROOT / "ocr/tessdata/spa.traineddata",
    "niza": ROOT / "niza/nice_es_flat_2027.pdf",
}

missing = []
for name, path in REQUIRED.items():
    if path.exists():
        size = path.stat().st_size / 1e6
        print(f"[OK] {name:<10} {path.name} ({size:.1f} MB)")
    else:
        print(f"[MISS] {name:<10} {path}")
        missing.append(name)

if missing:
    print(f"\n❌ Faltan: {', '.join(missing)}")
    raise SystemExit(1)
print("\n✅ Todos los pesos están presentes.")
