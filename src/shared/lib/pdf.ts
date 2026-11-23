/**
 * Generación de PDF minimalista (mock local) para exportar dictámenes.
 * Crea un PDF válido 1.4 de una página con Helvetica.
 *
 * TODO(backend): en producción la descarga debe provenir del backend Django
 * (ej: GET /exams/{id}/draft/export) o un servicio de renderizado; esta
 * utilidad es el fallback mock cuando ese endpoint no existe.
 */
import type { DraftDictamen, ExamDetail } from '@/shared/types';
import { formatDateTime } from '@/shared/lib/format';
import { DICTAMEN_RECOMMENDATION_LABELS } from '@/shared/ui/bits';

const PAGE_WIDTH = 595;
const PAGE_HEIGHT = 842;
const MARGIN = 50;
const MAX_LINE_CHARS = 92;
const MAX_LINES = 52;

/** Escapa y convierte a Latin-1/WimAnsi un texto para el content stream PDF. */
function pdfEscape(text: string): string {
  let out = '';
  for (const char of text) {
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
  // Preparar content stream
  let y = PAGE_HEIGHT - MARGIN;
  const chunks: string[] = [];
  for (const line of lines.slice(0, MAX_LINES)) {
    y -= (line.gapBefore ?? 0) + (line.size ?? 10) + 4;
    const font = line.bold ? '/F2' : '/F1';
    const size = line.size ?? 10;
    chunks.push(`BT ${font} ${size} Tf ${MARGIN} ${y} Td (${pdfEscape(line.text)}) Tj ET`);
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

/** Descarga el dictamen como PDF (blob mock). */
export function exportDictamenPdf(draft: DraftDictamen, exam: ExamDetail): void {
  const lines: PdfTextLine[] = [
    { text: 'Oficina Cubana de la Propiedad Industrial (OCPI)', bold: true, size: 14 },
    { text: 'Dictamen de examen sustantivo - Registro de Marcas', bold: true, size: 12, gapBefore: 6 },
    { text: `Expediente: ${exam.fileNumber}   Clase Niza: ${exam.nizaClass}`, gapBefore: 10 },
    { text: `Signo solicitado: ${exam.trademarkName}` },
    { text: `Titular: ${exam.applicantName}` },
    { text: `Generado por IA: ${formatDateTime(draft.generatedAt)}   Version: v${draft.version}` },
    { text: `Score de confianza de la IA: ${draft.confidence}%`, gapBefore: 4 },
    { text: `Recomendacion: ${DICTAMEN_RECOMMENDATION_LABELS[draft.recommendation]}`, bold: true, gapBefore: 10 },
    { text: 'I. Analisis', bold: true, gapBefore: 12 },
    ...wrap(draft.analysis).map((text) => ({ text })),
    { text: 'II. Fundamentacion legal', bold: true, gapBefore: 10 },
    ...draft.legalBasis.flatMap((basis) => wrap(`- ${basis}`).map((text) => ({ text }))),
    { text: 'III. Conclusion', bold: true, gapBefore: 10 },
    ...wrap(draft.conclusion).map((text) => ({ text })),
    ...(draft.editedAt && draft.editedBy
      ? [{ text: `Editado por el examinador: ${draft.editedBy} - ${formatDateTime(draft.editedAt)}`, gapBefore: 10 }]
      : []),
    {
      text: 'Documento generado en modo de datos simulados; en produccion el PDF se emitira desde el backend.',
      gapBefore: 14,
    },
  ];

  const bytes = buildPdf(lines);
  const blob = new Blob([bytes as unknown as BlobPart], { type: 'application/pdf' });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = `dictamen-${exam.fileNumber}.pdf`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
