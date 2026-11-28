'use client';

/**
 * Página del Glosario Niza (OCPI).
 * Buscador contextual de productos y servicios con sugerencia de clase,
 * usando debounce de 400 ms antes de consultar el backend.
 */
import { useState } from 'react';
import { BookOpenText, Search, SearchX } from 'lucide-react';
import { Card, CardContent } from '@/components/ui/card';
import { Input } from '@/components/ui/input';
import { Skeleton } from '@/components/ui/skeleton';
import { useNizaGlossary } from '@/features/glossary/hooks';
import { useDebounce } from '@/shared/hooks/use-debounce';
import { EmptyState, ErrorState, PageHeader, SectionCard, ToneBadge } from '@/shared/ui/bits';

/** Límite de resultados mostrados (la búsqueda ya viene acotada del backend). */
const MAX_VISIBLE_RESULTS = 30;

export function GlossaryPage() {
  const [query, setQuery] = useState('');
  const term = useDebounce(query, 400);
  const {
    data: results,
    isLoading,
    isError,
    refetch,
  } = useNizaGlossary(term);

  const trimmed = query.trim();
  const debouncedTerm = term.trim();
  const hasValidTerm = debouncedTerm.length >= 2;
  const shortQuery = trimmed.length > 0 && trimmed.length < 2;
  /** El usuario ya escribió 2+ caracteres pero el debounce aún no dispara la búsqueda. */
  const awaitingDebounce = trimmed.length >= 2 && !hasValidTerm;
  const items = results ?? [];
  const noMatches = hasValidTerm && !awaitingDebounce && !isLoading && !isError && items.length === 0;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Glosario Niza"
        description="Buscador contextual de productos y servicios con sugerencia de clase"
        icon={<BookOpenText className="size-5" aria-hidden />}
      />

      <SectionCard title="Búsqueda" description="Escriba un producto o servicio (mínimo 2 caracteres)">
        <div className="space-y-4">
          <div className="relative">
            <Search
              className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              aria-hidden
            />
            <Input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Escriba un producto o servicio"
              aria-label="Buscar en el glosario de Niza"
              className="h-11 pl-9 text-base"
            />
          </div>

          <p className="text-xs text-muted-foreground">
            La Clasificación de Niza agrupa productos (clases 1-34) y servicios (clases 35-45) en 45 clases.
          </p>

          {shortQuery ? (
            <p className="text-sm text-muted-foreground" role="status">
              Escriba al menos 2 caracteres para buscar.
            </p>
          ) : trimmed.length === 0 ? (
            <EmptyState
              title="Busque un término"
              description="Ej.: ron, café, servicios jurídicos, software."
              icon={<BookOpenText className="size-6" aria-hidden />}
            />
          ) : isLoading || awaitingDebounce ? (
            <div className="grid gap-3 md:grid-cols-2" aria-hidden>
              {Array.from({ length: 4 }).map((_, i) => (
                <Skeleton key={i} className="h-14 w-full" />
              ))}
            </div>
          ) : isError ? (
            <ErrorState onRetry={() => void refetch()} />
          ) : noMatches ? (
            <EmptyState
              title="Sin coincidencias"
              description={`No se encontraron términos para «${debouncedTerm}». Pruebe con un sinónimo.`}
              icon={<SearchX className="size-6" aria-hidden />}
            />
          ) : (
            <div className="grid max-h-[480px] gap-3 overflow-y-auto scrollbar-slim pr-1 md:grid-cols-2" role="list">
              {items.slice(0, MAX_VISIBLE_RESULTS).map((item) => (
                <Card key={`${item.nizaClass}-${item.term}`} className="gap-2 py-4" role="listitem">
                  <CardContent className="flex flex-col gap-1.5 px-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="min-w-0 truncate font-semibold" title={item.term}>
                        {item.term}
                      </p>
                      <ToneBadge tone="info">Clase {item.nizaClass}</ToneBadge>
                    </div>
                    <p className="text-sm text-muted-foreground">{item.classDescription}</p>
                    {item.synonyms.length > 0 ? (
                      <p className="text-xs text-muted-foreground">También: {item.synonyms.join(', ')}</p>
                    ) : null}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      </SectionCard>
    </div>
  );
}
