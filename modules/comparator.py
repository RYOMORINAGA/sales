import logging
from dataclasses import dataclass, field

import config
from modules.extractor import CompanyWebInfo
from utils.japanese_text import normalize_address, normalize_name, strip_building_info

logger = logging.getLogger(__name__)


@dataclass
class CompanyAction:
    """1社に対する更新アクション。"""
    row_index: int  # 2始まりの行番号
    company_name: str
    website_url: str = ""

    # 住所更新
    address_changed: bool = False
    new_address: str = ""
    old_address: str = ""

    # 代表者変更
    rep_changed: bool = False
    sheet_rep: str = ""
    web_rep: str = ""

    # M&A検出
    ma_detected: bool = False
    ma_evidence: str = ""
    ma_confidence: str = ""

    # 代表者役職
    rep_title: str = ""

    # 送付対象外フラグ
    exclude: bool = False

    # エラー・スキップ
    skipped: bool = False
    skip_reason: str = ""
    errors: list[str] = field(default_factory=list)

    # 手動レビューが必要
    needs_review: bool = False
    review_reason: str = ""


class Comparator:
    """シートデータとWeb情報を比較し、更新アクションを決定する。"""

    def compare(
        self, sheet_row: dict, web_info: CompanyWebInfo, row_index: int
    ) -> CompanyAction:
        """1行分のデータを比較してアクションを返す。

        Args:
            sheet_row: シートの行データ（辞書）
            web_info: Webから抽出した情報
            row_index: 2始まりの行番号

        Returns:
            CompanyAction: 実行すべきアクション
        """
        company_name = str(sheet_row.get(config.COL_COMPANY_NAME, ""))
        action = CompanyAction(
            row_index=row_index,
            company_name=company_name,
            website_url=web_info.source_url,
        )

        # エラーがあれば記録
        action.errors = web_info.errors[:]

        # 1. M&A検出チェック（最優先）
        if web_info.ma_info and web_info.ma_info.detected:
            if web_info.ma_info.confidence == "high":
                action.ma_detected = True
                action.ma_evidence = web_info.ma_info.evidence
                action.ma_confidence = web_info.ma_info.confidence
                action.exclude = True
                logger.info(
                    f"[{company_name}] M&A detected (high confidence): "
                    f"{web_info.ma_info.evidence}"
                )
                return action
            else:
                # 中程度の信頼度 → 手動レビュー
                action.needs_review = True
                action.review_reason = (
                    f"M&A possible ({web_info.ma_info.confidence}): "
                    f"{web_info.ma_info.evidence}"
                )
                logger.info(
                    f"[{company_name}] M&A possible, needs review: "
                    f"{web_info.ma_info.evidence}"
                )

        # 2. 住所比較
        if web_info.address:
            sheet_address = str(sheet_row.get(config.COL_ADDRESS, ""))
            web_address = web_info.address.full_address

            if not self._addresses_match(sheet_address, web_address):
                action.address_changed = True
                action.old_address = sheet_address
                action.new_address = web_address
                logger.info(
                    f"[{company_name}] Address changed: "
                    f"'{sheet_address}' → '{web_address}'"
                )

        # 3. 代表者比較
        if web_info.representative:
            sheet_rep = str(sheet_row.get(config.COL_REP_NAME, ""))
            web_rep = web_info.representative.name

            if not self._names_match(sheet_rep, web_rep):
                action.rep_changed = True
                action.sheet_rep = sheet_rep
                action.web_rep = web_rep
                action.exclude = True
                logger.info(
                    f"[{company_name}] Representative changed: "
                    f"'{sheet_rep}' → '{web_rep}'"
                )

        # 4. 代表者役職（送付対象外でない場合のみ）
        if not action.exclude and web_info.representative:
            if web_info.representative.title:
                action.rep_title = web_info.representative.title
                logger.debug(
                    f"[{company_name}] Title: {web_info.representative.title}"
                )

        return action

    def _addresses_match(self, sheet_addr: str, web_addr: str) -> bool:
        """住所が一致するか判定する（正規化後の比較）。"""
        if not sheet_addr or not web_addr:
            return True  # 片方が空の場合は一致扱い

        norm_sheet = normalize_address(sheet_addr)
        norm_web = normalize_address(web_addr)

        # 完全一致
        if norm_sheet == norm_web:
            return True

        # ビル名を除いた比較
        stripped_sheet = strip_building_info(norm_sheet)
        stripped_web = strip_building_info(norm_web)
        if stripped_sheet and stripped_web and stripped_sheet == stripped_web:
            return True

        # 片方が他方を含む場合（より詳細な住所）
        if norm_sheet in norm_web or norm_web in norm_sheet:
            return True

        return False

    def _names_match(self, sheet_name: str, web_name: str) -> bool:
        """代表者名が一致するか判定する（正規化後の比較）。"""
        if not sheet_name or not web_name:
            return True  # 片方が空の場合は一致扱い

        norm_sheet = normalize_name(sheet_name)
        norm_web = normalize_name(web_name)

        # 完全一致
        if norm_sheet == norm_web:
            return True

        # 片方が他方を含む場合（姓のみ vs フルネーム等）
        if len(norm_sheet) >= 2 and len(norm_web) >= 2:
            if norm_sheet in norm_web or norm_web in norm_sheet:
                return True

        return False
