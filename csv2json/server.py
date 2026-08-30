#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Servidor web local de csv2json (solo 127.0.0.1).

Uso:  python3 -m csv2json.server [--port 5000] [--open-browser]
"""

import argparse
import json
import os
import re
import shutil
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

from .core import analyze, convert, convert_rows, detect_encoding, \
    detect_dialect, detect_header_row, read_rows, write_json, \
    SUPPORTED_FORMATS

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
UPLOADS_DIR = BASE_DIR / "uploads"
HISTORY_FILE = BASE_DIR / "history.json"

HOME = Path.home()
DEFAULT_OUTPUT_DIR = HOME / "python-test" / "data" / "output"

MAX_HISTORY = 50
JSON_PREVIEW_CHARS = 6000

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024


# -------------------------------------------------
# Utilidades
# -------------------------------------------------

def _err(message, status=400):
    return jsonify({"ok": False, "error": message}), status


def _load_history():
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def _save_history(entries):
    entries = entries[:MAX_HISTORY]
    HISTORY_FILE.write_text(
        json.dumps(entries, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def _safe_name(name):
    name = Path(name).name
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()

    return name or "output.json"


def _unique_path(directory, filename):
    target = directory / filename

    if not target.exists():
        return target

    stem, suffix = target.stem, target.suffix

    for i in range(1, 1000):
        candidate = directory / f"{stem}_{i}{suffix}"
        if not candidate.exists():
            return candidate

    return directory / f"{stem}_{int(time.time())}{suffix}"


def _json_preview(records, indent):
    if indent == "tab":
        indent_str = "\t"
    elif isinstance(indent, int) and indent > 0:
        indent_str = indent
    else:
        indent_str = None

    text = json.dumps(records, indent=indent_str, ensure_ascii=False)

    if len(text) > JSON_PREVIEW_CHARS:
        text = text[:JSON_PREVIEW_CHARS] + "\n… (vista previa truncada)"

    return text


def _folder_shortcuts():
    """Carpetas habituales del dispositivo (solo las que existen)."""
    candidates = [
        ("Descargas", Path("/sdcard/Download")),
        ("Documentos", Path("/sdcard/Documents")),
        ("Memoria interna", Path("/sdcard")),
        ("Salida de la app", DEFAULT_OUTPUT_DIR),
    ]

    seen = set()
    shortcuts = []

    for label, path in candidates:
        try:
            if path.is_dir():
                key = str(path)
                if key not in seen:
                    seen.add(key)
                    shortcuts.append({"label": label, "path": key})
        except OSError:
            continue

    return shortcuts


def _browse(path, mode):
    path = Path(path).expanduser() if path else HOME

    if path.is_file():
        path = path.parent

    if not path.is_dir():
        path = HOME

    entries = []

    try:
        for child in sorted(path.iterdir(), key=lambda c: c.name.lower()):
            if child.name.startswith("."):
                continue

            try:
                is_dir = child.is_dir()
                size = child.stat().st_size if not is_dir else None
            except OSError:
                continue

            if is_dir:
                kind = "dir"
            elif child.suffix.lower() == ".csv":
                kind = "csv"
            elif child.suffix.lower() == ".json":
                kind = "json"
            else:
                kind = "file"

            if mode == "dir" and not is_dir:
                continue

            entries.append({
                "name": child.name,
                "path": str(child),
                "kind": kind,
                "size": size,
            })
    except PermissionError:
        return _err("Permisos insuficientes", 403)

    return jsonify({
        "ok": True,
        "path": str(path),
        "parent": str(path.parent) if path.parent != path else None,
        "writable": os.access(path, os.W_OK),
        "entries": entries,
    })


# -------------------------------------------------
# Rutas estáticas
# -------------------------------------------------

@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC_DIR, filename)


# -------------------------------------------------
# API
# -------------------------------------------------

@app.route("/api/defaults")
def api_defaults():
    return jsonify({
        "ok": True,
        "home": str(HOME),
        "defaultOutputDir": str(DEFAULT_OUTPUT_DIR),
        "shortcuts": _folder_shortcuts(),
        "formats": list(SUPPORTED_FORMATS),
    })


@app.route("/api/browse")
def api_browse():
    return _browse(request.args.get("path", str(HOME)),
                   request.args.get("mode", "file"))


@app.route("/api/mkdir", methods=["POST"])
def api_mkdir():
    data = request.get_json(silent=True) or {}
    parent = Path(data.get("path") or str(HOME)).expanduser()

    if parent.is_file():
        parent = parent.parent
    if not parent.is_dir():
        return _err("La carpeta de destino no existe", 404)

    raw = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", data.get("name") or "")
    name = raw.strip().rstrip(".")

    if not name or name in (".", ".."):
        return _err("Escribe un nombre para la carpeta")
    if name.lower().endswith(".json"):
        name = name[:-5].strip().rstrip(".")

    if not name:
        return _err("Escribe un nombre para la carpeta")

    target = parent / name

    try:
        target.mkdir(exist_ok=True)
    except PermissionError:
        return _err("Sin permiso de escritura aquí", 403)
    except OSError as exc:
        return _err(f"No se pudo crear la carpeta: {exc}")

    return _browse(str(target), "dir")


@app.route("/api/upload", methods=["POST"])
def api_upload():
    if "file" not in request.files:
        return _err("No se recibió ningún archivo")

    uploaded = request.files["file"]

    if not uploaded.filename:
        return _err("Archivo sin nombre")

    name = _safe_name(uploaded.filename)

    if not name.lower().endswith(".csv"):
        name += ".csv"

    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    target = _unique_path(UPLOADS_DIR, name)
    uploaded.save(target)

    return jsonify({"ok": True, "path": str(target), "name": target.name})


@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    data = request.get_json(silent=True) or {}
    path = data.get("path", "").strip()

    if not path:
        return _err("Falta la ruta del archivo")

    path = Path(path).expanduser()

    try:
        result = analyze(
            path,
            encoding=data.get("encoding"),
            delimiter=data.get("delimiter"),
            quotechar=data.get("quotechar"),
            header_row=data.get("header_row"),
        )
    except FileNotFoundError as exc:
        return _err(str(exc), 404)
    except (UnicodeDecodeError, ValueError) as exc:
        return _err(f"No se pudo leer el CSV: {exc}")
    except Exception as exc:  # noqa: BLE001
        return _err(f"Error inesperado: {exc}", 500)

    result["ok"] = True
    return jsonify(result)


@app.route("/api/convert", methods=["POST"])
def api_convert():
    data = request.get_json(silent=True) or {}

    path_str = (data.get("path") or "").strip()
    fmt = data.get("format", "objects")

    if not path_str:
        return _err("Falta la ruta del archivo")

    path = Path(path_str).expanduser()

    if fmt not in SUPPORTED_FORMATS:
        return _err(f"Formato inválido: {fmt}")

    cast = bool(data.get("cast", True))
    indent = data.get("indent", 4)

    encoding = data.get("encoding") or None
    delimiter = data.get("delimiter") or None
    quotechar = data.get("quotechar") or None
    header_row = data.get("header_row")

    output_dir = Path(
        data.get("output_dir") or DEFAULT_OUTPUT_DIR
    ).expanduser()
    filename = _safe_name(data.get("filename") or f"{path.stem}.json")
    overwrite = bool(data.get("overwrite", False))

    if not path.exists():
        return _err(f"No existe el archivo: {path}", 404)

    target = output_dir / filename

    if target.exists() and not overwrite:
        return jsonify({
            "ok": False,
            "error": "exists",
            "message": f"El archivo ya existe: {target}",
            "existing_path": str(target),
        }), 409

    try:
        encoding = encoding or detect_encoding(path)

        if delimiter is None:
            delimiter, quotechar = detect_dialect(path, encoding)

        rows = read_rows(path, encoding, delimiter, quotechar)

        if header_row is None:
            header_row = detect_header_row(rows)

        records = convert_rows(rows, header_row, fmt, cast=cast)

        out_path, size = write_json(records, target, indent)
    except Exception as exc:  # noqa: BLE001
        return _err(f"Error al convertir: {exc}", 500)

    entries = _load_history()
    entries.insert(0, {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "input": str(path),
        "output": out_path,
        "format": fmt,
        "count": len(records),
        "size": size,
    })
    _save_history(entries)

    return jsonify({
        "ok": True,
        "output": out_path,
        "count": len(records),
        "size": size,
        "format": fmt,
        "encoding": encoding,
        "header_row": header_row,
        "preview": _json_preview(records, indent),
    })


@app.route("/api/history")
def api_history():
    return jsonify({"ok": True, "history": _load_history()})


@app.route("/api/history/clear", methods=["POST"])
def api_history_clear():
    _save_history([])
    return jsonify({"ok": True})


def _open_browser(url):
    def _open():
        time.sleep(1.2)

        try:
            subprocess_open(url)
        except Exception:
            webbrowser.open(url)

    threading.Thread(target=_open, daemon=True).start()


def subprocess_open(url):
    import subprocess

    subprocess.run(
        ["termux-open-url", url],
        check=False,
        timeout=5,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    parser = argparse.ArgumentParser(
        description="csv2json: servidor web de conversión CSV a JSON"
    )
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--open-browser", action="store_true",
        help="Abrir el navegador automáticamente al iniciar",
    )
    args = parser.parse_args()

    if UPLOADS_DIR.exists():
        shutil.rmtree(UPLOADS_DIR, ignore_errors=True)

    url = f"http://{args.host}:{args.port}"
    print(f"csv2json corriendo en {url}")

    if args.open_browser:
        _open_browser(url)

    app.run(host=args.host, port=args.port, debug=False)


if __name__ == "__main__":
    main()
