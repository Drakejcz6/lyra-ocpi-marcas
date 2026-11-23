'use client';

/**
 * Página de Monitoreo del modelo de IA (solo Administrador):
 * métricas por versión, tasa de aceptación mensual y derivas (drift)
 * respecto a los umbrales definidos.
 */
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert';
import { Skeleton } from '@/components/ui/skeleton';
import { Activity, Clock, GitCompareArrows, ShieldAlert, TrendingUp } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { ErrorState, EmptyState, PageHeader, SectionCard, StatCard, ToneBadge } from '@/shared/ui/bits';
import { formatDateTime, formatMonth } from '@/shared/lib/format';
import { normalizeError } from '@/shared/api/api-error';
import { useMonitoring } from '@/features/admin/hooks';

const monthShortFormatter = new Intl.DateTimeFormat('es-CU', { month: 'short' });

const percentTickFormatter = (value: number) => `${Math.round(value * 100)}%`;
const percentTooltipFormatter = (value: number | string | (number | string)[]) =>
  `${Math.round(Number(value) * 100)}%`;

/** Página de monitoreo del modelo en producción. */
export function MonitoringPage() {
  const { data, isLoading, isError, error, refetch } = useMonitoring();

  const lastAcceptance = data?.acceptanceRate.at(-1);
  const acceptanceMonth = lastAcceptance
    ? monthShortFormatter.format(new Date(`${lastAcceptance.month}-01T12:00:00Z`))
    : null;
  const flaggedDrifts = data?.drift.filter((d) => d.flagged) ?? [];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Monitoreo del modelo"
        description="Precisión, aceptación y deriva del modelo de IA en producción"
        icon={<Activity className="size-5" aria-hidden />}
        actions={
          data ? (
            <span className="text-xs text-muted-foreground">Actualizado: {formatDateTime(data.generatedAt)}</span>
          ) : null
        }
      />

      {isError ? (
        <ErrorState message={normalizeError(error).message} onRetry={() => void refetch()} />
      ) : (
        <>
          {/* Indicadores principales */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatCard
              title="Casos de baja confianza"
              value={data?.lowConfidenceCases ?? 0}
              hint="<70%: exigen revisión humana"
              icon={<ShieldAlert className="size-4" aria-hidden />}
              tone="danger"
              isLoading={isLoading}
            />
            <StatCard
              title="Tiempo promedio"
              value={data ? `${data.avgProcessingTimeDays} días` : '—'}
              icon={<Clock className="size-4" aria-hidden />}
              tone="info"
              isLoading={isLoading}
            />
            <StatCard
              title="Interferencias por examen"
              value={data?.interferencesPerExam ?? 0}
              icon={<GitCompareArrows className="size-4" aria-hidden />}
              tone="warning"
              isLoading={isLoading}
            />
            <StatCard
              title={acceptanceMonth ? `Tasa de aceptación (${acceptanceMonth}.)` : 'Tasa de aceptación'}
              value={lastAcceptance ? `${Math.round(lastAcceptance.rate * 100)}%` : '—'}
              icon={<TrendingUp className="size-4" aria-hidden />}
              tone="success"
              isLoading={isLoading}
            />
          </div>

          {/* Métricas por versión */}
          <SectionCard
            title="Métricas por versión del modelo"
            description="Evolución de precisión, sensibilidad (recall) y F1 entre versiones entrenadas"
          >
            {isLoading ? (
              <Skeleton className="h-[260px] w-full" aria-hidden />
            ) : data && data.byVersion.length > 0 ? (
              <div className="w-full" aria-label="Gráfico de líneas con las métricas por versión del modelo">
                <ResponsiveContainer width="100%" height={260}>
                  <LineChart data={data.byVersion} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="version" tick={{ fontSize: 12 }} />
                    <YAxis domain={[0.7, 1]} tickFormatter={percentTickFormatter} tick={{ fontSize: 12 }} width={48} />
                    <Tooltip formatter={percentTooltipFormatter} />
                    <Legend />
                    <Line type="monotone" dataKey="precision" name="Precisión" stroke="#0d9488" strokeWidth={2} />
                    <Line type="monotone" dataKey="recall" name="Sensibilidad (recall)" stroke="#16a34a" strokeWidth={2} />
                    <Line type="monotone" dataKey="f1" name="F1" stroke="#d97706" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState title="Sin métricas por versión" description="Aún no hay versiones entrenadas con métricas registradas." />
            )}
          </SectionCard>

          {/* Tasa de aceptación */}
          <SectionCard
            title="Tasa de aceptación de recomendaciones IA"
            description="Proporción de recomendaciones aceptadas por los examinadores cada mes"
          >
            {isLoading ? (
              <Skeleton className="h-[220px] w-full" aria-hidden />
            ) : data && data.acceptanceRate.length > 0 ? (
              <div className="w-full" aria-label="Gráfico de barras con la tasa de aceptación mensual">
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={data.acceptanceRate} margin={{ top: 8, right: 16, bottom: 0, left: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="month" tickFormatter={(m: string) => formatMonth(m)} tick={{ fontSize: 12 }} />
                    <YAxis domain={[0, 1]} tickFormatter={percentTickFormatter} tick={{ fontSize: 12 }} width={48} />
                    <Tooltip formatter={percentTooltipFormatter} />
                    <Bar dataKey="rate" name="Tasa de aceptación" fill="#0d9488" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState title="Sin datos de aceptación" description="Aún no hay retroalimentación de examinadores registrada." />
            )}
          </SectionCard>

          {/* Indicadores de deriva */}
          <SectionCard
            title="Indicadores de deriva (drift)"
            description="Comparación de la distribución de datos contra el umbral definido"
          >
            {isLoading ? (
              <div className="space-y-3">
                {Array.from({ length: 3 }).map((_, i) => (
                  <Skeleton key={`drift-skeleton-${i}`} className="h-16 w-full" aria-hidden />
                ))}
              </div>
            ) : data && data.drift.length > 0 ? (
              <div className="space-y-3">
                {data.drift.map((drift) => (
                  <div
                    key={drift.metric}
                    className="flex flex-col justify-between gap-2 rounded-lg border p-3 sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0">
                      <p className="font-medium">{drift.metric}</p>
                      <p className="text-sm text-muted-foreground tabular-nums">
                        Valor: {drift.value} {drift.unit} · Umbral: {drift.threshold} {drift.unit}
                      </p>
                    </div>
                    {drift.flagged ? (
                      <span role="status" className="shrink-0">
                        <ToneBadge tone="danger">Deriva detectada</ToneBadge>
                      </span>
                    ) : (
                      <span role="status" className="shrink-0">
                        <ToneBadge tone="success">Estable</ToneBadge>
                      </span>
                    )}
                  </div>
                ))}

                {flaggedDrifts.length > 0 ? (
                  <Alert variant="destructive" role="alert">
                    <ShieldAlert aria-hidden />
                    <AlertTitle>Deriva detectada</AlertTitle>
                    <AlertDescription>
                      Se detectó deriva en {flaggedDrifts.length} indicador(es). Considere lanzar un re-entrenamiento.
                    </AlertDescription>
                  </Alert>
                ) : null}
              </div>
            ) : (
              <EmptyState title="Sin indicadores de deriva" description="No hay métricas de deriva disponibles para este modelo." />
            )}
          </SectionCard>
        </>
      )}
    </div>
  );
}
