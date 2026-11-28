"""Enriquecimiento central del esquema OpenAPI (verificación de contrato).

drf-spectacular documenta los códigos de éxito declarados por vista, pero el
envelope de error global {code, message, details?} del handler
(`apps/common/exceptions.api_exception_handler`) aplica a TODAS las
operaciones sin quedar plasmado en el schema: `spectacular --validate` valida
SINTAXIS, no comportamiento (hallazgo de revisión). Schemathesis marcaría
cada 400/401/403/404/429 real como "undocumented HTTP status code".

`ContractAutoSchema` plasma el contrato de error en cada operación:

- 400: operaciones con cuerpo (POST/PUT/PATCH) o con filtros de consulta
  (django-filter valida los parámetros declarados y responde 400).
- 401: token ausente/inválido/expirado (autenticación JWT global). En
  vistas AllowAny sin autenticación (login/refresh/health) queda como
  sobre-documentación aceptada si el handler no puede emitirla; en login ya
  estaba documentada por vista y prevalece la declaración existente.
- 403: operaciones permission-gated (no AllowAny): rol insuficiente.
- 404: rutas con parámetros o endpoints paginados (página fuera de rango
  produce NotFound -> 404 en DRF).
- 429: throttling global (anon/user/login/refresh).

Los 409 de negocio (ANALYSIS_IN_PROGRESS, DECISION_ALREADY_TAKEN,
IDEMPOTENCY_CONFLICT, ...) SON específicos por endpoint y se declaran en el
`@extend_schema` de cada vista con el mismo componente `ApiError`.

Con el contrato de error plasmado, schemathesis valida la respuesta de error
contra `#/components/schemas/ApiError` en lugar de reportarla como divergencia.
"""

from typing import Any, Literal

from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import OpenApiResponse
from rest_framework import serializers
from rest_framework.permissions import AllowAny


class ApiErrorSerializer(serializers.Serializer):
    """Envelope de error del contrato ({code, message, details?}).

    Fuente de verdad: `apps/common/exceptions.api_exception_handler`; los
    `code` coinciden con `ApiErrorCode` del frontend Next.js.
    """

    code = serializers.CharField(
        help_text=(
            "Código estable del error: UNAUTHORIZED | FORBIDDEN | NOT_FOUND | "
            "VALIDATION | CONFLICT | INVALID_FILE_TYPE | SERVER (coincide con "
            "ApiErrorCode del frontend)."
        )
    )
    message = serializers.CharField(help_text="Mensaje legible para el usuario (español).")
    details = serializers.DictField(
        required=False,
        help_text="Detalle opcional: errores de campo (VALIDATION) o {'reason': ...} (CONFLICT).",
    )


_ERROR_STATUS_DESCRIPTIONS: dict[str, str] = {
    "400": "Solicitud inválida: el cuerpo o los parámetros de consulta no superan la validación.",
    "401": "No autenticado: token ausente, inválido o expirado.",
    "403": "Prohibido: el rol del usuario no permite la operación.",
    "404": "Recurso inexistente (incluye página de paginación fuera de rango).",
    "429": "Límite de peticiones excedido (throttling).",
}

_BODY_METHODS: tuple[str, ...] = ("POST", "PUT", "PATCH")


def _to_camel_case(name: str) -> str:
    """snake_case -> camelCase (el renderer djangorestframework-camel-case)."""
    parts = name.split("_")
    return parts[0] + "".join(part.capitalize() for part in parts[1:])


