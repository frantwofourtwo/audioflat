"""AudioDesk - Herramienta de igualación automática de niveles de audio.

Arquitectura por capas:
    core/            -> Clases de datos centrales (AudioFile, Segment, Project)
    ffmpeg_backend/  -> Encapsula por completo FFmpeg (AudioDecoder, Exporter)
    analysis/        -> Análisis de la señal (AudioAnalyzer, SegmentDetector, ClusterEngine)
    processing/       -> Cálculo y aplicación de ganancia (GainCalculator, GainProcessor)
    controller/      -> AppController: único punto de contacto entre la GUI y el resto
    gui/             -> Interfaz gráfica (nunca llama a FFmpeg directamente)
    utils/           -> Configuración, logging e hilos de ejecución
"""

__version__ = "0.1.0-beta"
