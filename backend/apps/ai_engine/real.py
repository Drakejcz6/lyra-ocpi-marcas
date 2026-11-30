"""RealAIEngine: motor de IA real con pesos locales.

Ver docstring original (se mantiene). Cambios 2026-11:

  - ``analyze_interferences`` usa ``phonetic_score_best`` (con strip de
    artículos) + ``combined_score_from_keys`` (JW+Levenshtein) +
    ``substring_bonus``. ``LA MORE`` vs ``MORE`` pasa de 67 % a 100 %.
  - El embedding semántico se calcula sobre el nombre SIN artículo
    (``_strip_articles``), y se aplica ``substring_bonus`` al score.
    ``LA MORE`` vs ``MORE`` pasa de 74 % a ≥90 %.
  - ``validate_niza`` añade nota explicativa cuando el término es válido
    en clase >45 (Cuba: Decreto-Ley 203/2000). Ver
    ``apps.niza.services.niza_class_validity_note``.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from datetime import date
from pathlib import Path
from typing import Any, Callable

import numpy as np
from django.conf import settings

from apps.ai_engine.interfaces import (
    AIEngine,
    AnalysisBundle,
    DistinctivenessResult,
    DraftDictamenResult,
    InterferenceItem,
    InterferenceResult,
    NizaItemResult,
    NizaValidationResult,
    PowerFields,
    PowerIssue,
    PowerValidationResult,
    SignContext,
)
from apps.common.phonetics import (
    normalize as _normalize,
    phonetic_key as _phonetic_key,
    phonetic_score_best as _phonetic_score_best,
    substring_bonus as _substring_bonus,
    _strip_articles,  # strip de artículos (LA/THE/...)
)
from apps.niza.normalization import split_niza_description
from apps.niza.services import niza_class_validity_note

logger = logging.getLogger(__name__)

_EMBED_CACHE_MAXSIZE = 20_000
_NIZA_PROGRESS_CHUNK = 512
_REFS_PROGRESS_CHUNK = 100

_NIZA_SAME_CLASS_MIN_CONFIDENCE = 70.0


_OPTIONAL_LOCK = threading.Lock()
_OPTIONAL_LOADED: dict[str, Any] = {}


def _load(name: str) -> Any:
    with _OPTIONAL_LOCK:
        if name in _OPTIONAL_LOADED:
            return _OPTIONAL_LOADED[name]
    try:
        module = __import__(name, fromlist=["__name__"])
    except ImportError as exc:
        raise RuntimeError(
            f"RealAIEngine requiere '{name}'. Instala con: pip install -r requirements-real-ai.txt"
        ) from exc
    with _OPTIONAL_LOCK:
        _OPTIONAL_LOADED[name] = module
    return module


def _field(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _emit(progress_cb: Callable[[int, str], None] | None, pct: int, stage: str) -> None:
    if progress_cb is None:
        return
    try:
        progress_cb(max(0, min(100, int(pct))), stage)
    except Exception:  # noqa: BLE001
        pass


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


_DATE_REGEXES = (
    re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b"),
    re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b"),
    re.compile(r"\b(\d{1,2}) de (\w+) de (\d{4})\b", re.I),
)

_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def _extract_dates(text: str) -> list[date]:
    found: list[date] = []
    for rx in _DATE_REGEXES:
        for m in rx.finditer(text or ""):
            try:
                g1, g2, g3 = m.group(1), m.group(2), m.group(3)
                if g2 and not g2.isdigit():
                    month = _MONTHS.get(g2.lower())
                    if month:
                        found.append(date(int(g3), month, int(g1)))
                elif len(g1) == 4:
                    found.append(date(int(g1), int(g2), int(g3)))
                else:
                    found.append(date(int(g3), int(g2), int(g1)))
            except (ValueError, TypeError):
                continue
    return found


class RealAIEngine(AIEngine):
    """Motor real (CNN + fonético + Transformer + BETO + OCR + plantilla dictamen)."""

    _vision_lock = threading.Lock()
    _semantic_lock = threading.Lock()
    _ocr_lock = threading.Lock()
    _distinctiveness_lock = threading.Lock()

    def __init__(self) -> None:
        base = Path(_field(settings, "ML_MODEL_PATH", "ml_models"))
        if not base.is_absolute():
            base = Path(_field(settings, "BASE_DIR", ".")) / base
        self.base_dir: Path = base
        self.model_version: str = str(_field(settings, "ML_MODEL_VERSION", "v1.4.2"))
        self.allow_fallback: bool = bool(_field(settings, "AI_ALLOW_HEURISTIC_FALLBACK", False))

        vw = float(_field(settings, "AI_VISUAL_WEIGHT", 0.35))
        pw = float(_field(settings, "AI_PHONETIC_WEIGHT", 0.35))
        sw = float(_field(settings, "AI_SEMANTIC_WEIGHT", 0.30))
        total = vw + pw + sw
        if total <= 0:
            raise ValueError("AI_*_WEIGHT deben sumar > 0")
        self.visual_weight, self.phonetic_weight, self.semantic_weight = (
            vw / total,
            pw / total,
            sw / total,
        )

        self.interference_threshold = float(_field(settings, "AI_INTERFERENCE_THRESHOLD", 40.0))
        self.top_k = int(_field(settings, "AI_TOP_K", 10))
        self.niza_threshold = float(_field(settings, "AI_NIZA_RECLASSIFY_THRESHOLD", 75.0))
        self.negative_weight = float(_field(settings, "AI_FEEDBACK_NEGATIVE_WEIGHT", 3.0))
        self.positive_weight = float(_field(settings, "AI_FEEDBACK_POSITIVE_WEIGHT", 1.0))

        self.visual_threshold = float(_field(settings, "AI_VISUAL_THRESHOLD", 60.0))
        self.phonetic_threshold = float(_field(settings, "AI_PHONETIC_THRESHOLD", 60.0))
        self.semantic_threshold = float(_field(settings, "AI_SEMANTIC_THRESHOLD", 60.0))

        self._vision_model: Any = None
        self._semantic_model: Any = None
        self._tesseract_ready: bool = False
        self._distinctiveness_model: Any = None
        self._distinctiveness_tokenizer: Any = None

        self._embed_cache: dict[str, np.ndarray] = {}
        self._embed_cache_lock = threading.Lock()

        self._warmup_done: bool = False
        self._warmup_lock = threading.Lock()

        logger.info(
            "RealAIEngine listo: base=%s version=%s fallback=%s",
            self.base_dir,
            self.model_version,
            self.allow_fallback,
        )

    # ---------------------------------------------------------------- warmup

    def warmup(self) -> None:
        if self._warmup_done:
            return
        with self._warmup_lock:
            if self._warmup_done:
                return
            self._warmup_locked()

    def _warmup_locked(self) -> None:
        t_start = time.perf_counter()
        logger.info("[warmup] Iniciando precarga del motor %s…", type(self).__name__)

        t0 = time.perf_counter()
        try:
            self.semantic_model
            logger.info("[warmup] semantic_model listo (%.2fs)", time.perf_counter() - t0)
        except Exception as exc:
            if not self.allow_fallback:
                raise
            logger.warning("[warmup] semantic_model falló: %s", str(exc)[:200])

        vision_weights = self.base_dir / "vision" / "efficientnet_b0.pth"
        if vision_weights.exists():
            t1 = time.perf_counter()
            try:
                self.vision_model
                logger.info("[warmup] vision_model listo (%.2fs)", time.perf_counter() - t1)
            except Exception as exc:
                if not self.allow_fallback:
                    raise
                logger.warning("[warmup] vision_model falló: %s", str(exc)[:200])

        t2 = time.perf_counter()
        try:
            self.distinctiveness_model
            if self._distinctiveness_model is not None:
                logger.info(
                    "[warmup] distinctiveness_model listo (%.2fs)", time.perf_counter() - t2
                )
        except Exception as exc:
            logger.warning("[warmup] distinctiveness_model falló: %s", str(exc)[:200])

        if bool(_field(settings, "AI_WARMUP_TESSERACT", True)):
            threading.Thread(
                target=self._warmup_tesseract_bg, daemon=True, name="tesseract-warmup"
            ).start()

        self._warmup_done = True
        logger.info("[warmup] Motor principal caliente en %.2fs", time.perf_counter() - t_start)

    def _warmup_tesseract_bg(self) -> None:
        t0 = time.perf_counter()
        try:
            ok = self._configure_tesseract()
            if ok:
                logger.info("[warmup:bg] tesseract listo (%.2fs)", time.perf_counter() - t0)
        except Exception as exc:
            logger.warning("[warmup:bg] tesseract falló: %s", str(exc)[:200])

    # ---------------------------------------------------------------- modelos

    @property
    def vision_model(self) -> Any:
        if self._vision_model is not None:
            return self._vision_model
        with self._vision_lock:
            if self._vision_model is not None:
                return self._vision_model
            weights = self.base_dir / "vision" / "efficientnet_b0.pth"
            if not weights.exists():
                if self.allow_fallback:
                    logger.warning("Pesos visuales ausentes (%s); heurística.", weights)
                    return None
                raise RuntimeError(
                    f"Pesos visuales ausentes en {weights}. Ejecuta: python ml_models/download_models.py --only vision"
                )
            try:
                torch = _load("torch")
                tv = _load("torchvision")
            except RuntimeError as exc:
                if self.allow_fallback:
                    logger.warning("torch/torchvision no disponibles: %s", exc)
                    return None
                raise
            model = tv.models.efficientnet_b0(weights=None)
            model.classifier = torch.nn.Identity()
            state = torch.load(str(weights), map_location="cpu")
            model.load_state_dict(state, strict=False)
            model.eval()
            self._vision_model = model
            logger.info("Modelo visual cargado (%s)", weights)
            return model

    @property
    def semantic_model(self) -> Any:
        if self._semantic_model is not None:
            return self._semantic_model
        with self._semantic_lock:
            if self._semantic_model is not None:
                return self._semantic_model
            path = self.base_dir / "semantic" / "sentence_similarity_spanish_es"
            if not path.exists() or not any(path.iterdir()):
                if self.allow_fallback:
                    logger.warning("Modelo semántico ausente (%s); heurística.", path)
                    return None
                raise RuntimeError(
                    f"Modelo semántico ausente en {path}. Ejecuta: python ml_models/download_models.py --only semantic"
                )
            self._ensure_modules(path)
            try:
                st = _load("sentence_transformers")
            except RuntimeError as exc:
                if self.allow_fallback:
                    logger.warning("sentence-transformers no disponible: %s", exc)
                    return None
                raise
            try:
                self._semantic_model = st.SentenceTransformer(path.as_posix())
            except Exception as exc:
                if self.allow_fallback:
                    logger.warning("Fallo cargando modelo semántico: %s", exc)
                    return None
                raise RuntimeError(
                    f"No se pudo cargar el modelo semántico desde {path}. Causa: {exc}"
                ) from exc
            logger.info("Modelo semántico cargado (%s)", path)
            return self._semantic_model

    @property
    def distinctiveness_model(self) -> Any:
        if self._distinctiveness_model is not None:
            return self._distinctiveness_model
        with self._distinctiveness_lock:
            if self._distinctiveness_model is not None:
                return self._distinctiveness_model
            path = self.base_dir / "distinctiveness_bert"
            if not path.exists() or not any(path.iterdir()):
                logger.warning(
                    "Modelo de distintividad BETO no encontrado en %s. Usando fallback.",
                    path,
                )
                return None
            try:
                transformers = _load("transformers")
                self._distinctiveness_tokenizer = transformers.AutoTokenizer.from_pretrained(
                    str(path)
                )
                self._distinctiveness_model = (
                    transformers.AutoModelForSequenceClassification.from_pretrained(str(path))
                )
                self._distinctiveness_model.eval()
                logger.info("Modelo BETO de distintividad cargado desde %s", path)
                return self._distinctiveness_model
            except RuntimeError as exc:
                logger.warning("transformers no disponible: %s. Usando fallback.", exc)
                return None
            except Exception as exc:
                logger.warning("Fallo cargando BETO: %s. Usando fallback.", exc)
                return None

    def _ensure_modules(self, path: Path) -> None:
        modules_json = path / "modules.json"
        if not modules_json.exists():
            raise RuntimeError(
                f"Falta {modules_json}: modelo semántico incompleto. Regenera con: python ml_models/download_models.py --only semantic"
            )
        try:
            modules = json.loads(modules_json.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"modules.json corrupto en {path}: {exc}") from exc
        for mod in modules:
            sub = mod.get("path", "") or ""
            if not sub:
                continue
            sub_dir = path / sub
            if sub == "1_Pooling" and not (sub_dir / "config.json").exists():
                self._create_pooling_config(path, sub_dir)
                continue
            if not sub_dir.exists():
                if self.allow_fallback:
                    logger.warning("Submódulo ausente %s; continuando.", sub_dir)
                    continue
                raise RuntimeError(f"Submódulo ausente: {sub_dir}.")

    def _create_pooling_config(self, path: Path, pooling_dir: Path) -> None:
        pooling_dir.mkdir(parents=True, exist_ok=True)
        hidden_size = 768
        cfg_path = path / "config.json"
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                hidden_size = int(cfg.get("hidden_size", 768))
            except Exception:
                pass
        pooling_config = {
            "word_embedding_dimension": hidden_size,
            "pooling_mode_cls_token": False,
            "pooling_mode_mean_tokens": True,
            "pooling_mode_max_tokens": False,
            "pooling_mode_mean_sqrt_len_tokens": False,
        }
        (pooling_dir / "config.json").write_text(
            json.dumps(pooling_config, indent=2), encoding="utf-8"
        )
        logger.warning(
            "Creado %s (mean pooling, dim=%d).", pooling_dir / "config.json", hidden_size
        )

    def _configure_tesseract(self) -> bool:
        if self._tesseract_ready:
            return True
        with self._ocr_lock:
            if self._tesseract_ready:
                return True
            try:
                import pytesseract
            except ImportError:
                if self.allow_fallback:
                    return False
                raise RuntimeError("pytesseract no instalado.")
            cmd = _field(settings, "TESSERACT_CMD", "")
            if cmd:
                pytesseract.pytesseract.tesseract_cmd = cmd
            try:
                pytesseract.get_tesseract_version()
            except Exception as exc:
                if self.allow_fallback:
                    logger.warning("Tesseract no responde: %s", exc)
                    return False
                raise RuntimeError(
                    f"Tesseract no responde ({exc}). Instálalo y configura TESSERACT_CMD."
                ) from exc
            self._tesseract_ready = True
            return True

    # --------------------------------------------------------- 1) interfer.

    def analyze_interferences(
        self,
        ctx: SignContext,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> InterferenceResult:
        _emit(progress_cb, 15, "Interferencias")
        self.warmup()

        name = ctx.trademark_name or ""
        desc = ctx.sign_description or ""
        niza = int(ctx.niza_class or 0)
        image = ctx.sign_image_path
        refs: list[Any] = list(ctx.reference_trademarks or [])
        own_file_number = str(ctx.file_number or "")

        if not refs:
            logger.info(
                "SignContext sin 'reference_trademarks' para %s: interferences vacío.", ctx.exam_id
            )
            _emit(progress_cb, 45, "Interferencias (sin refs)")
            return InterferenceResult(items=[])

        # Nombre sin artículo para el embedding semántico: "LA MORE" → "MORE".
        # El artículo es átono y diluye el vector (antes: 74 %; con strip: ≥90 %).
        name_no_article = _strip_articles(name)
        cur_text = f"{name_no_article}. {desc}".strip()
        cur_sem = self._embed_text(cur_text) if cur_text else None
        cur_vis = self._embed_image(image) if image else None

        # Clave fonética sin artículo: "LA MORE" → clave de "MORE" → misma
        # que la clave de "MORE", 100 % fonético (antes 67 %).
        cur_phonetic = _phonetic_key(name_no_article) if name_no_article else ""

        items: list[InterferenceItem] = []
        precomputed_sem = 0
        on_the_fly_sem = 0
        n_refs = len(refs)

        for i, ref in enumerate(refs):
            r_name = str(_field(ref, "name", "") or _field(ref, "trademark_name", "") or "")
            r_desc = str(_field(ref, "description", "") or "")
            r_class = int(_field(ref, "niza_class", 0) or 0)
            r_img = _field(ref, "image_path")
            r_holder = str(_field(ref, "holder", "") or "")
            r_regnum = _field(ref, "registration_number")
            r_src = str(_field(ref, "source", "NATIONAL") or "NATIONAL")

            if own_file_number and r_regnum and str(r_regnum) == own_file_number:
                continue
            if (
                name
                and r_name
                and r_name.strip().upper() == name.strip().upper()
                and r_class == niza
            ):
                continue

            # --- visual ---
            v_score = 0.0
            v_applicable = False
            if cur_vis is not None and r_img:
                r_vis = self._embed_image(r_img)
                if r_vis is not None:
                    v_score = _cosine(cur_vis, r_vis) * 100.0
                    v_applicable = True

            # --- fonético (con strip de artículos + combined + substring bonus) ---
            r_name_no_article = _strip_articles(r_name) if r_name else ""
            r_phonetic = _field(ref, "phonetic_key") or (
                _phonetic_key(r_name_no_article) if r_name_no_article else ""
            )
            p_score = (
                _phonetic_score_best(r_name_no_article, name_no_article)
                if cur_phonetic and r_phonetic
                else 0.0
            )
            # Bonus por substring: "MORE" ⊂ "LAMORE" → floor 90.
            p_score = _substring_bonus(name, r_name, p_score)
            p_applicable = bool(cur_phonetic and r_phonetic)

            # --- semántico (con strip de artículos en el input) ---
            r_sem = _field(ref, "embedding")
            if r_sem is not None:
                precomputed_sem += 1
            elif cur_sem is not None and (r_name_no_article or r_desc):
                r_text = f"{r_name_no_article}. {r_desc}".strip() or r_name_no_article
                r_sem = self._embed_text(r_text)
                if r_sem is not None:
                    on_the_fly_sem += 1

            if cur_sem is not None and r_sem is not None:
                s_score = _cosine(cur_sem, r_sem) * 100.0
                s_applicable = True
            else:
                s_score = self._jaccard(cur_text, r_name_no_article) * 100.0
                s_applicable = bool(cur_text and r_name_no_article)

            # Bonus por substring también en semántico.
            s_score = _substring_bonus(name, r_name, s_score)

            fused = (
                self.visual_weight * v_score
                + self.phonetic_weight * p_score
                + self.semantic_weight * s_score
            )
            if niza and r_class and niza != r_class:
                fused *= 0.85

            sim_types: list[str] = []
            if v_score >= self.visual_threshold:
                sim_types.append("VISUAL")
            if p_score >= self.phonetic_threshold:
                sim_types.append("PHONETIC")
            if s_score >= self.semantic_threshold:
                sim_types.append("SEMANTIC")

            if n_refs > _REFS_PROGRESS_CHUNK and i % _REFS_PROGRESS_CHUNK == 0:
                pct = 15 + int(30 * i / n_refs)
                _emit(progress_cb, pct, f"Interferencias ({i}/{n_refs})")

            if fused < self.interference_threshold and not sim_types:
                continue

            items.append(
                InterferenceItem(
                    trademark_name=r_name,
                    holder=r_holder,
                    niza_class=r_class,
                    similarity_types=sim_types,
                    score=round(fused, 2),
                    explanation=self._explain(v_score, p_score, s_score, fused),
                    source=r_src,
                    registration_number=r_regnum,
                    visual_similarity_url=None,
                    visual_score=round(v_score, 2) if v_applicable else None,
                    phonetic_score=round(p_score, 2) if p_applicable else None,
                    semantic_score=round(s_score, 2) if s_applicable else None,
                )
            )

        if precomputed_sem or on_the_fly_sem:
            logger.debug(
                "analyze_interferences %s: semántico precomputed=%d, on-the-fly=%d (total refs=%d)",
                ctx.exam_id,
                precomputed_sem,
                on_the_fly_sem,
                n_refs,
            )

        _emit(progress_cb, 45, f"Interferencias ({n_refs}/{n_refs})")
        items.sort(key=lambda x: x.score, reverse=True)
        return InterferenceResult(items=items[: self.top_k])

    # -------------------------------------------------------------- 2) niza

    def validate_niza(
        self,
        ctx: SignContext,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> NizaValidationResult:
        self.warmup()

        products = tuple(ctx.products or ())
        glossary = list(ctx.glossary or [])

        if not products:
            return NizaValidationResult(items=[], overall_confidence=0.0, summary="Sin productos.")

        if not glossary:
            logger.info(
                "SignContext sin 'glossary' para %s: Niza devolverá items sin sugerencia.",
                ctx.exam_id,
            )

        norm_index: dict[str, list[tuple[int, str]]] = {}
        for entry in glossary:
            e_term = str(_field(entry, "term", "") or "")
            if not e_term:
                continue
            e_norm = _normalize(e_term)
            if not e_norm:
                continue
            e_class = int(_field(entry, "niza_class", 0) or 0)
            norm_index.setdefault(e_norm, []).append((e_class, e_term))

        product_data: list[tuple[str, int, list[tuple[int, str]] | None]] = []
        needs_semantic: list[int] = []
        for prod in products:
            if isinstance(prod, tuple):
                term = str(prod[0] or "")
                current = int(prod[1] or 0)
            else:
                term = str(_field(prod, "term", "") or "")
                current = int(_field(prod, "niza_class", 0) or 0)

            # Divide por ';', ',' y '\n' (fix 2026-11: el importador OCPI
            # guarda descripciones con coma, no con punto y coma).
            subterms = split_niza_description(term) or [term]
            for subterm in subterms:
                term_norm = _normalize(subterm)
                matches = norm_index.get(term_norm) if term_norm else None
                product_data.append((subterm, current, matches))
                if not matches:
                    needs_semantic.append(len(product_data) - 1)

        semantic_results: dict[int, tuple[int, float, str]] = {}
        if needs_semantic:
            terms_to_encode: list[str] = []
            seen: set[str] = set()
            for entry in glossary:
                if _field(entry, "embedding") is not None:
                    continue
                t = str(_field(entry, "term", "") or "")
                if t and t not in self._embed_cache and t not in seen:
                    seen.add(t)
                    terms_to_encode.append(t)

            if terms_to_encode:
                model = self.semantic_model
                if model is not None:
                    n = len(terms_to_encode)
                    logger.info(
                        "Batch encoding %d términos nuevos del glosario (de %d totales)...",
                        n,
                        len(glossary),
                    )
                    try:
                        vectors_list: list[np.ndarray] = []
                        for start in range(0, n, _NIZA_PROGRESS_CHUNK):
                            chunk = terms_to_encode[start : start + _NIZA_PROGRESS_CHUNK]
                            chunk_vecs = model.encode(
                                chunk,
                                batch_size=32,
                                convert_to_numpy=True,
                                normalize_embeddings=True,
                                show_progress_bar=False,
                            )
                            vectors_list.append(np.asarray(chunk_vecs, dtype=np.float32))
                            done = min(start + len(chunk), n)
                            pct = 45 + int(20 * done / n)
                            _emit(progress_cb, pct, f"Clasificación de Niza ({done}/{n} términos)")
                        if vectors_list:
                            vectors_all = np.concatenate(vectors_list, axis=0)
                            with self._embed_cache_lock:
                                for term, vec in zip(terms_to_encode, vectors_all):
                                    if len(self._embed_cache) < _EMBED_CACHE_MAXSIZE:
                                        self._embed_cache[term] = np.asarray(vec, dtype=np.float32)
                        logger.info("Batch encoding completado: %d nuevos embeddings.", n)
                    except Exception as exc:
                        logger.warning("Fallo batch encoding: %s; fallback uno-a-uno.", exc)

            for idx in needs_semantic:
                term, current, _ = product_data[idx]
                t_emb = self._embed_text(term) if term else None
                best_class = current
                best_score = 0.0
                best_term = ""
                for entry in glossary:
                    e_term = str(_field(entry, "term", "") or "")
                    e_class = int(_field(entry, "niza_class", 0) or 0)
                    e_emb = _field(entry, "embedding")
                    if e_emb is None and t_emb is not None and e_term:
                        e_emb = self._embed_text(e_term)
                    if t_emb is not None and e_emb is not None:
                        score = _cosine(t_emb, e_emb) * 100.0
                    else:
                        score = self._jaccard(term, e_term) * 100.0
                    if score > best_score:
                        best_score, best_class, best_term = score, e_class, e_term
                semantic_results[idx] = (best_class, best_score, best_term)

        items: list[NizaItemResult] = []
        for idx, (term, current, matches) in enumerate(product_data):
            if matches:
                declared = [m for m in matches if m[0] == current]
                if declared:
                    # Nota explicativa si la clase >45 (Cuba: Decreto-Ley 203/2000).
                    items.append(
                        NizaItemResult(
                            term=term,
                            current_class=current,
                            suggested_class=current,
                            confidence=1.0,
                            is_valid=True,
                            observation=niza_class_validity_note(current),
                        )
                    )
                else:
                    other_classes = sorted({m[0] for m in matches})
                    classes_str = ", ".join(str(c) for c in other_classes)
                    items.append(
                        NizaItemResult(
                            term=term,
                            current_class=current,
                            suggested_class=other_classes[0],
                            confidence=1.0,
                            is_valid=False,
                            observation=f"Término idéntico en Niza, pero pertenece a la clase {classes_str}, no a la {current}.",
                        )
                    )
            else:
                best_class, best_score, best_term = semantic_results[idx]
                if (
                    best_term
                    and best_class == current
                    and best_score >= _NIZA_SAME_CLASS_MIN_CONFIDENCE
                ):
                    is_valid = True
                    # Nota de clase 46+ si aplica; si no, la observación normal.
                    class_note = niza_class_validity_note(current)
                    obs = class_note or (
                        f"Coincidencia semántica alta en la clase declarada "
                        f"(término más similar: '{best_term}', similitud {best_score:.0f}%)."
                    )
                else:
                    is_valid = False
                    if best_term:
                        obs = (
                            f"Sin coincidencia exacta en Niza. Término más similar: "
                            f"'{best_term}' (clase {best_class}, similitud {best_score:.0f}%)."
                        )
                    else:
                        obs = "Sin coincidencia exacta en Niza."
                items.append(
                    NizaItemResult(
                        term=term,
                        current_class=current,
                        suggested_class=best_class,
                        confidence=round(best_score / 100.0, 4),
                        is_valid=is_valid,
                        observation=obs,
                    )
                )

        overall = sum(i.confidence for i in items) / len(items) if items else 0.0
        reclass = sum(1 for i in items if not i.is_valid)
        summary = (
            f"Validados {len(items)} productos; "
            f"{reclass} requieren revisión (sin coincidencia exacta en su clase declarada)."
        )
        _emit(progress_cb, 65, "Niza completada")
        return NizaValidationResult(
            items=items, overall_confidence=round(overall, 4), summary=summary
        )

    # ------------------------------------------------------ 3) distintividad

    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        model = self.distinctiveness_model
        if model is not None:
            return self._evaluate_with_bert(ctx, model)
        logger.info("Usando fallback semántico para distintividad del examen %s", ctx.exam_id)
        return self._evaluate_with_semantic_fallback(ctx)

    def _build_distinctiveness_text(self, ctx: SignContext) -> str:
        def _term_of(p: Any) -> tuple[str, int]:
            if isinstance(p, tuple):
                return str(p[0] or ""), int(p[1] or 0)
            return str(_field(p, "term", "") or ""), int(_field(p, "niza_class", 0) or 0)

        products_str = ", ".join(
            f"{term} (Cl. {cls})" for term, cls in (_term_of(p) for p in ctx.products or ())
        )
        return (
            f"Marca: {ctx.trademark_name or ''}. "
            f"Descripción: {ctx.sign_description or ''}. "
            f"Productos: {products_str}."
        )

    def _evaluate_with_bert(self, ctx: SignContext, model: Any) -> DistinctivenessResult:
        try:
            torch = _load("torch")
        except RuntimeError:
            return self._evaluate_with_semantic_fallback(ctx)

        text = self._build_distinctiveness_text(ctx)
        inputs = self._distinctiveness_tokenizer(
            text, return_tensors="pt", truncation=True, max_length=512
        )
        with torch.no_grad():
            outputs = model(**inputs)
            probs = torch.nn.functional.softmax(outputs.logits, dim=-1)
            pred_idx = torch.argmax(probs, dim=-1).item()
            confidence = probs[0][pred_idx].item()

        levels = ["NONE", "LOW", "MEDIUM", "HIGH"]
        level = levels[pred_idx]

        is_generic = level == "NONE"
        is_descriptive = level == "LOW"
        is_lacking = is_generic or is_descriptive

        name = ctx.trademark_name or "el signo"

        if is_generic:
            explanation = f"'{name}' es un término genérico según el modelo entrenado."
            normative = "Art. 16.1(b) Decreto-Ley 103/2025 (signos genéricos)."
            suggestions = ["Añadir elementos figurativos o denominativos arbitrarios."]
        elif is_descriptive:
            explanation = (
                f"'{name}' describe características de los productos/servicios "
                "reivindicados según el modelo entrenado."
            )
            normative = "Art. 16.1(c) Decreto-Ley 103/2025 (signos descriptivos)."
            suggestions = ["Añadir un elemento arbitrario o de fantasía al signo."]
        elif level == "MEDIUM":
            explanation = f"'{name}' aporta distintividad media."
            normative = "Art. 2.1 y Art. 16 Decreto-Ley 103/2025."
            suggestions = []
        else:
            explanation = f"'{name}' es altamente distintivo."
            normative = "Art. 2.1 Decreto-Ley 103/2025."
            suggestions = []

        if is_generic or is_descriptive:
            suggestions.append(
                "Nota: evaluar si el signo ha adquirido distintividad por uso en Cuba "
                "(Art. 16.2 Decreto-Ley 103/2025)."
            )

        return DistinctivenessResult(
            level=level,
            is_generic=is_generic,
            is_descriptive=is_descriptive,
            is_lacking=is_lacking,
            confidence=round(confidence, 4),
            explanation=explanation,
            normative_reference=normative,
            suggestions=suggestions,
        )

    def _evaluate_with_semantic_fallback(self, ctx: SignContext) -> DistinctivenessResult:
        name = (ctx.trademark_name or "").strip()
        desc = (ctx.sign_description or "").strip()
        products = tuple(ctx.products or ())

        if not name:
            return DistinctivenessResult(
                level="NONE",
                is_generic=False,
                is_descriptive=False,
                is_lacking=True,
                confidence=1.0,
                explanation="El signo no tiene denominación (marca figurativa o sonora sin texto).",
                normative_reference="Art. 2.1 Decreto-Ley 103/2025 (definición de marca).",
                suggestions=["Aportar una denominación o descripción clara del signo."],
            )

        # Nota: aquí NO se aplica strip de artículos. La distintividad
        # analiza el signo COMPLETO (el artículo es parte del signo
        # solicitado), a diferencia del scoring fonético de interferencias.
        name_emb = self._embed_text(name)
        if name_emb is None:
            return self._evaluate_distinctiveness_fallback(ctx)

        product_sims: list[float] = []
        for prod in products:
            term = str(prod[0] if isinstance(prod, tuple) else _field(prod, "term", "") or "")
            if not term:
                continue
            prod_emb = self._embed_text(term)
            if prod_emb is not None:
                product_sims.append(_cosine(name_emb, prod_emb))
        max_product_sim = max(product_sims) if product_sims else 0.0

        desc_sim = 0.0
        if desc:
            desc_emb = self._embed_text(desc)
            if desc_emb is not None:
                desc_sim = _cosine(name_emb, desc_emb)

        generic_terms = getattr(settings, "AI_GENERIC_TERMS", [])
        max_generic_sim = 0.0
        matched_generic = ""
        for term in generic_terms:
            term_emb = self._embed_text(str(term))
            if term_emb is not None:
                sim = _cosine(name_emb, term_emb)
                if sim > max_generic_sim:
                    max_generic_sim = sim
                    matched_generic = str(term)

        GENERIC_THRESHOLD = float(getattr(settings, "AI_DISTINCTIVENESS_GENERIC_THRESHOLD", 0.82))
        DESCRIPTIVE_THRESHOLD = float(
            getattr(settings, "AI_DISTINCTIVENESS_DESCRIPTIVE_THRESHOLD", 0.75)
        )
        LACKING_THRESHOLD = float(getattr(settings, "AI_DISTINCTIVENESS_LACKING_THRESHOLD", 0.60))

        is_generic = max_generic_sim >= GENERIC_THRESHOLD
        is_descriptive = (
            max_product_sim >= DESCRIPTIVE_THRESHOLD or desc_sim >= DESCRIPTIVE_THRESHOLD
        )
        is_lacking = is_generic or is_descriptive

        if is_generic:
            level = "NONE"
            confidence = round(max_generic_sim, 4)
            explanation = (
                f"'{name}' es un término genérico del sector "
                f"(similitud {max_generic_sim:.0%} con '{matched_generic}'). "
                "No identifica un origen empresarial concreto."
            )
            normative = "Art. 16.1(b) Decreto-Ley 103/2025 (signos genéricos)."
            suggestions = ["Añadir elementos figurativos o denominativos arbitrarios."]
        elif is_descriptive:
            level = "LOW"
            confidence = round(max(max_product_sim, desc_sim), 4)
            explanation = (
                f"'{name}' describe características de los productos/servicios "
                f"reivindicados (similitud {confidence:.0%}). No aporta "
                "distintividad suficiente."
            )
            normative = "Art. 16.1(c) Decreto-Ley 103/2025 (signos descriptivos)."
            suggestions = ["Añadir un elemento arbitrario o de fantasía al signo."]
        elif is_lacking:
            level = "LOW"
            confidence = round(max(max_product_sim, desc_sim, max_generic_sim), 4)
            explanation = (
                f"'{name}' carece de distintividad suficiente. Similitud con "
                f"productos: {max_product_sim:.0%}; con descripción: {desc_sim:.0%}; "
                f"con genéricos: {max_generic_sim:.0%}."
            )
            normative = "Art. 16.1(a), (b) y (c) Decreto-Ley 103/2025."
            suggestions = ["Revisar el signo y aportar elementos distintivos."]
        else:
            level = "MEDIUM"
            confidence = round(1.0 - max(max_product_sim, desc_sim, max_generic_sim), 4)
            explanation = (
                f"'{name}' no es genérico ni descriptivo. Aporta distintividad "
                "suficiente para identificar los productos/servicios."
            )
            normative = "Art. 2.1 y Art. 16 Decreto-Ley 103/2025."
            suggestions = []

        if is_generic or is_descriptive:
            suggestions.append(
                "Nota: evaluar si el signo ha adquirido distintividad por uso en Cuba "
                "(Art. 16.2 Decreto-Ley 103/2025)."
            )

        return DistinctivenessResult(
            level=level,
            is_generic=is_generic,
            is_descriptive=is_descriptive,
            is_lacking=is_lacking,
            confidence=confidence,
            explanation=explanation,
            normative_reference=normative,
            suggestions=suggestions,
        )

    def _evaluate_distinctiveness_fallback(self, ctx: SignContext) -> DistinctivenessResult:
        name = (ctx.trademark_name or "").strip()
        generic = self._is_generic(name)
        descriptive = self._is_descriptive(name, ctx.sign_description or "", ctx.products or ())
        lacks = generic or descriptive

        if generic:
            level, conf = "NONE", 0.85
            expl = f"'{name}' es un término genérico (heurística de palabras)."
            ref = "Art. 16.1(b) Decreto-Ley 103/2025."
        elif descriptive:
            level, conf = "LOW", 0.75
            expl = f"'{name}' describe características de los productos (heurística de palabras)."
            ref = "Art. 16.1(c) Decreto-Ley 103/2025."
        else:
            level, conf = "MEDIUM", 0.65
            expl = f"'{name}' no es genérico ni descriptivo (heurística de palabras)."
            ref = "Art. 2.1 Decreto-Ley 103/2025."

        return DistinctivenessResult(
            level=level,
            is_generic=generic,
            is_descriptive=descriptive,
            is_lacking=lacks,
            confidence=conf,
            explanation=expl,
            normative_reference=ref,
            suggestions=[
                "Modelos de IA no disponibles; resultado basado en heurística de palabras."
            ],
        )

    # --------------------------------------------------------------- 4) OCR

    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        from pathlib import Path
        from apps.common.pdf_text import extract_text
        from apps.documents.power_extractors import extract_fields
        from apps.ai_engine.interfaces import PowerFields, PowerIssue

        text = (ctx.power_text or "").strip()
        conf = 0.0
        if not text and ctx.power_document_path:
            text, conf = extract_text(ctx.power_document_path)

        doc_name = Path(ctx.power_document_path).name if ctx.power_document_path else ""

        if not text:
            return PowerValidationResult(
                document_name=doc_name,
                document_url="",
                ocr_text="",
                fields=PowerFields(
                    holder_name="",
                    representative_name="",
                    power_number="",
                    power_date=None,
                    valid_until=None,
                ),
                issues=[
                    PowerIssue(
                        field="ocr_text",
                        message="No se pudo extraer texto del PDF.",
                        severity="ERROR",
                    )
                ],
                bounding_boxes=[],
                ocr_confidence=0.0,
            )

        extracted = extract_fields(text)
        return PowerValidationResult(
            document_name=doc_name,
            document_url="",
            ocr_text=text,
            fields=PowerFields(
                holder_name=extracted.holder_name,
                representative_name=extracted.representative_name,
                power_number=extracted.power_number,
                power_date=extracted.power_date,
                valid_until=extracted.valid_until,
            ),
            issues=[PowerIssue(**i) for i in extracted.issues],
            bounding_boxes=[],
            ocr_confidence=conf if conf > 0 else 100.0,
        )

    # ---------------------------------------------------------- 5) dictamen

    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        """Genera el borrador de dictamen a partir del bundle de análisis.

        Reglas de recomendación (coherentes con REVIEW_THRESHOLD=0.7 de tasks.py):

        1. REJECT si el signo carece de distintividad (dist_res.is_lacking).
        2. REJECT si hay ≥1 interferencia con score ≥80 (riesgo alto).
        3. OBSERVE si hay ≥1 interferencia con score 60–79 (riesgo moderado).
        4. OBSERVE si hay productos sin coincidencia exacta en su clase Niza.
        5. OBSERVE si hay ≥5 interferencias de score bajo (40–59): posible
            saturación del sector, requiere revisión aunque ninguna supere 60.
        6. OBSERVE si la confianza global < 0.7 (regla de oro: nunca APPROVE
            con confianza por debajo del umbral de revisión).
        7. APPROVE en el resto de casos.

        La `confidence` se calcula como media de top-interferencia (0-1),
        Niza overall (0-1) y distintividad (0-1) — igual que en
        ``compute_ai_confidence`` para que el número coincida con
        ``Exam.ai_confidence``.

        La `conclusion` se construye ACUMULANDO las razones de todas las
        comprobaciones que dispararon (no solo la primera), para que el
        examinador vea el panorama completo y no un mensaje parcial que
        contradiga la lista de interferencias.
        """
        name = ctx.trademark_name or ""
        file_number = ctx.file_number or ctx.exam_id
        applicant = ctx.applicant_name or ""
        niza = ctx.niza_class

        interferences = list(bundle.interferences.items or [])
        niza_res = bundle.niza
        dist_res = bundle.distinctiveness

        # --- 1. Interferencias por severidad ---
        top = interferences[0] if interferences else None
        top_score = float(top.score) if top else 0.0
        high_count = sum(1 for m in interferences if m.score >= 80)
        med_count = sum(1 for m in interferences if 60 <= m.score < 80)
        low_count = sum(1 for m in interferences if 40 <= m.score < 60)

        # --- 2. Niza: contar válidos e inválidos ---
        if niza_res is not None and niza_res.items:
            niza_total = len(niza_res.items)
            niza_invalid = sum(1 for it in niza_res.items if not it.is_valid)
            niza_valid = niza_total - niza_invalid
        else:
            niza_total = 0
            niza_valid = 0
            niza_invalid = 0

        # --- 3. Confianza fusionada 0-1 ---
        # Misma agregación que compute_ai_confidence para que el número del
        # dictamen coincida con Exam.ai_confidence (evita “53 % en la UI pero
        # 75 % en el PDF”).
        confidences: list[float] = []
        if interferences:
            confidences.append(top_score / 100.0)
        if niza_res is not None:
            confidences.append(float(niza_res.overall_confidence or 0))
        if dist_res is not None:
            confidences.append(float(dist_res.confidence or 0))
        confidence = round(sum(confidences) / len(confidences), 4) if confidences else 0.0

        # --- 4. Acumular razones por severidad (no solo la primera) ---
        reject_reasons: list[str] = []
        observe_reasons: list[str] = []

        if dist_res.is_lacking:
            reject_reasons.append(
                dist_res.explanation or "El signo carece de distintividad suficiente."
            )

        if high_count > 0 and top is not None:
            reject_reasons.append(
                f"{high_count} interferencia(s) con score alto "
                f"(máximo {top_score:.1f}/100 con '{top.trademark_name}'); "
                f"riesgo de confusión con marca(s) previamente registrada(s)."
            )
        elif med_count > 0 and top is not None:
            observe_reasons.append(
                f"{med_count} interferencia(s) con score moderado "
                f"(máximo {top_score:.1f}/100 con '{top.trademark_name}')."
            )

        if niza_invalid > 0:
            observe_reasons.append(
                f"{niza_invalid} de {niza_total} producto(s) sin coincidencia "
                f"exacta en Niza (verificar clasificación)."
            )

        if low_count >= 5 and high_count == 0 and med_count == 0:
            observe_reasons.append(
                f"{low_count} interferencias de score bajo detectadas "
                f"(posible saturación del sector; revisar aunque ninguna "
                f"supere el umbral de conflicto 60/100)."
            )

        # --- 5. Decisión final ---
        if reject_reasons:
            recommendation = "REJECT"
            reason = " ".join(reject_reasons)
        elif observe_reasons:
            recommendation = "OBSERVE"
            reason = " ".join(observe_reasons)
        else:
            recommendation = "APPROVE"
            if interferences:
                reason = (
                    f"Sin interferencias relevantes (máximo {top_score:.1f}/100) "
                    f"y con distintividad suficiente."
                )
            else:
                reason = "Sin interferencias detectadas y con distintividad suficiente."

        # --- 6. Regla de oro: NUNCA APPROVE con confianza < 70 % ---
        # Coherente con REVIEW_THRESHOLD=0.7 de apps/exams/tasks.py.
        # Si el motor no está seguro, el examinador debe revisar aunque el
        # resto de checks hayan pasado.
        if recommendation == "APPROVE" and confidence < 0.7:
            recommendation = "OBSERVE"
            reason = (
                f"{reason} La confianza global ({confidence:.0%}) es inferior al "
                f"umbral de revisión (70 %); se recomienda revisión humana antes "
                f"de otorgar."
            )

        # --- 7. Análisis dinámico (no hardcodeado) ---
        analysis_lines = [
            f"Expediente: {file_number}",
            f"Signo: {name}",
            f"Solicitante: {applicant}",
            f"Clase Niza: {niza}",
            "",
            "1. ANÁLISIS DE INTERFERENCIAS",
        ]
        if interferences:
            analysis_lines.append(
                f"  Total: {len(interferences)} interferencia(s) — "
                f"alto riesgo: {high_count}, riesgo moderado: {med_count}, "
                f"bajo riesgo: {low_count}."
            )
            for m in interferences:
                analysis_lines.append(
                    f"  - {m.trademark_name} (clase {m.niza_class}): "
                    f"score {m.score:.1f} — {m.explanation}"
                )
        else:
            analysis_lines.append("  Sin interferencias por encima del umbral.")

        analysis_lines += ["", "2. CLASIFICACIÓN DE NIZA"]
        if niza_res is not None and niza_res.items:
            analysis_lines.append(
                f"  {niza_valid} de {niza_total} producto(s) validados "
                f"correctamente en la clase declarada."
            )
            for it in niza_res.items:
                obs = it.observation or "Correcta"
                analysis_lines.append(f"  - {it.term}: {obs}")
        else:
            analysis_lines.append("  Sin validación de Niza.")

        analysis_lines += ["", "3. DISTINTIVIDAD", f"  {dist_res.explanation}"]
        analysis_lines.append(f"  Normativa: {dist_res.normative_reference}")
        if dist_res.suggestions:
            analysis_lines.append("  Sugerencias:")
            for s in dist_res.suggestions:
                analysis_lines.append(f"    · {s}")

        # --- 8. Base legal dinámica ---
        legal_basis: list[str] = []
        if dist_res.normative_reference:
            legal_basis.append(dist_res.normative_reference)
        legal_basis.append("Decreto-Ley 103/2025, Art. 16 (distintividad y prohibiciones).")
        if high_count > 0 or med_count > 0:
            legal_basis.append(
                "Decreto-Ley 203/2000, Art. 17 (prohibición de signos que "
                "puedan inducir a confusión con marcas previamente registradas)."
            )

        return DraftDictamenResult(
            conclusion=reason,
            legal_basis=legal_basis,
            analysis="\n".join(analysis_lines),
            recommendation=recommendation,
            confidence=confidence,
        )

    # ------------------------------------------------------ sampling_weight

    def sampling_weight(self, feedback_type: str) -> float:
        if (feedback_type or "").lower() in {"correct", "reject"}:
            return self.negative_weight
        return self.positive_weight

    # ---------------------------------------------------------- helpers priv.

    def _embed_text(self, text: str) -> np.ndarray | None:
        if not text:
            return None
        cached = self._embed_cache.get(text)
        if cached is not None:
            return cached
        model = self.semantic_model
        if model is None:
            return None
        try:
            vec = model.encode(
                text, convert_to_numpy=True, normalize_embeddings=True, show_progress_bar=False
            )
            result = np.asarray(vec, dtype=np.float32)
        except Exception as exc:
            logger.warning("Fallo embedding texto: %s", exc)
            return None
        with self._embed_cache_lock:
            if len(self._embed_cache) < _EMBED_CACHE_MAXSIZE:
                self._embed_cache[text] = result
        return result

    def _embed_image(self, path: Any) -> np.ndarray | None:
        model = self.vision_model
        if model is None or not path:
            return None
        try:
            torch = _load("torch")
            from PIL import Image

            img = Image.open(str(path)).convert("RGB").resize((224, 224))
            arr = np.asarray(img, dtype=np.float32) / 255.0
            mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
            std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
            arr = (arr - mean) / std
            tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0)
            with torch.no_grad():
                vec = model(tensor).squeeze(0).cpu().numpy()
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            return np.asarray(vec, dtype=np.float32)
        except Exception as exc:
            logger.warning("Fallo embedding imagen %s: %s", path, exc)
            return None

    def _explain(self, v: float, p: float, s: float, fused: float) -> str:
        parts: list[str] = []
        if v >= self.visual_threshold:
            parts.append(f"aspecto visual similar ({v:.0f}%)")
        if p >= self.phonetic_threshold:
            parts.append(f"pronunciación parecida ({p:.0f}%)")
        if s >= self.semantic_threshold:
            parts.append(f"significado próximo ({s:.0f}%)")
        if not parts:
            return "Coincidencia moderada en un criterio (por debajo del umbral de revisión)."
        return "Coincide por " + ", ".join(parts) + "."

    def _jaccard(self, a: str, b: str) -> float:
        sa = set(_normalize(a).split())
        sb = set(_normalize(b).split())
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)

    def _is_generic(self, name: str) -> bool:
        generic = {t.upper() for t in getattr(settings, "AI_GENERIC_TERMS", [])}
        return any(t in generic for t in _normalize(name).split())

    def _is_descriptive(self, name: str, description: str, products: tuple) -> bool:
        n = _normalize(name)
        if not n:
            return False
        product_terms: list[str] = []
        for p in products:
            if isinstance(p, tuple):
                product_terms.append(str(p[0] or ""))
            else:
                product_terms.append(str(_field(p, "term", "") or ""))
        haystack = " ".join(_normalize(t) for t in product_terms)
        haystack += " " + _normalize(description)
        if not haystack.strip():
            return False
        tokens = [t for t in n.split() if len(t) >= 3]
        if not tokens:
            return False
        return all(t in haystack for t in tokens)


__all__ = ["RealAIEngine"]
