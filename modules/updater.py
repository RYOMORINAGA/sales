import logging
from datetime import date

import config
from modules.comparator import CompanyAction
from modules.sheets_client import SheetsClient

logger = logging.getLogger(__name__)


class SheetUpdater:
    """CompanyActionに基づいてGoogle Sheetsを更新する。"""

    def __init__(self, sheets_client: SheetsClient):
        self.client = sheets_client

    def apply_actions(self, actions: list[CompanyAction], dry_run: bool = False):
        """全アクションをバッチ適用する。

        Args:
            actions: 更新アクションのリスト
            dry_run: Trueの場合、実際の更新は行わずログのみ出力
        """
        all_updates = []
        today = date.today().strftime("%Y/%m/%d")

        for action in actions:
            if action.skipped:
                continue

            row_updates = self._build_updates(action, today)
            if not row_updates:
                continue

            if dry_run:
                logger.info(
                    f"[DRY RUN] Row {action.row_index} ({action.company_name}): "
                    f"would update {row_updates}"
                )
                continue

            for col_name, value in row_updates.items():
                all_updates.append({
                    "row": action.row_index,
                    "col_name": col_name,
                    "value": value,
                })

        if dry_run:
            logger.info(f"[DRY RUN] Total updates that would be applied: {len(all_updates)}")
            return

        if all_updates:
            # バッチ更新を実行（API制限を考慮してチャンクに分割）
            chunk_size = 50  # 1回のバッチで更新するセル数の上限
            for i in range(0, len(all_updates), chunk_size):
                chunk = all_updates[i:i + chunk_size]
                self.client.batch_update_cells(chunk)

            logger.info(f"Applied {len(all_updates)} cell updates across {len(actions)} companies")

    def _build_updates(self, action: CompanyAction, today: str) -> dict:
        """アクションからセル更新の辞書を生成する。

        Returns:
            {列名: 値} の辞書
        """
        updates = {}

        # M&A検出
        if action.ma_detected:
            updates[config.COL_SOLD] = 1
            updates[config.COL_EXCLUDE] = 1
            updates[config.COL_SURVEY_DATE] = today
            return updates  # M&A検出時は住所・代表者は更新不要

        # 代表者変更
        if action.rep_changed:
            updates[config.COL_REP_CHANGED] = 1
            updates[config.COL_EXCLUDE] = 1

        # 住所変更
        if action.address_changed and action.new_address:
            updates[config.COL_ADDRESS] = action.new_address

        # 代表者役職（送付対象外でない場合のみ）
        if not action.exclude and action.rep_title:
            updates[config.COL_REP_TITLE] = action.rep_title

        # 調査年月日
        if updates:
            updates[config.COL_SURVEY_DATE] = today

        return updates

    def apply_single(self, action: CompanyAction, dry_run: bool = False):
        """1社分のアクションを即時適用する。"""
        self.apply_actions([action], dry_run=dry_run)
