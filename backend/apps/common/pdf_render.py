"""Render HTML -> PDF con WeasyPrint (primario) y Playwright (fallback).

WeasyPrint requiere GTK3 en Windows (DLLs nativas: libgobject, libcairo,
libpango). Si `import weasyprint` o `write_pdf()` fallan por OSError
(Windows sin GTK3 instalado), caemos automáticamente a Playwright +
Chromium, que trae su propio binario y respeta `@page` y `page-break-*`.

Contrato: `render_html_to_pdf(html) -> bytes`. Lanza RuntimeError solo si
AMBOS motores fallan, para que la vista pueda responder 501 honesto y el
frontend haga su fallback al mock.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def render_html_to_pdf(html: str) -> bytes:
    """Convierte HTML en PDF (A4, multi-página).

    Orden de intentos:
      1. WeasyPrint (si GTK3 está disponible).
      2. Playwright + Chromium (si `playwright install chromium` se ejecutó).

    Lanza RuntimeError si ninguno funciona.
    """
    # --------------------------------------------------------------- WeasyPrint
    try:
        from weasyprint import HTML  # type: ignore[import-not-found]

        pdf: bytes = HTML(string=html).write_pdf()
        logger.info("PDF generado con WeasyPrint (%d bytes).", len(pdf))
        return pdf
    except Exception as exc:
        logger.warning(
            "WeasyPrint no disponible (%s: %s); probando Playwright.",
            type(exc).__name__,
            exc,
        )

    # --------------------------------------------------------------- Playwright
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.set_content(html, wait_until="networkidle")
            pdf_bytes: bytes = page.pdf(
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template="<span></span>",
                footer_template=(
                    '<div style="width:100%;text-align:center;font-size:9px;'
                    'color:#555;font-family:Helvetica,Arial,sans-serif;">'
                    'Página <span class="pageNumber"></span> de '
                    '<span class="totalPages"></span></div>'
                ),
                margin={
                    "top": "2cm",
                    "bottom": "2.5cm",
                    "left": "2cm",
                    "right": "2cm",
                },
            )
            browser.close()
            logger.info("PDF generado con Playwright (%d bytes).", len(pdf_bytes))
            return pdf_bytes
    except Exception as exc:
        logger.exception("Playwright también falló: %s", exc)
        raise RuntimeError(
            "No hay motor de PDF disponible. Instale WeasyPrint + GTK3 "
            "(Windows: https://github.com/tschoonj/GTK-for-Windows-Runtime-"
            "Environment-Installer/releases) o ejecute "
            "`pip install playwright && playwright install chromium`."
        ) from exc
