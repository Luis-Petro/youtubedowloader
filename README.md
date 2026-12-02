<div align="center">

# 🎵 Descargador de YouTube Music

**Baja playlists completas de YouTube Music con sus tags y portadas, y escúchalas desde una interfaz web local.**

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![yt-dlp](https://img.shields.io/badge/powered%20by-yt--dlp-FF0000?logo=youtube&logoColor=white)](https://github.com/yt-dlp/yt-dlp)
[![FFmpeg](https://img.shields.io/badge/FFmpeg-requerido-007808?logo=ffmpeg&logoColor=white)](https://ffmpeg.org/)
[![License: MIT](https://img.shields.io/badge/licencia-MIT-yellow.svg)](LICENSE)
[![Sin dependencias web](https://img.shields.io/badge/frontend-HTML%20%2B%20JS%20puro-orange)](index.html)

</div>

---

Pegas la URL de una playlist, eliges carpeta y formato, y en unos minutos tienes cada canción con
**título, artista, álbum, año y portada** embebidos en el archivo. Desde la misma página navegas tu
biblioteca y la reproduces con un player que muestra las carátulas.

Todo corre en `127.0.0.1`: **nada sale de tu máquina** salvo las descargas desde YouTube.

## ✨ Qué hace

- 📥 **Playlists completas** de `music.youtube.com` o `youtube.com`, o solo un rango de pistas (`1-20`, `3,7,12`).
- 🏷️ **Metadata de verdad**: título, artista, álbum y año se escriben como tags del archivo, con la portada embebida.
- 🎧 **Sin pérdida extra**: el formato por defecto es el `m4a` (AAC) nativo de YouTube, que solo se remuxea, sin recodificar. También `mp3`, `opus`, `flac` y `wav`.
- 🔁 **Reanudable**: lleva un registro de lo ya descargado; si se corta, vuelves a lanzarlo y sigue donde iba.
- 🔒 **Playlists privadas** o de tu biblioteca, con las cookies de tu navegador (Chrome, Edge, Firefox, Brave, Opera).
- 📊 **Exporta la metadata** de la playlist a `JSON` y `CSV`, incluso sin bajar el audio.
- 🖥️ **Interfaz web local** con log en vivo, barra de progreso, selector de carpeta nativo y botón para detener.
- ▶️ **Reproductor integrado**: biblioteca con miniaturas, pista anterior/siguiente, saltos dentro de la canción e integración con los controles multimedia del sistema.
- 🌗 **Modo claro y oscuro** según tu sistema.

## 🚀 Cómo usarlo

### Windows: un doble clic

1. **[Descarga el ZIP](https://github.com/Luis-Petro/youtubedowloader/archive/refs/heads/main.zip)** y descomprímelo donde quieras.
2. Haz doble clic en **`Descargador.bat`**.
3. Pega la URL de tu playlist y pulsa **Descargar**.

Eso es todo. La primera vez el `.bat` instala lo que falte y tarda un par de minutos; las siguientes
arranca en segundos:

| Si falta… | El `.bat`… |
|---|---|
| **Python 3.10+** | lo instala con `winget`, solo para tu usuario |
| **yt-dlp y mutagen** | los instala en un entorno propio (`.venv`) dentro de la carpeta, sin tocar tu Python |
| **FFmpeg** | lo instala con `winget` |

Además, en cada arranque actualiza `yt-dlp`, que es lo que deja de funcionar cuando YouTube cambia.

Para cerrarlo: cierra la ventana negra o pulsa **Detener servidor** en la página.

> ℹ️ Necesita `winget`, que viene con Windows 10 y 11. Si no lo tienes, instala
> [App Installer](https://apps.microsoft.com/detail/9NBLGGH4NNS1) desde Microsoft Store.

### macOS y Linux

Instala FFmpeg (`brew install ffmpeg` o `sudo apt install ffmpeg`) y Python 3.10+, y luego:

```bash
git clone https://github.com/Luis-Petro/youtubedowloader.git
cd youtubedowloader
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python server.py                       # abre http://127.0.0.1:8765
```

`server.py` acepta `--port 9000` para usar otro puerto y `--no-browser` para no abrir el navegador.

## ⌨️ Desde la terminal

El motor es un script independiente; la interfaz web solo lo envuelve. Puedes usarlo directamente:

```bash
# Playlist pública, m4a en ./descargas
python ytmusic_playlist_download.py "https://music.youtube.com/playlist?list=PLxxxx"

# mp3 en otra carpeta
python ytmusic_playlist_download.py URL -o "D:/Musica/MiPlaylist" -f mp3

# Playlist privada, con las cookies de Chrome
python ytmusic_playlist_download.py URL --cookies-from-browser chrome

# Solo las pistas 1 a 10
python ytmusic_playlist_download.py URL --items 1-10

# Solo la metadata (JSON y CSV), sin bajar audio
python ytmusic_playlist_download.py URL --metadata-only
```

<details>
<summary><b>Todas las opciones</b></summary>

| Opción | Descripción | Por defecto |
|---|---|---|
| `url` | URL de la playlist (`music.youtube.com` o `youtube.com`) | — |
| `-o`, `--output` | Carpeta destino | `./descargas` |
| `-f`, `--format` | `m4a`, `mp3`, `opus`, `flac` o `wav` | `m4a` |
| `-q`, `--quality` | Calidad del codec; `0` es la mejor | `0` |
| `--items` | Subconjunto de pistas: `1-10` o `3,7,12` | todas |
| `--cookies-from-browser` | `chrome`, `edge`, `firefox`, `brave`… | — |
| `--cookies` | Archivo `cookies.txt` como alternativa | — |
| `--ffmpeg-location` | Carpeta o ruta de FFmpeg si no está en el `PATH` | — |
| `--reset` | Borra el registro y vuelve a bajar toda la playlist | — |
| `--metadata-only` | Solo exporta la metadata | — |

</details>

## 📁 Qué queda en disco

```text
Music/Playlists/
├── 001 - Primera canción.m4a      ← audio con tags y portada embebidos
├── 002 - Segunda canción.m4a
├── …
└── _meta/
    ├── metadata.json              ← playlist + una entrada por pista
    ├── metadata.csv               ← lo mismo, para Excel (UTF-8 con BOM)
    └── descargadas.txt            ← registro para reanudar
```

La carpeta por defecto es `~/Music/Playlists`; la cambias desde la interfaz o con `-o`.

## 🧩 Cómo está hecho

```mermaid
flowchart LR
    B["🌐 Navegador<br/>index.html"] -- "fetch /api/*" --> S["🐍 server.py<br/>127.0.0.1:8765"]
    S -- subprocess --> D["⬇️ ytmusic_playlist_download.py"]
    D -- yt-dlp --> Y[("YouTube Music")]
    D -- FFmpeg --> F["🎵 Audios con tags<br/>y portada"]
    S -- "mutagen / FFmpeg" --> F
```

| Archivo | Rol |
|---|---|
| [`ytmusic_playlist_download.py`](ytmusic_playlist_download.py) | El motor: `yt-dlp` + postprocesado de FFmpeg (audio, metadata, portada) y export a JSON/CSV |
| [`server.py`](server.py) | Servidor HTTP solo con la librería estándar: lanza descargas, lee la biblioteca y sirve audio y portadas |
| [`index.html`](index.html) | La interfaz completa en un solo archivo, sin frameworks ni build |
| [`Descargador.bat`](Descargador.bat) | Lanzador de doble clic para Windows |

<details>
<summary><b>API local</b> (por si quieres construir otra interfaz encima)</summary>

| Método | Ruta | Qué hace |
|---|---|---|
| `GET` | `/api/status` | FFmpeg detectado, versión de Python y carpeta por defecto |
| `POST` | `/api/download` | Lanza una descarga: `{url, output, format, cookies, items, reset, metadata_only}` → `{job}` |
| `GET` | `/api/job?id=&from=` | Log incremental del trabajo y si ya terminó |
| `POST` | `/api/cancel` | Detiene una descarga: `{job}` |
| `GET` | `/api/library?dir=` | Audios de la carpeta con sus tags |
| `GET` | `/api/audio?dir=&f=` | Sirve un audio, con soporte de `Range` |
| `GET` | `/api/cover?dir=&f=&size=` | Portada embebida, opcionalmente reducida |
| `POST` | `/api/browse` | Abre el diálogo nativo para elegir carpeta |
| `GET` | `/api/reveal?dir=` | Abre la carpeta en el explorador (Windows) |
| `POST` | `/api/shutdown` | Detiene el servidor |

El servidor solo escucha en `127.0.0.1`, y las rutas de audio y portada no dejan salir de la carpeta
elegida ni servir archivos que no sean de audio.

</details>

## 🛠️ Problemas frecuentes

<details>
<summary><b>Las canciones salen sin portada ni tags</b></summary>

Falta FFmpeg, y la tarjeta de estado de la página lo marca en rojo. En Windows, cierra y vuelve a
abrir `Descargador.bat`, que lo instala; en macOS y Linux, instálalo con `brew` o `apt` y recarga.
</details>

<details>
<summary><b>"This playlist is private" o la playlist sale vacía</b></summary>

Elige en **Cookies del navegador** el navegador donde tienes la sesión de YouTube iniciada. En
Chrome y Edge puede hacer falta cerrar el navegador antes, porque bloquean su base de cookies
mientras están abiertos.
</details>

<details>
<summary><b>Quiero volver a bajar canciones que ya había descargado</b></summary>

Marca **Volver a bajar todo** (o usa `--reset`). El registro de `_meta/descargadas.txt` hace que
las ya bajadas se salten.
</details>

<details>
<summary><b>Empezó a fallar de un día para otro</b></summary>

YouTube cambia a menudo y `yt-dlp` se actualiza para seguirle el paso. En Windows basta con cerrar y
volver a abrir `Descargador.bat`, que lo actualiza solo. En macOS y Linux:

```bash
source .venv/bin/activate && pip install -U yt-dlp
```
</details>

## 🤝 Contribuir

¡Las contribuciones son bienvenidas! Abre un *issue* para reportar un fallo o proponer una idea, o
manda un *pull request*:

1. Haz un fork y crea una rama: `git checkout -b mi-mejora`
2. Mantén la filosofía del proyecto: **librería estándar en el servidor y HTML/JS puro en la interfaz**, sin pasos de build.
3. Prueba tu cambio con una playlist real, desde la terminal y desde la interfaz.
4. Abre el PR contando qué cambia y por qué.

## ⚖️ Aviso legal

Esta herramienta es para uso personal y para contenido que tengas derecho a descargar. Respeta los
[Términos de Servicio de YouTube](https://www.youtube.com/t/terms) y los derechos de autor de los
artistas. Si te gusta la música, apoya a quien la hace. Los autores no se hacen responsables del uso
que se dé al software.

## 📄 Licencia

[MIT](LICENSE) © Luis Petro

<div align="center">
<sub>Hecho con ☕ sobre los hombros de <a href="https://github.com/yt-dlp/yt-dlp">yt-dlp</a>, <a href="https://ffmpeg.org/">FFmpeg</a> y <a href="https://github.com/quodlibet/mutagen">mutagen</a>.</sub>
</div>
