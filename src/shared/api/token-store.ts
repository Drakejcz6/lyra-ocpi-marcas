/**
 * Almacén de tokens JWT en memoria (nunca en localStorage):
 * el access token vive en memoria mientras dura la sesión de la pestaña.
 * El refresh token se mantiene solo en memoria; si el backend soporta
 * cookies HttpOnly seguras, eliminar este almacén y depender de las cookies.
 */
let accessToken: string | null = null;
let refreshToken: string | null = null;

export function setTokens(access: string, refresh?: string): void {
  accessToken = access;
  refreshToken = refresh ?? null;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getRefreshToken(): string | null {
  return refreshToken;
}

export function clearTokens(): void {
  accessToken = null;
  refreshToken = null;
}
