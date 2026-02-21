import json
import logging
import re
from dataclasses import dataclass, field

from bs4 import BeautifulSoup, Tag

import config
from utils.japanese_text import split_title_and_name

logger = logging.getLogger(__name__)


@dataclass
class ExtractedAddress:
    """抽出された住所情報。"""
    full_address: str
    postal_code: str | None = None
    source: str = ""  # 抽出元（"json-ld", "table", "dl", "address_tag", "regex"）


@dataclass
class ExtractedRepresentative:
    """抽出された代表者情報。"""
    name: str
    title: str | None = None
    raw_text: str = ""
    source: str = ""


@dataclass
class MAInfo:
    """M&A検出結果。"""
    detected: bool
    evidence: str = ""
    confidence: str = "low"  # "low", "medium", "high"


@dataclass
class CompanyWebInfo:
    """会社HPから抽出した全情報。"""
    address: ExtractedAddress | None = None
    representative: ExtractedRepresentative | None = None
    ma_info: MAInfo | None = None
    source_url: str = ""
    overview_url: str | None = None
    errors: list[str] = field(default_factory=list)


class CompanyInfoExtractor:
    """会社HPから住所・代表者・M&A情報を抽出する。"""

    # --- 住所抽出 ---

    def extract_address(self, soup: BeautifulSoup) -> ExtractedAddress | None:
        """住所を抽出する（複数の戦略を順に試行）。"""

        # 1. JSON-LD 構造化データ
        addr = self._extract_address_from_jsonld(soup)
        if addr:
            return addr

        # 2. テーブルからの抽出
        addr = self._extract_address_from_table(soup)
        if addr:
            return addr

        # 3. DLリストからの抽出
        addr = self._extract_address_from_dl(soup)
        if addr:
            return addr

        # 4. <address>タグ
        addr = self._extract_address_from_tag(soup)
        if addr:
            return addr

        # 5. 正規表現による全文スキャン
        addr = self._extract_address_by_regex(soup.get_text())
        if addr:
            return addr

        return None

    def _extract_address_from_jsonld(self, soup: BeautifulSoup) -> ExtractedAddress | None:
        """JSON-LD構造化データから住所を抽出する。"""
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                if isinstance(data, list):
                    data = data[0] if data else {}

                address_data = data.get("address", {})
                if isinstance(address_data, str):
                    return ExtractedAddress(
                        full_address=address_data,
                        source="json-ld",
                    )
                elif isinstance(address_data, dict):
                    parts = []
                    postal = address_data.get("postalCode", "")
                    for key in ["addressRegion", "addressLocality", "streetAddress"]:
                        val = address_data.get(key, "")
                        if val:
                            parts.append(val)
                    if parts:
                        return ExtractedAddress(
                            full_address="".join(parts),
                            postal_code=postal or None,
                            source="json-ld",
                        )
            except (json.JSONDecodeError, AttributeError, IndexError):
                continue
        return None

    def _extract_address_from_table(self, soup: BeautifulSoup) -> ExtractedAddress | None:
        """テーブル要素から住所を抽出する。"""
        for table in soup.find_all("table"):
            for row in table.find_all("tr"):
                cells = row.find_all(["th", "td"])
                if len(cells) < 2:
                    continue

                header_text = cells[0].get_text(strip=True)
                if self._is_address_keyword(header_text):
                    address_text = cells[1].get_text(strip=True)
                    address_text = self._clean_address_text(address_text)
                    if self._looks_like_address(address_text):
                        postal = self._extract_postal_code(address_text)
                        return ExtractedAddress(
                            full_address=address_text,
                            postal_code=postal,
                            source="table",
                        )
        return None

    def _extract_address_from_dl(self, soup: BeautifulSoup) -> ExtractedAddress | None:
        """DLリストから住所を抽出する。"""
        for dl in soup.find_all("dl"):
            dts = dl.find_all("dt")
            dds = dl.find_all("dd")
            for dt, dd in zip(dts, dds):
                dt_text = dt.get_text(strip=True)
                if self._is_address_keyword(dt_text):
                    address_text = dd.get_text(strip=True)
                    address_text = self._clean_address_text(address_text)
                    if self._looks_like_address(address_text):
                        postal = self._extract_postal_code(address_text)
                        return ExtractedAddress(
                            full_address=address_text,
                            postal_code=postal,
                            source="dl",
                        )
        return None

    def _extract_address_from_tag(self, soup: BeautifulSoup) -> ExtractedAddress | None:
        """<address>タグから住所を抽出する。"""
        for addr_tag in soup.find_all("address"):
            text = addr_tag.get_text(strip=True)
            text = self._clean_address_text(text)
            if self._looks_like_address(text):
                postal = self._extract_postal_code(text)
                return ExtractedAddress(
                    full_address=text,
                    postal_code=postal,
                    source="address_tag",
                )
        return None

    def _extract_address_by_regex(self, text: str) -> ExtractedAddress | None:
        """正規表現で住所を抽出する。"""
        # パターン1: 〒付き住所
        pattern_postal = re.compile(
            r"[〒〶]\s*(\d{3}[-ー−]\d{4})\s*"
            r"((?:" + "|".join(config.PREFECTURES) + r").+?)(?=[\n\r<。、TEL電話FAX]|$)"
        )
        match = pattern_postal.search(text)
        if match:
            addr_text = self._clean_address_text(match.group(2).strip())
            return ExtractedAddress(
                full_address=addr_text,
                postal_code=match.group(1),
                source="regex",
            )

        # パターン2: 都道府県名から始まる住所
        pattern_pref = re.compile(
            r"((?:" + "|".join(config.PREFECTURES) + r")[\w\d\-ー−丁目番地号階]+(?:[\s\u3000]+[\w\d\-ー−丁目番地号階]+)*)"
        )
        match = pattern_pref.search(text)
        if match:
            addr_text = match.group(1).strip()
            if len(addr_text) > 5:  # 都道府県名だけではないことを確認
                return ExtractedAddress(
                    full_address=addr_text,
                    source="regex",
                )

        return None

    # --- 代表者抽出 ---

    def extract_representative(self, soup: BeautifulSoup) -> ExtractedRepresentative | None:
        """代表者情報を抽出する（複数の戦略を順に試行）。"""

        # 1. テーブルからの抽出
        rep = self._extract_rep_from_table(soup)
        if rep:
            return rep

        # 2. DLリストからの抽出
        rep = self._extract_rep_from_dl(soup)
        if rep:
            return rep

        # 3. テキストスキャン
        rep = self._extract_rep_by_text_scan(soup)
        if rep:
            return rep

        return None

    def _extract_rep_from_table(self, soup: BeautifulSoup) -> ExtractedRepresentative | None:
        """テーブルから代表者情報を抽出する。"""
        for table in soup.find_all("table"):
            for row in table.find_all("tr"):
                cells = row.find_all(["th", "td"])
                if len(cells) < 2:
                    continue

                header_text = cells[0].get_text(strip=True)
                if self._is_representative_keyword(header_text):
                    value_text = cells[1].get_text(strip=True)
                    title, name = self._parse_representative_text(
                        header_text, value_text
                    )
                    if name and self._is_valid_person_name(name):
                        return ExtractedRepresentative(
                            name=name,
                            title=title or None,
                            raw_text=value_text,
                            source="table",
                        )
        return None

    def _extract_rep_from_dl(self, soup: BeautifulSoup) -> ExtractedRepresentative | None:
        """DLリストから代表者情報を抽出する。"""
        for dl in soup.find_all("dl"):
            dts = dl.find_all("dt")
            dds = dl.find_all("dd")
            for dt, dd in zip(dts, dds):
                dt_text = dt.get_text(strip=True)
                if self._is_representative_keyword(dt_text):
                    value_text = dd.get_text(strip=True)
                    title, name = self._parse_representative_text(
                        dt_text, value_text
                    )
                    if name and self._is_valid_person_name(name):
                        return ExtractedRepresentative(
                            name=name,
                            title=title or None,
                            raw_text=value_text,
                            source="dl",
                        )
        return None

    def _extract_rep_by_text_scan(self, soup: BeautifulSoup) -> ExtractedRepresentative | None:
        """ページ全体のテキストから代表者情報を抽出する。"""
        text = soup.get_text()

        # 「代表取締役xxx 名前」パターンを検索
        for title_pattern in config.TITLE_PATTERNS:
            pattern = re.compile(
                re.escape(title_pattern) + r"[\s\u3000]*([^\n\r<、。（(]+)"
            )
            match = pattern.search(text)
            if match:
                name_candidate = match.group(1).strip()
                # 名前として妥当か（2〜10文字程度の日本語名）
                name_clean = re.sub(r"[\s\u3000]+", "", name_candidate)
                if 2 <= len(name_clean) <= 10 and re.search(r"[\u4e00-\u9fff]", name_clean):
                    return ExtractedRepresentative(
                        name=name_clean,
                        title=title_pattern,
                        raw_text=match.group(0),
                        source="text_scan",
                    )

        return None

    def _parse_representative_text(
        self, header_text: str, value_text: str
    ) -> tuple[str, str]:
        """ヘッダーとバリューテキストから役職名と氏名を分離する。

        パターン例:
        - header="代表者", value="代表取締役社長 田中太郎"
        - header="代表取締役", value="田中太郎"
        - header="代表", value="代表取締役社長 田中 太郎"
        """
        # まずvalue_textに役職名が含まれているか確認
        title, name = split_title_and_name(value_text)

        if title and name:
            return (title, name)

        # value_textが名前のみの場合、headerから役職名を取得
        if not title and value_text:
            # headerが役職名の場合
            for t in config.TITLE_PATTERNS:
                if t in header_text:
                    return (t, re.sub(r"[\s\u3000]+", "", value_text))

            # headerが「代表者」などの一般的なキーワードの場合
            return ("", re.sub(r"[\s\u3000]+", "", value_text))

        return ("", "")

    # --- M&A検出 ---

    def detect_ma(self, soup: BeautifulSoup, company_name: str) -> MAInfo | None:
        """M&A（吸収合併・子会社化等）を検出する。"""
        text = soup.get_text()
        found_keywords = []

        for keyword in config.MA_KEYWORDS:
            if keyword in text:
                found_keywords.append(keyword)

        if not found_keywords:
            return MAInfo(detected=False)

        # 証拠テキストを抽出（キーワード周辺のコンテキスト）
        evidence_parts = []
        for keyword in found_keywords:
            idx = text.find(keyword)
            if idx >= 0:
                start = max(0, idx - 30)
                end = min(len(text), idx + len(keyword) + 30)
                context = text[start:end].strip()
                evidence_parts.append(context)

        evidence = " | ".join(evidence_parts[:3])

        # 信頼度判定
        confidence = self._assess_ma_confidence(found_keywords, text, company_name)

        return MAInfo(
            detected=confidence in ("medium", "high"),
            evidence=evidence,
            confidence=confidence,
        )

    def _assess_ma_confidence(
        self, keywords: list[str], full_text: str, company_name: str
    ) -> str:
        """M&A検出の信頼度を評価する。"""
        # 高信頼: 明確なフレーズが含まれている場合
        high_confidence_phrases = [
            "グループ会社になりました",
            "子会社になりました",
            "吸収合併",
            "完全子会社化",
            "事業譲渡しました",
        ]
        for phrase in high_confidence_phrases:
            if phrase in full_text:
                return "high"

        # 中信頼: 複数のキーワードが見つかった場合
        if len(keywords) >= 2:
            return "medium"

        # 低信頼: 単一キーワードのみ（他社のM&Aについて言及している可能性）
        return "low"

    # --- 統合抽出 ---

    def extract_all(
        self, soup: BeautifulSoup, company_name: str, source_url: str = ""
    ) -> CompanyWebInfo:
        """全情報を統合的に抽出する。"""
        info = CompanyWebInfo(source_url=source_url)

        try:
            info.address = self.extract_address(soup)
        except Exception as e:
            logger.error(f"Address extraction error: {e}")
            info.errors.append(f"Address extraction failed: {e}")

        try:
            info.representative = self.extract_representative(soup)
        except Exception as e:
            logger.error(f"Representative extraction error: {e}")
            info.errors.append(f"Representative extraction failed: {e}")

        try:
            info.ma_info = self.detect_ma(soup, company_name)
        except Exception as e:
            logger.error(f"M&A detection error: {e}")
            info.errors.append(f"M&A detection failed: {e}")

        return info

    # --- ヘルパーメソッド ---

    def _is_address_keyword(self, text: str) -> bool:
        """テキストが住所関連キーワードを含むか判定する。"""
        return any(kw in text for kw in config.ADDRESS_KEYWORDS)

    def _is_representative_keyword(self, text: str) -> bool:
        """テキストが代表者関連キーワードを含むか判定する。"""
        # ナビゲーションリンクを除外
        exclude_phrases = [
            "挨拶", "メッセージ", "紹介", "一覧", "View", "詳しく",
        ]
        if any(ex in text for ex in exclude_phrases):
            return False
        return any(kw in text for kw in config.REPRESENTATIVE_KEYWORDS)

    def _looks_like_address(self, text: str) -> bool:
        """テキストが住所らしいか判定する。"""
        if not text or len(text) < 5:
            return False
        # 都道府県名を含むか
        if any(pref in text for pref in config.PREFECTURES):
            return True
        # 郵便番号パターンを含むか
        if re.search(r"\d{3}[-ー−]\d{4}", text):
            return True
        return False

    def _extract_postal_code(self, text: str) -> str | None:
        """テキストから郵便番号を抽出する。"""
        match = re.search(r"(\d{3}[-ー−]\d{4})", text)
        if match:
            return match.group(1).replace("ー", "-").replace("−", "-")
        return None

    def _is_valid_person_name(self, name: str) -> bool:
        """テキストが人名として妥当か判定する。"""
        if not name:
            return False

        # 明らかに人名でないパターンを除外
        invalid_patterns = [
            "詳しく", "もっと見る", "View", "More", "挨拶", "メッセージ",
            "こちら", "ページ", "サイト", "トップ", "一覧", "紹介",
            "会社", "株式", "事業", "サービス", "お問い合わせ",
        ]
        for pattern in invalid_patterns:
            if pattern in name:
                return False

        # 名前の長さチェック（2〜15文字）
        clean_name = re.sub(r"[\s\u3000（()）]+", "", name)
        if len(clean_name) < 2 or len(clean_name) > 15:
            return False

        # 漢字を含むか（日本人名の基本条件）
        if not re.search(r"[\u4e00-\u9fff]", name):
            return False

        return True

    def _clean_address_text(self, text: str) -> str:
        """住所テキストから不要な付帯情報を除去する。"""
        if not text:
            return text

        # 改行やタブで分割し、住所を含む最初の部分のみ取得
        lines = re.split(r"[\n\r\t]+", text)
        if lines:
            # 住所を含む行を探す
            for line in lines:
                line = line.strip()
                if self._looks_like_address(line):
                    text = line
                    break

        # よくある付帯テキストを除去
        remove_patterns = [
            r"アクセス(マップ)?",
            r"地図(を見る|はこちら)?",
            r"MAP",
            r"Google\s*Map.*",
            r"エラーが発生しました.*",
            r"JavaScript.*",
            r"マップを開く",
            r"本社オフィス",
            r"本社\s*[:：]?\s*(?=〒|[都道府県])",
        ]
        for pattern in remove_patterns:
            text = re.sub(pattern, "", text, flags=re.IGNORECASE)

        return text.strip()