def _convert_properties_to_camel_case(node: Any) -> Any:
    """Convierte recursivamente `properties`/`required` de un JSON Schema a camelCase.

    El renderer camelCase del proyecto emite TODAS las claves de los cuerpos en
    camelCase (parser/render global), pero drf-spectacular nombra las
    propiedades a partir de los atributos snake_case de los serializers: sin
    este paso el schema declara `job_id` mientras la API responde `jobId`
    (divergencia de contrato detectada por schemathesis). Solo se renombran
    claves de `properties` (y sus `required` hermanos) DENTRO de
    components/schemas: los nombres de query/header/path parameters y las
    palabras clave OpenAPI no se tocan. `page_size` del paginador es un query
    parameter (pageSize) que DRF ya documenta camelCase por sí mismo.
    """
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict) and properties:
            node["properties"] = {
                _to_camel_case(key): _convert_properties_to_camel_case(value)
                for key, value in properties.items()
            }
            required = node.get("required")
            if isinstance(required, list):
                node["required"] = [
                    _to_camel_case(item) if isinstance(item, str) else item for item in required
                ]
        return {key: _convert_properties_to_camel_case(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_convert_properties_to_camel_case(item) for item in node]
    return node


def postprocess_camel_case_properties(
    result: dict[str, Any], generator: Any, request: Any, public: bool
) -> dict[str, Any]:
    """Hook POSTPROCESSING_HOOKS: alinea los nombres de propiedades con el runtime.

    Debe ir DESPUÉS de drf_spectacular.hooks.postprocess_schema_enums (que es
    el default de drf-spectacular y nombra los componentes de enums).
    """
    components = result.get("components")
    if isinstance(components, dict):
        schemas = components.get("schemas")
        if isinstance(schemas, dict):
            for name, schema in schemas.items():
                if isinstance(schema, dict):
                    components["schemas"][name] = _convert_properties_to_camel_case(schema)
    return result


# -------------------------------------------------------------------- links --
# Hipermedia funcional para el contract testing con schemathesis --stateful=links:
# los UUID generados al azar producen 404 y los endpoints con recurso nunca
# reciben 2xx en el fuzzing "ciego". Los links declaran la relación real de la
# API (el id del listado alimenta las operaciones del recurso) para que la fase
# stateful encadene peticiones con recursos EXISTENTES (exámenes seedeados).

_LIST_EXAM_ID_POINTER = "$response.body#/results/0/id"
_FLAT_LIST_ID_POINTER = "$response.body#/0/id"  # model-versions NO está paginado
_JOB_ID_POINTER = "$response.body#/jobId"
_USER_ID_POINTER = "$response.body#/id"

_EXAM_OPERATION_LINKS: tuple[str, ...] = (
    "exams_retrieve",
    "exams_analysis_create",
    "exams_decision_create",
    "exams_feedback_create",
    "exams_feedback_count_retrieve",
    "exams_draft_create",
    "exams_draft_partial_update",
    "exams_draft_pdf_retrieve",
    "exams_audit_list",
    "exams_interferences_list",
    "exams_niza_validation_retrieve",
    "exams_distinctiveness_retrieve",
    "exams_documents_power_retrieve",
)

_USER_OPERATION_LINKS: tuple[str, ...] = (
    "users_retrieve",
    "users_update",
    "users_partial_update",
    "users_destroy",
)


def _response_link(operation_id: str, parameter: str, pointer: str) -> dict[str, Any]:
    """Link OpenAPI de respuesta: alimenta `parameter` del target desde el cuerpo."""
    return {"operationId": operation_id, "parameters": {parameter: pointer}}


def _get_response(
    result: dict[str, Any], path: str, method: str, status_code: str
) -> dict[str, Any]:
    """Obtiene (creándolo si falta) el objeto response indicado del resultado."""
    paths = result.setdefault("paths", {})
    operation = paths.get(path, {}).get(method)
    if not isinstance(operation, dict):
        return {}
    responses = operation.setdefault("responses", {})
    response = responses.get(status_code)
    if not isinstance(response, dict):
        return {}
    return response


def postprocess_contract_links(
    result: dict[str, Any], generator: Any, request: Any, public: bool
) -> dict[str, Any]:
    """Hook POSTPROCESSING_HOOKS: declara los links de recurso de la API.

    GET /exams -> operaciones con {exam_id}; POST /analysis -> polling del job;
    GET /admin/model-versions -> rollback; POST /users -> ciclo del usuario
    creado. Verificación: schemathesis --stateful=links encadena flujos reales.
    """
    exams_response = _get_response(result, "/api/v1/exams", "get", "200")
    if exams_response:
        links = exams_response.setdefault("links", {})
        for operation_id in _EXAM_OPERATION_LINKS:
            links[f"Exam_{operation_id}"] = _response_link(
                operation_id, "exam_id", _LIST_EXAM_ID_POINTER
            )

    analysis_response = _get_response(result, "/api/v1/exams/{exam_id}/analysis", "post", "200")
    if analysis_response:
        analysis_response.setdefault("links", {})["Job_poll"] = _response_link(
            "jobs_retrieve", "job_id", _JOB_ID_POINTER
        )

    versions_response = _get_response(result, "/api/v1/admin/model-versions", "get", "200")
    if versions_response:
        versions_response.setdefault("links", {})["Model_version_rollback"] = _response_link(
            "admin_model_versions_rollback_create", "version_id", _FLAT_LIST_ID_POINTER
        )

    users_response = _get_response(result, "/api/v1/users", "post", "201")
    if users_response:
        links = users_response.setdefault("links", {})
        for operation_id in _USER_OPERATION_LINKS:
            links[f"User_{operation_id}"] = _response_link(operation_id, "id", _USER_ID_POINTER)
    return result


def _free_form_oneof_to_free_form(node: Any) -> Any:
    """Normaliza `oneOf` donde una rama es free-form (`{}`).

    Un JSONField nullable genera `oneOf: [{}, {"type": "null"}]`: en OpenAPI
    3.1 la rama `{}` valida CUALQUIER valor, así que `null` cumple las DOS
    ramas y `oneOf` (exactamente una) falla — schemathesis marca "None is
    valid under each of". El JSONField del runtime acepta cualquier valor
    JSON (incluido null con allow_null=True): el schema fiel es el free-form
    plano `{}`, que ya incluye null.
    """
    if isinstance(node, dict):
        one_of = node.get("oneOf")
        if isinstance(one_of, list) and any(item == {} for item in one_of):
            return {}
        return {key: _free_form_oneof_to_free_form(value) for key, value in node.items()}
    if isinstance(node, list):
        return [_free_form_oneof_to_free_form(item) for item in node]
    return node


def postprocess_fix_unconstrained_oneof(
    result: dict[str, Any], generator: Any, request: Any, public: bool
) -> dict[str, Any]:
    """Hook POSTPROCESSING_HOOKS: JSONField nullable -> free-form plano."""
    components = result.get("components")
    if isinstance(components, dict):
        schemas = components.get("schemas")
        if isinstance(schemas, dict):
            for name, schema in schemas.items():
                if isinstance(schema, dict):
                    components["schemas"][name] = _free_form_oneof_to_free_form(schema)
    return result


class ContractAutoSchema(AutoSchema):
    """AutoSchema que añade el envelope de error global a cada operación."""

    def _get_response_bodies(
        self, direction: Literal["request", "response"] = "response"
    ) -> dict[str, Any]:
        bodies = super()._get_response_bodies(direction=direction)
        if direction != "response":
            return bodies
        for status_code, description in _ERROR_STATUS_DESCRIPTIONS.items():
            if status_code in bodies:
                continue  # la declaración de la vista prevalece (p. ej. login 401)
            if status_code == "400" and not (self._has_request_body() or self._has_filters()):
                continue
            if status_code == "404" and not (self._has_path_parameters() or self._has_pagination()):
                continue
            if status_code == "403" and self._is_public():
                continue
            bodies[status_code] = self._get_response_for_code(
                OpenApiResponse(response=ApiErrorSerializer, description=description),
                status_code,
                direction=direction,
            )
        return bodies

    # ------------------------------------------------------------- helpers --
    def _has_request_body(self) -> bool:
        """POST/PUT/PATCH admiten cuerpo (validación del serializer -> 400)."""
        return self.method in _BODY_METHODS

    def _has_filters(self) -> bool:
        """La vista aplica filter backends (parámetros de consulta validados)."""
        get_backends = getattr(self.view, "get_filter_backends", None)
        if callable(get_backends):
            return bool(get_backends())
        return bool(getattr(self.view, "filter_backends", None))

    def _has_path_parameters(self) -> bool:
        """La ruta tiene parámetros (recursos por id -> 404 alcanzable)."""
        return "{" in self.path

    def _has_pagination(self) -> bool:
        """Endpoint paginado: página fuera de rango produce 404 (DRF NotFound)."""
        return getattr(self.view, "pagination_class", None) is not None

    def _is_public(self) -> bool:
        """Vista AllowAny: sin control de permisos no hay 403 alcanzable."""
        for permission_class in getattr(self.view, "permission_classes", None) or []:
            try:
                if issubclass(permission_class, AllowAny):
                    return True
            except TypeError:
                continue
        return False
