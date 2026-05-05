from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import parse_qs, unquote_plus, urljoin, urlparse

import requests
from playwright.sync_api import sync_playwright


URL = "https://novenyvedoszer.nebih.gov.hu/Engedelykereso/kereso"


@dataclass(frozen=True)
class Variant:
    name: str
    select_href: str


def _safe_filename(name: str) -> str:
    name = name.strip().strip(".")
    name = re.sub(r'[<>:"/\\\\|?*]+', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name or "output"


def _filename_from_url(href: str) -> str:
    parsed = urlparse(href)
    qs = parse_qs(parsed.query)
    if "documentName" in qs and qs["documentName"]:
        return _safe_filename(unquote_plus(qs["documentName"][0]))
    tail = Path(parsed.path).name
    return _safe_filename(tail or "document.pdf")


def _collect_pdf_links(page, container_selector: str) -> list[str]:
    hrefs: list[str] = page.eval_on_selector_all(
        f"{container_selector} a",
        "els=>els.map(a=>a.getAttribute('href')).filter(Boolean)",
    )
    out: list[str] = []
    for href in hrefs:
        if re.search(r"\.pdf(\?|$)", href, re.IGNORECASE):
            out.append(urljoin(URL, href))
    seen: set[str] = set()
    deduped: list[str] = []
    for h in out:
        if h in seen:
            continue
        seen.add(h)
        deduped.append(h)
    return deduped


def _save_popup_html(page, container_selector: str, out_path: Path) -> None:
    container = page.query_selector(container_selector)
    if not container:
        raise RuntimeError(f"Popup container not found: {container_selector}")

    head = page.eval_on_selector("head", "h=>h.innerHTML") or ""
    body_fragment = container.evaluate("e=>e.outerHTML")

    html = (
        "<!doctype html>\n"
        "<html lang=\"hu\">\n"
        "<head>\n"
        "<meta charset=\"utf-8\" />\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />\n"
        f"<base href=\"{URL}\" />\n"
        f"{head}\n"
        "</head>\n"
        "<body style=\"background:#fff; padding: 16px;\">\n"
        f"{body_fragment}\n"
        "</body>\n"
        "</html>\n"
    )
    out_path.write_text(html, encoding="utf-8")


def _save_popup_pdf(page, container_selector: str, out_path: Path) -> None:
    style = page.add_style_tag(
        content=f"""
@page {{ size: A4; margin: 10mm; }}
body {{ background: white !important; }}
body * {{ visibility: hidden !important; }}
{container_selector}, {container_selector} * {{ visibility: visible !important; }}
{container_selector} {{
  position: static !important;
  margin: 0 !important;
  left: 0 !important;
  top: 0 !important;
  box-shadow: none !important;
  width: auto !important;
}}
#ContentPlaceHolder1_InfoNovszerControl_NovszerModalPopupExtender_backgroundElement {{ display:none !important; }}
""".strip()
    )
    page.pdf(path=str(out_path), format="A4", print_background=True)
    # Remove the temporary PDF-only style so it doesn't affect subsequent searches.
    try:
        style.evaluate("e=>e.remove()")
    except Exception:
        pass


def _download_pdfs(session: requests.Session, urls: Iterable[str], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for href in urls:
        filename = _filename_from_url(href)
        if not filename.lower().endswith(".pdf"):
            filename += ".pdf"
        target = out_dir / filename

        r = session.get(href, stream=True, timeout=120)
        r.raise_for_status()
        ctype = (r.headers.get("Content-Type") or "").lower()
        if "pdf" not in ctype and "octet-stream" not in ctype:
            raise RuntimeError(f"Unexpected Content-Type for {href}: {ctype}")

        with target.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1024 * 256):
                if chunk:
                    f.write(chunk)
        written.append(target)
    return written


def _get_text(page, selector: str) -> str:
    el = page.query_selector(selector)
    if not el:
        return ""
    return (el.inner_text() or "").strip()


def _variant_dir_name(eng_szam: str, eng_tipus: str, ervenyesseg: str) -> str:
    parts = [
        eng_szam or "ismeretlen-engszam",
        eng_tipus or "ismeretlen-tipus",
        ervenyesseg or "ismeretlen-ervenyesseg",
    ]
    return _safe_filename("__".join(parts))


def _normalize_name(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).casefold()


def _find_variants_for_name(page, product_name: str, match_mode: str) -> list[Variant]:
    wanted = _normalize_name(product_name)
    variants: list[Variant] = []
    rows = page.eval_on_selector_all(
        "table#ContentPlaceHolder1_NovszerGridView tr",
        """els => els.map(tr => {
  const a = tr.querySelector("a[href*='__doPostBack'][href*='Select$']");
  const nameDiv = tr.querySelector("div[id*='NovszerGridView_SzerNevPanel_']");
  return {
    href: a ? a.getAttribute('href') : null,
    name: nameDiv ? nameDiv.innerText.trim() : (tr.innerText || '').trim()
  };
})""",
    )
    for r in rows:
        href = r.get("href")
        name = (r.get("name") or "").strip()
        if not href:
            continue
        norm = _normalize_name(name)
        if match_mode == "contains":
            if wanted not in norm:
                continue
        else:
            if norm != wanted:
                continue
        variants.append(Variant(name=name, select_href=href))
    return variants


def _open_variant_popup(page, select_href: str) -> None:
    # Some rows are treated as "not visible" by Playwright; use DOM click.
    link = page.locator(f"a[href=\"{select_href}\"]").first
    link.scroll_into_view_if_needed(timeout=120000)
    link.evaluate("e=>e.click()")
    page.wait_for_selector("#ContentPlaceHolder1_InfoNovszerControl_CloseButton", timeout=120000)


def _close_popup(page) -> None:
    close_sel = "#ContentPlaceHolder1_InfoNovszerControl_CloseButton"
    try:
        page.click(close_sel, timeout=5000)
    except Exception:
        _click_dom(page, close_sel)
    # Ensure modal is gone before continuing (prevents state bleed between searches).
    page.wait_for_selector(close_sel, state="hidden", timeout=120000)
    page.wait_for_selector(
        "#ContentPlaceHolder1_InfoNovszerControl_NovszerModalPopupExtender_backgroundElement",
        state="hidden",
        timeout=120000,
    )


def _set_input_value(page, selector: str, value: str) -> None:
    page.eval_on_selector(
        selector,
        """(el, v) => {
  el.value = v;
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
}""",
        value,
    )


def _click_dom(page, selector: str) -> None:
    page.eval_on_selector(selector, "el => el.click()")


def _fill_input(page, selector: str, value: str) -> None:
    loc = page.locator(selector).first
    loc.scroll_into_view_if_needed(timeout=120000)
    try:
        loc.click(timeout=5000)
        loc.fill(value, timeout=5000)
    except Exception:
        _set_input_value(page, selector, value)


def _click_and_wait_post(page, selector: str) -> None:
    with page.expect_response(lambda r: r.url.endswith("/Engedelykereso/kereso") and r.request.method == "POST"):
        try:
            page.click(selector, timeout=5000)
        except Exception:
            _click_dom(page, selector)


def run_one_name(page, session: requests.Session, out_root: Path, product_name: str, match_mode: str) -> dict:
    page.evaluate("window.scrollTo(0, 0)")
    # Reset filters to avoid cross-run state in ASP.NET UpdatePanels.
    _click_and_wait_post(page, "#ContentPlaceHolder1_CancelButton")
    page.wait_for_timeout(300)
    _fill_input(page, "#ContentPlaceHolder1_SzernevTextControl", product_name)
    _click_and_wait_post(page, "#ContentPlaceHolder1_KeresesButton")
    page.wait_for_timeout(600)
    # Table can be present but hidden when there are 0 results; don't require visible.
    page.wait_for_selector("table#ContentPlaceHolder1_NovszerGridView", timeout=120000, state="attached")

    used_match = match_mode
    variants = _find_variants_for_name(page, product_name, "exact" if match_mode == "auto" else match_mode)
    if match_mode == "auto" and not variants:
        used_match = "contains"
        variants = _find_variants_for_name(page, product_name, "contains")
    # For debugging (when no exact match): capture a few names from results.
    result_names: list[str] = page.eval_on_selector_all(
        "table#ContentPlaceHolder1_NovszerGridView div[id*='NovszerGridView_SzerNevPanel_']",
        "els=>els.map(e=>(e.innerText||'').trim()).filter(Boolean)",
    )

    popup_selector = "#ContentPlaceHolder1_InfoNovszerControl_NovszerPanel"
    okirat_selector = "#ContentPlaceHolder1_InfoNovszerControl_OkiratUpdatePanel"

    product_dir = out_root / _safe_filename(product_name)
    product_dir.mkdir(parents=True, exist_ok=True)

    downloaded_total: list[Path] = []

    for v in variants:
        _open_variant_popup(page, v.select_href)

        eng_szam = _get_text(page, "#ContentPlaceHolder1_InfoNovszerControl_EngszamDiv")
        eng_tipus = _get_text(page, "#ContentPlaceHolder1_InfoNovszerControl_EngTipusDiv")
        ervenyesseg = _get_text(page, "#ContentPlaceHolder1_InfoNovszerControl_ErvenyessegDiv")

        variant_dir = product_dir / _variant_dir_name(eng_szam, eng_tipus, ervenyesseg)
        variant_dir.mkdir(parents=True, exist_ok=True)

        _save_popup_html(page, popup_selector, variant_dir / "popup.html")
        _save_popup_pdf(page, popup_selector, variant_dir / "popup.pdf")

        pdf_urls = _collect_pdf_links(page, okirat_selector)
        downloaded_total.extend(_download_pdfs(session, pdf_urls, variant_dir / "pdf"))

        _close_popup(page)
        page.wait_for_timeout(200)

    return {
        "name": product_name,
        "match": used_match,
        "variants": len(variants),
        "pdfs": len(downloaded_total),
        "out_dir": str(product_dir),
        "sample_results": result_names[:10],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", action="append", required=True, help="KĂ©szĂ­tmĂ©ny neve (tĂ¶bbszĂ¶r is megadhatĂł)")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "out"), help="Kimeneti gyĂ¶kĂ©r mappa")
    ap.add_argument("--match", choices=["auto", "exact", "contains"], default="auto", help="NĂ©v egyezĂ©s mĂłdja")
    args = ap.parse_args()

    out_root = Path(args.out).resolve()
    out_root.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0"})

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.goto(URL, wait_until="networkidle", timeout=120000)

        results: list[dict] = []
        for name in args.name:
            results.append(run_one_name(page, session, out_root, name, args.match))

        browser.close()

    for r in results:
        sample = ", ".join(r.get("sample_results") or [])
        print(
            f"{r['name']} [{r['match']}]: variants={r['variants']}, pdfs={r['pdfs']}, out={r['out_dir']}"
            + (f", sample_results=[{sample}]" if r["variants"] == 0 and sample else "")
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

