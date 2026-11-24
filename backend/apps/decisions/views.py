"""Vistas de decisiones: POST /exams/{id}/decision."""

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.serializers import OkSerializer
from apps.decisions.serializers import DecisionInputSerializer
from apps.decisions.services import submit_decision
from apps.exams.selectors import visible_to


class DecisionView(APIView):
    """POST /api/v1/exams/{exam_id}/decision -> {ok: true}."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=DecisionInputSerializer, responses=OkSerializer)
    def post(self, request: Request, exam_id: str) -> Response:
        exam = get_object_or_404(visible_to(request.user), pk=exam_id)
        serializer = DecisionInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(submit_decision(exam, serializer.validated_data, request.user, request))
