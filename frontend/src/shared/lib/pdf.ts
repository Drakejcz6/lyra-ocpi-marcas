/**
 * Generación de PDF minimalista (mock local) para exportar dictámenes.
 * Crea un PDF válido 1.4 de una página con Helvetica.
 *
 * TODO(backend): en producción la descarga debe provenir del backend Django
 * (GET /exams/{id}/draft/pdf, WeasyPrint) o un servicio de renderizado. Este
 * mock es SOLO el fallback cuando el backend no responde (p. ej. en Windows
 * local sin GTK3, donde WeasyPrint falla con OSError). El mock está limitado
 * a 1 página y 52 líneas: si el dictamen es más largo, se trunca y se añade
 * un aviso visible ("Documento truncado"). Para el dictamen completo,
 * instala WeasyPrint (Linux: `apt install libpango-1.0-0 libcairo2`; Windows:
 * GTK3 Runtime + WEASYPRINT_DLL_DIRECTORIES) o descarga desde el backend en
 * CI/prod (donde WeasyPrint ya funciona).
 *
 * Fix 2026-11:
 *   - Eliminada la recursión infinita del fallback (antes llamaba a
 *     `exportDictamenPdf(draft, exam)` desde dentro de sí misma).
 *   - Extraída `exportDictamenPdfMock` (1 página) y `triggerBlobDownload`.
 *   - Añadido import de `getAccessToken`.
 *   - Diferida la revocación del blob URL (1000 ms) para que la descarga
 *     se inicie antes de revocar (Safari/Firefox).
 *   - Verificado `Content-Type: application/pdf` antes de descargar
 *     (evita guardar una página HTML de error como "PDF").
 *   - `pdfEscape` normaliza a ASCII (NFD + quitar diacríticos) y sustituye
 *     unicode comunes (• → -, → → ->) en vez de convertirlos a `?`.
 *   - El mock añade aviso "Documento truncado" si el contenido supera
 *     MAX_LINES (52), en lugar de truncar silenciosamente.
 */
import type { DraftDictamen, ExamDetail } from '@/shared/types';
import { getAccessToken } from '@/shared/api/token-store';
import { formatDateTime } from '@/shared/lib/format';
import { DICTAMEN_RECOMMENDATION_LABELS } from '@/shared/ui/bits';

const PAGE_WIDTH = 595;
const PAGE_HEIGHT = 842;
const MARGIN = 50;
const MAX_LINE_CHARS = 92;
const MAX_LINES = 52;

/* ----------------------------- helpers PDF ----------------------------- */

/**
 * Escapa un texto para el content stream PDF.
 *
 * - Normaliza a NFD y elimina diacríticos (Á → A, Ñ → N) para que no
 *   acaben como `?`.
 * - Sustituye unicode comunes por equivalentes ASCII (• → -, → → ->,
 *   ✓ → [OK], ⚠ → [!], “ → ", ’ → ').
 * - Cualquier char fuera de Latin-1 que sobreviva se convierte en `?`
 *   (el mock usa Helvetica con WinAnsiEncoding, que no soporta unicode
 *   amplio; para unicode completo, el backend con WeasyPrint + DejaVu).
 * - Escapa `(`, `)`, `\` que son especiales en PDF.
 */
function pdfEscape(text: string): string {
  // 1. Normalizar unicode y quitar diacríticos (Á → A, Ñ → N, ü → u).
  let s = text.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  // 2. Sustituir unicode comunes por ASCII equivalentes.
  s = s
    .replace(/[•·]/g, '-')
    .replace(/→/g, '->')
    .replace(/←/g, '<-')
    .replace(/[✓✔]/g, '[OK]')
    .replace(/[⚠❌✗]/g, '[!]')
    .replace(/[“”]/g, '"')
    .replace(/[‘’]/g, "'")
    .replace(/…/g, '...');
  // 3. Escapar chars especiales de PDF y convertir el resto a Latin-1/`?`.
  let out = '';
  for (const char of s) {
    const code = char.charCodeAt(0);
    if (code > 255) {
      out += '?';
    } else if (char === '(' || char === ')' || char === '\\') {
      out += `\\${char}`;
    } else {
      out += char;
    }
  }
  return out;
}

