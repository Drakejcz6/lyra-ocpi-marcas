"""RealAIEngine: motor de IA real con pesos locales.

Implementa la interfaz ``AIEngine`` usando los modelos descargados en
``ML_MODEL_PATH``. Devuelve los DTOs de ``apps.ai_engine.interfaces``
(dataclasses frozen), nunca dicts.

Diseño:
  - NO accede a la base de datos: recibe ``SignContext`` y devuelve DTOs.
  - Carga los pesos de forma diferida (lazy) al primer uso, Y ofrece un
    ``warmup()`` explícito que paga el coste de arranque de golpe. El worker
    de Celery llama a ``warmup()`` en ``worker_ready`` para que el primer
    job del worker no lo pague el usuario. Ver ``config/celery.py``.
  - Thread-safe (Lock por modelo + Lock de cache de embeddings).
  - Cache de embeddings por texto en la instancia + fast-path para
    embeddings precomputados (``SignContext.glossary[i]["embedding"]`` y
    ``SignContext.reference_trademarks[i]["embedding"]``).
  - Progreso fino opcional via ``progress_cb``: ``validate_niza`` emite
    45→65 durante el batch encode; ``analyze_interferences`` emite 15→45
    durante el scoring de refs. Si es ``None``, no emite (compat).
  - Si faltan pesos:
      * ``AI_ALLOW_HEURISTIC_FALLBACK=true``  -> heurísticas puras (dev/tests).
      * ``AI_ALLOW_HEURISTIC_FALLBACK=false`` -> RuntimeError con instrucciones.

Cold-start (diagnóstico del bench):
  El benchmark ``scripts/bench_analisis.py`` mostró cold/warm = 50.68x
  (62.79 s vs 1.22 s) con ~38.6 s de import de torch + sentence_transformers
  ocurriendo dentro de ``analyze_interferences`` por el lazy init. Con
  ``warmup()`` invocado desde ``worker_ready`` y desde ``run_analysis``,
  ese coste se paga UNA vez por worker y NO en el primer request del usuario.

Activar:
    AI_ENGINE_CLASS=apps.ai_engine.real.RealAIEngine
    # + registrar en AI_ENGINE_ALLOWLIST (apps/ai_engine/registry.py)
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata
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
    phonetic_score_from_keys as _phonetic_score_from_keys,
)

logger = logging.getLogger(__name__)

# Tope del cache de embeddings por instancia del engine. Con 768 floats
# (BERT-base) son ~60 MB. Ajustable si el worker tiene poca RAM.
_EMBED_CACHE_MAXSIZE = 20_000

# Tope del sub-batch para emitir progreso en validate_niza. Cada sub-batch
# de 512 términos supone ~5% del progreso 45→65 (con 15 259 términos).
_NIZA_PROGRESS_CHUNK = 512

# Tope de refs por tick de progreso en analyze_interferences.
_REFS_PROGRESS_CHUNK = 100


# =============================================================================
# Importación diferida de dependencias opcionales
# =============================================================================

_OPTIONAL_LOCK = threading.Lock()
_OPTIONAL_LOADED: dict[str, Any] = {}


def _load(name: str) -> Any:
    """Importa un módulo opcional una sola vez (thread-safe)."""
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
    """Acceso defensivo: funciona con dicts y objetos indistintamente."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _emit(progress_cb: Callable[[int, str], None] | None, pct: int, stage: str) -> None:
    """Llama al callback si existe, con clamp a 0..100 y swallow de errores."""
    if progress_cb is None:
        return
    try:
        progress_cb(max(0, min(100, int(pct))), stage)
    except Exception:  # noqa: BLE001
        # Un fallo del callback no debe romper el motor.
        pass


# =============================================================================
# Helpers de similitud vectorial
# =============================================================================


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


# =============================================================================
# Parsing de fechas (para OCR del poder)
# =============================================================================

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


# =============================================================================
# Motor
# =============================================================================


