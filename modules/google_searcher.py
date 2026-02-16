import json
import logging
import os
import time
from pathlib import Path
from urllib.parse import urlparse

from googlesearch import search

import config
from utils.japanese_text import extract_prefecture
from utils.rate_limiter import rate_limited

logger = logging.getLogger(__name__)

CACHE_DIR = Path("cache")
CACHE_FILE = CACHE_DIR / "url_cache.json"


class GoogleSearcher:
    """Google検索で会社の公式HPを発見する。"""

    def __init__(self, delay_seconds: float = None):
        self.delay = delay_seconds or config.GOOGLE_SEARCH_DELAY_SEC
        self._cache = self._load_cache()

    def _load_cache(self) -> dict:
        """URLキャッシュを読み込む。"""
        if CACHE_FILE.exists():
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except (json.JSONDecodeError, OSError):
                logger.warning("Cache file corrupted, starting fresh")
        return {}

    def _save_cache(self):
        """URLキャッシュを保存する。"""
        CACHE_DIR.mkdir(exist_ok=True)
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(self._cache, f, ensure_ascii=False, indent=2)

    def find_company_website(
        self, company_name: str, address: str = ""
    ) -> str | None:
        """会社名から公式HPのURLを取得する。

        Args:
            company_name: 会社名（商号）
            address: 住所（都道府県の特定に使用）

        Returns:
            公式HPのURL、見つからない場合はNone
        """
        # キャッシュ確認
        if company_name in self._cache:
            cached_url = self._cache[company_name]
            logger.debug(f"Cache hit for {company_name}: {cached_url}")
            return cached_url

        prefecture = extract_prefecture(address) or ""

        # 複数の検索クエリを試行
        queries = self._build_search_queries(company_name, prefecture)

        for query in queries:
            url = self._search_and_filter(query, company_name)
            if url:
                self._cache[company_name] = url
                self._save_cache()
                logger.info(f"Found website for {company_name}: {url}")
                return url

        logger.warning(f"No website found for {company_name}")
        self._cache[company_name] = None
        self._save_cache()
        return None

    def _build_search_queries(
        self, company_name: str, prefecture: str
    ) -> list[str]:
        """検索クエリのリストを生成する。"""
        queries = [
            f"{company_name} 公式サイト",
            f"{company_name} 会社概要",
        ]
        if prefecture:
            queries.append(f"{company_name} {prefecture}")
        return queries

    def _search_and_filter(
        self, query: str, company_name: str
    ) -> str | None:
        """Google検索を実行し、結果をフィルタリングする。"""
        try:
            time.sleep(self.delay)
            results = list(search(query, num_results=10, lang="ja"))
        except Exception as e:
            logger.error(f"Google search failed for query '{query}': {e}")
            return None

        if not results:
            return None

        return self._select_best_url(results, company_name)

    def _select_best_url(
        self, urls: list[str], company_name: str
    ) -> str | None:
        """検索結果から最適なURLを選択する。

        優先順位:
        1. .co.jp ドメインで除外リストに含まれないもの
        2. .jp ドメインで除外リストに含まれないもの
        3. その他で除外リストに含まれないもの
        """
        scored = []
        for url in urls:
            parsed = urlparse(url)
            domain = parsed.netloc.lower()

            # 除外ドメインのチェック
            if any(excluded in domain for excluded in config.EXCLUDED_DOMAINS):
                continue

            score = 0
            # .co.jp ドメインを優先
            if domain.endswith(".co.jp"):
                score += 10
            elif domain.endswith(".jp"):
                score += 5
            elif domain.endswith(".com"):
                score += 3

            # トップページを優先
            path = parsed.path.rstrip("/")
            if path == "" or path == "/":
                score += 3
            elif "/company" in path or "/about" in path or "/corporate" in path:
                score += 2

            scored.append((score, url))

        if not scored:
            return None

        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1]

    def clear_cache(self):
        """キャッシュをクリアする。"""
        self._cache = {}
        if CACHE_FILE.exists():
            CACHE_FILE.unlink()
