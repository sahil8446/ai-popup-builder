import asyncio
import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup


class WebsiteFetchError(ValueError):
    pass


def _validate_public_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        raise WebsiteFetchError("Only http and https websites are supported.")
    if not parsed.hostname:
        raise WebsiteFetchError("Please provide a valid website URL.")
    host = parsed.hostname.lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise WebsiteFetchError("Local and private network addresses are not allowed.")
    try:
        addresses = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise WebsiteFetchError("The website host could not be resolved.") from exc
    for item in addresses:
        address = ipaddress.ip_address(item[4][0])
        if not address.is_global:
            raise WebsiteFetchError("Local and private network addresses are not allowed.")


async def _fetch_html(url: str) -> str:
    headers = {"User-Agent": "AIPopupBuilderBot/0.1 (+website analysis)"}
    async with httpx.AsyncClient(timeout=12, follow_redirects=False, headers=headers) as client:
        for _ in range(5):
            await asyncio.to_thread(_validate_public_url, url)  # check every hop
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers.get("location", ""))
                    continue
                if response.is_error:
                    raise WebsiteFetchError(f"The website returned HTTP {response.status_code}.")
                if "text/html" not in response.headers.get("content-type", ""):
                    raise WebsiteFetchError("That URL did not return an HTML page.")
                body = b""
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) >= 1_500_000:
                        break
                return body.decode(response.encoding or "utf-8", errors="replace")
    raise WebsiteFetchError("Too many redirects.")


async def analyze_website(url: str) -> dict[str, str]:
    try:
        html = await _fetch_html(url)
    except httpx.HTTPError as exc:
        raise WebsiteFetchError("Could not fetch that website. Check the URL and try again.") from exc

    soup = BeautifulSoup(html, "html.parser")
    for node in soup(["script", "style", "noscript", "svg", "nav", "footer"]):
        node.decompose()
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta = soup.find("meta", attrs={"name": "description"})
    description = meta.get("content", "").strip() if meta else ""
    main = soup.find("main") or soup.body or soup
    page_text = " ".join(main.stripped_strings)
    if len(page_text) < 1500 and soup.body:
        page_text = " ".join(soup.body.stripped_strings)
    return {
        "title": title[:180],
        "description": description[:400],
        "page_text": page_text[:7000],
    }