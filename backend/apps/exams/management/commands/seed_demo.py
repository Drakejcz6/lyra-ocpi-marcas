"""Comando `seed_demo`: siembra datos demo idempotentes para la intranet OCPI.

Ejecuta: python manage.py seed_demo [--force]

Crea usuarios por rol, el corpus de marcas de referencia del stub, el glosario
de Niza, versiones del modelo, 20 exámenes con análisis REAL del motor stub,
borradores de dictamen, 3 decisiones con feedback y 1 lote COMPLETED. Todo
dentro de una transacción; `--force` elimina y vuelve a crear la siembra.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.batch.models import BatchJob
from apps.batch.services import create_batch
from apps.batch.tasks import process_batch
from apps.common.jobs import create_job
from apps.decisions.services import submit_decision
from apps.dictamen.services import generate_draft
from apps.exams.models import Applicant, Exam, ExamProduct, ExamStatus, Representative, SignType
from apps.exams.tasks import run_analysis
from apps.feedback.services import submit_feedback
from apps.glossary.models import NizaGlossaryItem
from apps.model_registry.models import ModelVersion, VersionStatus
from apps.trademarks.models import ReferenceTrademark

PASSWORDS = {
    "examinador1": "OcpiExamen#2025",
    "supervisor1": "OcpiSupervisor#2025",
    "admin1": "OcpiAdmin#2025",
}

ROLES = {
    "examinador1": Role.EXAMINER,
    "supervisor1": Role.SUPERVISOR,
    "admin1": Role.ADMIN,
}

FULL_NAMES = {
    "examinador1": ("Yusmila", "Rodríguez"),
    "supervisor1": ("Ernesto", "Pérez"),
    "admin1": ("Marta", "González"),
}

# Corpus idéntico al del stub (apps/ai_engine/stub.py) para coherencia demo.
REFERENCE_MARKS = (
    ("CAFÉ CUBANO", "Compañía Café Cuba S.A.", 30, "NATIONAL", "RC-2019-0451"),
    ("HABANA DORADA", "Destilería Habana S.A.", 33, "NATIONAL", "RC-2020-1187"),
    ("ISLA VERDE", "Agroindustrial Isla S.A.", 31, "NATIONAL", "RC-2018-0233"),
    ("TROPICANA SUN", "Bebidas del Caribe Ltd.", 32, "INTERNATIONAL", "INT-88021"),
    ("PIONERO", "Calzado Pionero S.A.", 25, "NATIONAL", "RC-1997-0102"),
    ("GUAYABERA REAL", "Confecciones Real S.A.", 25, "NATIONAL", "RC-2015-0789"),
    ("FARO DEL ESTE", "Inversiones Faro S.A.", 36, "NATIONAL", "RC-2021-0540"),
    ("MIEL DE MAYABE", "Apícola Mayabe S.A.", 30, "NATIONAL", "RC-2016-0348"),
    ("CRISTAL AZUL", "Cerámicas Cristal S.A.", 21, "NATIONAL", "RC-2012-0066"),
    ("VAPOR CRIOLLO", "Bebidas Criollas S.A.", 32, "NATIONAL", "RC-2022-0915"),
)

GLOSSARY_ITEMS = (
    (25, "Calzado", "Calzado y partes de calzado", ["zapatos", "botas", "sandalias"]),
    (25, "Camiseta", "Prendas de vestir superiores", ["playera", "remera"]),
    (25, "Guayabera", "Camisa tropical de bolsillos", ["camisa guayabera"]),
    (30, "Café", "Café en grano, molido o en cápsulas", ["coffee", "café tostado"]),
    (30, "Miel", "Producto apícola para alimentación", ["miel de abeja"]),
    (30, "Azúcar", "Edulcorante de caña o remolacha", ["sugar"]),
    (32, "Agua mineral", "Aguas embotelladas sin gas", ["agua embotellada"]),
    (32, "Refrescos", "Bebidas no alcohólicas carbonatadas", ["sodas"]),
    (33, "Ron", "Bebidas alcohólicas destiladas de caña", ["aguardiente de caña"]),
    (33, "Vino", "Bebidas alcohólicas fermentadas de uva", ["wine"]),
    (35, "Publicidad", "Servicios de publicidad y difusión comercial", ["advertising"]),
    (35, "Comercio al por menor", "Venta minorista de productos", ["minorista"]),
    (36, "Seguros", "Servicios financieros de aseguramiento", ["insurance"]),
    (21, "Vajilla", "Utensilios y recipientes para la mesa", ["platos", "cristalería"]),
    (11, "Lámparas", "Aparatos de iluminación y alumbrado", ["focos", "bombillas"]),
)

MODEL_VERSIONS = (
    (
        "v1.0.0",
        {"precision": 0.81, "recall": 0.78, "f1": 0.795, "accuracy": 0.84},
        VersionStatus.ARCHIVED,
        30,
    ),
    (
        "v1.1.0",
        {"precision": 0.82, "recall": 0.80, "f1": 0.810, "accuracy": 0.85},
        VersionStatus.ARCHIVED,
        22,
    ),
    (
        "v1.2.0",
        {"precision": 0.84, "recall": 0.82, "f1": 0.830, "accuracy": 0.86},
        VersionStatus.ARCHIVED,
        14,
    ),
    (
        "v1.3.0",
        {"precision": 0.86, "recall": 0.84, "f1": 0.850, "accuracy": 0.88},
        VersionStatus.ARCHIVED,
        7,
    ),
    (
        "v1.4.2",
        {"precision": 0.88, "recall": 0.86, "f1": 0.870, "accuracy": 0.90},
        VersionStatus.ACTIVE,
        0,
    ),
)

APPLICANTS = (
    ("Industrias Alimentarias Cuba S.A.", "CU-830101", "Av. Independencia 205, Boyeros, La Habana"),
    ("Combinado Lácteo Habana S.A.", "CU-830202", "Calle 42 No. 1503, Playa, La Habana"),
    ("Frutas Selectas del Este", "CU-830303", "Reparto Vigía 45, Santiago de Cuba"),
    ("Textiles Villa Clara S.A.", "CU-830404", "Carretera Central 78, Santa Clara"),
    ("Cosméticos Nacional S.A.", "CU-830505", "Calle Martí 12, Camagüey"),
    ("Financiera Ocpi Servicios", "CU-830606", "Zona Portuaria 5, La Habana Vieja"),
)

REPRESENTATIVES = (
    ("Lic. Ana Teresa Duarte", "Bufete Duarte & Asociados", "P-2024-0311"),
    ("Lic. Jorge Luis Ferrer", "Bufete Ferrer y Cía.", "P-2024-0522"),
    ("Lic. Elena M. Cárdenas", "Consultoría Jurídica OCPI", "P-2025-0143"),
)

# (file_number, nombre, clase, signo, productos, representante, poder, analizar)
# representante: None (sin poder -> WARNING), True (poder válido), "posterior" (ERROR)
EXAMS = (
    (
        "OS-2025-0001",
        "SOL CARIBE",
        25,
        SignType.WORD,
        [("Calzado deportivo", 25), ("Sandalias", 25)],
        True,
        None,
        True,
    ),
    ("OS-2025-0002", "CAFE CUBANO", 30, SignType.WORD, [("Café molido", 30)], True, None, True),
    (
        "OS-2025-0003",
        "HABANA AZUL",
        32,
        SignType.MIXED,
        [("Agua mineral embotellada", 32)],
        True,
        None,
        True,
    ),
    ("OS-2025-0004", "ORIENTE AZUL", 33, SignType.WORD, [("Ron añejo", 33)], True, None, True),
    ("OS-2025-0005", "MIEL DORADA", 30, SignType.WORD, [("Miel natural", 30)], True, None, True),
    (
        "OS-2025-0006",
        "BANCO ORIENTAL",
        36,
        SignType.WORD,
        [("Seguros generales", 36)],
        True,
        None,
        True,
    ),
    (
        "OS-2025-0007",
        "GUAYABERA NUEVA",
        25,
        SignType.WORD,
        [("Guayaberas de lino", 25), ("Camisas tropicales", 25)],
        True,
        None,
        True,
    ),
    (
        "OS-2025-0008",
        "ESTRELLA ORIENTAL",
        21,
        SignType.FIGURATIVE,
        [("Vajillas de porcelana", 21)],
        True,
        None,
        True,
    ),
    (
        "OS-2025-0009",
        "FOCO LUMINOSO",
        11,
        SignType.MIXED,
        [("Lámparas LED", 11)],
        True,
        None,
        False,
    ),
    (
        "OS-2025-0010",
        "PUBLICIDAD ORIENTE",
        35,
        SignType.WORD,
        [("Servicios de publicidad", 35)],
        True,
        None,
        False,
    ),
    (
        "OS-2025-0011",
        "TROPICANA SOL",
        32,
        SignType.WORD,
        [("Bebidas no alcohólicas", 32), ("Jugos de frutas", 32)],
        True,
        None,
        True,
    ),
    (
        "OS-2025-0012",
        "CRISTAL BLANCO",
        21,
        SignType.FIGURATIVE,
        [("Cristalería fina", 21)],
        "posterior",
        None,
        True,
    ),
    (
        "OS-2025-0013",
        "LUNA NUEVA",
        3,
        SignType.WORD,
        [("Cosméticos para el rostro", 3)],
        "posterior",
        None,
        True,
    ),
    (
        "OS-2025-0014",
        "VAPOR CRIOLLO SUR",
        32,
        SignType.WORD,
        [("Bebidas energéticas", 32)],
        "posterior",
        None,
        True,
    ),
    (
        "OS-2025-0015",
        "FARO OCCIDENTAL",
        36,
        SignType.WORD,
        [("Servicios financieros", 36)],
        True,
        None,
        False,
    ),
    (
        "OS-2025-0016",
        "PIONERO VERDE",
        25,
        SignType.WORD,
        [("Calzado infantil", 25)],
        True,
        None,
        False,
    ),
    (
        "OS-2025-0017",
        "RON MAYABE",
        33,
        SignType.WORD,
        [("Ron añejo premium", 33)],
        True,
        None,
        False,
    ),
    (
        "OS-2025-0018",
        "AZÚCAR CUBANA",
        30,
        SignType.WORD,
        [("Azúcar refinada", 30)],
        None,
        None,
        False,
    ),
    (
        "OS-2025-0019",
        "JUGO TROPICAL",
        32,
        SignType.THREE_D,
        [("Jugos de frutas", 32)],
        None,
        None,
        False,
    ),
    (
        "OS-2025-0020",
        "TIENDA IDEAL",
        35,
        SignType.WORD,
        [("Comercio al por menor", 35)],
        None,
        None,
        False,
    ),
)

DECISIONS = (
    # (file_number, tipo, justificación >=20) — el 1º acepta, luego corrige y rechaza.
    ("OS-2025-0001", "accept", "Sin interferencias relevantes y la documentación está correcta."),
    (
        "OS-2025-0003",
        "correct",
        "La clase de Niza indicada por la IA no corresponde con el producto principal.",
    ),
    (
        "OS-2025-0004",
        "reject",
        "Riesgo de confusión con la marca HABANA DORADA registrada en la clase 33.",
    ),
)

DRAFTS = (
    "OS-2025-0002",
    "OS-2025-0005",
    "OS-2025-0006",
    "OS-2025-0007",
    "OS-2025-0011",
    "OS-2025-0013",
)

BATCH_FILE_NAMES = ("lote-solicitud-cafe.pdf", "lote-solicitud-agua.png", "lote-solicitud-ron.jpg")


class Command(BaseCommand):
    """Siembra datos demo completos e idempotentes (ver módulo)."""

    help = "Siembra usuarios, corpus, glosario, exámenes con análisis real y datos demo."

    def add_arguments(self, parser) -> None:  # type: ignore[no-untyped-def]
        parser.add_argument(
            "--force",
            action="store_true",
            help="Elimina la siembra previa (exámenes OS-2025-, corpus, versiones) y la recrea.",
        )

    # ------------------------------------------------------------- limpieza --
    def _limpiar(self) -> None:
        """Borra la siembra previa (en cascada con los resultados de análisis)."""
        Exam.objects.filter(file_number__in=[row[0] for row in EXAMS]).delete()
        Exam.objects.filter(file_number__startswith="BATCH-").delete()
        BatchJob.objects.all().delete()
        ReferenceTrademark.objects.filter(name__in=[m[0] for m in REFERENCE_MARKS]).delete()
        NizaGlossaryItem.objects.filter(term__in=[g[1] for g in GLOSSARY_ITEMS]).delete()
        ModelVersion.objects.filter(version__in=[v[0] for v in MODEL_VERSIONS]).delete()
        self.stdout.write("Siembra previa eliminada (--force).")

    # --------------------------------------------------------------- siembra --
    def _sembrar_usuarios(self) -> None:
        for username, password in PASSWORDS.items():
            user, creado = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": f"{username}@ocpi.cu",
                    "role": ROLES[username],
                    "first_name": FULL_NAMES[username][0],
                    "last_name": FULL_NAMES[username][1],
                },
            )
            if creado:
                user.set_password(password)
                user.save(update_fields=["password"])
            elif user.role != ROLES[username] or not user.is_active:
                user.role = ROLES[username]
                user.is_active = True
                user.set_password(password)
                user.save(update_fields=["role", "is_active", "password"])
        self._users = {u.username: u for u in User.objects.filter(username__in=PASSWORDS)}

    def _sembrar_corpus_y_glosario(self) -> None:
        for name, holder, klass, source, registration in REFERENCE_MARKS:
            ReferenceTrademark.objects.get_or_create(
                name=name,
                defaults={
                    "holder": holder,
                    "niza_class": klass,
                    "source": source,
                    "registration_number": registration,
                },
            )
        for klass, term, desc, synonyms in GLOSSARY_ITEMS:
            NizaGlossaryItem.objects.get_or_create(
                term=term,
                defaults={"niza_class": klass, "class_description": desc, "synonyms": synonyms},
            )

    def _sembrar_versiones(self) -> None:
        hoy = timezone.now()
        for version, metrics, status, dias_atras in MODEL_VERSIONS:
            mv, creado = ModelVersion.objects.get_or_create(
                version=version,
                defaults={
                    "status": status,
                    "metrics": metrics,
                    "notes": "Versión demo del motor de IA (entrenamiento simulado).",
                },
            )
            if creado:
                # trained_at es auto_now_add: se reordena para el histórico legible.
                ModelVersion.objects.filter(pk=mv.pk).update(
                    trained_at=hoy - timedelta(days=dias_atras + 1)
                )
        activos = ModelVersion.objects.filter(status=VersionStatus.ACTIVE)
        if activos.count() != 1:
            # Consistencia: solo v1.4.2 queda ACTIVE.
            activos.exclude(version="v1.4.2").update(
                status=VersionStatus.ARCHIVED, rollback_reason="Ajuste de siembra demo"
            )
            ModelVersion.objects.filter(version="v1.4.2").update(status=VersionStatus.ACTIVE)

    def _sembrar_examenes(self) -> None:
        hoy = timezone.now().date()
        self._exams: dict[str, Exam] = {}
        for indice, (file_number, name, klass, signo, products, rep, _, _) in enumerate(EXAMS):
            applicant_name, tax_id, address = APPLICANTS[indice % len(APPLICANTS)]
            applicant, _ = Applicant.objects.get_or_create(
                name=applicant_name,
                defaults={"tax_id": tax_id, "address": address, "country": "CU"},
            )
            defaults = {
                "trademark_name": name,
                "sign_type": signo,
                "sign_description": f"Signo {signo.lower()} con elementos gráficos propios.",
                "applicant": applicant,
                "niza_class": klass,
                "filed_at": hoy - timedelta(days=30 - indice),
                "assigned_to": self._users["examinador1"] if indice % 2 == 0 else None,
            }
            exam, creado = Exam.objects.get_or_create(file_number=file_number, defaults=defaults)
            if creado:
                if not exam.products.exists():
                    ExamProduct.objects.bulk_create(
                        ExamProduct(exam=exam, term=term, niza_class=pc) for term, pc in products
                    )
                if rep is None:
                    if exam.representative_id:
                        exam.representative = None
                        exam.save(update_fields=["representative", "updated_at"])
                elif rep == "posterior":
                    base_name, firm, power_number = REPRESENTATIVES[indice % len(REPRESENTATIVES)]
                    rep_obj = Representative.objects.create(
                        name=f"{base_name} (poder posterior)",
                        document_id=f"CI-9{indice:08d}",
                        firm=firm,
                        power_number=f"{power_number}-POST",
                        # Poder posterior a la presentación => ERROR (regla 5).
                        power_date=exam.filed_at + timedelta(days=10),
                    )
                    exam.representative = rep_obj
                    exam.save(update_fields=["representative", "updated_at"])
                else:
                    base_name, firm, power_number = REPRESENTATIVES[indice % len(REPRESENTATIVES)]
                    rep_obj, _ = Representative.objects.get_or_create(
                        name=base_name,
                        defaults={
                            "document_id": f"CI-8{indice:08d}",
                            "firm": firm,
                            "power_number": power_number,
                            "power_date": hoy - timedelta(days=200),
                        },
                    )
                    if rep_obj.power_date is None:
                        rep_obj.power_date = hoy - timedelta(days=200)
                        rep_obj.save(update_fields=["power_date"])
                    exam.representative = rep_obj
                    exam.save(update_fields=["representative", "updated_at"])
            self._exams[file_number] = exam

    def _analizar(self) -> None:
        """Ejecuta el análisis REAL del stub en los 12 exámenes marcados."""
        analizadas = 0
        for file_number, _, _, _, _, _, _, analizar in EXAMS:
            if not analizar:
                continue
            exam = self._exams[file_number]
            if exam.ai_confidence is None:
                run_analysis(str(exam.pk), create_job(f"Seed {file_number}"))
                analizadas += 1
        self.stdout.write(f"Análisis real del stub ejecutado en {analizadas} exámenes nuevos.")

    def _sembrar_dictamenes(self) -> None:
        from apps.dictamen.models import DraftDictamen

        for file_number in DRAFTS:
            exam = self._exams[file_number]
            if DraftDictamen.objects.filter(exam=exam).exists():
                continue
            generate_draft(exam, self._users["examinador1"], request=None)

    def _sembrar_decisiones_y_feedback(self) -> None:
        from apps.decisions.models import Decision

        for file_number, decision_type, justificacion in DECISIONS:
            exam = self._exams[file_number]
            if Decision.objects.filter(exam=exam, decision=decision_type).exists():
                continue
            payload = {"decision": decision_type, "justification": justificacion}
            submit_decision(exam, payload, self._users["examinador1"], request=None)
            exam.refresh_from_db()
            submit_feedback(
                exam,
                {
                    "decision": decision_type,
                    "justification": justificacion,
                    "ai_output": {"aiConfidence": exam.ai_confidence},
                    "human_decision": payload,
                },
                self._users["examinador1"],
                request=None,
            )

    def _sembrar_lote(self) -> None:
        job = BatchJob.objects.filter(total_files=len(BATCH_FILE_NAMES)).first()
        if job is None:
            job = create_batch(
                file_names=list(BATCH_FILE_NAMES),
                created_by=self._users["examinador1"],
                request=None,
            )
        if job.status != "COMPLETED":
            process_batch(str(job.pk))
        job.refresh_from_db()  # process_batch actualiza estado y contadores en BD
        self._batch = job

    # --------------------------------------------------------------- resumen --
    def _resumen(self) -> None:
        conteo: dict[str, int] = {
            estado: Exam.objects.filter(status=estado).count() for estado in ExamStatus.values
        }
        confianzas: list[float] = [
            valor
            for valor in Exam.objects.exclude(ai_confidence__isnull=True).values_list(
                "ai_confidence", flat=True
            )
            if valor is not None
        ]
        minimas = sorted(confianzas)[:3]
        maxima = max(confianzas, default=None)
        minima = min(confianzas, default=None)
        versiones = ", ".join(
            f"{v.version}({v.status})" for v in ModelVersion.objects.order_by("version")
        )
        self.stdout.write(self.style.SUCCESS("=== seed_demo completado ==="))
        self.stdout.write(f"Usuarios: {', '.join(sorted(self._users))}")
        self.stdout.write(f"Exámenes totales: {Exam.objects.count()} — por estado: {conteo}")
        self.stdout.write(
            f"Confianza IA: min={minima} / max={maxima} "
            f"(3 más bajas: {', '.join(f'{v:.1f}' for v in minimas)})"
        )
        self.stdout.write(f"Versiones del modelo: {versiones}")
        self.stdout.write(
            f"Corpus de referencia: {ReferenceTrademark.objects.count()} marcas; "
            f"Glosario Niza: {NizaGlossaryItem.objects.count()} términos; "
            f"Lote demo: {self._batch.status} con {self._batch.processed_files} ítems procesados."
        )

    # ------------------------------------------------------------- principal --
    def handle(self, *args, **options) -> None:  # type: ignore[no-untyped-def]
        with transaction.atomic():
            if options["force"]:
                self._limpiar()
            self._sembrar_usuarios()
            self._sembrar_corpus_y_glosario()
            self._sembrar_versiones()
            self._sembrar_examenes()
            self._analizar()
            self._sembrar_dictamenes()
            self._sembrar_decisiones_y_feedback()
            self._sembrar_lote()
        self._resumen()
