"""Google Sheets memory/log interface with an in-memory teaching fallback."""

from datetime import date
from pathlib import Path
from typing import Any

from boilerplate.config import get_settings
from sheets.schema import COLUMNS, to_row


class SheetsClient:
    def __init__(self) -> None:
        settings = get_settings()
        self.settings = settings
        self._worksheet = None
        self.last_error = ""
        self._rows: list[dict[str, Any]] = []
        if settings.memory_mode == "memory" and settings.seed_duplicate_reference:
            self._rows.append(
                {
                    "logged_at": f"{date.today().isoformat()}T09:00:00",
                    "order_id": "seed-order",
                    "status": "confirmed",
                    "reason": "",
                    "reference_number": settings.seed_duplicate_reference,
                    "amount": 500.0,
                    "sender_name": "Seed Customer",
                    "timestamp": "2026-06-03T09:00:00+08:00",
                    "source": "GCash",
                }
            )
        self.memory_source = (
            "google_sheets"
            if settings.memory_mode == "google_sheets"
            else "in_memory_teaching_mode"
        )

    def append_payment(self, transaction: dict[str, Any], status: str, reason: str) -> None:
        row = to_row(transaction, status=status, reason=reason)
        if self.settings.memory_mode == "google_sheets":
            try:
                worksheet = self._get_worksheet()
                worksheet.append_row([row.get(column, "") for column in COLUMNS])
                self.last_error = ""
            except Exception as error:
                self.last_error = f"{type(error).__name__}: {error}"
            return
        self._rows.append(row)

    def reference_exists(self, reference_number: str) -> bool:
        return any(row["reference_number"] == reference_number for row in self._read_rows())

    def known_references(self) -> list[str]:
        return [row["reference_number"] for row in self._read_rows() if row.get("reference_number")]

    def summary_today(self) -> dict[str, Any]:
        today = date.today().isoformat()
        todays_rows = [row for row in self._read_rows() if str(row["logged_at"]).startswith(today)]
        flagged = [row for row in todays_rows if row["status"] == "flagged"]
        return {
            "total_confirmed_today": sum(1 for row in todays_rows if row["status"] == "confirmed"),
            "total_flagged_today": len(flagged),
            "flagged_transactions": flagged,
        }

    def connectivity_status(self) -> str:
        if self.settings.memory_mode != "google_sheets":
            return self.memory_source
        try:
            self._get_worksheet()
        except Exception as error:
            self.last_error = f"{type(error).__name__}: {error}"
            return f"google_sheets_error: {self.last_error}"
        return "google_sheets_connected"

    def _read_rows(self) -> list[dict[str, Any]]:
        if self.settings.memory_mode != "google_sheets":
            return self._rows
        try:
            worksheet = self._get_worksheet()
            records = worksheet.get_all_records()
            self.last_error = ""
            return [{column: row.get(column, "") for column in COLUMNS} for row in records]
        except Exception as error:
            self.last_error = f"{type(error).__name__}: {error}"
            return []

    def _get_worksheet(self):
        if self._worksheet is not None:
            return self._worksheet
        if not self.settings.google_sheet_id:
            raise ValueError("GOOGLE_SHEET_ID is required when MEMORY_MODE=google_sheets")
        if not self.settings.google_service_account_json:
            raise ValueError(
                "GOOGLE_SERVICE_ACCOUNT_JSON is required when MEMORY_MODE=google_sheets"
            )
        credentials_path = Path(self.settings.google_service_account_json)
        if not credentials_path.exists():
            raise FileNotFoundError(f"Service account file not found: {credentials_path}")

        import gspread

        client = gspread.service_account(filename=str(credentials_path))
        spreadsheet = client.open_by_key(self.settings.google_sheet_id)
        try:
            worksheet = spreadsheet.worksheet(self.settings.google_sheet_worksheet)
        except gspread.WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(
                title=self.settings.google_sheet_worksheet,
                rows=1000,
                cols=len(COLUMNS),
            )
        self._ensure_header(worksheet)
        self._worksheet = worksheet
        return worksheet

    def _ensure_header(self, worksheet) -> None:
        header = worksheet.row_values(1)
        if header == COLUMNS:
            return
        if not header:
            worksheet.append_row(COLUMNS)
            return
        worksheet.update("1:1", [COLUMNS])
