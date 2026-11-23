'use client';

import { useEffect, useState } from 'react';

/** Devuelve el valor tras `delayMs` sin cambios (para búsquedas debounced). */
export function useDebounce<T>(value: T, delayMs = 400): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), delayMs);
    return () => clearTimeout(timer);
  }, [value, delayMs]);
  return debounced;
}
