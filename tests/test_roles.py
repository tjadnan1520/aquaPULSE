from app.roles import classifier, reports
from app.util import redact

GAZETTEER = [{"landmark": "Mirpur-10", "aliases": "মিরপুর ১০|Mirpur 10", "dma_id": "DMA-MDP-007"},
             {"landmark": "Mirpur-12", "aliases": "মিরপুর ১২|Mirpur 12", "dma_id": "DMA-MDP-019"}]


def test_vague_place_is_not_guessed():
    assert reports.resolve_dma({"text": "Mirpur te pani nai"}, GAZETTEER)[0] is None
    assert reports.resolve_dma({"text": "মিরপুর ১০ এ পানি নেই"}, GAZETTEER)[0] == "DMA-MDP-007"


def test_classifier_handles_three_writing_styles():
    assert classifier.classify("পানি নেই")["category"] == "no_water"
    assert classifier.classify("low pressure")["category"] == "low_pressure"
    assert classifier.classify("pipe phete pani ber hocche")["category"] == "visible_leak"


def test_logs_redact_phone_and_email():
    text = redact("call 01712345678 or a@b.com")
    assert "01712345678" not in text and "a@b.com" not in text


def test_other_entities_are_schema_validated():
    from app import schemas
    from app.ingest import validate_rows

    rows = [{"wo_id": "W1", "dma_id": "DMA-XXX", "opened_at": "2025-12-01T00:00:00Z", "type": "suspected_leak", "status": "open"},
            {"wo_id": "W2", "dma_id": "DMA-A", "opened_at": "yesterday", "type": "suspected_leak", "status": "open"},
            {"wo_id": "W3", "dma_id": "DMA-A", "opened_at": "2025-12-01T00:00:00Z", "type": "unknown", "status": "open"}]
    accepted, rejected = validate_rows(rows, schemas.WorkOrderRow, {"DMA-A"}, "test")
    assert not accepted and len(rejected) == 3
