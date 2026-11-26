#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
benchmark_analysis.py
=====================
Analisis estadistico del benchmark empirico del sistema de asistencia al
examen de marcas (OCPI). Diseno dentro-sujeto pareado: los mismos expedientes
se examinan en condicion control (sin IA) y tratamiento (con IA).

Uso:
    python3 benchmark_analysis.py                          # usa los placeholders de abajo
    python3 benchmark_analysis.py datos_benchmark.csv --sus sus.csv --tlx tlx.csv
    python3 benchmark_analysis.py datos_ejemplo.csv --sus sus_ejemplo.csv \
        --tlx tlx_ejemplo.csv --salida resultados_demo

Formato del CSV principal (una fila por examinador x expediente x condicion):
    examinador, expediente, condicion(control|tratamiento), tiempo_seg,
    dictamen_examinador, dictamen_sistema (solo tratamiento),
    dictamen_referencia, aceptada_ia (solo tratamiento, TRUE/FALSE),
    experiencia_anios, clase_niza, tipo_signo
Columnas opcionales (covariables, el script las ignora si no existen):
    longitud_signo, numero_productos

Salidas en <salida>/:
    tablas/*.csv y *.md   -> tablas para el anexo de la tesis
    figuras/*.png         -> figuras 300 dpi (formato APA)
    informe_resumen.md    -> titulares del analisis

Autor: (alumno) | Tesis: "Modelo de IA con Aprendizaje Activo para
Automatizar el Examen de las Marcas" - OCPI, La Habana.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

import matplotlib
matplotlib.use("Agg")  # entorno sin pantalla
import matplotlib.pyplot as plt
import seaborn as sns

# =========================================================================
# PLACEHOLDERS DEL ALUMNO: ajustar rutas y constantes antes de la corrida real
# =========================================================================
RUTA_DATOS = Path("datos_benchmark.csv")   # CSV principal (mediciones por expediente)
RUTA_SUS   = Path("sus.csv")               # SUS: examinador,s1..s10 (opcional)
RUTA_TLX   = Path("tlx.csv")               # NASA-TLX abreviado (opcional)
DIR_SALIDA = Path("resultados")            # carpeta de salida

SEMILLA        = 20250615   # reproducibilidad de la aleatorizacion/bootstrap
N_BOOTSTRAP    = 5000       # remuestreos para IC de efectos
ALFA           = 0.05       # nivel de significancia global
UMBRAL_KAPPA   = 0.8        # consenso del gold standard (Landis & Koch: casi perfecto)
BENCHMARK_SUS  = 68.0       # promedio de la industria (Sauro & Lewis, 2016)

# Familia primaria de hipotesis (correccion de Bonferroni: ALFA / 2 = 0.025)
FAMILIA_PRIMARIA = ["tiempo", "error"]
ALFA_AJUSTADO = ALFA / len(FAMILIA_PRIMARIA)

# Taxonomia del dictamen: AJUSTAR a la clasificacion real usada por OCPI
CATEGORIAS_DICTAMEN = ["favorable", "objecion", "denegatoria"]

COLS_REQUERIDAS = [
    "examinador", "expediente", "condicion", "tiempo_seg",
    "dictamen_examinador", "dictamen_sistema", "dictamen_referencia",
    "aceptada_ia", "experiencia_anios", "clase_niza", "tipo_signo",
]

RNG = np.random.default_rng(SEMILLA)


# =========================================================================
# UTILIDADES DE SALIDA
# =========================================================================
def df_a_markdown(df: pd.DataFrame, indice: bool = False) -> str:
    """Convierte un DataFrame a tabla Markdown sin depender de 'tabulate'."""
    if indice:
        df = df.reset_index()
    cols = [str(c) for c in df.columns]
    lineas = ["| " + " | ".join(cols) + " |",
              "| " + " | ".join(["---"] * len(cols)) + " |"]
    for _, fila in df.iterrows():
        lineas.append("| " + " | ".join(str(v) for v in fila) + " |")
    return "\n".join(lineas)


def exportar_tabla(df: pd.DataFrame, nombre: str, titulo: str, nota: str,
                   dir_tablas: Path, indice: bool = False) -> None:
    """Exporta una tabla en CSV y Markdown para el anexo de la tesis."""
    dir_tablas.mkdir(parents=True, exist_ok=True)
    df_csv = df.reset_index() if indice else df
    df_csv.to_csv(dir_tablas / f"{nombre}.csv", index=False)
    md = (f"**{titulo}**\n\n{df_a_markdown(df, indice=indice)}\n\n"
          f"*Nota.* {nota}\n")
    (dir_tablas / f"{nombre}.md").write_text(md, encoding="utf-8")
    print(f"  [tabla] {nombre} -> {dir_tablas / nombre}.csv/.md")


# =========================================================================
# 1. CARGA Y VALIDACION DE DATOS
# =========================================================================
def load_data(ruta: Path) -> pd.DataFrame:
    """Carga el CSV principal y valida el esquema y los dominios de valores."""
    if not ruta.exists():
        sys.exit(f"ERROR: no existe el archivo de datos '{ruta}'.")
    df = pd.read_csv(ruta)

    faltantes = [c for c in COLS_REQUERIDAS if c not in df.columns]
    if faltantes:
        sys.exit(f"ERROR: faltan columnas requeridas: {faltantes}")

    df["condicion"] = df["condicion"].str.strip().str.lower()
    if not set(df["condicion"]).issubset({"control", "tratamiento"}):
        sys.exit("ERROR: 'condicion' solo admite 'control' o 'tratamiento'.")

    df["tiempo_seg"] = pd.to_numeric(df["tiempo_seg"], errors="coerce")
    if df["tiempo_seg"].isna().any() or (df["tiempo_seg"] <= 0).any():
        sys.exit("ERROR: 'tiempo_seg' debe ser numerico y positivo en todas las filas.")

    categorias = set(CATEGORIAS_DICTAMEN)
    for col in ["dictamen_examinador", "dictamen_referencia"]:
        fuera = set(df[col].dropna()) - categorias
        if fuera:
            sys.exit(f"ERROR: valores de dictamen no reconocidos en '{col}': {fuera}. "
                     f"Ajuste CATEGORIAS_DICTAMEN o corrija el CSV.")

    fuera_sys = set(df.loc[df["condicion"] == "tratamiento", "dictamen_sistema"].dropna()) - categorias
    if fuera_sys:
        sys.exit(f"ERROR: valores no reconocidos en 'dictamen_sistema': {fuera_sys}.")

    # aceptada_ia: TRUE/FALSE; vacio solo permitido en control
    # (pandas puede leer TRUE/FALSE como bool o como str: se normaliza a str)
    df["aceptada_ia"] = (df["aceptada_ia"].astype(str).str.strip().str.upper()
                         .map({"TRUE": True, "FALSE": False}).astype("boolean"))
    incon = df[(df["condicion"] == "control") & df["aceptada_ia"].notna()]
    if len(incon):
        sys.exit("ERROR: 'aceptada_ia' debe estar vacia en la condicion control.")

    # Variables derivadas
    df["correcto"] = df["dictamen_examinador"] == df["dictamen_referencia"]
    df["tiempo_min"] = df["tiempo_seg"] / 60.0
    df["experiencia_anios"] = pd.to_numeric(df["experiencia_anios"], errors="coerce")
    df["clase_niza"] = df["clase_niza"].astype(str)

    # Integridad: una sola fila por (examinador, expediente, condicion)
    duplicados = df.duplicated(subset=["examinador", "expediente", "condicion"])
    if duplicados.any():
        sys.exit(f"ERROR: filas duplicadas por (examinador, expediente, condicion): "
                 f"{df.loc[duplicados, ['examinador','expediente','condicion']].to_dict('records')}")

    print(f"[carga] {len(df)} filas | "
          f"examinadores: {sorted(df['examinador'].unique())} | "
          f"expedientes: {df['expediente'].nunique()} | "
          f"decisiones por condicion: "
          f"{df[df['condicion']=='control'].shape[0]} control / "
          f"{df[df['condicion']=='tratamiento'].shape[0]} tratamiento")
    return df


# =========================================================================
# 2. ESTADISTICOS DESCRIPTIVOS
# =========================================================================
def descriptive_stats(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Descriptivos de tiempo y tasa de error por condicion y por examinador."""
    filas = []
    for cond, sub in df.groupby("condicion"):
        t = sub["tiempo_min"]
        errores = int((~sub["correcto"]).sum())
        n = len(sub)
        fila = {
            "condicion": cond,
            "n_decisiones": n,
            "tiempo_media_min": round(t.mean(), 2),
            "tiempo_de": round(t.std(ddof=1), 2),
            "tiempo_mediana_min": round(t.median(), 2),
            "tiempo_riq_min": round(t.quantile(0.75) - t.quantile(0.25), 2),
            "tiempo_min_min": round(t.min(), 2),
            "tiempo_max_min": round(t.max(), 2),
            "tasa_error": round(errores / n, 4) if n else np.nan,
            "errores": errores,
        }
        if cond == "tratamiento":
            acept = sub["aceptada_ia"].dropna()
            fila["tasa_aceptacion_ia"] = round(acept.mean(), 4) if len(acept) else np.nan
        filas.append(fila)
    tabla_cond = pd.DataFrame(filas)

    filas = []
    for (exam, cond), sub in df.groupby(["examinador", "condicion"]):
        filas.append({
            "examinador": exam,
            "condicion": cond,
            "experiencia_anios": int(sub["experiencia_anios"].iloc[0]),
            "n": len(sub),
            "tiempo_media_min": round(sub["tiempo_min"].mean(), 2),
            "tasa_error": round((~sub["correcto"]).mean(), 4),
        })
    tabla_exam = pd.DataFrame(filas).sort_values(["examinador", "condicion"])
    return tabla_cond, tabla_exam


# =========================================================================
# 3. NORMALIDAD Y PRUEBAS PAREADAS
# =========================================================================
def test_normality(diferencias: np.ndarray) -> dict:
    """Shapiro-Wilk sobre las diferencias pareadas + recomendacion de prueba."""
    diferencias = np.asarray(diferencias, dtype=float)
    diferencias = diferencias[~np.isnan(diferencias)]
    res: dict = {"n": len(diferencias)}
    if len(diferencias) < 3:
        res.update({"w": np.nan, "p": np.nan,
                    "prueba_recomendada": "no-parametrica (n insuficiente)"})
        return res
    w, p = stats.shapiro(diferencias)
    res.update({"w": round(float(w), 4), "p": round(float(p), 5)})
    res["prueba_recomendada"] = ("parametrica (t-Student pareada)"
                                 if p >= ALFA else "no-parametrica (Wilcoxon signed-rank)")
    return res


def paired_test(df: pd.DataFrame) -> dict:
    """Prueba pareada del tiempo de resolucion control vs tratamiento.

    H0: mu_d = 0 (la duracion media de la diferencia tratamiento-control es cero).
    H1: mu_d != 0 (prueba bilateral).
    Familia primaria -> se reporta tambien el p ajustado por Bonferroni.
    """
    pares = df.pivot_table(index=["examinador", "expediente"],
                           columns="condicion", values="tiempo_seg",
                           aggfunc="first")
    perdidos = int(pares.isna().any(axis=1).sum())
    if perdidos:
        print(f"  [aviso] {perdidos} pares sin ambas condiciones se excluyen "
              f"del analisis pareado (datos parciales, criterio ITT).")
    pares = pares.dropna(subset=["control", "tratamiento"])
    dif = (pares["tratamiento"] - pares["control"]).values / 60.0  # minutos

    norm = test_normality(dif)
    n = len(dif)
    media_dif = float(np.mean(dif))
    de_dif = float(np.std(dif, ddof=1)) if n > 1 else np.nan
    ic_lo = media_dif - stats.t.ppf(1 - ALFA / 2, n - 1) * de_dif / np.sqrt(n)
    ic_hi = media_dif + stats.t.ppf(1 - ALFA / 2, n - 1) * de_dif / np.sqrt(n)

    resultado: dict = {"variable": "tiempo", "n_pares": n,
                       "media_dif_min": round(media_dif, 3),
                       "de_dif_min": round(de_dif, 3),
                       "ic95_dif_min": f"[{ic_lo:.2f}, {ic_hi:.2f}]"}
    if norm["prueba_recomendada"].startswith("parametrica") and n > 1:
        t_stat, p_val = stats.ttest_rel(pares["tratamiento"], pares["control"])
        resultado.update({"metodo": "t-Student pareada",
                          "estadistico": round(float(t_stat), 3),
                          "p": float(p_val)})
        dz, lo, hi = effect_size_t(dif)
        resultado.update({"efecto": f"d_z = {dz:.3f}", "ic95_efecto": f"[{lo:.3f}, {hi:.3f}]"})
    else:
        w_stat, p_val = stats.wilcoxon(dif)
        resultado.update({"metodo": "Wilcoxon signed-rank",
                          "estadistico": round(float(w_stat), 3),
                          "p": float(p_val)})
        # r = z/sqrt(n) aproximado a partir del p bilateral (documentado en el anexo)
        z_aprox = stats.norm.isf(max(p_val, 1e-10) / 2)
        r = float(min(abs(z_aprox) / np.sqrt(n), 1.0))
        resultado.update({"efecto": f"r = {r:.3f}", "ic95_efecto": "no reportado (r aproximado)"})
    resultado["p_ajustado_bonferroni"] = min(1.0, resultado["p"] * len(FAMILIA_PRIMARIA))
    resultado["significancia"] = ("rechaza H0 (alfa ajustado)" if resultado["p"] <= ALFA_AJUSTADO
                                  else "no rechaza H0 (alfa ajustado)")
    resultado["normalidad"] = norm
    return resultado


def effect_size_t(diferencias: np.ndarray,
                  n_boot: int = N_BOOTSTRAP) -> tuple[float, float, float]:
    """d_z de Cohen (= media(dif)/DE(dif)) con IC 95% bootstrap percentil."""
    dif = np.asarray(diferencias, dtype=float)
    dz = float(np.mean(dif) / np.std(dif, ddof=1))
    valores = []
    for _ in range(n_boot):
        muestra = RNG.choice(dif, size=len(dif), replace=True)
        de = np.std(muestra, ddof=1)
        if de > 0:
            valores.append(np.mean(muestra) / de)
    lo, hi = np.percentile(valores, [2.5, 97.5])
    return dz, float(lo), float(hi)


# =========================================================================
# 4. TASA DE ERROR: MCNEMAR EXACTO (pares binarios pareados)
# =========================================================================
def wilson_ci(exitos: int, n: int) -> tuple[float, float]:
    """Intervalo de Wilson para una proporcion (recomendado con n pequeno)."""
    if n == 0:
        return (np.nan, np.nan)
    p = exitos / n
    z = stats.norm.ppf(1 - ALFA / 2)
    den = 1 + z**2 / n
    centro = (p + z**2 / (2 * n)) / den
    amplitud = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / den
    return (max(0.0, centro - amplitud), min(1.0, centro + amplitud))


def mcnemar_exact(df: pd.DataFrame) -> dict:
    """McNemar exacto sobre las decisiones correctas pareadas.

    b = pares (control correcto, tratamiento incorrecto)
    c = pares (control incorrecto, tratamiento correcto)
    H0: P(control correcto y tratamiento incorrecto) = P(control incorrecto y
    tratamiento correcto) = 0.5 dentro de los pares discordantes.
    Tamano del efecto: g de Cohen y diferencia absoluta de tasas de error.
    """
    pares = df.pivot_table(index=["examinador", "expediente"],
                           columns="condicion", values="correcto",
                           aggfunc="first").dropna(subset=["control", "tratamiento"])
    ctrl, trat = pares["control"].astype(bool), pares["tratamiento"].astype(bool)
    b = int((ctrl & ~trat).sum())   # empeoro con IA
    c = int((~ctrl & trat).sum())   # mejoro con IA
    n_disc = b + c

    res: dict = {"b_control_ok_trat_mal": b, "c_control_mal_trat_ok": c,
                 "pares_discordantes": n_disc, "n_pares": len(pares)}
    if n_disc == 0:
        res.update({"p": np.nan, "efecto": "g de Cohen = 0",
                    "significancia": "sin pares discordantes: no rechaza H0"})
    else:
        p_val = float(stats.binomtest(min(b, c), n_disc, 0.5,
                                      alternative="two-sided").pvalue)
        g = abs(b - c) / (2 * n_disc)
        res.update({"p": p_val,
                    "efecto": f"g de Cohen = {g:.3f}",
                    "ic95_efecto": "no reportado (g discreto)",
                    "p_ajustado_bonferroni": min(1.0, p_val * len(FAMILIA_PRIMARIA)),
                    "significancia": ("rechaza H0 (alfa ajustado)" if p_val <= ALFA_AJUSTADO
                                      else "no rechaza H0 (alfa ajustado)")})

    err_ctrl = int((~ctrl).sum())
    err_trat = int((~trat).sum())
    n_tot = len(pares)
    # IC de Wilson sobre la TASA DE ERROR (exitos = errores)
    lo_c, hi_c = wilson_ci(err_ctrl, n_tot)
    lo_t, hi_t = wilson_ci(err_trat, n_tot)
    res.update({
        "errores_control": err_ctrl, "errores_tratamiento": err_trat,
        "tasa_error_control": round(err_ctrl / n_tot, 4),
        "tasa_error_tratamiento": round(err_trat / n_tot, 4),
        "ic95_tasa_control": f"[{lo_c:.3f}, {hi_c:.3f}]",
        "ic95_tasa_tratamiento": f"[{lo_t:.3f}, {hi_t:.3f}]",
        "reduccion_errores": err_ctrl - err_trat,
        "reduccion_relativa": (round((err_ctrl - err_trat) / err_ctrl, 4) if err_ctrl else np.nan),
    })
    return res


# =========================================================================
# 5. CONSISTENCIA INTER-EXAMINADOR: FLEISS KAPPA
# =========================================================================
def construir_matriz_kappa(df: pd.DataFrame, condicion: str) -> tuple[pd.DataFrame, int]:
    """Matriz de conteos expedientes x categorias para una condicion.

    Cada fila (expediente) acumula cuantos examinadores emitieron cada
    categoria de dictamen. Si un expediente no tiene todas las evaluaciones,
    se excluye con aviso (kappa exige diseno balanceado).
    """
    sub = df[df["condicion"] == condicion]
    n_evaluadores_esperado = sub["examinador"].nunique()
    matriz = (sub.groupby(["expediente", "dictamen_examinador"]).size()
              .unstack(fill_value=0)
              .reindex(columns=CATEGORIAS_DICTAMEN, fill_value=0)
              .sort_index())
    incompletos = matriz[matriz.sum(axis=1) != n_evaluadores_esperado]
    if len(incompletos):
        print(f"  [aviso] {len(incompletos)} expedientes incompletos excluidos de "
              f"kappa ({condicion}): {list(incompletos.index)}")
        matriz = matriz[matriz.sum(axis=1) == n_evaluadores_esperado]
    return matriz, n_evaluadores_esperado


def fleiss_kappa(matriz: pd.DataFrame,
                 n_boot: int = N_BOOTSTRAP) -> dict:
    """Kappa de Fleiss con IC 95% bootstrap percentil (remuestreo de items).

    kappa = (P_bar - P_e) / (1 - P_e), con P_bar = acuerdo observado promedio
    y P_e = acuerdo esperado por azar (Fleiss, 1971).
    Interpretacion: Landis & Koch (1977).
    """
    m = matriz.to_numpy(dtype=float)
    n_items, n_evaluadores = m.shape
    if n_items < 2:
        return {"kappa": np.nan, "ic95": "n insuficiente", "interpretacion": "n/d"}

    prop_cat = m.sum(axis=0) / (n_items * n_evaluadores)
    p_e = float((prop_cat ** 2).sum())
    p_i = ((m ** 2).sum(axis=1) - n_evaluadores) / (n_evaluadores * (n_evaluadores - 1))
    p_bar = float(p_i.mean())
    kappa = (p_bar - p_e) / (1 - p_e)

    valores = []
    for _ in range(n_boot):
        idx = RNG.choice(n_items, size=n_items, replace=True)
        mb = m[idx]
        pe_b = float((((mb.sum(axis=0) / (n_items * n_evaluadores))) ** 2).sum())
        pi_b = ((mb ** 2).sum(axis=1) - n_evaluadores) / (n_evaluadores * (n_evaluadores - 1))
        pb_b = float(pi_b.mean())
        if pe_b < 1:
            valores.append((pb_b - pe_b) / (1 - pe_b))
    lo, hi = np.percentile(valores, [2.5, 97.5])

    def interpretar(k: float) -> str:
        if np.isnan(k):        return "n/d"
        if k < 0:              return "pobre"
        if k <= 0.20:          return "leve"
        if k <= 0.40:          return "aceptable"
        if k <= 0.60:          return "moderado"
        if k <= 0.80:          return "considerable"
        return "casi perfecto"  # Landis & Koch (1977)

    return {"n_items": n_items, "n_evaluadores": n_evaluadores,
            "p_bar": round(p_bar, 4), "p_e": round(p_e, 4),
            "kappa": round(float(kappa), 3),
            "ic95": f"[{lo:.3f}, {hi:.3f}]",
            "interpretacion": interpretar(float(kappa)),
            "supera_umbral": bool(kappa >= UMBRAL_KAPPA)}


# =========================================================================
# 5b. VALIDACION DEL GOLD STANDARD (Dia 1): kappa de Cohen entre 2 seniors
# =========================================================================
def cohen_kappa(senior1: list[str], senior2: list[str]) -> dict:
    """Kappa de Cohen para 2 evaluadores: valida la fiabilidad del gold
    standard antes de iniciar sesiones. Exigir kappa >= UMBRAL_KAPPA (0.8);
    si es menor, adjudicar los desacuerdos con un tercer senior y repetir."""
    tabla = pd.crosstab(pd.Series(senior1, name="senior1"),
                        pd.Series(senior2, name="senior2"))
    n = int(tabla.to_numpy().sum())
    acuerdo = float(np.trace(tabla.to_numpy()) / n)
    marg1 = tabla.sum(axis=1) / n
    marg2 = tabla.sum(axis=0) / n
    esperado = float((marg1.to_numpy()[:, None] * marg2.to_numpy()).sum())
    desacuerdos = [a for a, b in zip(senior1, senior2) if a != b]
    # acuerdo perfecto (marginales identicas): kappa = 1.0 por convencion;
    # esperado >= 1 con desacuerdos = rater constante: kappa indefinida
    if acuerdo >= 1.0:
        kappa = 1.0
        accion = "proceder: gold standard confiable"
    elif esperado >= 1:
        kappa = np.nan
        accion = ("kappa indefinida: un evaluador emite siempre la misma "
                  "categoria; revisar la definicion de categorias con el "
                  "senior antes de proceder")
    else:
        kappa = (acuerdo - esperado) / (1 - esperado)
        accion = ("proceder: gold standard confiable"
                  if kappa >= UMBRAL_KAPPA else
                  "NO proceder: adjudicar los desacuerdos con un tercer "
                  "senior, documentar y recalcular")
    return {"n_items": n, "acuerdo_observado": round(acuerdo, 4),
            "acuerdo_esperado": round(esperado, 4),
            "kappa_cohen": round(float(kappa), 3),
            "desacuerdos": len(desacuerdos),
            "supera_umbral": bool(kappa >= UMBRAL_KAPPA),
            "accion": accion}


# =========================================================================
# 6. ACEPTACION DE SUGERENCIAS IA Y SOBREDIENCIA
# =========================================================================
def acceptance_analysis(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Tasa de aceptacion de la sugerencia IA (tratamiento) y sobrediencia.

    Aceptacion = dictamen del examinador coincide con la sugerencia del sistema.
    Sobrediencia = aceptaciones sobre sugerencias INCORRECTAS del sistema
    (el examinador avala un error del sistema) - metrica clave de seguridad.
    """
    trat = df[(df["condicion"] == "tratamiento") & df["aceptada_ia"].notna()].copy()
    trat["sistema_correcto"] = trat["dictamen_sistema"] == trat["dictamen_referencia"]

    filas = []
    for exam, sub in trat.groupby("examinador"):
        n = len(sub)
        acept = int(sub["aceptada_ia"].sum())
        lo, hi = wilson_ci(acept, n)
        filas.append({"examinador": exam, "n": n, "aceptadas": acept,
                      "tasa_aceptacion": round(acept / n, 4),
                      "ic95": f"[{lo:.3f}, {hi:.3f}]"})
    n = len(trat)
    acept = int(trat["aceptada_ia"].sum())
    lo, hi = wilson_ci(acept, n)
    filas.append({"examinador": "TOTAL", "n": n, "aceptadas": acept,
                  "tasa_aceptacion": round(acept / n, 4),
                  "ic95": f"[{lo:.3f}, {hi:.3f}]"})
    tabla = pd.DataFrame(filas)

    sobrediencia = {
        "sugerencias_incorrectas": int((~trat["sistema_correcto"]).sum()),
        "aceptadas_sobre_incorrectas": int((trat["aceptada_ia"] & ~trat["sistema_correcto"]).sum()),
        "corregidas_por_examinador": int((~trat["aceptada_ia"] & ~trat["sistema_correcto"]).sum()),
    }
    if sobrediencia["sugerencias_incorrectas"]:
        sobrediencia["tasa_sobrediencia"] = round(
            sobrediencia["aceptadas_sobre_incorrectas"]
            / sobrediencia["sugerencias_incorrectas"], 4)
    else:
        sobrediencia["tasa_sobrediencia"] = np.nan
    return tabla, sobrediencia


# =========================================================================
# 7. MATRIZ DE CONFUSION DEL SISTEMA VS GOLD STANDARD
# =========================================================================
def confusion_sistema(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Confusion del SISTEMA (sugerencia) vs referencia, una fila por expediente.

    La sugerencia del sistema es identica para todos los examinadores, por lo
    que se desduplica por expediente antes de construir la matriz.
    """
    trat = df[df["condicion"] == "tratamiento"]
    una_por_expediente = (trat.sort_values("examinador")
                          .drop_duplicates("expediente")
                          .set_index("expediente"))
    matriz = pd.crosstab(una_por_expediente["dictamen_sistema"],
                         una_por_expediente["dictamen_referencia"])
    matriz = (matriz.reindex(index=CATEGORIAS_DICTAMEN, fill_value=0)
                    .reindex(columns=CATEGORIAS_DICTAMEN, fill_value=0))
    matriz.index.name = "sistema (predicho)"
    matriz.columns.name = "referencia (oro)"

    n = matriz.to_numpy().sum()
    aciertos = int(np.trace(matriz.to_numpy()))
    filas = [{"clase": cat,
              "precision": round(matriz.loc[cat, cat] / matriz.loc[cat].sum(), 3)
              if matriz.loc[cat].sum() else np.nan,
              "exhaustividad": round(matriz.loc[cat, cat] / matriz[cat].sum(), 3)
              if matriz[cat].sum() else np.nan}
             for cat in CATEGORIAS_DICTAMEN]
    metricas = pd.DataFrame(filas)
    metricas.loc[len(metricas)] = {"clase": "EXACTITUD GLOBAL",
                                   "precision": round(aciertos / n, 4) if n else np.nan,
                                   "exhaustividad": np.nan}
    return matriz, metricas


# =========================================================================
# 8. SUS (System Usability Scale)
# =========================================================================
def sus_score(fila: pd.Series) -> float:
    """Puntuacion SUS estandar (Brooke, 1996): items pares invertidos, x2.5."""
    total = 0.0
    for i in range(1, 11):
        valor = float(fila[f"s{i}"])
        if not 1 <= valor <= 5:
            raise ValueError(f"SUS s{i} fuera de rango 1-5 para {fila['examinador']}")
        total += (valor - 1) if i % 2 == 1 else (5 - valor)
    return total * 2.5


def sus_interpretacion(puntuacion: float) -> str:
    """Adjetivos de Bangor et al. (2008), Tabla de correspondencia, + benchmark
    de 68 de Sauro & Lewis (2016). Bandas: mejor imaginale >=84.1, excelente
    80.8-84.0, bueno 73.1-80.7, aceptable 64.6-73.0, pobre 51.7-64.5, terrible
    25.0-51.6, peor imaginable <25.0."""
    if puntuacion >= 84.1:  return "mejor imaginable"
    if puntuacion >= 80.8:  return "excelente"
    if puntuacion >= 73.1:  return "bueno"
    if puntuacion >= 64.6:  return "aceptable (OK)"
    if puntuacion >= 51.7:  return "pobre"
    if puntuacion >= 25.0:  return "terrible"
    return "peor imaginable"


def sus_tabla(sus_df: pd.DataFrame) -> pd.DataFrame:
    filas = []
    for _, fila in sus_df.iterrows():
        s = sus_score(fila)
        filas.append({"examinador": fila["examinador"], "sus_0_100": round(s, 1),
                      "interpretacion": sus_interpretacion(s)})
    media = np.mean([f["sus_0_100"] for f in filas])
    filas.append({"examinador": "MEDIA", "sus_0_100": round(media, 1),
                  "interpretacion": sus_interpretacion(media)})
    return pd.DataFrame(filas)


# =========================================================================
# 9. NASA-TLX ABREVIADO (carga cognitiva subjetiva)
# =========================================================================
def tlx_tabla(tlx_df: pd.DataFrame) -> pd.DataFrame:
    dims = [c for c in ["exigencia_mental", "exigencia_temporal", "esfuerzo", "frustracion"]
            if c in tlx_df.columns]
    fuera = tlx_df[(tlx_df[dims] < 0) | (tlx_df[dims] > 100)].any(axis=1)
    if fuera.any():
        sys.exit("ERROR: NASA-TLX admite valores 0-100 por dimension.")
    tlx = tlx_df.copy()
    tlx["tlx_crudo_0_100"] = tlx[dims].mean(axis=1).round(1)
    return tlx[["examinador", "condicion", "tlx_crudo_0_100"] + dims].sort_values(
        ["examinador", "condicion"])


# =========================================================================
# 10. ANALISIS DE SENSIBILIDAD (excluir al examinador menos experimentado)
# =========================================================================
def sensitivity_analysis(df: pd.DataFrame) -> pd.DataFrame:
    """Repite las pruebas primarias y kappa excluyendo al examinador con
    menos anios de experiencia; reporta si cambian las CONCLUSIONES
    (se comparan conclusiones, no valores numericos exactos)."""
    exp_min = df.groupby("examinador")["experiencia_anios"].first().idxmin()
    df_sin = df[df["examinador"] != exp_min].copy()
    col_sin = f"sin_{exp_min}_menos_experiencia"

    if df_sin["examinador"].nunique() < 2:
        return pd.DataFrame({"aviso": ["El analisis de sensibilidad requiere "
                                       "al menos 2 examinadores restantes."]})

    metricas = [
        ("tiempo", _firma_pareada(df), _firma_pareada(df_sin)),
        ("error", _firma_mcnemar(df), _firma_mcnemar(df_sin)),
        ("kappa control", _firma_kappa(df, "control"), _firma_kappa(df_sin, "control")),
        ("kappa tratamiento", _firma_kappa(df, "tratamiento"), _firma_kappa(df_sin, "tratamiento")),
    ]

    filas = []
    for nombre, (detalle_a, concl_a), (detalle_b, concl_b) in metricas:
        filas.append({
            "metrica": nombre,
            "detalle_muestra_completa": detalle_a,
            f"detalle_{col_sin}": detalle_b,
            "conclusion_muestra_completa": concl_a,
            f"conclusion_{col_sin}": concl_b,
            "cambia_conclusion": "NO" if concl_a == concl_b else "SI",
        })
    tabla = pd.DataFrame(filas)
    tabla.attrs["examinador_excluido"] = str(exp_min)
    return tabla


def _firma_pareada(dfx: pd.DataFrame) -> tuple[str, str]:
    r = paired_test(dfx)
    detalle = (f"{r['metodo']}; p={r['p']:.4f}; {r['efecto']}; "
               f"dif. media={r['media_dif_min']} min (IC95 {r['ic95_dif_min']})")
    return detalle, r["significancia"]


def _firma_mcnemar(dfx: pd.DataFrame) -> tuple[str, str]:
    r = mcnemar_exact(dfx)
    p = r.get("p", np.nan)
    p_txt = f"p={p:.4f}" if pd.notna(p) else "p=n/d"
    detalle = (f"b={r['b_control_ok_trat_mal']}, c={r['c_control_mal_trat_ok']}; {p_txt}; "
               f"errores {r['errores_control']} vs {r['errores_tratamiento']}")
    return detalle, r["significancia"]


def _firma_kappa(dfx: pd.DataFrame, cond: str) -> tuple[str, str]:
    res_k = fleiss_kappa(construir_matriz_kappa(dfx, cond)[0])
    detalle = f"kappa={res_k['kappa']} (IC95 {res_k['ic95']})"
    return detalle, res_k["interpretacion"]


# =========================================================================
# 11. POTENCIA DEL DISENO (tabla informativa, ejecutar ANTES de recolectar)
# =========================================================================
def potencia_pareada(n_pares: float, dz: float, alfa: float = ALFA) -> float:
    """Potencia exacta de la t pareada bajo t no central."""
    df = n_pares - 1
    ncp = dz * np.sqrt(n_pares)
    tcrit = stats.t.ppf(1 - alfa / 2, df)
    return float(stats.nct.sf(tcrit, df, ncp) + stats.nct.cdf(-tcrit, df, ncp))


def power_analysis() -> pd.DataFrame:
    """Potencia para d=0.5 (mediano) bajo independencia y con correccion por
    agrupamiento por examinador (DEFF = 1 + (m-1)*ICC), y MDE al 80%."""
    filas = []
    for n_pares, m in [(60, 20), (45, 15)]:
        for r_par in [0.5, 0.7]:
            dz = 0.5 / np.sqrt(2 * (1 - r_par))
            filas.append({"escenario": f"n={n_pares} (3x{m}) naive, r={r_par}",
                          "n_efectivo": n_pares, "dz": round(dz, 3),
                          "potencia": round(potencia_pareada(n_pares, dz), 3)})
            for icc in [0.2, 0.3]:
                deff = 1 + (m - 1) * icc
                n_eff = n_pares / deff
                filas.append({"escenario": f"n={n_pares} (3x{m}) ICC={icc}, r={r_par}",
                              "n_efectivo": round(n_eff, 1), "dz": round(dz, 3),
                              "potencia": round(potencia_pareada(n_eff, dz), 3)})
    for n_pares, m in [(60, 20), (45, 15)]:
        deff = 1 + (m - 1) * 0.2
        n_eff = n_pares / deff
        dz_mde = (stats.t.ppf(0.975, n_eff - 1) + stats.t.ppf(0.80, n_eff - 1)) / np.sqrt(n_eff)
        filas.append({"escenario": f"n={n_pares} (3x{m}) MDE al 80% (ICC=0.2)",
                      "n_efectivo": round(n_eff, 1),
                      "dz": f">= {round(dz_mde, 3)}", "potencia": 0.80})
    return pd.DataFrame(filas)


# =========================================================================
# 12. FIGURAS (300 dpi, estilo APA)
# =========================================================================
def _estilo():
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.15)
    plt.rcParams.update({"figure.dpi": 120, "savefig.dpi": 300,
                         "font.family": "DejaVu Sans"})


def fig1_boxplot_tiempo(df: pd.DataFrame, dir_fig: Path) -> None:
    _estilo()
    fig, ejes = plt.subplots(figsize=(7, 4.5))
    orden_exam = sorted(df["examinador"].unique())
    sns.boxplot(data=df, x="examinador", y="tiempo_min", hue="condicion",
                hue_order=["control", "tratamiento"], order=orden_exam,
                palette={"control": "#b0b0b0", "tratamiento": "#2e7d32"}, ax=ejes)
    ejes.set_xlabel("Examinador")
    ejes.set_ylabel("Tiempo de resolucion (min)")
    ejes.set_title("Tiempo de resolucion por examinador y condicion")
    ejes.legend(title="Condicion")
    fig.tight_layout()
    fig.savefig(dir_fig / "fig1_boxplot_tiempo.png")
    plt.close(fig)


def fig2_tasa_error(mcn: dict, dir_fig: Path) -> None:
    _estilo()
    conds = ["Control", "Tratamiento"]
    tasas = [mcn["tasa_error_control"] * 100, mcn["tasa_error_tratamiento"] * 100]
    los = [mcn["tasa_error_control"] - float(mcn["ic95_tasa_control"].strip("[]").split(",")[0]),
           mcn["tasa_error_tratamiento"] - float(mcn["ic95_tasa_tratamiento"].strip("[]").split(",")[0])]
    his = [float(mcn["ic95_tasa_control"].strip("[]").split(",")[1]) - mcn["tasa_error_control"],
           float(mcn["ic95_tasa_tratamiento"].strip("[]").split(",")[1]) - mcn["tasa_error_tratamiento"]]
    fig, ejes = plt.subplots(figsize=(5.5, 4.2))
    barras = ejes.bar(conds, tasas, color=["#b0b0b0", "#2e7d32"], width=0.55,
                      yerr=[np.array(los) * 100, np.array(his) * 100],
                      capsize=6, error_kw={"elinewidth": 1.2})
    for barra, tasa in zip(barras, tasas):
        ejes.text(barra.get_x() + barra.get_width() / 2, tasa + 1.5,
                  f"{tasa:.1f}%", ha="center", fontsize=11)
    ejes.set_ylabel("Tasa de error vs gold standard (%)")
    ejes.set_title("Tasa de error por condicion (IC 95% Wilson)")
    ejes.set_ylim(0, max(tasas) + max(max(los), max(his)) * 100 + 8)
    fig.tight_layout()
    fig.savefig(dir_fig / "fig2_tasa_error.png")
    plt.close(fig)


def fig3_matriz_confusion(matriz: pd.DataFrame, dir_fig: Path) -> None:
    _estilo()
    fig, ejes = plt.subplots(figsize=(5.8, 4.6))
    sns.heatmap(matriz, annot=True, fmt="d", cmap="Greens", cbar=True,
                linewidths=0.6, linecolor="white", ax=ejes)
    ejes.set_xlabel("Referencia (gold standard)")
    ejes.set_ylabel("Sistema (sugerencia)")
    ejes.set_title("Confusion del sistema vs gold standard (tratamiento)")
    fig.tight_layout()
    fig.savefig(dir_fig / "fig3_matriz_confusion_sistema.png")
    plt.close(fig)


def fig4_aceptacion_ia(tabla_acep: pd.DataFrame, dir_fig: Path) -> None:
    _estilo()
    datos = tabla_acep[tabla_acep["examinador"] != "TOTAL"]
    total = tabla_acep[tabla_acep["examinador"] == "TOTAL"]["tasa_aceptacion"].iloc[0]
    fig, ejes = plt.subplots(figsize=(6, 4.2))
    ejes.bar(datos["examinador"], datos["tasa_aceptacion"] * 100,
             color="#2e7d32", width=0.5)
    ejes.axhline(total * 100, ls="--", color="#555555",
                 label=f"Global ({total*100:.1f}%)")
    for _, fila in datos.iterrows():
        ejes.text(fila["examinador"], fila["tasa_aceptacion"] * 100 + 1.5,
                  f"{fila['tasa_aceptacion']*100:.1f}%", ha="center", fontsize=11)
    ejes.set_ylim(0, 110)
    ejes.set_ylabel("Tasa de aceptacion de la sugerencia IA (%)")
    ejes.set_title("Aceptacion de sugerencias IA por examinador (tratamiento)")
    ejes.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(dir_fig / "fig4_aceptacion_ia.png")
    plt.close(fig)


def fig5_sus(tabla_sus: pd.DataFrame, dir_fig: Path) -> None:
    _estilo()
    datos = tabla_sus[tabla_sus["examinador"] != "MEDIA"]
    media = tabla_sus[tabla_sus["examinador"] == "MEDIA"]["sus_0_100"].iloc[0]
    fig, ejes = plt.subplots(figsize=(6.5, 3.8))
    ejes.barh(datos["examinador"], datos["sus_0_100"], color="#2e7d32", height=0.5)
    ejes.axvline(BENCHMARK_SUS, ls="--", color="#555555",
                 label=f"Promedio de la industria ({BENCHMARK_SUS:.0f})")
    ejes.axvline(float(media), ls=":", color="#1b5e20",
                 label=f"Media del estudio ({media:.1f})")
    for _, fila in datos.iterrows():
        ejes.text(fila["sus_0_100"] + 1, fila["examinador"],
                  f"{fila['sus_0_100']:.1f}", va="center", fontsize=11)
    ejes.set_xlim(0, 105)
    ejes.set_xlabel("Puntuacion SUS (0-100)")
    ejes.set_title("SUS por examinador (tratamiento)")
    ejes.legend(loc="lower right")
    fig.tight_layout()
    fig.savefig(dir_fig / "fig5_sus.png")
    plt.close(fig)


# =========================================================================
# PROGRAMA PRINCIPAL
# =========================================================================
def main() -> None:
    parser = argparse.ArgumentParser(description="Analisis del benchmark OCPI")
    parser.add_argument("datos", nargs="?", default=str(RUTA_DATOS),
                        help="CSV principal de mediciones")
    parser.add_argument("--sus", default=str(RUTA_SUS), help="CSV de SUS (opcional)")
    parser.add_argument("--tlx", default=str(RUTA_TLX), help="CSV de NASA-TLX (opcional)")
    parser.add_argument("--gold", default=None,
                        help="CSV del gold standard (expediente,dictamen_senior1,"
                             "dictamen_senior2): valida kappa de Cohen (Dia 1)")
    parser.add_argument("--salida", default=str(DIR_SALIDA), help="Directorio de salida")
    parser.add_argument("--sin-figuras", action="store_true",
                        help="No generar figuras")
    args = parser.parse_args()

    salida = Path(args.salida)
    dir_tablas, dir_fig = salida / "tablas", salida / "figuras"

    df = load_data(Path(args.datos))

    if args.gold:
        print("\n== VALIDACION DEL GOLD STANDARD (Dia 1) ==")
        gold = pd.read_csv(Path(args.gold))
        res_gold = cohen_kappa(gold["dictamen_senior1"].tolist(),
                               gold["dictamen_senior2"].tolist())
        exportar_tabla(pd.DataFrame([res_gold]), "validacion_gold_standard",
                       "Fiabilidad del gold standard (kappa de Cohen, 2 seniors)",
                       "Umbral exigido: kappa >= 0.8 (Landis & Koch: casi "
                       "perfecto). Si no supera el umbral, adjudicar los "
                       "desacuerdos con un tercer senior y recalcular.",
                       dir_tablas)
        print(f"  kappa={res_gold['kappa_cohen']} | desacuerdos="
              f"{res_gold['desacuerdos']} | {res_gold['accion']}")

    print("\n== POTENCIA DEL DISENO (informativa) ==")
    tabla_pot = power_analysis()
    exportar_tabla(tabla_pot, "tabla_potencia_diseno",
                   "Potencia del diseno pareado (alfa=0.05, d=0.5)",
                   "Naive = asume pares independientes; ICC corrige por "
                   "agrupamiento por examinador (DEFF = 1 + (m-1)*ICC). "
                   "Con correccion, la potencia real es baja: estudio piloto "
                   "con enfoque de estimacion.", dir_tablas)
    print(tabla_pot.to_string(index=False))

    print("\n== TABLA 1. MUESTRA ==")
    expedientes = df.drop_duplicates("expediente")[
        ["expediente", "clase_niza", "tipo_signo"]]
    tabla1 = pd.crosstab(expedientes["clase_niza"], expedientes["tipo_signo"],
                         margins=True, margins_name="Total")
    exportar_tabla(tabla1, "tabla1_muestra",
                   "Expedientes por clase Niza y tipo de signo",
                   "Muestra estratificada por las clases Niza mas frecuentes "
                   "y tipo de signo. Fuente: registro de la seleccion (Dia 1).",
                   dir_tablas, indice=True)
    print(tabla1)

    print("\n== TABLA 2. PERFIL DE EXAMINADORES ==")
    tabla2 = (df.drop_duplicates("examinador")
              [["examinador", "experiencia_anios"]]
              .assign(condicion_inicial="ver hoja de asignacion ABBA"))
    exportar_tabla(tabla2, "tabla2_examinadores",
                   "Perfil de examinadores participantes",
                   "E=examinador; la condicion inicial y el orden de sesiones "
                   "constan en la hoja de asignacion contrabalanceada.",
                   dir_tablas, indice=False)
    print(tabla2.to_string(index=False))

    print("\n== TABLA 3. DESCRIPTIVOS POR CONDICION ==")
    tabla3, tabla3b = descriptive_stats(df)
    exportar_tabla(tabla3, "tabla3_descriptivos",
                   "Estadisticos descriptivos por condicion",
                   "Tiempo en minutos; tasa de error = proporcion de dictamenes "
                   "discordantes con el gold standard.", dir_tablas)
    exportar_tabla(tabla3b, "tabla3b_descriptivos_por_examinador",
                   "Descriptivos por examinador y condicion",
                   "Desglose por examinador (n pequeno: leer con cautela).",
                   dir_tablas)
    print(tabla3.to_string(index=False))

    print("\n== PRUEBAS DE HIPOTESIS ==")
    res_tiempo = paired_test(df)
    res_error = mcnemar_exact(df)
    filas = [
        {"variable": "tiempo", "h0": "mu_d = 0", "metodo": res_tiempo["metodo"],
         "estadistico": res_tiempo["estadistico"], "p": round(res_tiempo["p"], 5),
         "p_aj_bonferroni": round(res_tiempo["p_ajustado_bonferroni"], 5),
         "efecto": res_tiempo["efecto"], "ic95": res_tiempo["ic95_efecto"],
         "conclusion": res_tiempo["significancia"]},
        {"variable": "error", "h0": "b = c (discordancia simetrica)",
         "metodo": "McNemar exacto", "estadistico": f"b={res_error['b_control_ok_trat_mal']}, c={res_error['c_control_mal_trat_ok']}",
         "p": round(res_error.get("p", np.nan), 5) if pd.notna(res_error.get("p")) else "n/d",
         "p_aj_bonferroni": (round(res_error["p_ajustado_bonferroni"], 5)
                             if pd.notna(res_error.get("p")) else "n/d"),
         "efecto": res_error["efecto"], "ic95": res_error.get("ic95_efecto", "n/d"),
         "conclusion": res_error["significancia"]},
    ]
    tabla4 = pd.DataFrame(filas)
    exportar_tabla(tabla4, "tabla4_hipotesis",
                   "Pruebas de hipotesis (familia primaria, alfa ajustado = "
                   f"{ALFA_AJUSTADO})",
                   "Tiempo: t pareada o Wilcoxon segun Shapiro-Wilk sobre las "
                   "diferencias. Error: McNemar exacto sobre pares "
                   "discordantes. Efectos: d_z de Cohen / g de Cohen.",
                   dir_tablas)
    print(tabla4.to_string(index=False))
    print(f"\n  Normalidad de diferencias (tiempo): W={res_tiempo['normalidad']['w']}, "
          f"p={res_tiempo['normalidad']['p']} -> {res_tiempo['normalidad']['prueba_recomendada']}")
    print(f"  Diferencia media de tiempo: {res_tiempo['media_dif_min']} min "
          f"(IC95 {res_tiempo['ic95_dif_min']})")
    print(f"  Tasa de error control: {res_error['tasa_error_control']}"
          f" {res_error['ic95_tasa_control']} | tratamiento: "
          f"{res_error['tasa_error_tratamiento']} {res_error['ic95_tasa_tratamiento']} "
          f"| reduccion: {res_error['reduccion_errores']} errores "
          f"({res_error['reduccion_relativa']*100:.1f}%)")

    print("\n== TABLA 5. MATRIZ DE CONFUSION DEL SISTEMA (tratamiento) ==")
    matriz, metricas = confusion_sistema(df)
    exportar_tabla(matriz, "tabla5_matriz_confusion",
                   "Matriz de confusion del sistema vs gold standard",
                   "Una fila por expediente (la sugerencia del sistema es "
                   "identica para todos los examinadores).", dir_tablas,
                   indice=True)
    exportar_tabla(metricas, "tabla5b_metricas_sistema",
                   "Metricas del sistema por clase",
                   "Precision = columnas propias / total predicho por clase; "
                   "exhaustividad = aciertos / total real de la clase.",
                   dir_tablas)
    print(matriz)

    print("\n== CONSISTENCIA INTER-EXAMINADOR (Fleiss kappa) ==")
    filas_kappa = []
    for cond in ["control", "tratamiento"]:
        matriz_k, n_eval = construir_matriz_kappa(df, cond)
        res_k = fleiss_kappa(matriz_k)
        filas_kappa.append({"condicion": cond, **res_k})
    tabla_kappa = pd.DataFrame(filas_kappa)
    exportar_tabla(tabla_kappa, "tabla_kappa",
                   "Consistencia inter-examinador (Fleiss kappa, 3 evaluadores)",
                   "IC 95% bootstrap percentil (5000 remuestreos de "
                   "expedientes). Interpretacion Landis & Koch (1977).",
                   dir_tablas)
    print(tabla_kappa.to_string(index=False))

    print("\n== ACEPTACION DE SUGERENCIAS IA (tratamiento) ==")
    tabla_acep, sobrediencia = acceptance_analysis(df)
    exportar_tabla(tabla_acep, "tabla_aceptacion_ia",
                   "Tasa de aceptacion de la sugerencia IA por examinador",
                   "Aceptacion = dictamen final coincide con la sugerencia del "
                   "sistema. IC 95% Wilson.", dir_tablas)
    print(tabla_acep.to_string(index=False))
    print(f"  Sobrediencia: {sobrediencia['aceptadas_sobre_incorrectas']}/"
          f"{sobrediencia['sugerencias_incorrectas']} sugerencias incorrectas "
          f"fueron aceptadas (tasa={sobrediencia['tasa_sobrediencia']}); "
          f"corregidas por el examinador: {sobrediencia['corregidas_por_examinador']}")

    tabla_sus = None
    ruta_sus = Path(args.sus)
    if ruta_sus.exists():
        print("\n== TABLA 6. SUS ==")
        tabla_sus = sus_tabla(pd.read_csv(ruta_sus))
        exportar_tabla(tabla_sus, "tabla6_sus",
                       "SUS por examinador y promedio (0-100)",
                       "Escala estandar de Brooke (1996); adjetivos "
                       "aproximados de Bangor et al. (2008); benchmark 68 de "
                       "Sauro & Lewis (2016).", dir_tablas)
        print(tabla_sus.to_string(index=False))
    else:
        print("\n== SUS: archivo no encontrado, se omite ==")

    tabla_tlx = None
    ruta_tlx = Path(args.tlx)
    if ruta_tlx.exists():
        print("\n== NASA-TLX ABREVIADO ==")
        tabla_tlx = tlx_tabla(pd.read_csv(ruta_tlx))
        exportar_tabla(tabla_tlx, "tabla_tlx",
                       "NASA-TLX crudo abreviado por examinador y condicion",
                       "Media de las dimensiones incluidas (0-100). "
                       "Comparacion descriptiva (n=3): se reporta, no se prueba.",
                       dir_tablas)
        print(tabla_tlx.to_string(index=False))
    else:
        print("\n== NASA-TLX: archivo no encontrado, se omite ==")

    print("\n== ANALISIS DE SENSIBILIDAD ==")
    tabla_sens = sensitivity_analysis(df)
    exportar_tabla(tabla_sens, "tabla_sensibilidad",
                   "Analisis de sensibilidad excluyendo al examinador con "
                   f"menos experiencia ({tabla_sens.attrs.get('examinador_excluido', 'n/d')})",
                   "Se comparan las conclusiones con y sin el examinador menos "
                   "experimentado.", dir_tablas)
    print(tabla_sens.to_string(index=False))

    if not args.sin_figuras:
        print("\n== FIGURAS ==")
        dir_fig.mkdir(parents=True, exist_ok=True)
        fig1_boxplot_tiempo(df, dir_fig)
        print(f"  [figura] fig1_boxplot_tiempo.png -> {dir_fig}")
        fig2_tasa_error(res_error, dir_fig)
        print(f"  [figura] fig2_tasa_error.png -> {dir_fig}")
        fig3_matriz_confusion(matriz, dir_fig)
        print(f"  [figura] fig3_matriz_confusion_sistema.png -> {dir_fig}")
        fig4_aceptacion_ia(tabla_acep, dir_fig)
        print(f"  [figura] fig4_aceptacion_ia.png -> {dir_fig}")
        if tabla_sus is not None:
            fig5_sus(tabla_sus, dir_fig)
            print(f"  [figura] fig5_sus.png -> {dir_fig}")

    # Informe resumen en Markdown
    lineas = [
        "# Informe resumen del benchmark",
        "",
        f"- Datos analizados: `{args.datos}` ({len(df)} mediciones).",
        f"- Tiempo: {res_tiempo['metodo']}, diferencia media "
        f"{res_tiempo['media_dif_min']} min (IC95 {res_tiempo['ic95_dif_min']}), "
        f"p={res_tiempo['p']:.4f} -> {res_tiempo['significancia']}.",
        f"- Tasa de error: control {res_error['tasa_error_control']} vs "
        f"tratamiento {res_error['tasa_error_tratamiento']} "
        f"(McNemar p={res_error.get('p')} -> {res_error['significancia']}).",
        f"- Kappa Fleiss: control "
        f"{tabla_kappa.iloc[0]['kappa']} / tratamiento "
        f"{tabla_kappa.iloc[1]['kappa']}.",
        f"- Exactitud del sistema vs oro: {metricas.iloc[-1]['precision']}.",
        f"- Aceptacion IA global: "
        f"{tabla_acep[tabla_acep['examinador']=='TOTAL']['tasa_aceptacion'].iloc[0]}.",
        f"- Sensibilidad: examinador excluido "
        f"{tabla_sens.attrs.get('examinador_excluido', 'n/d')}; cambios de "
        f"conclusion: "
        f"{(tabla_sens['cambia_conclusion']=='SI').sum()} de {len(tabla_sens)}.",
        "",
        "Ver tablas y figuras en las carpetas `tablas/` y `figuras/`.",
    ]
    (salida / "informe_resumen.md").write_text("\n".join(lineas), encoding="utf-8")
    print(f"\n[informe] {salida / 'informe_resumen.md'}")
    print("[fin] analisis completado.")


if __name__ == "__main__":
    main()
