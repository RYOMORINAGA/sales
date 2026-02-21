"""統合テスト: 実際のWebサイトからの情報抽出テスト"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from modules.web_scraper import WebScraper
from modules.extractor import CompanyInfoExtractor


class TestRealWebsiteScraping(unittest.TestCase):
    """実際の企業サイトへのアクセスと情報抽出のテスト"""

    @classmethod
    def setUpClass(cls):
        cls.scraper = WebScraper()
        cls.extractor = CompanyInfoExtractor()

    @classmethod
    def tearDownClass(cls):
        cls.scraper.close()

    def test_fetch_page(self):
        """ページ取得の基本テスト"""
        page = self.scraper.fetch_page("https://www.toyota.co.jp/jpn/company/about_toyota/outline.html")
        self.assertIsNotNone(page, "ページ取得に失敗しました")
        self.assertGreater(len(page.html), 100)
        self.assertEqual(page.method, "requests")

    def test_extract_from_toyota(self):
        """トヨタ自動車の会社概要ページから情報抽出"""
        page = self.scraper.fetch_page("https://www.toyota.co.jp/jpn/company/about_toyota/outline.html")
        if page is None:
            self.skipTest("Could not access Toyota website")

        info = self.extractor.extract_all(page.soup, "トヨタ自動車株式会社")

        # 住所が取得できること
        if info.address:
            print(f"  Toyota address: {info.address.full_address} (source: {info.address.source})")
            self.assertIn("愛知", info.address.full_address)

        # 代表者が取得できること
        if info.representative:
            print(f"  Toyota rep: {info.representative.name} (title: {info.representative.title})")
            self.assertGreater(len(info.representative.name), 0)

        # M&Aは検出されないこと
        if info.ma_info:
            self.assertFalse(info.ma_info.detected)

    def test_find_overview_page(self):
        """会社概要ページの自動検出テスト"""
        # トヨタのトップページから会社概要ページを発見
        overview = self.scraper.find_company_overview_page("https://www.toyota.co.jp")
        if overview:
            print(f"  Found overview page: {overview}")
            self.assertIn("toyota.co.jp", overview)

    def test_fetch_nonexistent_page(self):
        """存在しないページへのアクセステスト"""
        page = self.scraper.fetch_page("https://this-domain-definitely-does-not-exist-12345.co.jp")
        self.assertIsNone(page)

    def test_encoding_detection(self):
        """エンコーディング検出のテスト (UTF-8 site)"""
        page = self.scraper.fetch_page("https://www.google.co.jp")
        if page:
            self.assertIsNotNone(page.encoding)
            # ページが文字化けしていないことを確認
            self.assertNotIn("ã", page.html[:1000])  # mojibake marker


class TestGoogleSearcher(unittest.TestCase):
    """Google検索のテスト"""

    def test_search_known_company(self):
        """知名度の高い会社のHP検索テスト"""
        from modules.google_searcher import GoogleSearcher
        searcher = GoogleSearcher(delay_seconds=2)

        url = searcher.find_company_website("トヨタ自動車株式会社", "愛知県豊田市")
        print(f"  Search result for Toyota: {url}")
        if url:
            self.assertIn("toyota", url.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
