/**
 * MockApiClient: implementación en memoria de la interfaz ApiClient.
 * Simula latencia, JWT, jobs asíncronos con progreso, procesamiento por lotes,
 * retroalimentación human-in-the-loop y auditoría.
 *
 * TODO(backend): sustituir por HttpApiClient cuando Django/DRF esté disponible.
 */
import { ApiError } from '@/shared/api/api-error';
import { EXAMS_SEED, GLOSSARY_SEED, MOCK_CREDENTIALS, NIZA_CLASS_DESCRIPTIONS, USERS_SEED } from '@/shared/api/mock-data';
import type { ApiClient, IdempotencyOptions } from '@/shared/api/api-client';
import type {
  Applicant,
  AuditAction,
  AuditEvent,
  BatchItem,
  BatchStatus,
  DecisionPayload,
  DraftDictamen,
  DistinctivenessResult,
  ExamDetail,
  ExamListParams,
  ExamStatus,
  ExamSummary,
  FeedbackPayload,
  Interference,
  JobStatus,
  LoginPayload,
  LoginResponse,
  MonitoringMetrics,
  ModelVersion,
  NizaItem,
  NizaValidation,
  Paginated,
  PowerValidation,
  Representative,
  Role,
  TrademarkSign,
  UpdateUserPayload,
  User,
  CreateUserPayload,
  DraftUpdatePayload,
} from '@/shared/types';
import { normalizeText } from '@/shared/lib/format';

/* ------------------------------ utilidades ------------------------------- */

