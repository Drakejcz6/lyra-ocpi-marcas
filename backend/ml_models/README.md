# Modelos del motor de IA real (RealAIEngine)

Esta carpeta contiene los pesos descargados. **NO se versionan en git**
(ver .gitignore raíz). Para obtenerlos:

    python ml_models/download_models.py
    python ml_models/verify_models.py

## Contenido esperado

| Carpeta | Archivo | Origen | Tamaño |
|---------|---------|--------|--------|
| `vision/` | `efficientnet_b0.pth` | PyTorch Hub | ~20 MB |
| `semantic/` | `sentence_similarity_spanish_es/` | HuggingFace `hiiamsid/sentence_similarity_spanish_es` | ~440 MB |
| `ocr/` | `spa.traineddata` | `tesseract-ocr/tessdata` | ~13 MB |
| `niza/` | `nice_es_flat_2027.pdf` | OMPI Clasificación de Niza 2027 | ~2 MB |

Total: ~475 MB.

## Cómo se cargan

Configurable con `ML_MODEL_PATH` en `.env`.
Ver `apps/ai_engine/real.py` para el código de carga y
`docs/REAL_AI_ENGINE.md` para la guía de integración.