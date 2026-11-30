# backend/apps/exams/tests/test_serializers.py
def test_exam_summary_handles_figurative_without_name(db):
    from apps.exams.models import Applicant, Exam
    from apps.exams.serializers import ExamSummarySerializer
    from datetime import date

    applicant = Applicant.objects.create(name="X")
    exam = Exam.objects.create(
        file_number="T-001",
        trademark_name=None,
        sign_type="FIGURATIVE",
        applicant=applicant,
        niza_class=25,
        filed_at=date.today(),
    )
    data = ExamSummarySerializer(exam).data
    assert data["trademarkName"] is None
