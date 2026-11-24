/**
 * Generación de claves de idempotencia (UUID v4) para los POST críticos.
 *
 * El backend exige el header `Idempotency-Key` en POST /decision, /feedback y
 * /batch. La clave se genera UNA VEZ por intento de envío del usuario (cada
 * submit), no por reintento de red: así el transport puede reintentar sin
 * duplicar la operación y el backend responde con X-Idempotent-Replay.
 *
 * Documento de referencia: openapi.yaml (parámetro Idempotency-Key, format uuid)
 * y README "Concurrencia e idempotencia".
 */

function uuidV4(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  // Fallback RFC 4122 v4 para navegadores sin crypto.randomUUID (Safari < 15.4).
  const bytes = new Uint8Array(16);
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i += 1) {
      bytes[i] = Math.floor(Math.random() * 256);
    }
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // versión 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // variante RFC 4122
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

/** Clave UUID v4 nueva por envío (llamar dentro del mutationFn de cada submit). */
export function newIdempotencyKey(): string {
  return uuidV4();
}
