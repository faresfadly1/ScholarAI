import http.client
import ipaddress
import re
import socket
import ssl
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup, NavigableString


class FetchError(ValueError):
    pass


MAX_HTML = 2_000_000
MAX_DOCUMENT = 15_000_000
DOCUMENT_TYPES = {
    "application/pdf": "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
}


def validate_url(url):
    parsed = urlsplit(url)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        raise FetchError("Only public HTTP/HTTPS URLs are supported")
    if parsed.port and parsed.port not in {80, 443}:
        raise FetchError("Only standard HTTP/HTTPS ports are allowed")
    host = parsed.hostname.rstrip(".")
    if host.lower() == "localhost" or host.lower().endswith((".local", ".internal", ".localhost")):
        raise FetchError("Internal addresses are blocked")
    try:
        ips = {
            info[4][0]
            for info in socket.getaddrinfo(
                host,
                parsed.port or (443 if parsed.scheme == "https" else 80),
                type=socket.SOCK_STREAM,
            )
        }
    except OSError as exc:
        raise FetchError("Could not resolve this website") from exc
    if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
        raise FetchError("Private, loopback and metadata addresses are blocked")
    # IPv4 first: the free API host has no IPv6 route, and most readers accept either.
    return parsed, sorted(ips, key=lambda ip: (ipaddress.ip_address(ip).version, ip))


def _connect(ips, port):
    """Connect to one of the addresses that were validated, never to a newly resolved name."""
    for ip in ips[:4]:
        try:
            return socket.create_connection((ip, port), timeout=15)
        except OSError as exc:
            failure = exc
    raise failure


def _get(url):
    """GET a public URL. Each connection is pinned to the validated IP, including every redirect
    (DNS-rebinding safe). Returns (final_url, content_type, body)."""
    for _ in range(5):
        parsed, ips = validate_url(url)
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        conn = http.client.HTTPConnection(parsed.hostname, port, timeout=15)
        try:
            sock = _connect(ips, port)
            if parsed.scheme == "https":
                sock = ssl.create_default_context().wrap_socket(
                    sock, server_hostname=parsed.hostname
                )
            conn.sock = sock
            path = parsed.path or "/"
            if parsed.query:
                path += "?" + parsed.query
            conn.request(
                "GET",
                path,
                headers={
                    "Host": parsed.netloc,
                    "User-Agent": "Mozilla/5.0 (compatible; ScholarAI/2.0; public scholarship reader)",
                    "Accept": "text/html,application/xhtml+xml,application/pdf,text/plain;q=0.8",
                    "Accept-Language": "en,*;q=0.5",
                },
            )
            response = conn.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location:
                    raise FetchError("The website sent an invalid redirect.")
                url = urljoin(url, location)
                continue
            if response.status in {401, 403, 429, 503}:
                raise FetchError(
                    "The website refused automated access (HTTP "
                    f"{response.status}). Open it in your browser and paste the official "
                    "requirements, or upload the official PDF guide."
                )
            if response.status != 200:
                raise FetchError(
                    f"The website answered HTTP {response.status}. Check the address, or paste "
                    "the official requirements instead."
                )
            content_type = (response.getheader("Content-Type") or "").split(";")[0].strip().lower()
            limit = MAX_DOCUMENT if content_type in DOCUMENT_TYPES else MAX_HTML
            body = response.read(limit + 1)
            if len(body) > limit:
                raise FetchError(f"The source exceeds the {limit // 1_000_000} MB limit.")
            return url, content_type, body
        except (TimeoutError, socket.timeout) as exc:
            raise FetchError(
                "The website did not answer in time. It may block automated readers; paste the "
                "official requirements or upload the official PDF guide instead."
            ) from exc
        except ssl.SSLError as exc:
            raise FetchError("The website's security certificate could not be verified.") from exc
        except (OSError, http.client.HTTPException) as exc:
            raise FetchError(
                "The website closed the connection. It may block automated readers; paste the "
                "official requirements or upload the official PDF guide instead."
            ) from exc
        finally:
            conn.close()
    raise FetchError("Too many redirects. Paste the scholarship text instead.")


BLOCK_TAGS = [
    "p", "div", "section", "article", "main", "li", "ul", "ol", "dl", "dt", "dd", "table",
    "tr", "td", "th", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6", "header",
    "details", "summary", "figure", "figcaption", "label",
]  # fmt: skip
NOISE_TAGS = [
    "script", "style", "noscript", "template", "svg", "iframe", "nav", "footer", "aside", "form",
    "button", "select", "input", "dialog",
]  # fmt: skip
NOISE_HINT = re.compile(
    r"cookie|consent|gdpr|banner|newsletter|breadcrumb|skip-?link|share|social|navbar|menu|"
    r"site-header|site-footer|offcanvas|modal|popup|search-form|language-switch",
    re.I,
)


