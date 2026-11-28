import pytest


@pytest.mark.django_db
def test_api_returns_latest_run(client, supervisor_user, exam, edition):
    from apps.niza.models import NizaValidation, NizaValidationItem

    old = NizaValidation.objects.create(
        exam=exam,
        edition=edition,
        run_number=1,
        overall_confidence=0.5,
        summary="old",
    )
    NizaValidationItem.objects.create(validation=old, term="a", suggested_class=1, confidence=0.5)
    new = NizaValidation.objects.create(
        exam=exam,
        edition=edition,
        run_number=2,
        overall_confidence=0.9,
        summary="new",
    )
    NizaValidationItem.objects.create(validation=new, term="b", suggested_class=2, confidence=0.9)

    client.force_authenticate(supervisor_user)
    r = client.get(f"/api/v1/exams/{exam.id}/niza-validation")
    assert r.status_code == 200
    assert r.data["runNumber"] == 2
    assert r.data["summary"] == "new"
    assert len(r.data["items"]) == 1
    assert r.data["items"][0]["term"] == "b"
