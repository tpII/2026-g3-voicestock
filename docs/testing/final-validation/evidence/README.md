# Evidencia

El [informe](../informe.md) enlaza estos archivos. No repite sus cifras.

- [EX-FV-02-20261203-01-sqlite.md](EX-FV-02-20261203-01-sqlite.md) — salida de la consulta SQLite aportada por el operador para FV-02. No es una consulta ejecutada al escribir el registro.
- [EX-FV-03-20261204-01-http-sqlite.md](EX-FV-03-20261204-01-http-sqlite.md) — HTTP y SQLite aportados por el operador para FV-03. No son consultas ejecutadas al escribir el registro.
- [EX-FV-04-20261204-01-sqlite.md](EX-FV-04-20261204-01-sqlite.md) — SQLite aportado por el operador para FV-04. No es una consulta ejecutada al escribir el registro.
- [EX-FV-05-20261204-01-http-sqlite.md](EX-FV-05-20261204-01-http-sqlite.md) — HTTP, cierre del proceso y SQLite aportados por el operador para FV-05. No son consultas ejecutadas al escribir el registro.

## Qué puede commitearse

- Transcripciones cortas de comandos, sin secretos.
- Consultas SQL o respuestas HTTP citadas por una ejecución.
- Líneas SHA-256 de archivos que quedan fuera del repositorio.
- Una captura de la tarjeta pendiente, del stock en Catálogo o de la tabla de
  movimientos, cuando no muestra credenciales ni la frase de la red.

## Qué queda fuera de Git

- WAV y cualquier otro audio.
- Video del operador o de la pantalla.
- Capturas de paquetes.
- Registros sin recortar.
- Claves, tokens y la frase de la red VoiceStock.

El registro de ejecución guarda el URI externo y el SHA-256. El archivo
externo lleva el id de evidencia.

```bash
sha256sum path/to/file
```

Una copia posterior que no coincide con el hash es una referencia rota. Una
repetición es una ejecución con otro id.
