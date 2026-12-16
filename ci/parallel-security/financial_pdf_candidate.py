"""Scoped WeasyPrint candidate for already-authorized financial HTML.

No Frappe monkeypatch, fake PDFKit package, ambient filesystem/network retrieval,
or silent fallback. Integration with Frappe's print pipeline remains a separate gate.
"""
from __future__ import annotations

import base64
import binascii
import io
import re
from collections.abc import Mapping

from pypdf import PdfReader, PdfWriter
from weasyprint import CSS, HTML
from weasyprint.urls import FatalURLFetchingError, URLFetcher, URLFetcherResponse

MAX_HTML = 2 * 1024 * 1024
MAX_ASSET = 4 * 1024 * 1024
MAX_ASSETS = 16 * 1024 * 1024
MAX_PAGES = 100
MAX_PDF = 50 * 1024 * 1024
BASE = "https://lifeline.invalid/"
MIME = {"image/png", "image/jpeg", "image/webp", "text/css", "font/woff2"}
DATA = re.compile(r"data:(image/png|image/jpeg|image/webp);base64,([A-Za-z0-9+/=]+)\Z")
LENGTH = re.compile(r"(?:0|[1-9][0-9]{0,2})(?:\.[0-9]{1,2})?(?:mm|cm|in|pt)\Z")
ASSET = re.compile(r"https://lifeline\.invalid/[A-Za-z0-9._/-]+\Z")


class ResourceDenied(ValueError):
    """Only bounded, explicitly supplied resources can be rendered."""


class MemoryFetcher(URLFetcher):
    def __init__(self, assets: Mapping[str, tuple[str, bytes]]):
        super().__init__(allowed_protocols=(), allow_redirects=False, fail_on_errors=True)
        self.assets = {}
        total = 0
        for key, (mime, raw) in assets.items():
            if not ASSET.fullmatch(key) or ".." in key.split("/") or mime not in MIME:
                raise ValueError("Unapproved asset identity")
            if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_ASSET:
                raise ValueError("Invalid asset size")
            total += len(raw)
            if total > MAX_ASSETS:
                raise ValueError("Asset budget exceeded")
            self.assets[key] = (mime, raw)
        self.consumed = 0

    def fetch(self, url, headers=None):
        # Do not call the parent implementation; it opens external resources.
        if url in self.assets:
            mime, raw = self.assets[url]
        elif match := DATA.fullmatch(url):
            if len(match[2]) > (MAX_ASSET * 4 // 3 + 4):
                raise FatalURLFetchingError("Inline asset budget exceeded")
            mime = match[1]
            try:
                raw = base64.b64decode(match[2], validate=True)
            except binascii.Error:
                raise FatalURLFetchingError("Invalid inline asset") from None
        else:
            raise FatalURLFetchingError("Unapproved rendering resource")
        self.consumed += len(raw)
        if not 0 < len(raw) <= MAX_ASSET or self.consumed > MAX_ASSETS:
            raise FatalURLFetchingError("Asset budget exceeded")
        return URLFetcherResponse(url, body=raw, headers={"Content-Type": mime})


def _length(value):
    if not isinstance(value, str) or not LENGTH.fullmatch(value):
        raise ValueError("Explicit bounded CSS length required")
    return value


def render_financial_html(html, *, page_size="A4", orientation="portrait",
                          margins=("15mm", "15mm", "15mm", "15mm"),
                          assets=None, header_html=None, footer_html=None,
                          output=None, password=None):
    """Render authorized, self-contained HTML; return PDF bytes or supplied writer.

    Header/footer HTML is passed as content, never as a path. Caller owns
    application permissions and provenance. External links are not retrieved.
    This limited contract intentionally excludes arbitrary wkhtmltopdf options.
    """
    if not isinstance(html, str) or not html.strip():
        raise ValueError("HTML required")
    fragments = (html, header_html or "", footer_html or "")
    if any(not isinstance(s, str) for s in fragments):
        raise ValueError("HTML fragments must be strings")
    if sum(len(s.encode("utf-8")) for s in fragments) > MAX_HTML:
        raise ValueError("HTML budget exceeded")
    if page_size not in {"A4", "A5", "Letter", "Legal"}:
        raise ValueError("Unsupported page size")
    if orientation not in {"portrait", "landscape"}:
        raise ValueError("Unsupported orientation")
    if len(margins) != 4:
        raise ValueError("Four margins required")
    margin = " ".join(_length(x) for x in margins)
    if password is not None and (not isinstance(password, str) or not password):
        raise ValueError("Nonempty PDF password required")
    if output is not None and (not isinstance(output, PdfWriter) or password is not None):
        raise ValueError("Writer append and encryption are separate operations")
    fetcher = MemoryFetcher(assets or {})
    rules = [f"@page {{ size: {page_size} {orientation}; margin: {margin}; }}"]
    # Running elements implement repeated HTML header/footer content in the
    # candidate. Native Frappe header/footer hook parity is not yet established.
    prefix = ""
    if header_html is not None:
        prefix += '<div id="lifeline-pdf-header">' + header_html + '</div>'
        rules += ["#lifeline-pdf-header { position: running(lifelineHeader); }",
                  "@page { @top-center { content: element(lifelineHeader); } }"]
    if footer_html is not None:
        prefix += '<div id="lifeline-pdf-footer">' + footer_html + '</div>'
        rules += ["#lifeline-pdf-footer { position: running(lifelineFooter); }",
                  "@page { @bottom-center { content: element(lifelineFooter); } }"]
    # Input is pre-rendered HTML, with no base URL that could reach a live site.
    # WeasyPrint does not execute JavaScript. The process also runs offline in CI.
    try:
        doc = HTML(string=prefix + html, base_url=BASE, url_fetcher=fetcher).render(
            stylesheets=[CSS(string="\n".join(rules), base_url=BASE, url_fetcher=fetcher)])
        if not 1 <= len(doc.pages) <= MAX_PAGES:
            raise ValueError("PDF page budget exceeded")
        data = doc.write_pdf()
    except FatalURLFetchingError:
        raise ResourceDenied("Unapproved rendering resource") from None
    if len(data) > MAX_PDF or not data.startswith(b"%PDF-"):
        raise ValueError("Invalid or oversized PDF")
    reader = PdfReader(io.BytesIO(data), strict=True)
    if len(reader.pages) != len(doc.pages):
        raise ValueError("PDF page readback mismatch")
    writer = output if output is not None else PdfWriter()
    writer.append_pages_from_reader(reader)
    if output is not None:
        return output
    if password is not None:
        writer.encrypt(password, algorithm="AES-256")
    buf = io.BytesIO()
    writer.write(buf)
    result = buf.getvalue()
    if len(result) > MAX_PDF:
        raise ValueError("Final PDF budget exceeded")
    return result
