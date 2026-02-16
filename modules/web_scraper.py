import logging
import re
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

import config
from utils.rate_limiter import retry_on_network_error

logger = logging.getLogger(__name__)

# 会社概要ページを示すリンクテキスト
OVERVIEW_LINK_PATTERNS = [
    "会社概要", "企業情報", "会社情報", "企業概要", "会社案内",
    "About", "about us", "Company", "Corporate",
    "COMPANY", "ABOUT", "CORPORATE",
]

# 会社概要ページを示すURLパス
OVERVIEW_URL_PATTERNS = [
    "/company", "/about", "/corporate", "/profile",
    "/outline", "/info", "/gaiyou",
]


@dataclass
class ScrapedPage:
    """スクレイピング結果を保持するデータクラス。"""
    url: str
    html: str
    soup: BeautifulSoup
    method: str  # "requests" or "playwright"
    encoding: str = "utf-8"
    errors: list[str] = field(default_factory=list)


class WebScraper:
    """Webページの取得とパースを行うスクレイパー。"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": config.USER_AGENT,
            "Accept-Language": "ja,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        })
        self._playwright = None
        self._browser = None

    @retry_on_network_error(max_retries=2)
    def fetch_page(self, url: str) -> ScrapedPage | None:
        """URLからページを取得する。

        1. まずrequestsで試行
        2. JS重いページならPlaywrightでフォールバック
        """
        page = self._fetch_with_requests(url)
        if page is None:
            return None

        # JSレンダリングが必要か判定
        if self._needs_javascript(page.soup):
            logger.info(f"JS rendering needed for {url}, trying Playwright")
            js_page = self._fetch_with_playwright(url)
            if js_page:
                return js_page
            logger.warning(f"Playwright fallback failed for {url}")

        return page

    def _fetch_with_requests(self, url: str) -> ScrapedPage | None:
        """requestsでページを取得する。"""
        try:
            resp = self.session.get(
                url,
                timeout=config.REQUEST_TIMEOUT_SEC,
                allow_redirects=True,
            )
            resp.raise_for_status()

            # エンコーディング検出
            encoding = self._detect_encoding(resp)
            resp.encoding = encoding
            html = resp.text

            soup = BeautifulSoup(html, "lxml")

            return ScrapedPage(
                url=resp.url,
                html=html,
                soup=soup,
                method="requests",
                encoding=encoding,
            )

        except requests.RequestException as e:
            logger.error(f"Failed to fetch {url}: {e}")
            return None

    def _detect_encoding(self, resp: requests.Response) -> str:
        """レスポンスのエンコーディングを検出する。"""
        # Content-Typeヘッダーからcharsetを取得
        content_type = resp.headers.get("Content-Type", "")
        if "charset=" in content_type.lower():
            charset = content_type.lower().split("charset=")[-1].split(";")[0].strip()
            return charset

        # HTMLのmetaタグからcharsetを検出
        raw = resp.content[:4096]
        for pattern in [
            rb'<meta[^>]+charset=["\']?([^"\'\s>]+)',
            rb'<meta[^>]+content=["\'][^"\']*charset=([^"\'\s;>]+)',
        ]:
            match = re.search(pattern, raw, re.IGNORECASE)
            if match:
                return match.group(1).decode("ascii", errors="ignore")

        # 日本語サイトでよくあるエンコーディングを試行
        for enc in ["utf-8", "shift_jis", "euc-jp", "iso-2022-jp"]:
            try:
                resp.content.decode(enc)
                return enc
            except (UnicodeDecodeError, LookupError):
                continue

        return "utf-8"

    def _needs_javascript(self, soup: BeautifulSoup) -> bool:
        """JSレンダリングが必要か判定する。"""
        body = soup.find("body")
        if body is None:
            return True

        # body内のテキストが極端に少ない場合
        visible_text = body.get_text(strip=True)
        if len(visible_text) < 100:
            return True

        # SPA フレームワークのマーカーを検出
        spa_markers = ["id=\"__next\"", "id=\"app\"", "id=\"root\"", "data-reactroot"]
        html_str = str(soup)
        for marker in spa_markers:
            if marker in html_str:
                # マーカーが存在し、かつそのコンテナの中身が空に近い場合
                element = soup.find(id=marker.split('"')[1]) if "id=" in marker else None
                if element and len(element.get_text(strip=True)) < 50:
                    return True

        return False

    def _fetch_with_playwright(self, url: str) -> ScrapedPage | None:
        """Playwrightでページを取得する（JSレンダリング対応）。"""
        try:
            from playwright.sync_api import sync_playwright

            if self._playwright is None:
                self._playwright = sync_playwright().start()
                self._browser = self._playwright.chromium.launch(headless=True)

            context = self._browser.new_context(
                locale="ja-JP",
                user_agent=config.USER_AGENT,
            )
            page = context.new_page()

            try:
                page.goto(url, wait_until="networkidle", timeout=20000)
                html = page.content()
                soup = BeautifulSoup(html, "lxml")

                return ScrapedPage(
                    url=page.url,
                    html=html,
                    soup=soup,
                    method="playwright",
                )
            finally:
                context.close()

        except Exception as e:
            logger.error(f"Playwright fetch failed for {url}: {e}")
            return None

    def find_company_overview_page(self, base_url: str) -> str | None:
        """トップページから会社概要ページのURLを発見する。

        Args:
            base_url: 会社のトップページURL

        Returns:
            会社概要ページのURL、見つからない場合はNone
        """
        page = self.fetch_page(base_url)
        if page is None:
            return None

        # リンクテキストからマッチングを探索
        for a_tag in page.soup.find_all("a", href=True):
            link_text = a_tag.get_text(strip=True)
            href = a_tag["href"]

            # テキストマッチング
            for pattern in OVERVIEW_LINK_PATTERNS:
                if pattern.lower() in link_text.lower():
                    abs_url = urljoin(base_url, href)
                    # 外部リンクを除外
                    if self._is_same_domain(base_url, abs_url):
                        logger.debug(f"Found overview page: {abs_url}")
                        return abs_url

            # URLパスマッチング
            for url_pattern in OVERVIEW_URL_PATTERNS:
                if url_pattern in href.lower():
                    abs_url = urljoin(base_url, href)
                    if self._is_same_domain(base_url, abs_url):
                        logger.debug(f"Found overview page by URL: {abs_url}")
                        return abs_url

        logger.debug(f"No overview page found for {base_url}")
        return None

    def _is_same_domain(self, url1: str, url2: str) -> bool:
        """2つのURLが同じドメインかどうか確認する。"""
        domain1 = urlparse(url1).netloc.lower().replace("www.", "")
        domain2 = urlparse(url2).netloc.lower().replace("www.", "")
        return domain1 == domain2

    def close(self):
        """リソースを解放する。"""
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()
        self.session.close()
