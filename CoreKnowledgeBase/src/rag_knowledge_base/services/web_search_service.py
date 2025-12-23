"""
Web Search Service - Performs web searches and scrapes content

This service handles:
1. Web search using multiple providers (Brave, Google, DuckDuckGo)
2. Web scraping and content extraction
3. Content summarization and relevance filtering
"""

from typing import List, Dict, Any, Optional
import requests
from bs4 import BeautifulSoup
import json
import time
from urllib.parse import quote_plus
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
import random
import urllib3

# Suppress SSL warnings when we disable verification
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


class WebSearchService:
    """Service for web search and content extraction"""

    def __init__(self, llm_service=None):
        """
        Initialize web search service

        Args:
            llm_service: Optional LLM service for content summarization
        """
        self.llm_service = llm_service
        self.serper_api_key = os.getenv("SERPER_API_KEY")  # Serper.dev (BEST!)
        self.brave_api_key = os.getenv("BRAVE_API_KEY")
        self.google_api_key = os.getenv("GOOGLE_API_KEY")
        self.google_search_engine_id = os.getenv("GOOGLE_SEARCH_ENGINE_ID")
        self.serpapi_key = os.getenv("SERPAPI_KEY")

        # Headers for web scraping - multiple User-Agents for rotation
        self.user_agents = [
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0',
            'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.1 Safari/605.1.15'
        ]

        # Default headers
        self.headers = self._get_random_headers()

        # In-memory cache for scraped content
        self.content_cache = {}  # {url: (content, timestamp)}
        self.cache_ttl_seconds = 3600  # 1 hour

    def search(self, query: str, num_results: int = 5) -> List[Dict[str, Any]]:
        """
        Perform web search using available providers

        Args:
            query: Search query
            num_results: Number of results to return

        Returns:
            List of search results with title, url, snippet, and content
        """
        print(f"🌐 Performing web search: '{query}'")

        # Try providers in order of preference
        results = None

        # 1. Try Serper.dev (BEST! - clean API, great results)
        if self.serper_api_key:
            results = self._search_serper(query, num_results)

        # 2. Try Brave Search (good quality, requires API key)
        if not results and self.brave_api_key:
            results = self._search_brave(query, num_results)

        # 3. Try Google Custom Search (good quality, requires API key)
        if not results and self.google_api_key and self.google_search_engine_id:
            results = self._search_google(query, num_results)

        # 4. Try SerpAPI (paid service, good quality)
        if not results and self.serpapi_key:
            results = self._search_serpapi(query, num_results)

        # 5. Fallback to DuckDuckGo HTML scraping (free, no API key)
        if not results:
            results = self._search_duckduckgo(query, num_results)

        if not results:
            print("⚠️  All search providers failed")
            print("💡 TIP: Configure web search API keys for better results:")
            print("   - BRAVE_API_KEY (recommended - free tier available)")
            print("   - GOOGLE_API_KEY + GOOGLE_SEARCH_ENGINE_ID")
            print("   - SERPAPI_KEY")
            print("   Add them to your .env file")
            return []

        # Parallel scraping for faster performance
        print(f"  → Scraping {len(results[:num_results])} URLs in parallel...")
        enriched_results = self._scrape_urls_parallel(results[:num_results])

        return enriched_results

    def _scrape_urls_parallel(self, results: List[Dict[str, Any]], max_workers: int = 5) -> List[Dict[str, Any]]:
        """
        Scrape multiple URLs in parallel for faster performance

        Args:
            results: List of search results to scrape
            max_workers: Maximum number of parallel workers

        Returns:
            List of enriched results with content
        """
        enriched_results = []

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all scraping tasks
            future_to_result = {
                executor.submit(self._scrape_with_fallback, result['url']): result
                for result in results
            }

            # Collect results as they complete (don't wait for all to finish)
            for future in as_completed(future_to_result, timeout=5):
                result = future_to_result[future]
                try:
                    content = future.result(timeout=3)
                    result['content'] = content
                    result['content_length'] = len(content)
                    print(f"  ✓ {result['title'][:60]}... ({len(content)} chars)")
                except Exception as e:
                    print(f"  ⚠️  Failed to scrape {result['url']}: {e}")
                    result['content'] = result.get('snippet', '')
                    result['content_length'] = len(result['content'])

                enriched_results.append(result)

        return enriched_results

    def _scrape_with_fallback(self, url: str, max_chars: int = 5000) -> str:
        """
        Scrape URL with smart fallback strategies

        Strategy chain:
        1. Check cache
        2. Try normal scraping (3s timeout)
        3. Try with SSL disabled (2s timeout)
        4. Try with different User-Agent (2s timeout)
        5. Raise exception (caller will use snippet)

        Args:
            url: URL to scrape
            max_chars: Maximum characters to extract

        Returns:
            Extracted content

        Raises:
            Exception: If all strategies fail
        """
        # Strategy 0: Check cache first
        cached_content = self._get_cached_content(url)
        if cached_content:
            return cached_content

        # Strategy 1: Normal scraping with aggressive timeout
        try:
            content = self._extract_webpage_content(url, timeout=3, max_chars=max_chars)
            self._cache_content(url, content)
            return content
        except requests.exceptions.SSLError:
            # Strategy 2: Retry without SSL verification
            try:
                response = requests.get(
                    url,
                    headers=self._get_random_headers(),
                    verify=False,  # Disable SSL verification
                    timeout=2
                )
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
                content = self._clean_text(soup, max_chars)
                self._cache_content(url, content)
                return content
            except Exception:
                pass
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 403:
                # Strategy 3: Different User-Agent to bypass bot detection
                try:
                    headers = self._get_random_headers()
                    response = requests.get(url, headers=headers, timeout=2)
                    response.raise_for_status()
                    soup = BeautifulSoup(response.text, 'html.parser')
                    content = self._clean_text(soup, max_chars)
                    self._cache_content(url, content)
                    return content
                except Exception:
                    pass
        except Exception:
            pass

        # All strategies failed
        raise Exception("All scraping strategies failed")

    def _get_random_headers(self) -> Dict[str, str]:
        """
        Get headers with random User-Agent for bot detection avoidance
        """
        return {
            'User-Agent': random.choice(self.user_agents),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }

    def _get_cached_content(self, url: str) -> Optional[str]:
        """
        Get cached content if still valid

        Args:
            url: URL to check

        Returns:
            Cached content or None if expired/missing
        """
        if url in self.content_cache:
            content, timestamp = self.content_cache[url]
            age = time.time() - timestamp
            if age < self.cache_ttl_seconds:
                return content
            else:
                # Remove expired entry
                del self.content_cache[url]
        return None

    def _cache_content(self, url: str, content: str):
        """
        Cache scraped content with timestamp

        Args:
            url: URL to cache
            content: Content to cache
        """
        self.content_cache[url] = (content, time.time())

    def _clean_text(self, soup: BeautifulSoup, max_chars: int = 5000) -> str:
        """
        Extract and clean text from BeautifulSoup object

        Args:
            soup: BeautifulSoup parsed HTML
            max_chars: Maximum characters to return

        Returns:
            Clean text content
        """
        # Remove unwanted elements
        for element in soup(['script', 'style', 'nav', 'footer', 'header', 'aside', 'ad', 'iframe']):
            element.decompose()

        # Extract text from main content areas
        main_content = soup.find('main') or soup.find('article') or soup.find('body')

        if main_content:
            text = main_content.get_text(separator='\n', strip=True)
        else:
            text = soup.get_text(separator='\n', strip=True)

        # Clean up whitespace
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        text = '\n'.join(lines)

        # Truncate if too long
        if len(text) > max_chars:
            text = text[:max_chars] + "..."

        return text

    def _search_serper(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using Serper.dev API (BEST!)"""
        try:
            print("  → Trying Serper.dev API...")
            import http.client

            conn = http.client.HTTPSConnection("google.serper.dev")
            payload = json.dumps({"q": query, "num": num_results})
            headers = {
                'X-API-KEY': self.serper_api_key,
                'Content-Type': 'application/json'
            }

            conn.request("POST", "/search", payload, headers)
            res = conn.getresponse()
            data = res.read()
            conn.close()

            response_data = json.loads(data.decode("utf-8"))
            results = []

            # Extract organic results
            for item in response_data.get('organic', [])[:num_results]:
                results.append({
                    'title': item.get('title', ''),
                    'url': item.get('link', ''),
                    'snippet': item.get('snippet', ''),
                    'source': 'serper'
                })

            print(f"  ✓ Serper.dev returned {len(results)} results")
            return results if results else None

        except Exception as e:
            print(f"  ⚠️  Serper.dev failed: {e}")
            return None

    def _search_brave(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using Brave Search API"""
        try:
            print("  → Trying Brave Search API...")
            url = "https://api.search.brave.com/res/v1/web/search"
            headers = {
                "Accept": "application/json",
                "X-Subscription-Token": self.brave_api_key
            }
            params = {
                "q": query,
                "count": num_results
            }

            response = requests.get(url, headers=headers, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            results = []

            for item in data.get('web', {}).get('results', [])[:num_results]:
                results.append({
                    'title': item.get('title', ''),
                    'url': item.get('url', ''),
                    'snippet': item.get('description', ''),
                    'source': 'brave'
                })

            print(f"  ✓ Brave Search returned {len(results)} results")
            return results

        except Exception as e:
            print(f"  ⚠️  Brave Search failed: {e}")
            return None

    def _search_google(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using Google Custom Search API"""
        try:
            print("  → Trying Google Custom Search API...")
            url = "https://www.googleapis.com/customsearch/v1"
            params = {
                "key": self.google_api_key,
                "cx": self.google_search_engine_id,
                "q": query,
                "num": min(num_results, 10)  # Google API max is 10
            }

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            results = []

            for item in data.get('items', [])[:num_results]:
                results.append({
                    'title': item.get('title', ''),
                    'url': item.get('link', ''),
                    'snippet': item.get('snippet', ''),
                    'source': 'google'
                })

            print(f"  ✓ Google Search returned {len(results)} results")
            return results

        except Exception as e:
            print(f"  ⚠️  Google Search failed: {e}")
            return None

    def _search_serpapi(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using SerpAPI"""
        try:
            print("  → Trying SerpAPI...")
            url = "https://serpapi.com/search"
            params = {
                "api_key": self.serpapi_key,
                "q": query,
                "num": num_results
            }

            response = requests.get(url, params=params, timeout=10)
            response.raise_for_status()

            data = response.json()
            results = []

            for item in data.get('organic_results', [])[:num_results]:
                results.append({
                    'title': item.get('title', ''),
                    'url': item.get('link', ''),
                    'snippet': item.get('snippet', ''),
                    'source': 'serpapi'
                })

            print(f"  ✓ SerpAPI returned {len(results)} results")
            return results

        except Exception as e:
            print(f"  ⚠️  SerpAPI failed: {e}")
            return None

    def _search_duckduckgo(self, query: str, num_results: int) -> List[Dict[str, Any]]:
        """Search using DuckDuckGo HTML scraping (fallback, no API key needed)"""
        try:
            print("  → Trying DuckDuckGo (fallback)...")
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"

            # Use random headers to avoid bot detection
            headers = self._get_random_headers()
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')
            results = []

            # Try multiple parsing strategies
            # Strategy 1: Standard result divs
            for result_div in soup.find_all('div', class_='result')[:num_results]:
                title_elem = result_div.find('a', class_='result__a')
                snippet_elem = result_div.find('a', class_='result__snippet')

                if title_elem:
                    results.append({
                        'title': title_elem.get_text(strip=True),
                        'url': title_elem.get('href', ''),
                        'snippet': snippet_elem.get_text(strip=True) if snippet_elem else '',
                        'source': 'duckduckgo'
                    })

            # Strategy 2: Try alternative selectors if no results
            if not results:
                for result_div in soup.find_all('div', class_='links_main')[:num_results]:
                    title_elem = result_div.find('a', class_='large')
                    snippet_elem = result_div.find('div', class_='snippet')

                    if title_elem:
                        results.append({
                            'title': title_elem.get_text(strip=True),
                            'url': title_elem.get('href', ''),
                            'snippet': snippet_elem.get_text(strip=True) if snippet_elem else '',
                            'source': 'duckduckgo'
                        })

            # Strategy 3: Find all links as last resort
            if not results:
                all_links = soup.find_all('a', href=True)
                for link in all_links[:num_results]:
                    href = link.get('href', '')
                    if href.startswith('http') and 'duckduckgo.com' not in href:
                        results.append({
                            'title': link.get_text(strip=True) or 'Untitled',
                            'url': href,
                            'snippet': '',
                            'source': 'duckduckgo'
                        })

            if results:
                print(f"  ✓ DuckDuckGo returned {len(results)} results")
                return results
            else:
                print(f"  ⚠️  DuckDuckGo: No results found for query '{query}'")
                print(f"  → HTML structure may have changed or query blocked")
                return None

        except Exception as e:
            print(f"  ⚠️  DuckDuckGo failed: {e}")
            return None

    def _extract_webpage_content(self, url: str, timeout: int = 10, max_chars: int = 5000) -> str:
        """
        Extract clean text content from a webpage

        Args:
            url: URL to scrape
            timeout: Request timeout in seconds (default 10)
            max_chars: Maximum characters to extract

        Returns:
            Clean text content
        """
        try:
            response = requests.get(url, headers=self._get_random_headers(), timeout=timeout)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, 'html.parser')
            return self._clean_text(soup, max_chars)

        except Exception as e:
            raise Exception(f"Failed to extract content: {e}")

    def summarize_results(self, query: str, search_results: List[Dict[str, Any]]) -> str:
        """
        Use LLM to summarize and synthesize information from search results

        Args:
            query: Original query
            search_results: List of search results with content

        Returns:
            Synthesized answer from web sources
        """
        if not self.llm_service:
            # Return concatenated snippets if no LLM available
            return "\n\n".join([
                f"**{r['title']}**\n{r.get('snippet', '')}\nSource: {r['url']}"
                for r in search_results
            ])

        # Build context from search results
        context_parts = []
        for i, result in enumerate(search_results, 1):
            content = result.get('content', result.get('snippet', ''))[:2000]  # Limit per result
            context_parts.append(f"[Source {i}] {result['title']}\nURL: {result['url']}\n{content}")

        context = "\n\n---\n\n".join(context_parts)

        system_prompt = """You are a helpful assistant that synthesizes information from web search results.
Your task is to provide a comprehensive, accurate answer based on the search results provided.

Guidelines:
1. Use information from multiple sources when possible
2. Cite sources using [Source N] notation
3. Be factual and objective
4. If sources disagree, mention different viewpoints
5. Include relevant URLs at the end
6. If the information is insufficient, say so"""

        user_prompt = f"""Question: {query}

Search Results:
{context}

Please provide a comprehensive answer to the question based on these search results."""

        try:
            answer = self.llm_service.generate_response(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.3,
                max_tokens=1000
            )
            return answer
        except Exception as e:
            print(f"⚠️  LLM summarization failed: {e}")
            # Fallback to simple concatenation
            return self.summarize_results(query, search_results)