def clean_title(title):
    title = re.sub(r"\s+", " ", title).strip()
    # "Programme - DAAD - Deutscher Akademischer Austauschdienst" → "Programme"
    parts = re.split(r"\s+[|–—-]\s+", title)
    if len(parts) > 1 and len(parts[0]) >= 8:
        title = parts[0]
    return title[:250]


def page_title(soup):
    for attrs in ({"property": "og:title"}, {"name": "twitter:title"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content", "").strip():
            return clean_title(tag["content"])
    if soup.title and soup.title.get_text(strip=True):
        return clean_title(soup.title.get_text(" ", strip=True))
    h1 = soup.find("h1")
    return clean_title(h1.get_text(" ", strip=True)) if h1 else ""


def html_to_text(raw):
    """Readable main content with structure: '## ' headings, '- ' list items, one block per line.
    Inline elements (links, emphasis) stay inside their sentence."""
    soup = BeautifulSoup(raw, "html.parser")
    title = page_title(soup)
    lang = (soup.html.get("lang") if soup.html else "") or ""
    links = []
    for a in soup.find_all("a", href=True):
        text = a.get_text(" ", strip=True)
        href = a["href"]
        if re.search(r"\.(pdf|docx)(\?|#|$)", href, re.I) and not re.search(
            r"privacy|cookie|imprint|impressum|terms|datenschutz", href + text, re.I
        ):
            if all(link["href"] != href for link in links):
                links.append({"text": text[:160], "href": href})
    for tag in soup(NOISE_TAGS):
        tag.decompose()
    for tag in soup.find_all(True):
        if tag.decomposed or tag.attrs is None:
            continue
        hint = " ".join(
            [tag.get("id") or "", " ".join(tag.get("class") or []), tag.get("role") or ""]
        )
        if NOISE_HINT.search(hint) and tag.name not in {"html", "body", "main", "article"}:
            tag.decompose()
    root = (
        soup.find("main")
        or soup.find(attrs={"role": "main"})
        or soup.find("article")
        or soup.body
        or soup
    )
    for br in root.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for tag in root.find_all(BLOCK_TAGS):
        prefix = "\n"
        if re.fullmatch(r"h[1-6]", tag.name):
            prefix = "\n## "
        elif tag.name == "li":
            prefix = "\n- "
        elif tag.name in {"td", "th"}:
            prefix = " | "
        tag.insert_before(NavigableString(prefix))
        tag.insert_after(NavigableString("\n"))
    lines = []
    for line in root.get_text("").splitlines():
        line = re.sub(r"[ \t ​]+", " ", line).strip(" |")
        if not line or line in {"-", "##"} or re.fullmatch(r"(##|-)\s*", line):
            continue
        if lines and lines[-1] == line:
            continue
        lines.append(line)
    return {
        "title": title,
        "text": "\n".join(lines)[:150000],
        "lang": lang[:10],
        "links": links[:40],
    }


def document_to_text(body, mime):
    from app.parsers.documents import detect_mime, parse_pages

    if detect_mime(body) != mime:
        raise FetchError("The document's contents do not match its declared type.")
    pages = parse_pages(body, mime)
    text = "\n".join(f"[[page {p['page']}]]\n{p['text']}" for p in pages)
    first = next((ln.strip() for ln in pages[0]["text"].splitlines() if len(ln.strip()) > 8), "")
    return {
        "title": clean_title(first),
        "text": text[:300000],
        "lang": "",
        "links": [],
        "pages": len(pages),
    }


def fetch_public_source(url):
    final_url, content_type, body = _get(url)
    if content_type in DOCUMENT_TYPES:
        result = document_to_text(body, DOCUMENT_TYPES[content_type])
        result["kind"] = "pdf" if content_type == "application/pdf" else "docx"
    elif content_type in {"text/html", "application/xhtml+xml", "text/plain", ""}:
        if content_type == "text/plain":
            text = body.decode("utf-8", "replace")
            result = {"title": "", "text": text[:150000], "lang": "", "links": []}
        else:
            result = html_to_text(body)
        result["kind"] = "html"
        visible = len(re.sub(r"\s+", "", result["text"]))
        if visible < 300 and re.search(rb"<script", body, re.I):
            raise FetchError(
                "This page builds its content with JavaScript, which ScholarAI cannot run on its "
                "free server. Paste the official requirements or upload the official PDF guide."
            )
    else:
        raise FetchError(
            "This address returns an unsupported file type. Use an HTML page, a PDF or a DOCX."
        )
    if not result["text"].strip():
        raise FetchError("No readable text was found at this address.")
    result["final_url"] = final_url
    for link in result["links"]:
        link["href"] = urljoin(final_url, link["href"])
    return result


def fetch_public_page(url):
    return fetch_public_source(url)["text"]
