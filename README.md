# AudioDesk (beta v0.1.0)

Igualador automático de niveles de audio entre interlocutores/fuentes sonoras,
construido en capas sobre FFmpeg (a través de PyAV) y una interfaz gráfica en
PySide6 (Qt6).

> **Estado**: primera versión beta, totalmente funcional. El pipeline
> completo (abrir → analizar → detectar segmentos → agrupar interlocutores →
> calcular ganancia → aplicar con fundidos → exportar) ha sido probado de
> extremo a extremo, tanto por línea de comandos como desde la GUI.

## 1. Instalación

Requiere **Python 3.10+**.

```bash
python3 -m venv .venv
source .venv/bin/activate        # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

No hace falta instalar FFmpeg por separado: el paquete `av` (PyAV) incluye
sus propios binarios de FFmpeg.

Si `sounddevice` no encuentra PortAudio en tu sistema, la aplicación sigue
funcionando con normalidad; simplemente los botones de reproducción quedan
deshabilitados con un aviso.

## 2. Ejecutar la aplicación

```bash
python3 main.py
```

## 3. Flujo de trabajo típico

1. **Archivo → Abrir…** y selecciona tu grabación (WAV, MP3, OGG, FLAC,
   M4A, AAC, WMA, OPUS… cualquier formato que soporte FFmpeg).
2. Ajusta los parámetros del panel izquierdo si lo necesitas (umbral de
   volumen, duración mínima de segmento, número de interlocutores,
   estrategia de corrección, RMS objetivo, etc.).
3. Pulsa **Analizar**. Verás la forma de onda coloreada por interlocutor,
   la lista de segmentos detectados y las estadísticas por interlocutor.
4. Si cambias parámetros, pulsa **Recalcular**.
5. Pulsa **Aplicar correcciones** para generar el audio corregido con
   fundidos suaves entre segmentos.
6. Usa **▶ Reproducir original** / **▶ Reproducir corregido** para
   comparar, o haz clic en cualquier fila de la lista de segmentos para
   escuchar solo ese fragmento (la forma de onda se desplaza y lo resalta
   automáticamente).
7. Si no te convence, **Cancelar** restaura el audio original sin perder
   el análisis.
8. **Guardar** (o **Archivo → Exportar…**) para escribir el resultado en
   WAV, MP3, OGG o FLAC.

**Deshacer / Rehacer** (Ctrl+Z / Ctrl+Shift+Z) funciona sobre los
segmentos y la configuración, por si quieres volver a un estado anterior
del análisis.

## 4. Arquitectura por capas

```
main.py                     Punto de entrada
audiodesk/
  settings.py                Settings: todos los parámetros configurables
  core/
    audio_file.py             AudioFile: abrir/cerrar/leer/guardar (sin análisis)
    segment.py                Segment: fragmento detectado (inicio, fin, RMS, speaker, ganancia)
    project.py                Project: estado de sesión + undo/redo
  ffmpeg_backend/              ← ÚNICA capa que conoce FFmpeg (vía PyAV)
    audio_decoder.py           AudioDecoder: libavformat + libavcodec + libswresample -> PCM interno
    exporter.py                Exporter: codifica y guarda en WAV/MP3/OGG/FLAC
  analysis/
    audio_analyzer.py          AudioAnalyzer: RMS/energía/centroide espectral/MFCC por ventanas
    segment_detector.py        SegmentDetector: localiza segmentos (algoritmo RMS, sustituible)
    cluster_engine.py          ClusterEngine: agrupa segmentos en interlocutores (k-means, sustituible)
  processing/
    gain_calculator.py         GainCalculator: ganancia necesaria por segmento (4 estrategias)
    gain_processor.py          GainProcessor: aplica la ganancia con fundidos suaves
  controller/
    app_controller.py          AppController: ÚNICO punto de contacto entre la GUI y el resto
  gui/                         ← La GUI JAMÁS llama a FFmpeg ni a las clases de análisis directamente
    main_window.py             Ventana principal, menús, flujo de la app
    waveform_widget.py         Forma de onda interactiva (zoom, selección, resaltado de segmentos)
    params_panel.py            Panel de parámetros de análisis/corrección
    results_panel.py           Panel de estadísticas por interlocutor
    segments_panel.py          Lista de segmentos detectados
    playback_controller.py     Reproducción (sounddevice), opcional
  utils/
    logging_utils.py           Configuración de logging
    threading_utils.py         WorkerThread: ejecuta operaciones largas sin bloquear la GUI
tests/
  test_pipeline.py             Pruebas automáticas del análisis y la corrección de ganancia
```

La GUI solo interactúa con `AppController`. Si en el futuro cambias FFmpeg
por otra biblioteca, o sustituyes el algoritmo de detección/clustering por
uno basado en IA (diarización de voz), solo tienes que tocar los archivos
de `ffmpeg_backend/` o `analysis/` — nada en `gui/` cambia.

## 5. Puntos de extensión ya previstos

- **Detección de segmentos más avanzada**: sustituye `SegmentDetector` por
  una implementación basada en análisis espectral más fino, manteniendo el
  método `detect(features) -> List[Segment]`.
- **Clustering más avanzado / diarización con IA**: sustituye
  `ClusterEngine`, manteniendo el método `cluster(segments) -> None`
  (asigna `speaker_id` in-place).
- **MFCC**: ya implementado (banco de filtros mel + DCT, sin dependencias
  externas); actívalo con la casilla "Usar MFCC" en el panel de parámetros
  para clustering más robusto en grabaciones ruidosas.
- **Filtros FFmpeg (libavfilter)**: si en el futuro quieres aplicar
  ganancia u otros efectos usando filtros internos de FFmpeg en vez de
  numpy, ese código iría en `ffmpeg_backend/`, sin tocar `processing/` ni
  la GUI (bastaría con adaptar `GainProcessor` para delegar en un nuevo
  `FFmpegFilterChain`).

## 6. Pruebas automáticas

```bash
python3 -m pytest tests/ -v
```

Las pruebas cubren: análisis por ventanas, detección de segmentos,
clustering de interlocutores, las 4 estrategias de ganancia (incluyendo el
recorte a la ganancia máxima/mínima permitida) y que la corrección de
ganancia efectivamente iguala los niveles entre interlocutores.

## 7. Limitaciones conocidas de esta beta

- El widget de forma de onda recalcula la envolvente en Python puro; para
  archivos muy largos (>1h) puede notarse cierta latencia al hacer zoom.
- El historial de deshacer/rehacer guarda copias de los segmentos y la
  configuración, pero no del audio decodificado completo (por memoria);
  "Cancelar proceso" siempre puede recuperar el audio original decodificado.
- El clustering usa k-means simple sobre RMS + centroide espectral (+ MFCC
  opcional). Para grabaciones con más de 2-3 fuentes muy similares entre sí,
  un modelo de diarización dedicado dará mejores resultados (ver "Puntos de
  extensión").