class RealAIEngine(AIEngine):
    """Motor real (CNN + fonético + Transformer + OCR + plantilla dictamen)."""

    _vision_lock = threading.Lock()
    _semantic_lock = threading.Lock()
    _ocr_lock = threading.Lock()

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

        self._vision_model: Any = None
        self._semantic_model: Any = None
        self._tesseract_ready: bool = False

        # Cache de embeddings de texto (crítico con catálogos grandes: Niza
        # tiene ~15k términos; sin cache son minutos por examen en CPU).
        self._embed_cache: dict[str, np.ndarray] = {}
        self._embed_cache_lock = threading.Lock()

        # Flag de warmup completado (para logs solo-una-vez y evitar re-entrar
        # en las properties en cada llamada). No implica thread-safety por sí
        # solo: cada property tiene su propio Lock.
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
        """Precarga eagerly torch + sentence_transformers + pesos + tesseract.

        Idempotente y thread-safe. Llamado desde:
          - ``config/celery.py::worker_ready`` (boot del worker).
          - ``apps/exams/tasks.py::_warmup_engine_safe`` (red de seguridad).
          - ``scripts/bench_analisis.py --clear-cache`` (cold start controlado).

        Pagar el coste aquí (no en ``analyze_interferences``) es lo que evita
        que la UI se quede clavada al 15 % durante ~40 s en Windows. El bench
        midió 38.6 s de import + 3.3 s de carga de pesos dentro de
        ``analyze_interferences`` antes de este cambio.

        Los fallos se loguean y NO se propagan si ``allow_fallback=True``.
        Con ``allow_fallback=False`` (producción), un fallo de un recurso
        estrictamente necesario (modelo semántico) sí se propaga: mejor
        fallar en el boot del worker que en el primer request del usuario.
        """
        if self._warmup_done:
            return  # no-op instantáneo
        with self._warmup_lock:
            if self._warmup_done:
                return
            self._warmup_locked()

    def _warmup_locked(self) -> None:
        t_start = time.perf_counter()
        logger.info("[warmup] Iniciando precarga del motor %s…", type(self).__name__)

        # 1) Modelo semántico (~14.5 s: import torch + SentenceTransformer)
        t0 = time.perf_counter()
        try:
            self.semantic_model
            logger.info("[warmup] semantic_model listo (%.2fs)", time.perf_counter() - t0)
        except Exception as exc:  # noqa: BLE001
            if not self.allow_fallback:
                raise
            logger.warning(
                "[warmup] semantic_model falló (%.2fs): %s",
                time.perf_counter() - t0,
                str(exc)[:200],
            )

        # 2) Modelo visual (~1.5 s, opcional)
        vision_weights = self.base_dir / "vision" / "efficientnet_b0.pth"
        if vision_weights.exists():
            t1 = time.perf_counter()
            try:
                self.vision_model
                logger.info("[warmup] vision_model listo (%.2fs)", time.perf_counter() - t1)
            except Exception as exc:  # noqa: BLE001
                if not self.allow_fallback:
                    raise
                logger.warning(
                    "[warmup] vision_model falló (%.2fs): %s",
                    time.perf_counter() - t1,
                    str(exc)[:200],
                )

        # 3) Tesseract EN BACKGROUND (Windows: ~19 s por antivirus cold-start).
        #    El warmup principal NO espera: el flag _warmup_done se pone tras
        #    semantic+vision. Si llega un OCR antes de que el thread termine,
        #    _configure_tesseract() bloquea en _ocr_lock hasta que acabe (o
        #    inicializa él mismo si el thread falló); es transparente.
        if bool(_field(settings, "AI_WARMUP_TESSERACT", True)):
            threading.Thread(
                target=self._warmup_tesseract_bg,
                daemon=True,
                name="tesseract-warmup",
            ).start()
        else:
            logger.info("[warmup] tesseract warmup deshabilitado (AI_WARMUP_TESSERACT=false)")

        self._warmup_done = True
        logger.info(
            "[warmup] Motor principal caliente en %.2fs (tesseract en background)",
            time.perf_counter() - t_start,
        )

    def _warmup_tesseract_bg(self) -> None:
        """Warmup de tesseract en background (no-op si ya está listo)."""
        t0 = time.perf_counter()
        try:
            ok = self._configure_tesseract()
            if ok:
                logger.info("[warmup:bg] tesseract listo (%.2fs)", time.perf_counter() - t0)
            else:
                logger.info("[warmup:bg] tesseract no disponible (fallback permitido)")
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[warmup:bg] tesseract falló (%.2fs): %s",
                time.perf_counter() - t0,
                str(exc)[:200],
            )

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
                    f"Pesos visuales ausentes en {weights}. "
                    "Ejecuta: python ml_models/download_models.py --only vision"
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
                    f"Modelo semántico ausente en {path}. "
                    "Ejecuta: python ml_models/download_models.py --only semantic"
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
            except Exception as exc:  # noqa: BLE001
                if self.allow_fallback:
                    logger.warning("Fallo cargando modelo semántico: %s", exc)
                    return None
                raise RuntimeError(
                    f"No se pudo cargar el modelo semántico desde {path}. "
                    "Regenera con: python ml_models/download_models.py --only semantic. "
                    f"Causa: {exc}"
                ) from exc
            logger.info("Modelo semántico cargado (%s)", path)
            return self._semantic_model

    def _ensure_modules(self, path: Path) -> None:
        """Verifica modules.json y repara 1_Pooling si falta."""
        modules_json = path / "modules.json"
        if not modules_json.exists():
            raise RuntimeError(
                f"Falta {modules_json}: modelo semántico incompleto. "
                "Regenera con: python ml_models/download_models.py --only semantic"
            )
        try:
            modules = json.loads(modules_json.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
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
                    logger.warning("Submódulo ausente %s; continuando (fallback).", sub_dir)
                    continue
                raise RuntimeError(
                    f"Submódulo ausente: {sub_dir}. "
                    "Regenera con: python ml_models/download_models.py --only semantic"
                )

    def _create_pooling_config(self, path: Path, pooling_dir: Path) -> None:
        """Crea 1_Pooling/config.json con mean pooling si falta."""
        pooling_dir.mkdir(parents=True, exist_ok=True)
        hidden_size = 768
        cfg_path = path / "config.json"
        if cfg_path.exists():
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                hidden_size = int(cfg.get("hidden_size", 768))
            except Exception:  # noqa: BLE001
                pass
        pooling_config = {
            "word_embedding_dimension": hidden_size,
            "pooling_mode_cls_token": False,
            "pooling_mode_mean_tokens": True,
            "pooling_mode_max_tokens": False,
            "pooling_mode_mean_sqrt_len_tokens": False,
        }
        (pooling_dir / "config.json").write_text(
            json.dumps(pooling_config, indent=2),
            encoding="utf-8",
        )
        logger.warning(
            "Creado %s (mean pooling, dim=%d).",
            pooling_dir / "config.json",
            hidden_size,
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
                raise RuntimeError(
                    "pytesseract no instalado. pip install -r requirements-real-ai.txt"
                )
            cmd = _field(settings, "TESSERACT_CMD", "")
            if cmd:
                pytesseract.pytesseract.tesseract_cmd = cmd
            try:
                pytesseract.get_tesseract_version()
            except Exception as exc:  # noqa: BLE001
                if self.allow_fallback:
                    logger.warning("Tesseract no responde: %s", exc)
                    return False
                raise RuntimeError(
                    f"Tesseract no responde ({exc}). Instálalo y configura "
                    "TESSERACT_CMD en .env, o ponlo en el PATH."
                ) from exc
            self._tesseract_ready = True
            return True

    # ----------------------------------------------------------- 1) interfer.

    def analyze_interferences(
        self,
        ctx: SignContext,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> InterferenceResult:
        """Interferencias vs ``reference_trademarks`` de SignContext.

        Emite progreso 15→45 (configurable: si no hay refs, no emite).
        Optimizaciones: ``cur_phonetic`` una vez fuera del bucle; fonética y
        semántica se leen precomputadas de ``ref["phonetic_key"]`` y
        ``ref["embedding"]`` si vienen del catálogo (sin re-encode).

        Defensa en profundidad: ``self.warmup()`` al inicio garantiza que el
        motor esté caliente aunque el caller no lo haya hecho. Es no-op si ya
        se llamó en ``worker_ready`` o en ``_warmup_engine_safe``.
        """
        _emit(progress_cb, 15, "Interferencias")
        self.warmup()  # no-op si ya caliente

        name = ctx.trademark_name or ""
        desc = ctx.sign_description or ""
        niza = int(ctx.niza_class or 0)
        image = ctx.sign_image_path
        refs: list[Any] = list(ctx.reference_trademarks or [])

        if not refs:
            logger.info(
                "SignContext sin 'reference_trademarks' para %s: interferences vacío.",
                ctx.exam_id,
            )
            _emit(progress_cb, 45, "Interferencias (sin refs)")
            return InterferenceResult(items=[])

        cur_text = f"{name}. {desc}".strip()
        cur_sem = self._embed_text(cur_text) if cur_text else None
        cur_vis = self._embed_image(image) if image else None
        cur_phonetic = _phonetic_key(name) if name else ""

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

            v_score = 0.0
            if cur_vis is not None and r_img:
                r_vis = self._embed_image(r_img)
                if r_vis is not None:
                    v_score = _cosine(cur_vis, r_vis) * 100.0

            r_phonetic = _field(ref, "phonetic_key") or (_phonetic_key(r_name) if r_name else "")
            p_score = _phonetic_score_from_keys(cur_phonetic, r_phonetic)

            r_sem = _field(ref, "embedding")
            if r_sem is not None:
                precomputed_sem += 1
            elif cur_sem is not None and (r_name or r_desc):
                r_sem = self._embed_text(f"{r_name}. {r_desc}".strip() or r_name)
                if r_sem is not None:
                    on_the_fly_sem += 1

            if cur_sem is not None and r_sem is not None:
                s_score = _cosine(cur_sem, r_sem) * 100.0
            else:
                s_score = self._jaccard(cur_text, r_name) * 100.0

            fused = (
                self.visual_weight * v_score
                + self.phonetic_weight * p_score
                + self.semantic_weight * s_score
            )
            if niza and r_class and niza != r_class:
                fused *= 0.85

            # Progreso fino: 15→45 durante el bucle (cada _REFS_PROGRESS_CHUNK).
            if n_refs > _REFS_PROGRESS_CHUNK and i % _REFS_PROGRESS_CHUNK == 0:
                pct = 15 + int(30 * i / n_refs)
                _emit(progress_cb, pct, f"Interferencias ({i}/{n_refs})")

            if fused < self.interference_threshold:
                continue

            sim_types: list[str] = []
            if v_score >= 60:
                sim_types.append("VISUAL")
            if p_score >= 60:
                sim_types.append("PHONETIC")
            if s_score >= 60:
                sim_types.append("SEMANTIC")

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
        """Valida productos contra el glosario de SignContext.

        Emite progreso 45→65 durante el batch encode del glosario (si hace
        falta codificar). Con el precomputed cargado (``entry["embedding"]``
        presente), no emite (es instantáneo). Con ~15k términos sin
        precomputed, se rompe en sub-lotes de 512 para que el usuario vea
        el número moverse.

        Defensa en profundidad: ``self.warmup()`` al inicio (no-op si ya
        caliente). Sin esto, el primer ``validate_niza`` pagaría el import
        de sentence_transformers si ``analyze_interferences`` no se hubiera
        llamado antes (flujo atípico pero posible).
        """
        self.warmup()  # no-op si ya caliente

        products = tuple(ctx.products or ())
        glossary = list(ctx.glossary or [])

        if not products:
            return NizaValidationResult(items=[], overall_confidence=0.0, summary="Sin productos.")

        if not glossary:
            logger.info(
                "SignContext sin 'glossary' para %s: Niza devolverá items sin sugerencia.",
                ctx.exam_id,
            )

        # ---- Batch pre-compute en sub-lotes para emitir progreso ----
        terms_to_encode: list[str] = []
        for entry in glossary:
            if _field(entry, "embedding") is not None:
                continue
            t = str(_field(entry, "term", "") or "")
            if t and t not in self._embed_cache:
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
                        pct = 45 + int(20 * done / n)  # 45→65
                        _emit(
                            progress_cb,
                            pct,
                            f"Clasificación de Niza ({done}/{n} términos)",
                        )
                    if vectors_list:
                        vectors_all = np.concatenate(vectors_list, axis=0)
                        with self._embed_cache_lock:
                            for term, vec in zip(terms_to_encode, vectors_all):
                                if len(self._embed_cache) < _EMBED_CACHE_MAXSIZE:
                                    self._embed_cache[term] = np.asarray(vec, dtype=np.float32)
                    logger.info(
                        "Batch encoding completado: %d nuevos embeddings cacheados.",
                        n,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Fallo batch encoding: %s; se cae a embedding uno-a-uno.",
                        exc,
                    )

        # ---- Validación producto a producto ----
        items: list[NizaItemResult] = []
        for prod in products:
            if isinstance(prod, tuple):
                term = str(prod[0] or "")
                current = int(prod[1] or 0)
            else:
                term = str(_field(prod, "term", "") or "")
                current = int(_field(prod, "niza_class", 0) or 0)

            best_class, best_score = current, 0.0
            t_emb = self._embed_text(term) if term else None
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
                    best_score, best_class = score, e_class

            is_valid = best_class == current or best_score < self.niza_threshold
            obs = ""
            if not is_valid:
                obs = (
                    f"Posible reclasificación: {current} → {best_class} "
                    f"(confianza {best_score:.0f}%)"
                )
            items.append(
                NizaItemResult(
                    term=term,
                    current_class=current,
                    suggested_class=best_class,
                    confidence=round(best_score / 100.0, 4),  # 0–1
                    is_valid=is_valid,
                    observation=obs,
                )
            )

        overall = sum(i.confidence for i in items) / len(items) if items else 0.0
        reclass = sum(1 for i in items if not i.is_valid)
        summary = f"Validados {len(items)} productos; {reclass} con posible reclasificación."
        _emit(progress_cb, 65, "Niza completada")
        return NizaValidationResult(
            items=items,
            overall_confidence=round(overall, 4),
            summary=summary,
        )

    # ------------------------------------------------------ 3) distintividad

    def evaluate_distinctiveness(self, ctx: SignContext) -> DistinctivenessResult:
        name = ctx.trademark_name or ""
        desc = ctx.sign_description or ""
        products = tuple(ctx.products or ())

        generic = self._is_generic(name)
        descriptive = self._is_descriptive(name, desc, products)
        lacks = generic or descriptive

        if generic:
            level, conf = "NONE", 0.85
            expl = (
                f"'{name}' es un término genérico del sector: no identifica "
                "un origen empresarial concreto."
            )
            ref = "Art. 3.1.b) Decreto-Ley 203/2000 (signos genéricos)."
        elif descriptive:
            level, conf = "LOW", 0.75
            expl = (
                f"'{name}' describe características de los productos/servicios "
                "reivindicados, sin aportar distintividad."
            )
            ref = "Art. 3.1.c) Decreto-Ley 203/2000 (signos descriptivos)."
        else:
            level, conf = "MEDIUM", 0.65
            expl = (
                "El signo no es genérico ni descriptivo; aporta distintividad "
                "suficiente para identificar los productos/servicios."
            )
            ref = "Art. 3.1 Decreto-Ley 203/2000."

        return DistinctivenessResult(
            level=level,
            is_generic=generic,
            is_descriptive=descriptive,
            is_lacking=lacks,
            confidence=conf,
            explanation=expl,
            normative_reference=ref,
            suggestions=[],
        )

    # --------------------------------------------------------------- 4) OCR

    def ocr_power(self, ctx: SignContext) -> PowerValidationResult:
        doc_path = ctx.power_document_path
        filing = ctx.filed_at

        def _empty(issue_msg: str) -> PowerValidationResult:
            return PowerValidationResult(
                document_name="",
                document_url="",
                ocr_text="",
                fields=PowerFields(
                    holder_name=ctx.applicant_name or "",
                    representative_name=ctx.representative_name or "",
                    power_number=ctx.power_number or "",
                    power_date=ctx.power_date.isoformat() if ctx.power_date else None,
                    valid_until=None,
                ),
                issues=[PowerIssue(field="document", message=issue_msg, severity="ERROR")],
                bounding_boxes=[],
                ocr_confidence=0.0,
            )

        if not doc_path or not Path(str(doc_path)).exists():
            return _empty("No se adjuntó poder notarial o el archivo no existe.")

        text = self._ocr_file(Path(str(doc_path)))
        if not text:
            return _empty("El OCR no devolvió texto (Tesseract no disponible o archivo ilegible).")

        dates = _extract_dates(text)
        if not dates:
            return PowerValidationResult(
                document_name=Path(str(doc_path)).name,
                document_url="",
                ocr_text=text[:5000],
                fields=PowerFields(
                    holder_name=ctx.applicant_name or "",
                    representative_name=ctx.representative_name or "",
                    power_number=ctx.power_number or "",
                    power_date=None,
                    valid_until=None,
                ),
                issues=[
                    PowerIssue(
                        field="power_date",
                        message="No se pudo extraer la fecha del poder del OCR.",
                        severity="WARNING",
                    )
                ],
                bounding_boxes=[],
                ocr_confidence=0.5,
            )

        power_date = min(dates)
        issues: list[PowerIssue] = []
        if filing is not None and power_date >= filing:
            issues.append(
                PowerIssue(
                    field="power_date",
                    message=(
                        f"El poder ({power_date.isoformat()}) debe ser anterior "
                        f"a la presentación ({filing.isoformat()})."
                    ),
                    severity="ERROR",
                )
            )

        return PowerValidationResult(
            document_name=Path(str(doc_path)).name,
            document_url="",
            ocr_text=text[:5000],
            fields=PowerFields(
                holder_name=ctx.applicant_name or "",
                representative_name=ctx.representative_name or "",
                power_number=ctx.power_number or "",
                power_date=power_date.isoformat(),
                valid_until=None,
            ),
            issues=issues,
            bounding_boxes=[],
            ocr_confidence=0.85 if not issues else 0.7,
        )

    # ---------------------------------------------------------- 5) dictamen

    def draft_dictamen(self, ctx: SignContext, bundle: AnalysisBundle) -> DraftDictamenResult:
        name = ctx.trademark_name or ""
        file_number = ctx.file_number or ctx.exam_id
        applicant = ctx.applicant_name or ""
        niza = ctx.niza_class

        interferences = list(bundle.interferences.items or [])
        niza_res = bundle.niza
        dist_res = bundle.distinctiveness

        if dist_res.is_lacking:
            recommendation = "REJECT"
            reason = dist_res.explanation or "Signo no distintivo."
        elif interferences and interferences[0].score >= 85:
            recommendation = "REJECT"
            reason = (
                f"Interferencia crítica con '{interferences[0].trademark_name}' "
                f"(score {interferences[0].score:.1f})."
            )
        elif interferences and interferences[0].score >= 60:
            recommendation = "OBSERVE"
            reason = (
                f"Riesgo de confusión con '{interferences[0].trademark_name}' "
                f"(score {interferences[0].score:.1f}); requiere revisión."
            )
        else:
            recommendation = "APPROVE"
            reason = "Sin interferencias relevantes y con distintividad suficiente."

        confidences: list[float] = []
        if interferences:
            confidences.append(float(interferences[0].score))
        if niza_res is not None:
            confidences.append(float(niza_res.overall_confidence or 0))
        confidence = round(sum(confidences) / len(confidences), 2) if confidences else 0.0

        analysis_lines = [
            f"Expediente: {file_number}",
            f"Signo: {name}",
            f"Solicitante: {applicant}",
            f"Clase Niza: {niza}",
            "",
            "1. ANÁLISIS DE INTERFERENCIAS",
        ]
        if interferences:
            for m in interferences:
                analysis_lines.append(
                    f"  - {m.trademark_name} (clase {m.niza_class}): "
                    f"score {m.score:.1f} — {m.explanation}"
                )
        else:
            analysis_lines.append("  Sin interferencias por encima del umbral.")

        analysis_lines += ["", "2. CLASIFICACIÓN DE NIZA"]
        if niza_res is not None and niza_res.items:
            for it in niza_res.items:
                obs = it.observation or "Correcta"
                analysis_lines.append(f"  - {it.term}: {obs}")
        else:
            analysis_lines.append("  Sin validación de Niza.")

        analysis_lines += ["", "3. DISTINTIVIDAD", f"  {dist_res.explanation}"]
        analysis_lines.append(f"  Normativa: {dist_res.normative_reference}")

        legal_basis = [dist_res.normative_reference] if dist_res.normative_reference else []
        legal_basis.append("Decreto-Ley 203/2000, Art. 3.1 (distintividad).")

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
        """Embedding del texto, cacheado por instancia (thread-safe)."""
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
                text,
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )
            result = np.asarray(vec, dtype=np.float32)
        except Exception as exc:  # noqa: BLE001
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
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fallo embedding imagen %s: %s", path, exc)
            return None

    def _ocr_file(self, path: Path) -> str:
        if not self._configure_tesseract():
            return ""
        try:
            import pytesseract
            from PIL import Image

            if path.suffix.lower() == ".pdf":
                return (
                    "OCR PDF no soportado en este entorno. Convierte el PDF a "
                    "PNG (pdftoppm/pdf2image) o instala poppler."
                )
            return pytesseract.image_to_string(Image.open(path), lang="spa") or ""
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fallo OCR %s: %s", path, exc)
            return ""

    def _explain(self, v: float, p: float, s: float, fused: float) -> str:
        parts: list[str] = []
        if v >= 60:
            parts.append(f"aspecto visual similar ({v:.0f})")
        if p >= 60:
            parts.append(f"pronunciación parecida ({p:.0f})")
        if s >= 60:
            parts.append(f"significado próximo ({s:.0f})")
        if not parts:
            parts.append("similitud moderada en algún criterio")
        return "Interferencia por " + ", ".join(parts) + f"; score global {fused:.0f}."

    def _jaccard(self, a: str, b: str) -> float:
        sa = set(_normalize(a).split())
        sb = set(_normalize(b).split())
        if not sa or not sb:
            return 0.0
        return len(sa & sb) / len(sa | sb)

    def _is_generic(self, name: str) -> bool:
        generic = {
            "TIENDA",
            "CAFE",
            "CAFÉ",
            "RON",
            "AZUCAR",
            "AZÚCAR",
            "MIEL",
            "AGUA",
            "CERVEZA",
            "VINO",
            "PAN",
            "ARROZ",
            "TABACO",
            "HABANA",
            "CUBA",
            "CUBANO",
            "CUBANA",
            "NACIONAL",
            "IMPORTADO",
        }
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
