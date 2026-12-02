#!/usr/bin/env python3
"""Descarga una playlist completa de YouTube Music con su metadata.

Requisitos:
    pip install -U yt-dlp mutagen
    ffmpeg en el PATH  (winget install Gyan.FFmpeg)

Uso:
    python ytmusic_playlist_download.py "https://music.youtube.com/playlist?list=PLxxxx"
    python ytmusic_playlist_download.py URL -o "D:/Musica/MiPlaylist" -f mp3
    python ytmusic_playlist_download.py URL --cookies-from-browser chrome   # playlists privadas
"""

import argparse
import csv
import json
import sys
from pathlib import Path

try:
    from yt_dlp import YoutubeDL
except ImportError:
    sys.exit("Falta yt-dlp. Instala con:  pip install -U yt-dlp mutagen")

# Columnas que se exportan al CSV/JSON resumen.
META_FIELDS = [
    "playlist_index",
    "id",
    "title",
    "track",
    "artist",
    "album",
    "album_artist",
    "release_year",
    "genre",
    "duration",
    "duration_string",
    "view_count",
    "uploader",
    "channel",
    "webpage_url",
    "thumbnail",
    "filepath",
]


def meta_dir(args: argparse.Namespace) -> Path:
    """Subcarpeta para metadata y registro, para que el destino tenga solo audios."""
    return Path(args.output) / "_meta"


def build_opts(args: argparse.Namespace) -> dict:
    outdir = Path(args.output)
    opts = {
        # Preferimos el m4a nativo de YouTube (AAC) para que ffmpeg solo remuxee
        # y no haya recodificacion con perdida. Si no existe, cae a opus.
        "format": "bestaudio[ext=m4a]/bestaudio/best",
        "outtmpl": str(outdir / "%(playlist_index)03d - %(title)s.%(ext)s"),
        "paths": {"home": str(outdir)},
        "ignoreerrors": True,          # una pista caída no aborta la playlist
        "windowsfilenames": True,
        "writethumbnail": True,        # necesario para embeber la portada
        "allow_playlist_files": False,  # evita la miniatura suelta de la playlist
        "download_archive": str(meta_dir(args) / "descargadas.txt"),  # permite reanudar
        "retries": 5,
        "concurrent_fragment_downloads": 4,
        "quiet": False,
        "no_warnings": False,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": args.format,
                "preferredquality": args.quality,
            },
            {
                "key": "FFmpegMetadata",
                "add_metadata": True,
                "add_chapters": False,
            },
            {
                "key": "EmbedThumbnail",
                "already_have_thumbnail": False,
            },
        ],
    }

    if args.items:
        opts["playlist_items"] = args.items
    if args.cookies_from_browser:
        opts["cookiesfrombrowser"] = (args.cookies_from_browser,)
    if args.cookies:
        opts["cookiefile"] = args.cookies
    if args.ffmpeg_location:
        opts["ffmpeg_location"] = args.ffmpeg_location

    return opts


def flatten(entry: dict) -> dict:
    """Aplana una entrada de yt-dlp a las columnas de META_FIELDS."""
    row = {k: entry.get(k) for k in META_FIELDS}

    # Ruta final del archivo ya convertido.
    downloads = entry.get("requested_downloads") or []
    if downloads:
        row["filepath"] = downloads[0].get("filepath")

    # YouTube Music suele traer track/artist/album; si no, caemos al título.
    row["track"] = row["track"] or entry.get("title")
    row["artist"] = row["artist"] or entry.get("uploader") or entry.get("channel")
    return row


def main() -> int:
    p = argparse.ArgumentParser(description="Descarga una playlist de YouTube Music con metadata.")
    p.add_argument("url", help="URL de la playlist (music.youtube.com o youtube.com)")
    p.add_argument("-o", "--output", default="./descargas", help="Carpeta destino (default: ./descargas)")
    p.add_argument("-f", "--format", default="m4a", choices=["m4a", "mp3", "opus", "flac", "wav"],
                   help="Codec de audio de salida (default: m4a)")
    p.add_argument("-q", "--quality", default="0", help="Calidad para el codec, 0 = mejor (default: 0)")
    p.add_argument("--items", help='Subconjunto de pistas, ej. "1-10" o "3,7,12"')
    p.add_argument("--cookies-from-browser", metavar="BROWSER",
                   help="chrome, edge, firefox, brave... para playlists privadas o de tu biblioteca")
    p.add_argument("--cookies", metavar="FILE", help="Archivo cookies.txt como alternativa")
    p.add_argument("--ffmpeg-location", metavar="PATH",
                   help="Carpeta o ruta de ffmpeg si no esta en el PATH")
    p.add_argument("--reset", action="store_true",
                   help="Borra el registro de descargas para volver a bajar toda la playlist")
    p.add_argument("--metadata-only", action="store_true",
                   help="Solo extrae y exporta la metadata, sin descargar audio")
    args = p.parse_args()

    outdir = Path(args.output)
    outdir.mkdir(parents=True, exist_ok=True)

    metadir = meta_dir(args)
    metadir.mkdir(parents=True, exist_ok=True)

    if args.reset:
        archivo = metadir / "descargadas.txt"
        if archivo.exists():
            archivo.unlink()
            print(f"Registro de descargas borrado: {archivo}")

    opts = build_opts(args)
    if args.metadata_only:
        opts["skip_download"] = True
        opts["writethumbnail"] = False
        opts["postprocessors"] = []
        opts.pop("download_archive", None)

    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(args.url, download=not args.metadata_only)

    if not info:
        print("No se pudo obtener informacion de la playlist.", file=sys.stderr)
        return 1

    entries = [e for e in (info.get("entries") or [info]) if e]
    rows = [flatten(e) for e in entries]

    playlist_name = info.get("title") or "playlist"
    json_path = metadir / "metadata.json"
    csv_path = metadir / "metadata.csv"

    json_path.write_text(
        json.dumps(
            {
                "playlist": playlist_name,
                "playlist_url": info.get("webpage_url") or args.url,
                "playlist_uploader": info.get("uploader"),
                "count": len(rows),
                "tracks": rows,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=META_FIELDS)
        w.writeheader()
        w.writerows(rows)

    fallidas = sum(1 for r in rows if not args.metadata_only and not r["filepath"])
    print(f"\nPlaylist: {playlist_name}")
    print(f"Pistas procesadas: {len(rows)}" + (f"  (sin archivo: {fallidas})" if fallidas else ""))
    print(f"Metadata: {json_path}")
    print(f"          {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
