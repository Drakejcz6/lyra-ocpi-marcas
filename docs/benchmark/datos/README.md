# datos/ — Política de anonimización y manejo de datos

## Qué vive aquí

| Archivo | Contenido |
|---|---|
| `datos_ejemplo.csv` | 36 mediciones **ficticias** (3 examinadores × 6 expedientes × 2 condiciones) para validar el script |
| `gold_ejemplo.csv`, `sus_ejemplo.csv`, `tlx_ejemplo.csv` | ejemplos **ficticios** del gold standard, SUS y NASA-TLX |
| `gold_standard.csv` | *(a crear en D1)* gold standard real anonimizado |
| `datos_benchmark.csv`, `sus.csv`, `tlx.csv` | *(a crear en D4)* datos reales anonimizados |

## Reglas de anonimización (OBLIGATORIAS)

1. **Nunca** incluir: nombres de examinadores, solicitantes o representantes;
   números de expedientes reales; números de identidad; teléfonos; correos;
   direcciones; imágenes de logotipos con información identificable.
2. Identificadores usados en los CSV:
   - Examinadores: `E1`, `E2`, `E3` (correspondencia real solo en el
     cuaderno de campo físico, que NO se digitaliza en el repo).
   - Expedientes: `EXP-001`, `EXP-002`, ... (correlativos de la muestra).
   - Seniors del gold standard: `S1`, `S2` (`S3` = adjudicador).
3. Solo se conservan las variables del esquema del análisis: experiencia en
   años (agrupada si fuera necesario), clase Niza, tipo de signo, tiempos,
   dictámenes y aceptación IA.
4. Los CSV del repo se somete una revisión visual antes de cada commit
   (sin cabeceras con nombres, sin metadatos de la BD original).
5. El cuaderno de campo con la correspondencia código↔persona se destruye
   al finalizar la defensa (o se archiva según la política institucional de
   la OCPI — TODO(P0) confirmar con el tutor).

## Esquema del CSV principal (`datos_benchmark.csv`)

```
examinador,expediente,condicion,tiempo_seg,dictamen_sistema,dictamen_referencia,aceptada_ia,experiencia_anios,clase_niza,tipo_signo
```

- `condicion`: `control` | `tratamiento`
- `dictamen_*`: valores de la taxonomía de dictamen (por defecto
  `concesion | objecion | denegacion` — ajustar `CATEGORIAS_DICTAMEN` del
  script a la taxonomía real de OCPI)
- `aceptada_ia`: `si` | `no` (vacío en control)
- Una fila por examinador × expediente × condición.

## Si necesitas compartir datos con el tutor

Compartir solo los CSV anonimizados de esta carpeta (o los resúmenes de
`resultados/`), nunca el cuaderno de campo.
