# SDIS · Paxos de decisión única con proponentes en competencia

Grupo 9: Duarte Comesaña Comesaña y Pedro Guerra Pequeno.
Máster en Ingeniería de Telecomunicación · Sistemas Distribuidos 2026/27.

Evaluamos experimentalmente **Paxos de decisión única** (una instancia de consenso por ejecución) usando una implementación ya existente, sin modificar la lógica de prepare/accept.

## Implementación reutilizada

- **gdub/python-paxos**, https://github.com/gdub/python-paxos, commit `8580edc` (29-07-2012), licencia MIT (`third_party/python-paxos/LICENSE.txt`). Es la implementación que sugiere el enunciado.
- Cada rol (proponente, aceptador, aprendiz) es un proceso del sistema operativo. Los mensajes viajan por colas de `multiprocessing` a través de un `Mailbox` central, con entrega fiable.
- Cada proponente usa números de propuesta disjuntos: empieza en su PID y suma el número de proponentes.
- Usamos pesos iguales en todos los aceptadores, que es el Paxos clásico. El repositorio también permite pesos para estudiar Paxos ponderado.
- El código vendorizado en `third_party/python-paxos/` está **sin cambios**.

## Qué añadimos nosotros (`experiment/`)

| Fichero | Para qué sirve |
| --- | --- |
| `instrumented.py` | `DelayedLoggingMailbox` (subclase del `Mailbox` original): entrega cada mensaje tras un retardo fijo más un *jitter* con semilla, y registra cada mensaje del protocolo al enviarlo y al entregarlo. `TimedLearner` (subclase de `Learner`) anota el instante en que aprende el valor. |
| `single_run.py` | Ejecuta una instancia de consenso y devuelve una línea JSON con tiempo, mensajes, valores elegidos y la comprobación de seguridad. Con `--timeline` escribe la traza legible de mensajes. |
| `run_experiments.py` | Runner automático: 3 configuraciones × 10 semillas. Genera CSV, tabla y gráfico. |

## Cómo repetir los experimentos

Requisitos: Python 3.9 o superior (probado con 3.13 en Linux) y `matplotlib`.

```bash
pip install -r requirements.txt
python experiment/run_experiments.py --runs 10     # tarda unos 50 s
python experiment/run_experiments.py --plot-only   # rehace tabla y gráfico desde results/runs.json
# Una ejecución suelta, con traza de mensajes:
python experiment/single_run.py --acceptors 3 --proposers 2 --seed 6 --timeline traza.txt
```

En Linux y macOS se usa `fork` para crear los procesos. En Windows no está probado.

## Configuraciones

| Configuración | Aceptadores | Proponentes | Aprendices |
| --- | --- | --- | --- |
| Baseline | 3 | 1 | 1 |
| Escenario 1 | 5 | 1 | 1 |
| Escenario 2 | 3 | 2 | 1 |

Ajustes comunes a todas las configuraciones:

- Retardo de red de 10 ms más U(0, 2) ms por mensaje.
- `message_timeout` de 0,2 s, que el simulador solo usa para detectar el final de la ejecución.
- Semillas 1 a 10.
- En el escenario 2, P0 recibe su petición en t = 0 y P1 en t ~ U(0, 30) ms, sacado de la semilla. Las dos rondas se solapan.

## Cómo se mide

- **Tiempo de decisión**: es tiempo **real** de reloj (`time.time()`), no simulado. Va desde la primera petición del cliente hasta que el primer aprendiz registra el valor, es decir, cuando ve una mayoría de `accepted` con el mismo número de propuesta.
- **Mensajes**: mensajes del protocolo **enviados**: `prepare`, `promise`, `accept` y `accepted` (este último va al proponente y a cada aprendiz). No cuentan los mensajes de control del simulador (configuración inicial y `quit`). Como la red es fiable, enviados = entregados (`msgs_delivered` en el CSV).
- **Corrección (safety)**: en cada ejecución se reconstruye, a partir de los `accepted`, qué pares (número, valor) aceptó una mayoría. Esos son los valores **elegidos**. La comprobación pasa si como mucho hay un valor elegido y coincide con lo que aprendieron los aprendices.

## Resultados (`results/`)

| Configuración | Aceptadores | Proponentes | Ejecuciones | Mensajes (media ± desv.) | Mín–máx | Teoría 1 proponente | Tiempo de decisión ms (media ± desv.) | Seguridad OK |
|---|---|---|---|---|---|---|---|---|
| Baseline | 3 | 1 | 10 | 15 ± 0.0 | 15–15 | 15 | 50.9 ± 1.6 | 10/10 |
| Escenario 1 | 5 | 1 | 10 | 25 ± 0.0 | 25–25 | 25 | 50.8 ± 0.7 | 10/10 |
| Escenario 2 | 3 | 2 | 10 | 24.8 ± 1.9 | 24–30 | 15 | 61.0 ± 6.4 | 10/10 |

![comparación](results/comparison.png)

Ficheros generados:

- `runs.csv` y `runs.json`: una fila por ejecución, con los mensajes desglosados por tipo.
- `summary.csv` y `summary.md`: la tabla de resumen.
- `comparison.png`: el gráfico de comparación.
- `traces/`: la salida original del simulador para cada ejecución.
- `examples/`: trazas legibles del baseline (semilla 1) y del escenario 2 (semilla 6). En esta última P1 pide `v1` pero acaba proponiendo `v0`, porque un aceptador ya lo había aceptado.

Los tiempos exactos varían algo entre máquinas, porque son tiempo real. Los mensajes con un proponente son deterministas.

## Informe

`report/paxos_informe.tex` (fuente LaTeX) y `report/paxos_informe.pdf`. Las figuras se regeneran con `python experiment/make_figures.py`.

## Uso de IA generativa

Un asistente de IA (Claude) ayudó a revisar el código creado, buscar información y a redactar el informe y las diapositivas; el grupo eligió la hipótesis, creó el código y analizó los resultados para su posterior interpretación.