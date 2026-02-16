import logging
from datetime import date

import gspread
from google.oauth2.service_account import Credentials

import config

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive.readonly",
]


class SheetsClient:
    """Google Sheetsの読み書きを管理するクライアント。"""

    def __init__(
        self,
        credentials_path: str = None,
        spreadsheet_id: str = None,
        sheet_gid: int = None,
    ):
        credentials_path = credentials_path or config.SERVICE_ACCOUNT_FILE
        spreadsheet_id = spreadsheet_id or config.SPREADSHEET_ID
        sheet_gid = sheet_gid if sheet_gid is not None else config.SHEET_GID

        creds = Credentials.from_service_account_file(credentials_path, scopes=SCOPES)
        self.gc = gspread.authorize(creds)

        self.spreadsheet = self.gc.open_by_key(spreadsheet_id)
        self.worksheet = self._get_worksheet_by_gid(sheet_gid)

        self._headers = None
        logger.info(
            f"Connected to spreadsheet: {self.spreadsheet.title}, "
            f"worksheet: {self.worksheet.title}"
        )

    def _get_worksheet_by_gid(self, gid: int) -> gspread.Worksheet:
        """GIDでワークシートを取得する。"""
        for ws in self.spreadsheet.worksheets():
            if ws.id == gid:
                return ws
        raise ValueError(f"Worksheet with GID {gid} not found")

    @property
    def headers(self) -> list[str]:
        """ヘッダー行（1行目）を取得する。"""
        if self._headers is None:
            self._headers = self.worksheet.row_values(1)
        return self._headers

    def col_index(self, header_name: str) -> int:
        """列名から1始まりの列番号を取得する。"""
        try:
            return self.headers.index(header_name) + 1
        except ValueError:
            raise ValueError(
                f"Column '{header_name}' not found. "
                f"Available columns: {self.headers}"
            )

    def read_all_rows(self) -> list[dict]:
        """全行を辞書のリストとして読み込む。

        Returns:
            list[dict]: ヘッダー名をキーとする辞書のリスト。
                        空行は除外される。
        """
        records = self.worksheet.get_all_records()
        # 全セルが空の行を除外
        non_empty = [
            row for row in records
            if any(str(v).strip() for v in row.values())
        ]
        logger.info(f"Read {len(non_empty)} non-empty rows from sheet")
        return non_empty

    def batch_update_cells(self, updates: list[dict]):
        """複数セルを一括更新する。

        Args:
            updates: [{"row": int, "col_name": str, "value": any}, ...]
                     row は2始まり（ヘッダーが1行目）
        """
        if not updates:
            return

        cell_updates = []
        for u in updates:
            row = u["row"]
            col = self.col_index(u["col_name"])
            value = u["value"]
            cell_label = gspread.utils.rowcol_to_a1(row, col)
            cell_updates.append({"range": cell_label, "values": [[value]]})

        # バッチ更新で一度に送信
        self.worksheet.batch_update(cell_updates, value_input_option="USER_ENTERED")
        logger.info(f"Batch updated {len(cell_updates)} cells")

    def update_company_row(self, row_index: int, column_updates: dict):
        """1行の複数列を更新する。

        Args:
            row_index: 2始まりの行番号
            column_updates: {列ヘッダー名: 新しい値} の辞書
        """
        updates = [
            {"row": row_index, "col_name": col, "value": val}
            for col, val in column_updates.items()
        ]
        self.batch_update_cells(updates)

    def get_row_count(self) -> int:
        """データ行数を取得する（ヘッダー除く）。"""
        return len(self.worksheet.get_all_values()) - 1
