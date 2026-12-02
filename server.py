#!/usr/bin/env python3
"""Front local para ytmusic_playlist_download.py

Levanta un servidor en 127.0.0.1 que sirve index.html y expone el script
de descarga como API. Solo stdlib (mutagen opcional, para las portadas).

    Descargador.bat             -> lo mas simple, doble clic
    python server.py            -> abre http://127.0.0.1:8765
    python server.py --port 9000 --no-browser
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BASE = Path(__file__).resolve().parent
SCRIPT = BASE / "ytmusic_playlist_download.py"
DEFAULT_OUT = Path.home() / "Music" / "Playlists"

AUDIO_EXT = {".m4a", ".mp3", ".opus", ".flac", ".wav"}
MIME = {
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".wav": "audio/wav",
}
# Ruido que yt-dlp repite en cada pista y no aporta nada al log.
NOISE = ("No supported JavaScript runtime could be found",)

# Dialogo nativo de carpeta. Se corre en un proceso aparte porque tkinter
# necesita el hilo principal y aqui estamos dentro de un handler HTTP.
_BROWSE_CODE = """
import sys, tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
root.attributes('-topmost', True)
inicial = sys.argv[1] if len(sys.argv) > 1 else ''
print(filedialog.askdirectory(title='Elige la carpeta destino', initialdir=inicial) or '')
"""

_jobs = {}
_lock = threading.Lock()
_server = None


def find_ffmpeg() -> str | None:
    """Ubica la carpeta bin de ffmpeg: primero PATH, luego instalaciones de WinGet."""
    exe = shutil.which("ffmpeg")
    if exe:
        return str(Path(exe).parent)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        pkgs = Path(local) / "Microsoft" / "WinGet" / "Packages"
        if pkgs.is_dir():
            for cand in pkgs.glob("*FFmpeg*/**/bin/ffmpeg.exe"):
                return str(cand.parent)
    return None


# --------------------------------------------------------------------------
# Trabajos de descarga
# --------------------------------------------------------------------------


def _append(job_id: str, line: str) -> None:
    with _lock:
        _jobs[job_id]["lines"].append(line)


def run_job(job_id: str, cfg: dict) -> None:
    outdir = str(Path(cfg["output"]).expanduser())
    cmd = [sys.executable, "-u", str(SCRIPT), cfg["url"], "-o", outdir, "-f", cfg["format"]]

    ffmpeg = find_ffmpeg()
    if ffmpeg:
        cmd += ["--ffmpeg-location", ffmpeg]
    if cfg.get("cookies"):
        cmd += ["--cookies-from-browser", cfg["cookies"]]
    if cfg.get("items"):
        cmd += ["--items", cfg["items"]]
    if cfg.get("reset"):
        cmd.append("--reset")
    if cfg.get("metadata_only"):
        cmd.append("--metadata-only")

    _append(job_id, f"$ {' '.join(cmd)}")
    if not ffmpeg:
        _append(job_id, "WARNING: ffmpeg no encontrado. Sin el, no habra tags ni portada.")

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            cwd=str(BASE),
        )
    except OSError as exc:
        _append(job_id, f"ERROR: no se pudo lanzar el script: {exc}")
        with _lock:
            _jobs[job_id].update(done=True, rc=-1)
        return

    with _lock:
        _jobs[job_id]["proc"] = proc

    for line in proc.stdout:
        line = line.rstrip()
        if line and not any(n in line for n in NOISE):
            _append(job_id, line)

    rc = proc.wait()
    with _lock:
        cancelado = _jobs[job_id].get("cancelado")
        _jobs[job_id].update(done=True, rc=rc, proc=None)
    _append(job_id, "--- descarga detenida ---" if cancelado else f"--- proceso terminado (codigo {rc}) ---")


# --------------------------------------------------------------------------
# Biblioteca
# --------------------------------------------------------------------------


def read_tags(path: Path) -> dict:
    """Tags embebidos en el archivo. Es la fuente de verdad: no depende de
    metadata.json, que solo describe la ultima playlist descargada."""
    try:
        from mutagen import File as MutagenFile
    except ImportError:
        return {}
    try:
        audio = MutagenFile(path, easy=True)
    except Exception:  # mutagen lanza distintos errores segun el formato
        return {}
    if audio is None:
        return {}

    tags = audio.tags or {}

    def first(key: str) -> str:
        val = tags.get(key) or ""
        if isinstance(val, list):
            val = val[0] if val else ""
        return str(val)

    secs = int(getattr(audio.info, "length", 0) or 0)
    return {
        "track": first("title"),
        "artist": first("artist"),
        "album": first("album"),
        "year": first("date")[:4],
        "duration": f"{secs // 60}:{secs % 60:02d}" if secs else "",
    }


def list_tracks(outdir: Path) -> list[dict]:
    """Audios en disco. Tags leidos del archivo; metadata.json solo aporta la URL."""
    meta = {}
    mj = outdir / "_meta" / "metadata.json"
    if mj.is_file():
        try:
            data = json.loads(mj.read_text(encoding="utf-8"))
            for t in data.get("tracks", []):
                if t.get("filepath"):
                    meta[Path(t["filepath"]).stem] = t
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            pass

    rows = []
    for f in sorted(outdir.iterdir()):
        if not f.is_file() or f.suffix.lower() not in AUDIO_EXT:
            continue
        t = meta.get(f.stem, {})
        tags = read_tags(f)
        rows.append(
            {
                "file": f.name,
                "mb": round(f.stat().st_size / 1048576, 1),
                "track": tags.get("track") or t.get("track") or f.stem,
                "artist": tags.get("artist") or t.get("artist") or "",
                "album": tags.get("album") or t.get("album") or "",
                "year": tags.get("year") or t.get("release_year") or "",
                "duration": tags.get("duration") or t.get("duration_string") or "",
                "url": t.get("webpage_url") or "",
            }
        )
    return rows


def cover_bytes(path: Path) -> tuple[bytes, str] | tuple[None, None]:
    """Extrae la portada embebida. Soporta m4a/mp4, mp3 (APIC) y flac."""
    try:
        from mutagen import File as MutagenFile
        from mutagen.mp4 import MP4Cover
    except ImportError:
        return None, None

    try:
        audio = MutagenFile(path)
    except Exception:  # mutagen lanza varios tipos segun el formato
        return None, None
    if audio is None:
        return None, None

    tags = getattr(audio, "tags", None)

    # m4a / mp4
    if tags is not None and "covr" in tags:
        art = tags["covr"][0]
        fmt = getattr(art, "imageformat", None)
        return bytes(art), "image/png" if fmt == MP4Cover.FORMAT_PNG else "image/jpeg"

    # mp3 (ID3 APIC)
    if tags is not None and hasattr(tags, "getall"):
        apic = tags.getall("APIC")
        if apic:
            return apic[0].data, apic[0].mime or "image/jpeg"

    # flac
    pics = getattr(audio, "pictures", None)
    if pics:
        return pics[0].data, pics[0].mime or "image/jpeg"

    return None, None


def cover_scaled(path: Path, size: int) -> tuple[bytes, str] | tuple[None, None]:
    """Portada reducida via ffmpeg: 693 KB -> ~3 KB, para las miniaturas de la lista."""
    ffdir = find_ffmpeg()
    if not ffdir:
        return None, None
    exe = Path(ffdir) / ("ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    cmd = [
        str(exe), "-v", "error", "-i", str(path), "-an",
        "-vf", f"scale={size}:-2", "-frames:v", "1",
        "-f", "image2", "-vcodec", "mjpeg", "pipe:1",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=25)
    except (OSError, subprocess.TimeoutExpired):
        return None, None
    if res.returncode == 0 and res.stdout:
        return res.stdout, "image/jpeg"
    return None, None


def safe_audio(base: str, name: str) -> Path | None:
    """Evita salir de la carpeta destino y solo permite extensiones de audio."""
    try:
        root = Path(base).expanduser().resolve()
        target = (root / name).resolve()
    except OSError:
        return None
    if root not in target.parents:
        return None
    if target.suffix.lower() not in AUDIO_EXT or not target.is_file():
        return None
    return target


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(BASE), **kw)

    def log_message(self, fmt, *a):  # menos ruido en consola
        if "/api/job" not in self.path and "/api/cover" not in self.path:
            super().log_message(fmt, *a)

    def guess_type(self, path):
        ctype = super().guess_type(path)
        return "text/html; charset=utf-8" if ctype == "text/html" else ctype

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    # ---------- POST ----------

    def do_POST(self):
        route = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "JSON invalido"}, 400)

        if route == "/api/download":
            if not data.get("url"):
                return self._json({"error": "Falta la URL de la playlist"}, 400)
            cfg = {
                "url": data["url"].strip(),
                "format": data.get("format") or "m4a",
                "output": data.get("output") or str(DEFAULT_OUT),
                "cookies": data.get("cookies") or "",
                "items": data.get("items") or "",
                "reset": bool(data.get("reset")),
                "metadata_only": bool(data.get("metadata_only")),
            }
            with _lock:
                job_id = str(len(_jobs) + 1)
                _jobs[job_id] = {"lines": [], "done": False, "rc": None, "proc": None}
            threading.Thread(target=run_job, args=(job_id, cfg), daemon=True).start()
            return self._json({"job": job_id, "output": cfg["output"]})

        if route == "/api/cancel":
            job = _jobs.get(str(data.get("job")))
            proc = job and job.get("proc")
            if proc:
                job["cancelado"] = True
                proc.terminate()
                return self._json({"ok": True})
            return self._json({"ok": False, "error": "La descarga ya termino"}, 409)

        if route == "/api/browse":
            inicial = str(Path(data.get("dir") or str(DEFAULT_OUT)).expanduser())
            try:
                res = subprocess.run(
                    [sys.executable, "-c", _BROWSE_CODE, inicial],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                return self._json({"error": f"No se pudo abrir el dialogo: {exc}"}, 500)
            elegida = res.stdout.strip().splitlines()[-1] if res.stdout.strip() else ""
            if not elegida:
                return self._json({"cancelado": True})
            return self._json({"dir": str(Path(elegida))})

        if route == "/api/shutdown":
            if _server:
                threading.Thread(target=_server.shutdown, daemon=True).start()
            return self._json({"ok": True})

        self._json({"error": "Ruta no encontrada"}, 404)

    # ---------- GET ----------

    def do_GET(self):
        parts = urlparse(self.path)
        route, q = parts.path, parse_qs(parts.query)

        if route == "/api/status":
            return self._json(
                {
                    "ffmpeg": find_ffmpeg(),
                    "script": SCRIPT.is_file(),
                    "default_out": str(DEFAULT_OUT),
                    "python": sys.version.split()[0],
                }
            )

        if route == "/api/job":
            job = _jobs.get(q.get("id", [""])[0])
            if not job:
                return self._json({"error": "Trabajo desconocido"}, 404)
            start = int(q.get("from", ["0"])[0])
            with _lock:
                lines = job["lines"][start:]
                return self._json(
                    {"lines": lines, "next": start + len(lines), "done": job["done"], "rc": job["rc"]}
                )

        if route == "/api/library":
            outdir = Path(q.get("dir", [str(DEFAULT_OUT)])[0]).expanduser()
            if not outdir.is_dir():
                return self._json({"error": f"No existe la carpeta {outdir}", "tracks": []}, 404)
            return self._json({"dir": str(outdir), "tracks": list_tracks(outdir)})

        if route == "/api/audio":
            target = safe_audio(q.get("dir", [""])[0], q.get("f", [""])[0])
            if not target:
                return self._json({"error": "Archivo no permitido"}, 403)
            return self._serve_audio(target)

        if route == "/api/cover":
            target = safe_audio(q.get("dir", [""])[0], q.get("f", [""])[0])
            if not target:
                return self._json({"error": "Archivo no permitido"}, 403)
            data, ctype = None, None
            try:
                size = int(q.get("size", ["0"])[0])
            except ValueError:
                size = 0
            if size:
                data, ctype = cover_scaled(target, max(32, min(size, 1024)))
            if not data:
                data, ctype = cover_bytes(target)
            if not data:
                return self._json({"error": "Sin portada"}, 404)
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "max-age=3600")
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass
            return None

        if route == "/api/reveal":
            outdir = Path(q.get("dir", [""])[0]).expanduser()
            if outdir.is_dir() and hasattr(os, "startfile"):
                os.startfile(outdir)  # noqa: S606 - abrir el explorador local
                return self._json({"ok": True})
            return self._json({"ok": False, "error": "Carpeta no valida"}, 400)

        super().do_GET()

    def _serve_audio(self, path: Path):
        """Sirve el audio con soporte de Range para que el player pueda buscar."""
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        rng = self.headers.get("Range", "")
        if rng.startswith("bytes="):
            first, _, last = rng[6:].partition("-")
            try:
                if first.strip():
                    start, status = int(first), 206
                    end = int(last) if last.strip() else size - 1
                elif last.strip():
                    start, status = max(0, size - int(last)), 206
            except ValueError:
                start, end, status = 0, size - 1, 200
        end = min(end, size - 1)

        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", MIME.get(path.suffix.lower(), "application/octet-stream"))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()

        try:
            with path.open("rb") as fh:
                fh.seek(start)
                left = length
                while left > 0:
                    chunk = fh.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass  # el navegador corto la reproduccion


def main() -> int:
    global _server

    p = argparse.ArgumentParser(description="Front local para descargar playlists de YouTube Music.")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="No abrir el navegador al iniciar")
    args = p.parse_args()

    if not SCRIPT.is_file():
        print(f"No encuentro {SCRIPT.name} junto a server.py", file=sys.stderr)
        return 1

    url = f"http://127.0.0.1:{args.port}"
    print(f"Front:  {url}")
    print(f"ffmpeg: {find_ffmpeg() or 'NO ENCONTRADO (sin tags ni portada)'}")
    print("Ctrl+C o cerrar esta ventana para detener.\n")

    if not args.no_browser:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()

    _server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    try:
        _server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        _server.server_close()
        print("\nServidor detenido.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
