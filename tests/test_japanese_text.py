"""utils/japanese_text.py のユニットテスト"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import unittest
from utils.japanese_text import (
    normalize_address,
    normalize_name,
    extract_prefecture,
    normalize_postal_code,
    strip_building_info,
    split_title_and_name,
)


class TestNormalizeAddress(unittest.TestCase):
    def test_basic_address(self):
        result = normalize_address("東京都千代田区丸の内1丁目1番1号")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_with_postal_code(self):
        result = normalize_address("〒100-0005 東京都千代田区丸の内1-1-1")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_fullwidth_numbers(self):
        result = normalize_address("東京都千代田区丸の内１丁目１番１号")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_with_spaces(self):
        result = normalize_address("東京都 千代田区 丸の内 1-1-1")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_with_fullwidth_spaces(self):
        result = normalize_address("東京都　千代田区　丸の内　1-1-1")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_empty_string(self):
        self.assertEqual(normalize_address(""), "")

    def test_none(self):
        self.assertEqual(normalize_address(None), "")

    def test_banchi_format(self):
        result = normalize_address("大阪府大阪市北区梅田1番地2号")
        self.assertEqual(result, "大阪府大阪市北区梅田1-2")

    def test_fullwidth_hyphen(self):
        result = normalize_address("東京都渋谷区渋谷１ー２ー３")
        self.assertEqual(result, "東京都渋谷区渋谷1-2-3")


class TestNormalizeName(unittest.TestCase):
    def test_basic_name(self):
        result = normalize_name("田中 太郎")
        self.assertEqual(result, "田中太郎")

    def test_with_title(self):
        result = normalize_name("代表取締役社長 田中太郎")
        self.assertEqual(result, "田中太郎")

    def test_with_honorific(self):
        result = normalize_name("田中太郎様")
        self.assertEqual(result, "田中太郎")

    def test_fullwidth_space(self):
        result = normalize_name("田中　太郎")
        self.assertEqual(result, "田中太郎")

    def test_empty(self):
        self.assertEqual(normalize_name(""), "")

    def test_none(self):
        self.assertEqual(normalize_name(None), "")


class TestExtractPrefecture(unittest.TestCase):
    def test_tokyo(self):
        self.assertEqual(extract_prefecture("東京都千代田区"), "東京都")

    def test_osaka(self):
        self.assertEqual(extract_prefecture("大阪府大阪市"), "大阪府")

    def test_hokkaido(self):
        self.assertEqual(extract_prefecture("北海道札幌市"), "北海道")

    def test_no_prefecture(self):
        self.assertIsNone(extract_prefecture("丸の内1-1-1"))

    def test_empty(self):
        self.assertIsNone(extract_prefecture(""))

    def test_none(self):
        self.assertIsNone(extract_prefecture(None))


class TestNormalizePostalCode(unittest.TestCase):
    def test_standard_format(self):
        self.assertEqual(normalize_postal_code("100-0005"), "100-0005")

    def test_with_symbol(self):
        self.assertEqual(normalize_postal_code("〒100-0005"), "100-0005")

    def test_no_hyphen(self):
        self.assertEqual(normalize_postal_code("1000005"), "100-0005")

    def test_fullwidth(self):
        self.assertEqual(normalize_postal_code("１００ー０００５"), "100-0005")

    def test_empty(self):
        self.assertEqual(normalize_postal_code(""), "")


class TestStripBuildingInfo(unittest.TestCase):
    def test_with_building(self):
        result = strip_building_info("東京都千代田区丸の内1-1-1丸ビル5階")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_without_building(self):
        result = strip_building_info("東京都千代田区丸の内1-1-1")
        self.assertEqual(result, "東京都千代田区丸の内1-1-1")

    def test_empty(self):
        self.assertEqual(strip_building_info(""), "")


class TestSplitTitleAndName(unittest.TestCase):
    def test_basic_split(self):
        title, name = split_title_and_name("代表取締役社長 田中太郎")
        self.assertEqual(title, "代表取締役社長")
        self.assertEqual(name, "田中太郎")

    def test_chairman(self):
        title, name = split_title_and_name("代表取締役会長 山田次郎")
        self.assertEqual(title, "代表取締役会長")
        self.assertEqual(name, "山田次郎")

    def test_name_only(self):
        title, name = split_title_and_name("田中太郎")
        self.assertEqual(title, "")
        self.assertEqual(name, "田中太郎")

    def test_empty(self):
        title, name = split_title_and_name("")
        self.assertEqual(title, "")
        self.assertEqual(name, "")

    def test_with_fullwidth_space(self):
        title, name = split_title_and_name("代表取締役社長　田中太郎")
        self.assertEqual(title, "代表取締役社長")
        self.assertEqual(name, "田中太郎")

    def test_ceo(self):
        title, name = split_title_and_name("CEO 田中太郎")
        self.assertEqual(title, "CEO")
        self.assertEqual(name, "田中太郎")


if __name__ == "__main__":
    unittest.main()
