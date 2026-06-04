from integrations.telegram_bot import parse_caption


def test_parse_simple_telegram_caption() -> None:
    assert parse_caption("order-123 207") == {
        "order_id": "order-123",
        "expected_amount": 207.0,
    }


def test_parse_pay_command_with_peso_prefix() -> None:
    assert parse_caption("/pay invoice_9 PHP 1,250.50") == {
        "order_id": "invoice_9",
        "expected_amount": 1250.50,
    }


def test_parse_invalid_caption_returns_none() -> None:
    assert parse_caption("just a receipt thanks") is None

