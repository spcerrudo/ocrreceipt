from pathlib import Path

from agent.receipt_agent import ReceiptAgent
from boilerplate.config import get_settings
from ocr.extractor import ReceiptExtractor
from providers.mock_provider import MockProvider
from sheets.client import SheetsClient


def make_agent(monkeypatch) -> ReceiptAgent:
    monkeypatch.setenv("MEMORY_MODE", "memory")
    monkeypatch.setenv("VISION_FALLBACK_MODE", "mock")
    monkeypatch.setenv("OCR_MODE", "auto")
    get_settings.cache_clear()
    provider = MockProvider()
    sheets_client = SheetsClient()
    extractor = ReceiptExtractor(provider)
    return ReceiptAgent(extractor, provider, sheets_client)


def test_gcash_valid_confirms_payment(monkeypatch) -> None:
    agent = make_agent(monkeypatch)
    result = _process_sample(agent, "gcash_valid.jpg", 500.0)
    assert result["decision"] == "confirmed"


def test_maya_wrong_amount_is_flagged(monkeypatch) -> None:
    agent = make_agent(monkeypatch)
    result = _process_sample(agent, "maya_wrong_amount.jpg", 500.0)
    assert result["decision"] == "flagged"
    assert result["reason"] == "amount_mismatch"


def test_duplicate_gcash_is_flagged(monkeypatch) -> None:
    agent = make_agent(monkeypatch)
    result = _process_sample(agent, "duplicate_gcash.jpg", 500.0)
    assert result["decision"] == "flagged"
    assert result["reason"] == "duplicate_reference_number"


def test_handwritten_receipt_uses_fallback_and_requests_clarification(monkeypatch) -> None:
    agent = make_agent(monkeypatch)
    result = _process_sample(agent, "handwritten_receipt.jpg", 500.0)
    assert result["ocr"]["fallback_used"] is True
    assert result["decision"] == "needs_clarification"
    assert result["reason"] == "low_confidence_reference_number"


def _process_sample(agent: ReceiptAgent, filename: str, expected_amount: float) -> dict:
    path = Path("samples") / filename
    return agent.process(
        image_bytes=path.read_bytes(),
        filename=filename,
        expected_amount=expected_amount,
        order_id=f"test-{path.stem}",
    )
