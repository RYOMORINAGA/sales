"""modules/extractor.py のユニットテスト"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from bs4 import BeautifulSoup
from modules.extractor import CompanyInfoExtractor


class TestAddressExtraction(unittest.TestCase):
    def setUp(self):
        self.extractor = CompanyInfoExtractor()

    def test_extract_from_table(self):
        html = """
        <html><body>
        <table>
            <tr><th>所在地</th><td>〒100-0005 東京都千代田区丸の内1-1-1</td></tr>
            <tr><th>電話番号</th><td>03-1234-5678</td></tr>
        </table>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_address(soup)
        self.assertIsNotNone(result)
        self.assertIn("東京都千代田区", result.full_address)
        self.assertEqual(result.source, "table")

    def test_extract_from_dl(self):
        html = """
        <html><body>
        <dl>
            <dt>本社所在地</dt>
            <dd>〒530-0001 大阪府大阪市北区梅田1-2-3</dd>
            <dt>電話番号</dt>
            <dd>06-1234-5678</dd>
        </dl>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_address(soup)
        self.assertIsNotNone(result)
        self.assertIn("大阪府大阪市", result.full_address)
        self.assertEqual(result.source, "dl")

    def test_extract_from_jsonld(self):
        html = """
        <html><head>
        <script type="application/ld+json">
        {
            "@type": "Organization",
            "name": "テスト株式会社",
            "address": {
                "@type": "PostalAddress",
                "postalCode": "100-0005",
                "addressRegion": "東京都",
                "addressLocality": "千代田区",
                "streetAddress": "丸の内1-1-1"
            }
        }
        </script>
        </head><body></body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_address(soup)
        self.assertIsNotNone(result)
        self.assertIn("東京都", result.full_address)
        self.assertEqual(result.source, "json-ld")
        self.assertEqual(result.postal_code, "100-0005")

    def test_extract_from_address_tag(self):
        html = """
        <html><body>
        <address>〒100-0005 東京都千代田区丸の内1-1-1</address>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_address(soup)
        self.assertIsNotNone(result)
        self.assertIn("東京都千代田区", result.full_address)

    def test_no_address_found(self):
        html = "<html><body><p>Hello World</p></body></html>"
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_address(soup)
        self.assertIsNone(result)


class TestRepresentativeExtraction(unittest.TestCase):
    def setUp(self):
        self.extractor = CompanyInfoExtractor()

    def test_extract_from_table(self):
        html = """
        <html><body>
        <table>
            <tr><th>代表者</th><td>代表取締役社長 田中太郎</td></tr>
        </table>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_representative(soup)
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "田中太郎")
        self.assertEqual(result.title, "代表取締役社長")

    def test_extract_title_in_header(self):
        html = """
        <html><body>
        <table>
            <tr><th>代表取締役</th><td>山田花子</td></tr>
        </table>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_representative(soup)
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "山田花子")

    def test_extract_from_dl(self):
        html = """
        <html><body>
        <dl>
            <dt>代表取締役社長</dt>
            <dd>鈴木一郎</dd>
        </dl>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_representative(soup)
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "鈴木一郎")

    def test_extract_from_text_scan(self):
        html = """
        <html><body>
        <div class="info">
            <p>当社について</p>
            <p>代表取締役社長 佐藤健太</p>
            <p>設立: 2000年</p>
        </div>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_representative(soup)
        self.assertIsNotNone(result)
        self.assertEqual(result.name, "佐藤健太")
        self.assertEqual(result.title, "代表取締役社長")

    def test_no_representative_found(self):
        html = "<html><body><p>Hello World</p></body></html>"
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_representative(soup)
        self.assertIsNone(result)


class TestMADetection(unittest.TestCase):
    def setUp(self):
        self.extractor = CompanyInfoExtractor()

    def test_detect_merger(self):
        html = """
        <html><body>
        <h1>お知らせ</h1>
        <p>当社は2024年4月1日をもって、ABC株式会社に吸収合併されました。</p>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.detect_ma(soup, "テスト株式会社")
        self.assertIsNotNone(result)
        self.assertTrue(result.detected)
        self.assertEqual(result.confidence, "high")

    def test_detect_subsidiary(self):
        html = """
        <html><body>
        <p>当社はXYZグループの完全子会社化により、グループ会社になりました。</p>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.detect_ma(soup, "テスト株式会社")
        self.assertIsNotNone(result)
        self.assertTrue(result.detected)

    def test_no_ma(self):
        html = """
        <html><body>
        <h1>会社概要</h1>
        <p>当社は東京に本社を置く企業です。</p>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.detect_ma(soup, "テスト株式会社")
        self.assertFalse(result.detected)

    def test_low_confidence_single_keyword(self):
        html = """
        <html><body>
        <p>当社は複数のグループ会社と連携して事業を展開しています。</p>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.detect_ma(soup, "テスト株式会社")
        # 単一キーワードのみ → low confidence → detected=False
        self.assertEqual(result.confidence, "low")
        self.assertFalse(result.detected)


class TestExtractAll(unittest.TestCase):
    def setUp(self):
        self.extractor = CompanyInfoExtractor()

    def test_full_company_page(self):
        html = """
        <html><body>
        <h1>会社概要</h1>
        <table>
            <tr><th>商号</th><td>テスト株式会社</td></tr>
            <tr><th>所在地</th><td>〒100-0005 東京都千代田区丸の内1-1-1</td></tr>
            <tr><th>代表者</th><td>代表取締役社長 田中太郎</td></tr>
            <tr><th>設立</th><td>2000年1月</td></tr>
        </table>
        </body></html>
        """
        soup = BeautifulSoup(html, "lxml")
        result = self.extractor.extract_all(soup, "テスト株式会社")

        self.assertIsNotNone(result.address)
        self.assertIn("東京都千代田区", result.address.full_address)

        self.assertIsNotNone(result.representative)
        self.assertEqual(result.representative.name, "田中太郎")
        self.assertEqual(result.representative.title, "代表取締役社長")

        self.assertFalse(result.ma_info.detected)
        self.assertEqual(len(result.errors), 0)


if __name__ == "__main__":
    unittest.main()
