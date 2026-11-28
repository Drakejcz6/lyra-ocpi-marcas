'use client';

/**
 * Validación de cliente para la carga de documentos por lote (OCPI).
 * Define extensiones aceptadas, límite de archivos y mensajes en español.
 */
import { z } from 'zod';

export const ACCEPTED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg', '.webp'];
export const MAX_BATCH_FILES = 10;

export const batchFilesSchema = z
  .array(z.instanceof(File))
  .min(1, 'Seleccione al menos un documento.')
  .max(MAX_BATCH_FILES, `Máximo ${MAX_BATCH_FILES} documentos por lote.`);

export function validateFiles(files: File[]): { ok: true; files: File[] } | { ok: false; message: string } {
  if (files.length > MAX_BATCH_FILES) return { ok: false, message: `Máximo ${MAX_BATCH_FILES} documentos por lote.` };
  const invalid = files.find((f) => !ACCEPTED_EXTENSIONS.some((ext) => f.name.toLowerCase().endsWith(ext)));
  if (invalid) return { ok: false, message: `Formato no permitido: ${invalid.name}. Solo PDF o imágenes (PNG, JPG, WEBP).` };
  return { ok: true, files };
}
