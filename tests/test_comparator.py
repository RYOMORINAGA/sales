"""modules/comparator.py のユニットテスト"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
import config
from modules.extractor import (
    CompanyWebInfo,
    ExtractedAddress,
    ExtractedRepresentative,
    MAInfo,
)
from modules.comparator import Comparator


class TestComparator(unittest.TestCase):
    def setUp(self):
        self.comparator = Comparator()

    def _make_row(self, company="テスト株式会社", address="東京都千代田区丸の内1-1-1", rep="田中太郎"):
        return {
            config.COL_COMPANY_NAME: company,
            config.COL_ADDRESS: address,
            config.COL_REP_NAME: rep,
            config.COL_EXCLUDE: "",
        }

    def test_no_changes(self):
        """住所・代表者が一致する場合、変更なし"""
        row = self._make_row()
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="東京都千代田区丸の内1-1-1"),
            representative=ExtractedRepresentative(name="田中太郎", title="代表取締役社長"),
            ma_info=MAInfo(detected=False),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertFalse(action.address_changed)
        self.assertFalse(action.rep_changed)
        self.assertFalse(action.ma_detected)
        self.assertFalse(action.exclude)
        self.assertEqual(action.rep_title, "代表取締役社長")

    def test_address_changed(self):
        """住所が異なる場合、住所を更新"""
        row = self._make_row(address="東京都千代田区丸の内1-1-1")
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="大阪府大阪市北区梅田1-2-3"),
            representative=ExtractedRepresentative(name="田中太郎", title="代表取締役"),
            ma_info=MAInfo(detected=False),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertTrue(action.address_changed)
        self.assertEqual(action.new_address, "大阪府大阪市北区梅田1-2-3")
        self.assertFalse(action.exclude)

    def test_representative_changed(self):
        """代表者が異なる場合、代表変更=1、送付対象外=1"""
        row = self._make_row(rep="田中太郎")
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="東京都千代田区丸の内1-1-1"),
            representative=ExtractedRepresentative(name="山田花子", title="代表取締役社長"),
            ma_info=MAInfo(detected=False),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertTrue(action.rep_changed)
        self.assertTrue(action.exclude)
        self.assertEqual(action.rep_title, "")  # 送付対象外なので役職は不要

    def test_ma_detected_high_confidence(self):
        """M&A検出（高信頼度）→ 売却済=1、送付対象外=1"""
        row = self._make_row()
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="東京都千代田区丸の内1-1-1"),
            representative=ExtractedRepresentative(name="田中太郎", title="代表取締役"),
            ma_info=MAInfo(detected=True, evidence="吸収合併されました", confidence="high"),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertTrue(action.ma_detected)
        self.assertTrue(action.exclude)
        # M&A検出時は住所・代表者の比較は行わない
        self.assertFalse(action.address_changed)
        self.assertFalse(action.rep_changed)

    def test_ma_detected_medium_confidence(self):
        """M&A検出（中信頼度）→ 手動レビュー対象"""
        row = self._make_row()
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="東京都千代田区丸の内1-1-1"),
            representative=ExtractedRepresentative(name="田中太郎", title="代表取締役"),
            ma_info=MAInfo(detected=True, evidence="グループ会社 事業譲渡", confidence="medium"),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        # medium → detected=True in MAInfo, but comparator checks confidence
        self.assertTrue(action.needs_review)
        self.assertFalse(action.ma_detected)  # Not high confidence → not auto-marked

    def test_address_match_with_building(self):
        """ビル名の違いは一致とみなす"""
        row = self._make_row(address="東京都千代田区丸の内1-1-1")
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="東京都千代田区丸の内1丁目1番1号 丸ビル5F"),
            representative=ExtractedRepresentative(name="田中太郎", title="代表取締役"),
            ma_info=MAInfo(detected=False),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertFalse(action.address_changed)

    def test_name_match_with_spaces(self):
        """スペースの違いは一致とみなす"""
        row = self._make_row(rep="田中太郎")
        web_info = CompanyWebInfo(
            address=ExtractedAddress(full_address="東京都千代田区丸の内1-1-1"),
            representative=ExtractedRepresentative(name="田中 太郎", title="代表取締役"),
            ma_info=MAInfo(detected=False),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertFalse(action.rep_changed)

    def test_empty_web_data(self):
        """Web情報が取得できなかった場合は変更なし"""
        row = self._make_row()
        web_info = CompanyWebInfo(
            address=None,
            representative=None,
            ma_info=MAInfo(detected=False),
            source_url="https://example.co.jp",
        )
        action = self.comparator.compare(row, web_info, row_index=2)

        self.assertFalse(action.address_changed)
        self.assertFalse(action.rep_changed)
        self.assertFalse(action.exclude)


if __name__ == "__main__":
    unittest.main()
