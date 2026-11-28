'use client';

/** Hook de búsqueda en el Glosario Niza con debounce controlado por la página. */
import { useQuery } from '@tanstack/react-query';
import { getApiClient } from '@/shared/api';
import { queryKeys } from '@/shared/api/query-keys';

export function useNizaGlossary(term: string) {
  return useQuery({
    queryKey: queryKeys.glossary.search(term),
    queryFn: () => getApiClient().glossary.search(term),
    enabled: term.trim().length >= 2,
  });
}