/** Ajuste de línea simple por ancho de caracteres. */
function wrap(text: string, maxChars = MAX_LINE_CHARS): string[] {
  const paragraphs = text.split('\n');
  const lines: string[] = [];
  for (const paragraph of paragraphs) {
    if (paragraph.length <= maxChars) {
      lines.push(paragraph);
      continue;
    }
    let current = '';
    for (const word of paragraph.split(' ')) {
      if ((current + ' ' + word).trim().length > maxChars) {
        if (current) lines.push(current.trim());
        current = word;
      } else {
        current = `${current} ${word}`;
      }
    }
    if (current.trim()) lines.push(current.trim());
  }
  return lines;
}

interface PdfTextLine {
  text: string;
  bold?: boolean;
  size?: number;
  gapBefore?: number;
}

function buildPdf(lines: PdfTextLine[]): Uint8Array {
  // Reservar 1 línea para el aviso de truncado si hace falta.
  const truncated = lines.length > MAX_LINES;
  const visibleLines = truncated ? lines.slice(0, MAX_LINES - 1) : lines;

  let y = PAGE_HEIGHT - MARGIN;
  const chunks: string[] = [];
  for (const line of visibleLines) {
    y -= (line.gapBefore ?? 0) + (line.size ?? 10) + 4;
    const font = line.bold ? '/F2' : '/F1';
    const size = line.size ?? 10;
    chunks.push(`BT ${font} ${size} Tf ${MARGIN} ${y} Td (${pdfEscape(line.text)}) Tj ET`);
  }
  if (truncated) {
    y -= 8 + 4;
    chunks.push(
      `BT /F2 8 Tf ${MARGIN} ${y} Td ` +
        `(Documento truncado. Descargue el PDF completo desde el backend o instale WeasyPrint.) Tj ET`,
    );
  }
  const content = chunks.join('\n');

  const objects: string[] = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PAGE_WIDTH} ${PAGE_HEIGHT}] /Resources << /Font << /F1 4 0 R /F2 5 0 R >> >> /Contents 6 0 R >>`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>',
    `<< /Length ${content.length} >>\nstream\n${content}\nendstream`,
  ];

  let pdf = '%PDF-1.4\n';
  const offsets: number[] = [];
  objects.forEach((obj, index) => {
    offsets.push(pdf.length);
    pdf += `${index + 1} 0 obj\n${obj}\nendobj\n`;
  });
  const xrefStart = pdf.length;
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (const offset of offsets) {
    pdf += `${String(offset).padStart(10, '0')} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefStart}\n%%EOF`;

  const bytes = new Uint8Array(pdf.length);
  for (let i = 0; i < pdf.length; i++) {
    bytes[i] = pdf.charCodeAt(i) & 0xff;
  }
  return bytes;
}

/**
 * Dispara la descarga de un blob como archivo.
 *
 * La revocación del blob URL se DIFIERE 1000 ms: algunos navegadores
 * (Safari, Firefox antiguo) no inician la descarga si se revoca en el
 * mismo tick que `anchor.click()`. El `setTimeout` da tiempo a que el
 * navegador "consuma" el blob antes de liberar la URL.
 */
function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename;
  anchor.rel = 'noopener';
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ----------------------------- mock (fallback) ------------------------- */

/**
 * Fallback mock: genera un PDF de 1 página (local, sin backend).
 *
 * Reconstruido del dictamen original (2026-11). El contenido se corta a
 * MAX_LINES=52 líneas (con aviso "Documento truncado" si excede). Para el
 * dictamen completo, el backend con WeasyPrint genera N páginas.
 */
function exportDictamenPdfMock(draft: DraftDictamen, exam: ExamDetail): void {
  const lines: PdfTextLine[] = [
    { text: 'Oficina Cubana de la Propiedad Industrial (OCPI)', bold: true, size: 14 },
    {
      text: 'Dictamen de examen sustantivo - Registro de Marcas',
      bold: true,
      size: 12,
      gapBefore: 6,
    },
    {
      text: `Expediente: ${exam.fileNumber}   Clase Niza: ${exam.nizaClass}`,
      gapBefore: 10,
    },
    { text: `Signo solicitado: ${exam.trademarkName}` },
    { text: `Titular: ${exam.applicantName}` },
    { text: `Generado por IA: ${formatDateTime(draft.generatedAt)}   Version: v${draft.version}` },
    { text: `Score de confianza de la IA: ${draft.confidence}%`, gapBefore: 4 },
    {
      text: `Recomendacion: ${DICTAMEN_RECOMMENDATION_LABELS[draft.recommendation]}`,
      bold: true,
      gapBefore: 10,
    },
    { text: 'I. Analisis', bold: true, gapBefore: 12 },
    ...wrap(draft.analysis).map((text) => ({ text })),
    { text: 'II. Fundamentacion legal', bold: true, gapBefore: 10 },
    ...draft.legalBasis.flatMap((basis) => wrap(`- ${basis}`).map((text) => ({ text }))),
    { text: 'III. Conclusion', bold: true, gapBefore: 10 },
    ...wrap(draft.conclusion).map((text) => ({ text })),
    ...(draft.editedAt && draft.editedBy
      ? [
          {
            text: `Editado por el examinador: ${draft.editedBy} - ${formatDateTime(draft.editedAt)}`,
            gapBefore: 10,
          },
        ]
      : []),
    {
      text: 'Documento generado en modo de datos simulados; en produccion el PDF se emitira desde el backend.',
      gapBefore: 14,
    },
  ];

  const bytes = buildPdf(lines);
  const blob = new Blob([bytes as unknown as BlobPart], { type: 'application/pdf' });
  triggerBlobDownload(blob, `dictamen-${exam.fileNumber}.pdf`);
}

/* --------------------------- función pública -------------------------- */

/**
 * Descarga el dictamen como PDF.
 *
 * Estrategia:
 *   1. Backend (`GET /exams/{id}/draft/pdf`, WeasyPrint): multi-página,
 *      maquetación legal completa. Requiere WeasyPrint operativo (Linux
 *      en CI/prod; Windows con GTK3 instalado).
 *   2. Si el backend no responde (red) o devuelve 4xx/5xx (típicamente 409
 *      POWER_INVALID, 404 NOT_FOUND, 501 SERVER por WeasyPrint no
 *      disponible), cae al **mock local** de 1 página con aviso de
 *      truncado.
 *
 * `options.examId`: si se omite, se va directo al mock (útil para drafts
 * no persistidos en Storybook/dev). Si se pasa, se intenta primero el
 * backend.
 *
 * `options.useBackend`: `false` fuerza el mock (tests, dev sin WeasyPrint).
 */
export async function exportDictamenPdf(
  draft: DraftDictamen,
  exam: ExamDetail,
  options?: { examId?: string; useBackend?: boolean },
): Promise<void> {
  const useBackend = options?.useBackend ?? true;
  const examId = options?.examId;

  if (useBackend && examId) {
    try {
      const token = getAccessToken();
      const response = await fetch(`/api/v1/exams/${examId}/draft/pdf`, {
        method: 'GET',
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      });

      if (response.ok) {
        // Verificar que es un PDF antes de descargar: si el backend
        // devolviera HTML (p. ej. login redirect en proxy mal configurado),
        // no queremos guardar una página de error como "PDF".
        const contentType = response.headers.get('Content-Type') || '';
        if (!contentType.includes('application/pdf')) {
          console.warn(
            `[exportDictamenPdf] Backend devolvió Content-Type "${contentType}" (se esperaba application/pdf); usando mock local.`,
          );
        } else {
          const blob = await response.blob();
          triggerBlobDownload(blob, `dictamen-${exam.fileNumber}.pdf`);
          return;
        }
      } else {
        // 409 POWER_INVALID / 404 NOT_FOUND / 501 SERVER (WeasyPrint
        // no disponible en Windows local): fallback al mock.
        console.warn(
          `[exportDictamenPdf] Backend respondió ${response.status} ${response.statusText}; usando mock local (1 página).`,
        );
      }
    } catch (err) {
      // NetworkError, CORS, timeout, etc.: fallback al mock.
      console.warn('[exportDictamenPdf] Backend no disponible; usando mock local.', err);
    }
  }

  // Fallback: mock local (1 página, para drafts no persistidos en dev o
  // cuando WeasyPrint no está operativo).
  exportDictamenPdfMock(draft, exam);
}