function delay(min = 250, max = 600): Promise<void> {
  const ms = min + Math.random() * (max - min);
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/** RNG determinista por semilla para datos estables entre llamadas. */
function seededRandom(seed: string): () => number {
  let h = 1779033703 ^ seed.length;
  for (let i = 0; i < seed.length; i++) {
    h = Math.imul(h ^ seed.charCodeAt(i), 3432918353);
    h = (h << 13) | (h >>> 19);
  }
  return () => {
    h = Math.imul(h ^ (h >>> 16), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    h ^= h >>> 16;
    return (h >>> 0) / 4294967296;
  };
}

function pick<T>(rng: () => number, arr: T[]): T {
  return arr[Math.floor(rng() * arr.length)];
}

function daysAgoIso(days: number, hourOffset = 0): string {
  const d = new Date();
  d.setDate(d.getDate() - days);
  d.setHours(d.getHours() - hourOffset);
  return d.toISOString();
}

function nowIso(): string {
  return new Date().toISOString();
}

let idCounter = 100;
function nextId(prefix: string): string {
  idCounter += 1;
  return `${prefix}-${idCounter}`;
}

/* --------------------------------- estado -------------------------------- */

interface ExamState {
  summary: ExamSummary;
  sign: TrademarkSign;
  applicant: Applicant;
  representative: Representative | null;
  products: { term: string; nizaClass: number }[];
  notes: string | null;
  lastAnalysisAt: string | null;
  history: { status: ExamStatus; timestamp: string; actor: string; note?: string }[];
}

const SIGN_TYPE_LABELS: Record<string, string> = {
  WORD: 'Denominativa',
  FIGURATIVE: 'Gráfica',
  MIXED: 'Mixta',
  THREE_D: 'Tridimensional',
  SOUND: 'Sonora',
};

function buildExamState(seed: (typeof EXAMS_SEED)[number]): ExamState {
  const rng = seededRandom(seed.fileNumber);
  const filedAt = daysAgoIso(seed.daysAgo, Math.floor(rng() * 6));
  const summary: ExamSummary = {
    id: `exam-${seed.fileNumber}`,
    fileNumber: seed.fileNumber,
    trademarkName: seed.trademarkName,
    signType: seed.signType,
    applicantName: seed.applicantName,
    nizaClass: seed.nizaClass,
    status: seed.status,
    aiConfidence: seed.aiConfidence,
    filedAt,
    updatedAt: daysAgoIso(Math.max(0, seed.daysAgo - 1)),
    assignedTo: seed.assignedTo ?? null,
  };
  const applicant: Applicant = {
    name: seed.applicantName,
    taxId: `CU-JW-${String(Math.floor(rng() * 90000000) + 10000000)}`,
    address: pick(rng, [
      'Calle 42 No. 1503, Playa, La Habana',
      'Avenida 26 No. 1205, Nuevo Vedado, Plaza, La Habana',
      'Calle 20 No. 4110, Rpto. Siboney, Playa, La Habana',
      'Carretera Central Km 5, Santa Clara, Villa Clara',
      'Avenida de las Misiones No. 156, La Habana Vieja',
    ]),
    country: 'CU',
    phone: '+53 7 20' + String(Math.floor(rng() * 9000) + 1000),
    email: `registro@${normalizeText(seed.applicantName.split(' ')[0]).replace(/[^a-z0-9]/g, '') || 'empresa'}.cu`,
  };
  const products = buildProducts(seed, rng);
  const hasRepresentative = rng() > 0.25;
  const representative: Representative | null = hasRepresentative
    ? {
        name: pick(rng, ['Dra. Ana Martínez Reyes', 'Dr. Jorge Pérez Soto', 'Lic. Mirta González Blanco', 'Dra. Rosa Elena Prieto']),
        documentId: `98071${String(Math.floor(rng() * 9000) + 1000)}`,
        firm: 'UNEG Consultores, S.A.',
        powerNumber: `POD-${String(Math.floor(rng() * 90000) + 10000)}-2025`,
        powerDate: daysAgoIso(Math.floor(rng() * 200) + 30),
      }
    : null;
  return {
    summary,
    sign: {
      name: seed.trademarkName,
      type: seed.signType,
      figurativeUrl: seed.signType !== 'WORD' ? buildSignDataUri(seed.trademarkName) : null,
      description:
        seed.signType === 'WORD'
          ? 'Denominación verbal en mayúsculas sin elementos gráficos.'
          : `${SIGN_TYPE_LABELS[seed.signType]} que combina elementos verbales y gráficos según lo declarado por el solicitante.`,
    },
    applicant,
    representative,
    products,
    notes: rng() > 0.6 ? 'Solicitud presentada con declaración de uso previsto. Correos notificados.' : null,
    lastAnalysisAt: seed.aiConfidence !== null ? daysAgoIso(Math.max(0, seed.daysAgo - 1), 3) : null,
    history: [
      { status: 'PENDING', timestamp: filedAt, actor: 'Sistema', note: 'Solicitud recibida en el Registro de Marcas.' },
      ...(seed.status !== 'PENDING'
        ? [{ status: 'QUEUED' as ExamStatus, timestamp: daysAgoIso(Math.max(0, seed.daysAgo - 1)), actor: 'Sistema', note: 'Asignada a la cola de examen sustantivo.' }]
        : []),
      ...(seed.aiConfidence !== null
        ? [{ status: 'AI_COMPLETED' as ExamStatus, timestamp: daysAgoIso(Math.max(0, seed.daysAgo - 1), 3), actor: 'Modelo IA v1.1.0', note: `Análisis automático completado. Confianza: ${seed.aiConfidence}%.` }]
        : []),
      ...(['IN_REVIEW', 'APPROVED', 'REJECTED', 'OBSERVED'].includes(seed.status)
        ? [{ status: seed.status, timestamp: daysAgoIso(Math.max(0, seed.daysAgo - 2)), actor: seed.assignedTo ?? 'Examinador', note: 'Revisión humana registrada.' }]
        : []),
    ],
  };
}

function buildProducts(seed: (typeof EXAMS_SEED)[number], rng: () => number): { term: string; nizaClass: number }[] {
  const base = seed.nizaClass;
  const byClass: Record<number, string[]> = {
    33: ['Ron blanco', 'Ron añejo', 'Aguardiente de caña', 'Licores'],
    30: ['Café molido', 'Café tostado', 'Azúcar refinada', 'Cacao en polvo'],
    43: ['Servicios de restauración', 'Cafetería', 'Servicio de bar'],
    34: ['Tabaco para cigarros', 'Puros', 'Cigarros'],
    21: ['Vasos de cristal', 'Botellas vacías', 'Servicio de mesa (porcelana)'],
    42: ['Desarrollo de software', 'Diseño gráfico', 'Consultoría informática'],
    25: ['Camisas', 'Guayaberas', 'Calzado'],
    39: ['Transporte de pasajeros', 'Agencias de viaje', 'Excursiones turísticas'],
    41: ['Servicios educativos', 'Cursos de computación', 'Actividades culturales'],
    16: ['Libros', 'Revistas', 'Papelería'],
    44: ['Servicios médicos', 'Consultas médicas', 'Servicios de farmacia'],
    3: ['Perfumes', 'Cremas de belleza', 'Jabones de tocador'],
    11: ['Lámparas de iluminación', 'Aparatos de climatización'],
    31: ['Caña de azúcar', 'Frutas frescas'],
    35: ['Publicidad comercial', 'Gestión de negocios'],
    9: ['Software para meteorología', 'Aparatos de medición'],
    29: ['Embutidos', 'Carnes procesadas'],
  };
  const terms = byClass[base] ?? ['Productos genéricos de la clase'];
  return terms.slice(0, 2 + Math.floor(rng() * 2)).map((term, i) => ({
    term,
    nizaClass: base,
    ...(i > 0 && rng() > 0.85 ? { nizaClass: base } : {}),
  }));
}

/** Genera un SVG (data URI) sencillo para signos gráficos/mixtos. */
function buildSignDataUri(name: string): string {
  const initials = name.split(' ').map((w) => w.charAt(0)).join('').slice(0, 3);
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='240' height='160' viewBox='0 0 240 160'><rect width='240' height='160' fill='#f1f5f9'/><rect x='16' y='16' width='208' height='128' fill='none' stroke='#0f766e' stroke-width='3'/><circle cx='120' cy='66' r='34' fill='#0d9488' opacity='0.85'/><text x='120' y='74' font-family='Georgia, serif' font-size='26' fill='#ffffff' text-anchor='middle' font-weight='bold'>${initials}</text><text x='120' y='128' font-family='Georgia, serif' font-size='14' fill='#334155' text-anchor='middle' letter-spacing='2'>${name}</text></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

function daysAgoExams(): ExamState[] {
  return EXAMS_SEED.map(buildExamState);
}

const state = {
  exams: daysAgoExams(),
  drafts: new Map<string, DraftDictamen>(),
  audit: [] as AuditEvent[],
  jobs: new Map<string, JobStatus>(),
  batches: new Map<string, BatchStatus>(),
  users: USERS_SEED.map((u) => ({ ...u })),
  currentUser: null as User | null,
  modelVersions: [
    {
      id: 'mv-003',
      version: '1.2.0-rc',
      trainedAt: daysAgoIso(9),
      trainedBy: 'Ing. Dayana Fuentes Álvarez',
      status: 'SHADOW' as const,
      metrics: { precision: 0.918, recall: 0.872, f1: 0.894, accuracy: 0.908 },
      notes: 'Candidata con aprendizaje activo (3 lotes de retroalimentación). En evaluación sombra.',
    },
    {
      id: 'mv-002',
      version: '1.1.0',
      trainedAt: daysAgoIso(46),
      trainedBy: 'Ing. Dayana Fuentes Álvarez',
      status: 'ACTIVE' as const,
      metrics: { precision: 0.897, recall: 0.841, f1: 0.868, accuracy: 0.882 },
      notes: 'Versión activa en producción. Reentrenada con 210 casos etiquetados.',
    },
    {
      id: 'mv-001',
      version: '1.0.0',
      trainedAt: daysAgoIso(120),
      trainedBy: 'Equipo OCPI-ICIMAF',
      status: 'ARCHIVED' as const,
      metrics: { precision: 0.852, recall: 0.79, f1: 0.82, accuracy: 0.836 },
      notes: 'Versión inicial con datos históricos de 2019-2023.',
    },
  ] as ModelVersion[],
};

seedAuditHistory();

function seedAuditHistory(): void {
  const seedActions: Array<[AuditAction, string, string, Role, number]> = [
    ['ANALYSIS_COMPLETED', 'exam-2025-0147', 'Modelo IA v1.1.0', 'EXAMINER', 2],
    ['FEEDBACK_ACCEPTED', 'exam-2025-0143', 'Lic. Yaima Rodríguez Pozo', 'EXAMINER', 8],
    ['DECISION_SUBMITTED', 'exam-2025-0141', 'Lic. Raúl Santana Cruz', 'EXAMINER', 11],
    ['MODEL_ACTIVATED', 'mv-002', 'Ing. Dayana Fuentes Álvarez', 'ADMIN', 46],
    ['BATCH_UPLOADED', 'Lote L-2025-009', 'Lic. Yaima Rodríguez Pozo', 'EXAMINER', 3],
  ];
  for (const [action, target, actor, role, days] of seedActions) {
    state.audit.push({
      id: nextId('aud'),
      timestamp: daysAgoIso(days),
      actor,
      actorRole: role,
      action,
      target,
      details: undefined,
    });
  }
}

function requireAuth(): void {
  if (!state.currentUser) {
    throw new ApiError('UNAUTHORIZED', 'Sesión expirada. Inicie sesión nuevamente.', 401);
  }
}

function addAudit(action: AuditAction, target: string, details?: string): void {
  if (!state.currentUser) return;
  state.audit.unshift({
    id: nextId('aud'),
    timestamp: nowIso(),
    actor: `${state.currentUser.firstName} ${state.currentUser.lastName}`,
    actorRole: state.currentUser.role,
    action,
    target,
    details,
  });
}

function findExam(id: string): ExamState {
  const exam = state.exams.find((e) => e.summary.id === id);
  if (!exam) throw new ApiError('NOT_FOUND', `No se encontró el examen ${id}.`, 404);
  return exam;
}

function toPaginated<T>(items: T[], page = 1, pageSize = 10): Paginated<T> {
  const start = (page - 1) * pageSize;
  const results = items.slice(start, start + pageSize);
  return {
    count: items.length,
    next: start + pageSize < items.length ? `?page=${page + 1}` : null,
    previous: page > 1 ? `?page=${page - 1}` : null,
    results,
  };
}

/* --------------------- generación de resultados IA ----------------------- */

const KNOWN_INTERFERENCES: Record<string, Array<{ name: string; holder: string; score: number; types: Interference['similarityTypes']; source: Interference['source']; reg: string }>> = {
  'RON CANEY ORO': [
    { name: 'RON CANEY', holder: 'Corporación Cuba Ron S.A.', score: 92, types: ['VISUAL', 'PHONETIC', 'SEMANTIC'], source: 'NATIONAL', reg: 'RM-2019-0451' },
    { name: 'HAVANA CLUB AÑEJO ORO', holder: 'Cubaexport / Pernod Ricard', score: 74, types: ['VISUAL', 'SEMANTIC'], source: 'INTERNATIONAL', reg: 'RM-2016-1122' },
    { name: 'RON VIGÍA', holder: 'Empresa Comercializadora de Bebidas', score: 41, types: ['PHONETIC'], source: 'NATIONAL', reg: 'RM-2021-0778' },
  ],
  'HAVANA VIEJA GASTROBAR': [
    { name: 'HABANA VIEJA', holder: 'Oficina del Historiador de La Habana', score: 89, types: ['VISUAL', 'PHONETIC', 'SEMANTIC'], source: 'NATIONAL', reg: 'RM-2018-0300' },
    { name: 'LA BODEGUITA DEL MEDIO', holder: 'Paladar La Guarida S.A.', score: 35, types: ['SEMANTIC'], source: 'NATIONAL', reg: 'RM-2020-0199' },
  ],
  'CAFÉ SIERRA MAESTRA': [
    { name: 'CAFÉ SIERRA', holder: 'Empresa Agroindustrial de Granos', score: 81, types: ['PHONETIC', 'VISUAL'], source: 'NATIONAL', reg: 'RM-2017-0612' },
    { name: 'SERRANO CAFÉ', holder: 'Importadora Cubana de Café', score: 44, types: ['SEMANTIC'], source: 'NATIONAL', reg: 'RM-2022-0088' },
  ],
};

const GENERIC_SIMILAR_MARKS = [
  { name: 'SOL TROPICAL', holder: 'Comercializadora Caribe', types: ['VISUAL', 'SEMANTIC'] as const, source: 'INTERNATIONAL' as const },
  { name: 'ISLA BELLA', holder: 'Grupo Turístico Nacional', types: ['SEMANTIC'] as const, source: 'NATIONAL' as const },
  { name: 'EL CUBANO', holder: 'Importadora del Este', types: ['PHONETIC'] as const, source: 'NATIONAL' as const },
  { name: 'MALECÓN', holder: 'Empresas del Malecón S.A.', types: ['VISUAL'] as const, source: 'NATIONAL' as const },
  { name: 'TRINIDAD', holder: 'Conservación de Ciudades', types: ['SEMANTIC', 'VISUAL'] as const, source: 'NATIONAL' as const },
];

const SIM_TYPE_TEXT: Record<string, string> = {
  VISUAL: 'la coincidencia gráfica de letras y elementos ornamentales',
  PHONETIC: 'la proximidad fonética de las secuencias denotativas',
  SEMANTIC: 'la identidad conceptual del contenido ideológico del signo',
  CONCEPTUAL: 'la evocación de una misma idea asociativa en el público consumidor',
};

function buildInterferences(exam: ExamState): Interference[] {
  const rng = seededRandom(`${exam.summary.id}-interference`);
  const known = KNOWN_INTERFERENCES[exam.summary.trademarkName];
  const list: Interference[] = (known ?? GENERIC_SIMILAR_MARKS.slice(0, 2 + Math.floor(rng() * 2))).map((m, i) => {
    const score = 'score' in m && typeof m.score === 'number' ? m.score : Math.floor(30 + rng() * 55);
    const types = ('types' in m ? m.types : ['VISUAL', 'PHONETIC']) as Interference['similarityTypes'];
    return {
      id: `${exam.summary.id}-int-${i + 1}`,
      trademarkName: m.name,
      holder: m.holder,
      nizaClass: exam.summary.nizaClass,
      similarityTypes: types,
      score,
      explanation: `El signo solicitado "${exam.summary.trademarkName}" y la marca registrada "${m.name}" presentan ${types.map((t) => SIM_TYPE_TEXT[t]).join(', ')}. Ambas comparten el mercado relevante de la clase ${exam.summary.nizaClass} (${NIZA_CLASS_DESCRIPTIONS[exam.summary.nizaClass] ?? ''}), por lo que existe riesgo de asociación para el consumidor medio cubano.`,
      source: m.source,
      registrationNumber: 'reg' in m ? m.reg : `RM-${2020 + Math.floor(rng() * 5)}-${String(Math.floor(rng() * 9000) + 1000)}`,
      visualSimilarityUrl: types.includes('VISUAL') ? buildVisualComparisonUri(exam.summary.trademarkName, m.name) : null,
    };
  });
  return list.sort((a, b) => b.score - a.score);
}

function buildVisualComparisonUri(requested: string, registered: string): string {
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='420' height='140'><rect width='420' height='140' fill='#ffffff' stroke='#cbd5e1' rx='8'/><rect x='20' y='30' width='180' height='80' fill='#f0fdfa' stroke='#0f766e' rx='6'/><rect x='220' y='30' width='180' height='80' fill='#fef2f2' stroke='#b91c1c' rx='6'/><text x='110' y='66' font-family='Georgia, serif' font-size='15' fill='#0f766e' text-anchor='middle'>${requested.slice(0, 14)}</text><text x='110' y='88' font-size='10' fill='#0f766e' text-anchor='middle'>SOLICITADA</text><text x='310' y='66' font-family='Georgia, serif' font-size='15' fill='#b91c1c' text-anchor='middle'>${registered.slice(0, 14)}</text><text x='310' y='88' font-size='10' fill='#b91c1c' text-anchor='middle'>REGISTRADA</text></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

function buildNizaValidation(exam: ExamState): NizaValidation {
  const rng = seededRandom(`${exam.summary.id}-niza`);
  const invalidTerms = ['GRANOS', 'VEGETALES FRESCOS', 'CAFÉ VERDE SIN PROCESAR', 'TÉ HERBAL'];
  const items: NizaItem[] = exam.products.map((p, i) => {
    const shouldFail = rng() > 0.78;
    const suggested = shouldFail ? (exam.summary.nizaClass === 30 ? 31 : 30) : p.nizaClass;
    return {
      id: `${exam.summary.id}-niza-${i + 1}`,
      term: shouldFail ? (invalidTerms[i % invalidTerms.length]) : p.term,
      currentClass: p.nizaClass,
      suggestedClass: suggested,
      confidence: Math.floor(62 + rng() * 38),
      isValid: !shouldFail || suggested === p.nizaClass,
      observation: shouldFail
        ? `El término clasifica mejor en la clase ${suggested} según la ${10}ª edición de la Clasificación de Niza. Verifique la lista de productos/servicios.`
        : `Término válido en la clase ${p.nizaClass}. Coincide con las entradas de la lista alfabética de Niza.`,
    };
  });
  const allValid = items.every((i) => i.isValid);
  const overall = Math.floor(items.reduce((acc, i) => acc + i.confidence, 0) / Math.max(1, items.length));
  return {
    items,
    overallConfidence: overall,
    allValid,
    summary: allValid
      ? 'Todos los productos/servicios declarados son consistentes con la Clasificación de Niza vigente.'
      : `Se detectaron ${items.filter((i) => !i.isValid).length} término(s) con posible clasificación incorrecta. Revise las sugerencias antes de emitir el dictamen.`,
  };
}

function buildDistinctiveness(exam: ExamState): DistinctivenessResult {
  const rng = seededRandom(`${exam.summary.id}-distinct`);
  const name = exam.summary.trademarkName.toUpperCase();
  const genericWords = ['CAFÉ', 'RON', 'TABACO', 'MIEL', 'PAN', 'LECHE', 'AZÚCAR'];
  const descriptive = genericWords.some((w) => name.includes(w)) || exam.summary.signType === 'WORD';
  const isGeneric = genericWords.includes(name.replace(/ (DEL|DE|EL|LA|ORO|AZUL) /g, ' ').trim()) && rng() > 0.75;
  const isLacking = isGeneric || rng() > 0.9;
  const level: DistinctivenessResult['level'] = isLacking ? 'NONE' : isGeneric ? 'LOW' : descriptive ? 'MEDIUM' : 'HIGH';
  return {
    level,
    isGeneric,
    isDescriptive: descriptive && !isLacking,
    isLackingDistinctiveness: isLacking,
    confidence: Math.floor(64 + rng() * 34),
    explanation: isLacking
      ? `El signo "${exam.summary.trademarkName}" se compone esencialmente de elementos que describen las características del producto/servicio de la clase ${exam.summary.nizaClass}. Podría carecer de capacidad distintiva conforme a la normativa vigente y requerir una prueba de adquisición de distintividad.`
      : descriptive
        ? `El signo "${exam.summary.trademarkName}" contiene elementos descriptivos parciales, pero en su conjunto posee capacidad distintiva suficiente para diferenciar los productos/servicios en el mercado. Los elementos secundarios aportan diferenciación.`
        : `El signo "${exam.summary.trademarkName}" es arbitrario/cojuntivo respecto a los productos/servicios de la clase ${exam.summary.nizaClass}, con capacidad distintiva elevada.`,
    normativeReference: 'Ley No. 17 de 1999 "De Signos Distintivos" (Arts. 9-12) y su Reglamento; 10ª edición de la Clasificación de Niza.',
    suggestions: isLacking
      ? ['Solicitar declaración de distintividad adquirida por uso.', 'Sugerir al solicitante añadir elementos distintivos gráficos.', 'Evaluar exención de registro para los elementos descriptivos.']
      : ['Proceder con el examen de interferencias.', 'Documentar la evaluación de distintividad en el dictamen.'],
  };
}

function buildPowerValidation(exam: ExamState): PowerValidation {
  const rng = seededRandom(`${exam.summary.id}-power`);
  const filedAt = new Date(exam.summary.filedAt);
  const issues: PowerValidation['issues'] = [];
  const rep = exam.representative;
  const powerDate = rep?.powerDate ?? daysAgoIso(10);
  const validUntil = new Date(powerDate);
  validUntil.setFullYear(validUntil.getFullYear() + 2);
  const expired = validUntil.getTime() < Date.now();
  const powerAfterFiling = new Date(powerDate).getTime() > filedAt.getTime();
  if (powerAfterFiling) {
    issues.push({
      field: 'powerDate',
      message: `La fecha del poder (${powerDate.slice(0, 10)}) es posterior a la fecha de presentación de la solicitud (${exam.summary.filedAt.slice(0, 10)}). Verifique la documentación.`,
      severity: 'ERROR',
    });
  }
  if (expired) {
    issues.push({
      field: 'validUntil',
      message: 'El documento de poder aparece vencido según la fecha de vigencia detectada por OCR.',
      severity: 'ERROR',
    });
  }
  if (rng() > 0.7) {
    issues.push({
      field: 'representativeName',
      message: 'El nombre del apoderado difiere parcialmente del OCR detectado ("Gonzáles" vs "González"). Confirme con el documento original.',
      severity: 'WARNING',
    });
  }
  if (!rep) {
    issues.push({
      field: 'document',
      message: 'La solicitud declara no contar con representante. No se requiere validación de poder.',
      severity: 'WARNING',
    });
  }
  const ocrText = [
    'REPUBLICA DE CUBA',
    'PODER ESPECIAL',
    `Otorgado por: ${exam.applicant.name}, en adelante "EL PODERDANTE",`,
    `a favor de: ${rep?.name ?? '—'}, en adelante "EL APODERADO",`,
    `Los poderdantes otorgan poder especial para gestionar ante la Oficina Cubana`,
    'de la Propiedad Industrial (OCPI) las actuaciones relativas a la solicitud',
    `de registro de la marca "${exam.summary.trademarkName}", expediente ${exam.summary.fileNumber}.`,
    `En la ciudad de La Habana, a los ${filedAt.getDate()} días del mes de ${filedAt.toLocaleDateString('es-CU', { month: 'long' })}.`,
  ].join('\n');
  return {
    documentName: `poder-${exam.summary.fileNumber}.pdf`,
    documentUrl: buildPowerDocumentUri(exam),
    ocrText,
    fields: {
      holderName: exam.applicant.name,
      representativeName: rep?.name ?? '—',
      powerNumber: rep?.powerNumber ?? '—',
      powerDate: powerDate.slice(0, 10),
      validUntil: expired ? validUntil.toISOString().slice(0, 10) : null,
    },
    issues,
    boundingBoxes: [
      { field: 'holderName', label: 'Poderdante', x: 8, y: 22, width: 56, height: 6, confidence: 0.96 },
      { field: 'representativeName', label: 'Apoderado', x: 8, y: 31, width: 48, height: 6, confidence: 0.92 },
      { field: 'powerNumber', label: 'No. de expediente', x: 8, y: 48, width: 34, height: 5, confidence: 0.88 },
      { field: 'powerDate', label: 'Fecha', x: 62, y: 88, width: 28, height: 6, confidence: 0.9 },
    ],
    ocrConfidence: Math.floor(88 + rng() * 10),
  };
}

function buildPowerDocumentUri(exam: ExamState): string {
  const svg = `<svg xmlns='http://www.w3.org/2000/svg' width='620' height='800' viewBox='0 0 620 800'><rect width='620' height='800' fill='#fefce8'/><rect width='620' height='800' fill='url(#noise)' opacity='0.06'/><defs><pattern id='noise' width='4' height='4' patternUnits='userSpaceOnUse'><circle cx='1' cy='1' r='0.5' fill='#78716c'/></pattern></defs><text x='310' y='60' font-family='Georgia, serif' font-size='20' fill='#1c1917' text-anchor='middle' font-weight='bold'>REPUBLICA DE CUBA</text><text x='310' y='92' font-family='Georgia, serif' font-size='16' fill='#1c1917' text-anchor='middle'>PODER ESPECIAL</text><line x1='120' y1='112' x2='500' y2='112' stroke='#1c1917' stroke-width='1'/><text x='40' y='180' font-family='Georgia, serif' font-size='13' fill='#292524'>Otorgado por: ${exam.applicant.name}, en adelante "EL</text><text x='40' y='205' font-family='Georgia, serif' font-size='13' fill='#292524'>PODERDANTE", a favor de ${exam.representative?.name ?? '—'}, en</text><text x='40' y='230' font-family='Georgia, serif' font-size='13' fill='#292524'>adelante "EL APODERADO".</text><text x='40' y='300' font-family='Georgia, serif' font-size='13' fill='#292524'>Los poderdantes otorgan poder especial para gestionar ante</text><text x='40' y='325' font-family='Georgia, serif' font-size='13' fill='#292524'>la Oficina Cubana de la Propiedad Industrial (OCPI) las</text><text x='40' y='350' font-family='Georgia, serif' font-size='13' fill='#292524'>actuaciones relativas a la solicitud de registro de la marca</text><text x='40' y='375' font-family='Georgia, serif' font-size='13' fill='#292524'>"${exam.summary.trademarkName}", expediente ${exam.summary.fileNumber}.</text><text x='40' y='700' font-family='Georgia, serif' font-size='13' fill='#292524'>En la ciudad de La Habana, a los __ días del mes ____.</text><text x='440' y='760' font-family='Georgia, serif' font-size='12' fill='#57534e' text-anchor='middle'>[Firma y sello]</text></svg>`;
  return `data:image/svg+xml;utf8,${encodeURIComponent(svg)}`;
}

function buildDraft(exam: ExamState): DraftDictamen {
  const interferences = buildInterferences(exam);
  const distinctiveness = buildDistinctiveness(exam);
  const niza = buildNizaValidation(exam);
  const top = interferences[0];
  const recommendation: DraftDictamen['recommendation'] =
    top && top.score >= 75 ? 'REJECT' : top && top.score >= 55 ? 'OBSERVE' : distinctiveness.level === 'NONE' ? 'OBSERVE' : 'APPROVE';
  const analysisParts = [
    `1. Interferencias: ${interferences.length > 0 ? `se identificaron ${interferences.length} marca(s) registrada(s) con riesgo de interferencia. La más cercana es "${top?.trademarkName}" (score ${top?.score}%, similitud ${top?.similarityTypes.join('/').toLowerCase()}).` : 'no se identificaron interferencias relevantes en la base nacional ni en fuentes internacionales.'}`,
    `2. Clasificación de Niza: ${niza.allValid ? 'todos los productos/servicios son consistentes con la clase ' + exam.summary.nizaClass + '.' : 'se detectaron términos con clasificación cuestionable que requieren verificación.'}`,
    `3. Distintividad: nivel ${distinctiveness.level.toLowerCase()} (confianza ${distinctiveness.confidence}%). ${distinctiveness.isLackingDistinctiveness ? 'Se aprecia posible carencia de capacidad distintiva.' : 'El signo presenta capacidad distintiva suficiente.'}`,
    `4. Documentación: ${exam.representative ? 'poder especial presente y validado por OCR.' : 'la solicitud no declara representante; no aplica validación de poder.'}`,
  ];
  const legalBasis =
    recommendation === 'REJECT'
      ? ['Ley No. 17 de 1999 "De Signos Distintivos", Art. 11 (marcas inregistrables por interferencia).', 'Art. 12 (signos descriptivos o genéricos).', '10ª edición de la Clasificación de Niza.']
      : recommendation === 'OBSERVE'
        ? ['Ley No. 17 de 1999 "De Signos Distintivos", Arts. 9-12.', 'Reglamento de la Ley No. 17 (Decreto 62).', 'Directrices internas de examen de la OCPI.']
        : ['Ley No. 17 de 1999 "De Signos Distintivos", Art. 8 (marcas registrables).', '10ª edición de la Clasificación de Niza.'];
  return {
    id: `draft-${exam.summary.id}`,
    examId: exam.summary.id,
    version: 1,
    confidence: exam.summary.aiConfidence ?? 0,
    conclusion:
      recommendation === 'REJECT'
        ? `Se propone DENEGAR el registro de la marca "${exam.summary.trademarkName}" por interferencia con "${top?.trademarkName}" (registro ${top?.registrationNumber}).`
        : recommendation === 'OBSERVE'
          ? `Se propone EMITIR OBSERVACIONES para la marca "${exam.summary.trademarkName}": limitar la lista de productos/servicios y valorar elementos distintivos.`
          : `Se propone OTORGAR el registro de la marca "${exam.summary.trademarkName}" en la clase ${exam.summary.nizaClass}, previa publicación del extracto.`,
    legalBasis,
    analysis: analysisParts.join('\n\n'),
    recommendation,
    generatedAt: nowIso(),
    editedAt: null,
    editedBy: null,
    isFrozen: false,
  };
}

/* ------------------------------- jobs ----------------------------------- */

function simulateJob(exam: ExamState): string {
  const jobId = `job-${nextId('j')}`;
  const job: JobStatus = { jobId, status: 'QUEUED', progress: 0, stage: 'Encolado', result: null, error: null };
  state.jobs.set(jobId, job);
  const stages = [
    'Preprocesamiento del signo',
    'Extracción de características visuales',
    'Análisis fonético y semántico',
    'Búsqueda de interferencias',
    'Validación de Niza',
    'Evaluación de distintividad',
    'Generación de score de confianza',
  ];
  let progress = 0;
  const tick = () => {
    progress = Math.min(100, progress + 6 + Math.floor(Math.random() * 10));
    job.status = 'RUNNING';
    job.progress = progress;
    job.stage = stages[Math.min(stages.length - 1, Math.floor((progress / 100) * stages.length))];
    if (progress >= 100) {
      const rng = seededRandom(exam.summary.id + nowIso());
      const confidence = Math.floor(45 + rng() * 55);
      exam.summary.aiConfidence = confidence;
      exam.summary.status = 'AI_COMPLETED';
      exam.summary.updatedAt = nowIso();
      exam.lastAnalysisAt = nowIso();
      exam.history.push({ status: 'AI_COMPLETED', timestamp: nowIso(), actor: 'Modelo IA', note: `Análisis completado. Confianza: ${confidence}%.` });
      job.status = 'DONE';
      job.stage = 'Análisis completado';
      job.result = { examId: exam.summary.id, aiConfidence: confidence };
      addAudit('ANALYSIS_COMPLETED', exam.summary.id, `Confianza IA: ${confidence}%`);
      return;
    }
    setTimeout(tick, 700 + Math.random() * 500);
  };
  setTimeout(tick, 500);
  return jobId;
}

/* ------------------------------- cliente -------------------------------- */

export const mockClient: ApiClient = {
  auth: {
    async login(payload: LoginPayload): Promise<LoginResponse> {
      await delay(400, 800);
      const cred = MOCK_CREDENTIALS[payload.username.trim().toLowerCase()];
      if (!cred || cred.password !== payload.password) {
        throw new ApiError('UNAUTHORIZED', 'Usuario o contraseña incorrectos.', 401, {
          fields: { username: 'Revise el usuario.', password: 'Revise la contraseña.' },
        });
      }
      const user = state.users.find((u) => u.id === cred.userId);
      if (!user || !user.isActive) {
        throw new ApiError('FORBIDDEN', 'El usuario se encuentra inactivo. Contacte al administrador.', 403);
      }
      user.lastLoginAt = nowIso();
      state.currentUser = { ...user };
      const token = `mock-jwt.${btoa(user.id)}.${Date.now()}`;
      addAudit('LOGIN', user.id);
      return { access: token, refresh: `${token}.refresh`, user: { ...user } };
    },
    async refresh(): Promise<{ access: string }> {
      await delay(150, 300);
      if (!state.currentUser) throw new ApiError('UNAUTHORIZED', 'Sesión expirada.', 401);
      const token = `mock-jwt.${btoa(state.currentUser.id)}.${Date.now()}`;
      return { access: token };
    },
    async logout(): Promise<void> {
      await delay(150, 300);
      state.currentUser = null;
    },
    async me(): Promise<User> {
      await delay(150, 300);
      if (!state.currentUser) throw new ApiError('UNAUTHORIZED', 'Sesión expirada.', 401);
      return { ...state.currentUser };
    },
  },

  exams: {
    async list(params: ExamListParams = {}): Promise<Paginated<ExamSummary>> {
      await delay();
      requireAuth();
      const {
        status, search, nizaClass, confidence = 'all', dateFrom, page = 1, pageSize = 10, ordering = '-filedAt',
      } = params;
      let items = state.exams.map((e) => ({ ...e.summary }));
      if (status) items = items.filter((e) => e.status === status);
      if (nizaClass) items = items.filter((e) => e.nizaClass === nizaClass);
      if (search) {
        const q = normalizeText(search);
        items = items.filter(
          (e) =>
            normalizeText(e.trademarkName).includes(q) ||
            normalizeText(e.fileNumber).includes(q) ||
            normalizeText(e.applicantName).includes(q),
        );
      }
      if (confidence === 'low') items = items.filter((e) => e.aiConfidence !== null && e.aiConfidence < 70);
      if (confidence === 'medium') items = items.filter((e) => e.aiConfidence !== null && e.aiConfidence >= 70 && e.aiConfidence <= 90);
      if (confidence === 'high') items = items.filter((e) => e.aiConfidence !== null && e.aiConfidence > 90);
      if (dateFrom) items = items.filter((e) => new Date(e.filedAt) >= new Date(dateFrom));
      const desc = ordering.startsWith('-');
      const field = (desc ? ordering.slice(1) : ordering) as keyof ExamSummary;
      items.sort((a, b) => {
        const av = a[field] ?? '';
        const bv = b[field] ?? '';
        const cmp = typeof av === 'number' && typeof bv === 'number' ? av - bv : String(av).localeCompare(String(bv), 'es');
        return desc ? -cmp : cmp;
      });
      return toPaginated(items, page, pageSize);
    },

    async detail(id: string): Promise<ExamDetail> {
      await delay(200, 450);
      requireAuth();
      const exam = findExam(id);
      return {
        ...exam.summary,
        sign: exam.sign,
        applicant: exam.applicant,
        representative: exam.representative,
        products: exam.products,
        notes: exam.notes,
        lastAnalysisAt: exam.lastAnalysisAt,
        history: exam.history,
      };
    },

    async startAnalysis(id: string): Promise<{ jobId: string }> {
      await delay(200, 400);
      requireAuth();
      const exam = findExam(id);
      exam.summary.status = 'IN_ANALYSIS';
      exam.summary.updatedAt = nowIso();
      exam.history.push({ status: 'IN_ANALYSIS', timestamp: nowIso(), actor: state.currentUser!.firstName, note: 'Análisis de IA iniciado.' });
      addAudit('ANALYSIS_STARTED', id);
      return { jobId: simulateJob(exam) };
    },

    async job(jobId: string): Promise<JobStatus> {
      await delay(80, 160);
      const job = state.jobs.get(jobId);
      if (!job) throw new ApiError('NOT_FOUND', `No existe el job ${jobId}.`, 404);
      return { ...job };
    },

    async interferences(id: string): Promise<Interference[]> {
      await delay(200, 400);
      requireAuth();
      const exam = findExam(id);
      if (exam.summary.aiConfidence === null) return [];
      return buildInterferences(exam);
    },

    async nizaValidation(id: string): Promise<NizaValidation> {
      await delay(200, 400);
      requireAuth();
      const exam = findExam(id);
      if (exam.summary.aiConfidence === null) {
        throw new ApiError('NOT_FOUND', 'El análisis de IA aún no se ha ejecutado para este examen.', 404);
      }
      return buildNizaValidation(exam);
    },

    async distinctiveness(id: string): Promise<DistinctivenessResult> {
      await delay(200, 400);
      requireAuth();
      const exam = findExam(id);
      if (exam.summary.aiConfidence === null) {
        throw new ApiError('NOT_FOUND', 'El análisis de IA aún no se ha ejecutado para este examen.', 404);
      }
      return buildDistinctiveness(exam);
    },

    async powerValidation(id: string): Promise<PowerValidation> {
      await delay(200, 400);
      requireAuth();
      return buildPowerValidation(findExam(id));
    },

    async generateDraft(id: string): Promise<DraftDictamen> {
      await delay(600, 1100);
      requireAuth();
      const exam = findExam(id);
      if (exam.summary.aiConfidence === null) {
        throw new ApiError('VALIDATION', 'Ejecute el análisis de IA antes de generar el borrador de dictamen.', 422);
      }
      // Hallazgo P2.11: el dictamen de un expediente decidido no se regenera.
      if (exam.summary.status === 'APPROVED' || exam.summary.status === 'REJECTED') {
        throw new ApiError('CONFLICT', 'El dictamen está congelado: el examen tiene una decisión final registrada.', 409);
      }
      const draft = buildDraft(exam);
      const existing = state.drafts.get(id);
      draft.version = existing ? existing.version + 1 : 1;
      state.drafts.set(id, draft);
      addAudit('DRAFT_GENERATED', id, `Borrador v${draft.version} (${draft.recommendation}).`);
      return { ...draft };
    },

    async updateDraft(id: string, payload: DraftUpdatePayload): Promise<DraftDictamen> {
      await delay(200, 400);
      requireAuth();
      const draft = state.drafts.get(id);
      if (!draft) throw new ApiError('NOT_FOUND', 'Genere primero el borrador de dictamen.', 404);
      // Hallazgo P2.11: estados terminales/borrador congelado -> 409 DRAFT_LOCKED.
      const exam = state.exams.find((e) => e.summary.id === id);
      const locked = exam ? exam.summary.status === 'APPROVED' || exam.summary.status === 'REJECTED' : false;
      if (locked || draft.isFrozen) {
        throw new ApiError('CONFLICT', 'El dictamen está congelado: el examen tiene una decisión final registrada.', 409);
      }
      const updated: DraftDictamen = {
        ...draft,
        ...payload,
        // Cada PATCH crea una NUEVA versión (P2.11).
        version: draft.version + 1,
        editedAt: nowIso(),
        editedBy: `${state.currentUser!.firstName} ${state.currentUser!.lastName}`,
      };
      state.drafts.set(id, updated);
      addAudit('DRAFT_EDITED', id, `Corrección manual del borrador v${updated.version}.`);
      return { ...updated };
    },

    async decision(id: string, payload: DecisionPayload, _options: IdempotencyOptions): Promise<{ ok: boolean }> {
      await delay(300, 600);
      requireAuth();
      const exam = findExam(id);
      const map: Record<DecisionPayload['decision'], ExamStatus> = {
        accept: 'APPROVED',
        correct: 'IN_REVIEW',
        reject: 'REJECTED',
      };
      exam.summary.status = map[payload.decision];
      exam.summary.updatedAt = nowIso();
      // Hallazgo P2.11: decisión terminal congela el borrador (integridad legal).
      const draft = state.drafts.get(id);
      if (draft && (payload.decision === 'accept' || payload.decision === 'reject')) {
        draft.isFrozen = true;
      }
      exam.history.push({
        status: exam.summary.status,
        timestamp: nowIso(),
        actor: `${state.currentUser!.firstName} ${state.currentUser!.lastName}`,
        note: payload.justification ? `Decisión: ${payload.decision}. ${payload.justification}` : `Decisión: ${payload.decision}.`,
      });
      const auditAction: AuditAction = payload.decision === 'accept' ? 'FEEDBACK_ACCEPTED' : payload.decision === 'correct' ? 'FEEDBACK_CORRECTED' : 'FEEDBACK_REJECTED';
      addAudit(auditAction, id, payload.justification);
      addAudit('DECISION_SUBMITTED', id, `Decisión registrada: ${payload.decision}.`);
      return { ok: true };
    },

    async feedback(id: string, payload: FeedbackPayload, _options: IdempotencyOptions): Promise<{ ok: boolean }> {
      await delay(200, 450);
      requireAuth();
      addAudit(
        payload.decision === 'accept' ? 'FEEDBACK_ACCEPTED' : payload.decision === 'correct' ? 'FEEDBACK_CORRECTED' : 'FEEDBACK_REJECTED',
        id,
        'Retroalimentación registrada para re-entrenamiento con aprendizaje activo.',
      );
      return { ok: true };
    },

    async audit(id: string): Promise<AuditEvent[]> {
      await delay(200, 400);
      requireAuth();
      return state.audit.filter((e) => e.target === id).sort((a, b) => b.timestamp.localeCompare(a.timestamp));
    },
  },

  dashboard: {
    async metrics() {
      await delay(250, 500);
      requireAuth();
      const exams = state.exams.map((e) => ({ ...e.summary }));
      const pending = exams.filter((e) => e.status === 'PENDING' || e.status === 'QUEUED').length;
      const inAnalysis = exams.filter((e) => e.status === 'IN_ANALYSIS').length;
      const lowConfidence = exams.filter((e) => e.aiConfidence !== null && e.aiConfidence < 70).length;
      const weekly: DashboardMetricsData['weekly'] = [];
      const labels = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie'];
      const rng = seededRandom('weekly-' + new Date().toDateString());
      for (let i = 0; i < 5; i++) {
        weekly.push({ label: labels[i], completados: Math.floor(2 + rng() * 5), nuevos: Math.floor(2 + rng() * 6) });
      }
      return { pending, inAnalysis, lowConfidence, avgProcessingTimeDays: 6.4, weekly };
    },
  },

  glossary: {
    async search(q: string) {
      await delay(150, 350);
      requireAuth();
      const needle = normalizeText(q.trim());
      if (!needle) return [];
      return GLOSSARY_SEED.filter(
        (g) => normalizeText(g.term).includes(needle) || g.synonyms.some((s) => normalizeText(s).includes(needle)),
      ).slice(0, 30);
    },
  },

  batch: {
    async upload(fileNames: string[], _options: IdempotencyOptions): Promise<{ batchId: string }> {
      await delay(400, 700);
      requireAuth();
      if (fileNames.length === 0) throw new ApiError('VALIDATION', 'Debe seleccionar al menos un documento.', 422);
      if (fileNames.length > 10) throw new ApiError('VALIDATION', 'Máximo 10 documentos por lote.', 422);
      const batchId = `batch-${nextId('l')}`;
      const items: BatchItem[] = fileNames.map((fileName, i) => ({
        id: `${batchId}-item-${i + 1}`,
        fileName,
        status: 'QUEUED',
        examId: null,
        confidence: null,
        error: null,
      }));
      const batch: BatchStatus = {
        id: batchId,
        total: items.length,
        processed: 0,
        failed: 0,
        status: 'PROCESSING',
        createdAt: nowIso(),
        items,
      };
      state.batches.set(batchId, batch);
      addAudit('BATCH_UPLOADED', batchId, `${items.length} documento(s).`);
      let processed = 0;
      let failed = 0;
      items.forEach((item, index) => {
        setTimeout(() => {
          item.status = 'PROCESSING';
        }, 600 * index + 300);
        setTimeout(() => {
          const willFail = item.fileName.toLowerCase().includes('ilegible') || Math.random() < 0.12;
          if (willFail) {
            item.status = 'FAILED';
            item.error = 'Documento ilegible: calidad insuficiente del OCR. Intente con un escaneo de mayor resolución.';
            failed += 1;
          } else {
            item.status = 'DONE';
            const confidence = Math.floor(60 + Math.random() * 40);
            item.confidence = confidence;
            const baseName = item.fileName.replace(/\.[^.]+$/, '').toUpperCase();
            const newExam: ExamState = buildExamState({
              fileNumber: `2025-${String(149 + Math.floor(Math.random() * 100)).padStart(4, '0')}`,
              trademarkName: baseName.slice(0, 28),
              signType: Math.random() > 0.5 ? 'MIXED' : 'WORD',
              applicantName: 'Solicitante vía lote',
              nizaClass: 35,
              status: 'AI_COMPLETED',
              aiConfidence: confidence,
              daysAgo: 0,
            });
            state.exams.unshift(newExam);
            item.examId = newExam.summary.id;
          }
          processed += 1;
          batch.processed = processed;
          batch.failed = failed;
          if (processed >= items.length) {
            batch.status = failed === items.length ? 'FAILED' : 'COMPLETED';
          }
        }, 1400 * index + 900);
      });
      return { batchId };
    },

    async status(batchId: string): Promise<BatchStatus> {
      await delay(80, 160);
      const batch = state.batches.get(batchId);
      if (!batch) throw new ApiError('NOT_FOUND', `No existe el lote ${batchId}.`, 404);
      return { ...batch, items: batch.items.map((i) => ({ ...i })) };
    },

    async list(): Promise<BatchStatus[]> {
      await delay(200, 350);
      requireAuth();
      return [...state.batches.values()].map((b) => ({ ...b, items: b.items.map((i) => ({ ...i })) })).sort((a, b) => b.createdAt.localeCompare(a.createdAt));
    },
  },

  admin: {
    async retrain(reason?: string): Promise<{ jobId: string }> {
      await delay(500, 900);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') {
        throw new ApiError('FORBIDDEN', 'Solo el Administrador puede iniciar re-entrenamientos.', 403);
      }
      const jobId = `job-${nextId('rt')}`;
      const job: JobStatus = { jobId, status: 'RUNNING', progress: 0, stage: 'Preparando conjunto de retroalimentación', result: null, error: null };
      state.jobs.set(jobId, job);
      const stages = ['Preparando conjunto de retroalimentación', 'Balanceando clases', 'Entrenamiento incremental', 'Evaluación contra versión activa', 'Validación de métricas'];
      let progress = 0;
      const tick = () => {
        progress = Math.min(100, progress + 5 + Math.floor(Math.random() * 8));
        job.progress = progress;
        job.stage = stages[Math.min(stages.length - 1, Math.floor((progress / 100) * stages.length))];
        if (progress >= 100) {
          job.status = 'DONE';
          job.stage = 'Re-entrenamiento completado';
          const next = { precision: 0.921, recall: 0.886, f1: 0.903, accuracy: 0.912 };
          state.modelVersions.unshift({
            id: `mv-${nextId('v')}`,
            version: `1.${3 + state.modelVersions.length}.0`,
            trainedAt: nowIso(),
            trainedBy: `${state.currentUser!.firstName} ${state.currentUser!.lastName}`,
            status: 'SHADOW',
            metrics: next,
            notes: `Re-entrenamiento manual${reason ? ` — motivo: ${reason}` : ''}. Incluye retroalimentación reciente de examinadores.`,
          });
          addAudit('MODEL_RETRAINED', 'Entrenamiento incremental', reason);
          return;
        }
        setTimeout(tick, 800);
      };
      setTimeout(tick, 400);
      return { jobId };
    },

    async modelVersions() {
      await delay(250, 450);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      return state.modelVersions.map((v) => ({ ...v }));
    },

    async rollback(versionId: string): Promise<ModelVersion> {
      await delay(400, 700);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Solo el Administrador puede revertir versiones.', 403);
      const target = state.modelVersions.find((v) => v.id === versionId);
      if (!target) throw new ApiError('NOT_FOUND', 'Versión no encontrada.', 404);
      const current = state.modelVersions.find((v) => v.status === 'ACTIVE');
      if (current && current.id !== target.id) {
        current.status = 'ARCHIVED';
        addAudit('MODEL_ROLLBACK', target.version, `Reversión desde ${current.version}.`);
      }
      target.status = 'ACTIVE';
      addAudit('MODEL_ACTIVATED', target.version);
      return { ...target };
    },

    async monitoring(): Promise<MonitoringMetrics> {
      await delay(250, 500);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      return {
        byVersion: state.modelVersions
          .slice()
          .sort((a, b) => a.trainedAt.localeCompare(b.trainedAt))
          .map((v) => ({ version: v.version, precision: v.metrics.precision, recall: v.metrics.recall, f1: v.metrics.f1 })),
        acceptanceRate: [
          { month: '2025-01', rate: 0.62 },
          { month: '2025-02', rate: 0.65 },
          { month: '2025-03', rate: 0.68 },
          { month: '2025-04', rate: 0.72 },
          { month: '2025-05', rate: 0.76 },
          { month: '2025-06', rate: 0.78 },
        ],
        lowConfidenceCases: state.exams.filter((e) => e.summary.aiConfidence !== null && e.summary.aiConfidence < 70).length,
        avgProcessingTimeDays: 6.4,
        interferencesPerExam: 1.8,
        drift: [
          { metric: 'Tasa de interferencias detectadas', value: 2.4, threshold: 2.0, unit: 'por examen', flagged: true },
          { metric: 'Score medio de similitud', value: 63.2, threshold: 65, unit: '%', flagged: false },
          { metric: 'Distribución de clases Niza (divergencia KL)', value: 0.083, threshold: 0.1, unit: 'nats', flagged: false },
          { metric: 'Casos de baja confianza (<70%)', value: 4.2, threshold: 5, unit: '% del total', flagged: false },
        ],
        generatedAt: nowIso(),
      };
    },

    async auditLogs(params: { page?: number; pageSize?: number; action?: AuditAction } = {}) {
      await delay(200, 400);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      let events = [...state.audit];
      if (params.action) events = events.filter((e) => e.action === params.action);
      events.sort((a, b) => b.timestamp.localeCompare(a.timestamp));
      return toPaginated(events, params.page ?? 1, params.pageSize ?? 10);
    },
  },

  users: {
    async list(params: { page?: number; search?: string } = {}) {
      await delay(200, 400);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      let items = state.users.map((u) => ({ ...u }));
      if (params.search) {
        const q = normalizeText(params.search);
        items = items.filter(
          (u) => normalizeText(`${u.firstName} ${u.lastName} ${u.username} ${u.email}`).includes(q),
        );
      }
      return toPaginated(items, params.page ?? 1, 50);
    },
    async create(payload: CreateUserPayload): Promise<User> {
      await delay(300, 550);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      if (state.users.some((u) => u.username.toLowerCase() === payload.username.toLowerCase())) {
        throw new ApiError('CONFLICT', 'Ya existe un usuario con ese nombre de usuario.', 409);
      }
      const user: User = {
        id: nextId('usr'),
        username: payload.username,
        firstName: payload.firstName,
        lastName: payload.lastName,
        email: payload.email,
        role: payload.role,
        isActive: payload.isActive ?? true,
        lastLoginAt: null,
        createdAt: nowIso(),
      };
      state.users.push(user);
      addAudit('USER_CREATED', user.username);
      return { ...user };
    },
    async update(id: string, payload: UpdateUserPayload): Promise<User> {
      await delay(250, 500);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      const user = state.users.find((u) => u.id === id);
      if (!user) throw new ApiError('NOT_FOUND', 'Usuario no encontrado.', 404);
      Object.assign(user, { ...payload, id });
      addAudit('USER_UPDATED', user.username);
      return { ...user };
    },
    async remove(id: string): Promise<void> {
      await delay(250, 500);
      requireAuth();
      if (state.currentUser?.role !== 'ADMIN') throw new ApiError('FORBIDDEN', 'Acceso restringido al Administrador.', 403);
      if (id === state.currentUser?.id) throw new ApiError('CONFLICT', 'No puede eliminar su propio usuario.', 409);
      const index = state.users.findIndex((u) => u.id === id);
      if (index === -1) throw new ApiError('NOT_FOUND', 'Usuario no encontrado.', 404);
      const [removed] = state.users.splice(index, 1);
      addAudit('USER_DELETED', removed.username);
    },
  },
};

type DashboardMetricsData = {
  pending: number;
  inAnalysis: number;
  lowConfidence: number;
  avgProcessingTimeDays: number;
  weekly: { label: string; completados: number; nuevos: number }[];
};
