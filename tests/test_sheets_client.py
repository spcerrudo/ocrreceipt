from sheets.client import SheetsClient
from sheets.schema import COLUMNS


class FakeWorksheet:
    def __init__(self) -> None:
        self.rows = []

    def row_values(self, row_number: int):
        return self.rows[0] if self.rows else []

    def append_row(self, row):
        self.rows.append(row)

    def update(self, range_name, rows):
        self.rows = rows

    def get_all_records(self):
        return [dict(zip(COLUMNS, row)) for row in self.rows[1:]]


def test_google_sheets_mode_appends_and_reads_rows(monkeypatch) -> None:
    worksheet = FakeWorksheet()
    client = SheetsClient()
    client.settings = client.settings.__class__(
        **{
            **client.settings.__dict__,
            "memory_mode": "google_sheets",
            "google_sheet_id": "sheet-id",
            "google_service_account_json": "sheets.json",
        }
    )
    monkeypatch.setattr(client, "_get_worksheet", lambda: worksheet)
    client._ensure_header(worksheet)

    client.append_payment(
        {
            "order_id": "order-123",
            "extracted_fields": {
                "reference_number": "REF-123",
                "amount": 207.0,
                "sender_name": "Test User",
                "timestamp": "2026-06-03T13:00:00+08:00",
                "source": "GCash",
            },
        },
        status="confirmed",
        reason="",
    )

    assert worksheet.rows[0] == COLUMNS
    assert "REF-123" in client.known_references()
    assert client.summary_today()["total_confirmed_today"] == 1

