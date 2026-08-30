#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Motor universal de conversión CSV -> JSON.

Detecta encoding, separador, comillas y fila de encabezados, y permite
exportar en 4 formatos: objects, ansi, columns y raw.
"""

import csv
import json
import math
from pathlib import Path

from chardet import detect as _chardet_detect

from .ansi_profile import convert_ansi

SUPPORTED_FORMATS = ("objects", "ansi", "columns", "raw")

_NULL_TOKENS = {"", "nan", "null", "n/a", "na", "none", "-", "--"}

_PREVIEW_ROWS = 10
_PREVIEW_CELL = 60


# -------------------------------------------------
# Detección de encoding
# -------------------------------------------------

def detect_encoding(path, sample_size=1_000_000):
    """Detecta el encoding del archivo con chardet."""
    with open(path, "rb") as f:
        raw = f.read(sample_size)

    guess = _chardet_detect(raw) or {}
    enc = (guess.get("encoding") or "utf-8").strip()

    aliases = {
        "ascii": "utf-8",
        "utf8": "utf-8",
        "utf-8": "utf-8",
        "isoscii": "utf-8",
    }

    return aliases.get(enc.lower(), enc)


# -------------------------------------------------
# Detección de dialecto (separador / comillas)
# -------------------------------------------------

def detect_dialect(path, encoding):
    """Devuelve (delimitador, comilla) detectados por csv.Sniffer."""
    with open(path, "r", encoding=encoding, newline="") as f:
        sample = f.read(65536)

    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        return dialect.delimiter, dialect.quotechar or '"'
    except csv.Error:
        pass

    first_line = sample.splitlines()[0] if sample else ""
    counts = {c: first_line.count(c) for c in ",;\t|"}
    best = max(counts, key=counts.get)

    return (best if counts[best] > 0 else ","), '"'


# -------------------------------------------------
# Lectura de filas crudas
# -------------------------------------------------

def read_rows(path, encoding, delimiter, quotechar):
    """Lee el CSV completo conservando celdas multilínea como texto."""
    with open(path, "r", encoding=encoding, newline="") as f:
        reader = csv.reader(f, delimiter=delimiter, quotechar=quotechar)
        rows = [
            row for row in reader
            if any(str(cell).strip() != "" for cell in row)
        ]

    width = max(len(r) for r in rows) if rows else 0
    return [r + [""] * (width - len(r)) for r in rows]


# -------------------------------------------------
# Encabezados
# -------------------------------------------------

def _fill_ratio(row):
    if not row:
        return 0.0
    return sum(1 for c in row if str(c).strip() != "") / len(row)


def detect_header_row(rows, max_scan=10):
    """
    Detecta el índice de la fila de encabezados.

    Criterio: la fila más completa (mayor proporción de celdas no vacías)
    entre las primeras `max_scan` filas. Si ninguna alcanza 50% de llenado,
    devuelve None (sin encabezados).
    """
    best_index = None
    best_fill = 0.0

    for i, row in enumerate(rows[:max_scan]):
        fill = _fill_ratio(row)
        if fill > best_fill:
            best_fill = fill
            best_index = i

    if best_index is None or best_fill < 0.5:
        return None

    return best_index


def clean_header(name):
    """Normaliza un nombre de columna: sin saltos ni espacios múltiples."""
    return " ".join(str(name).split()).strip()


def make_unique(names):
    """Garantiza nombres de columna únicos añadiendo sufijos."""
    seen = {}
    result = []

    for name in names:
        key = name if name != "" else "(sin nombre)"
        if key in seen:
            seen[key] += 1
            result.append(f"{key}_{seen[key]}")
        else:
            seen[key] = 0
            result.append(key)

    return result


# -------------------------------------------------
# Valores
# -------------------------------------------------

def parse_value(cell, cast=True):
    """Convierte una celda a su valor JSON natural (int/float/None/str)."""
    if cell is None:
        return None

    text = str(cell).strip()

    if text == "":
        return None

    if not cast:
        return cell

    if text.lower() in _NULL_TOKENS:
        return None

    try:
        return int(text)
    except ValueError:
        pass

    try:
        return float(text)
    except ValueError:
        pass

    return cell


def _column_types(rows, header_row, names):
    """Clasifica el tipo mayoritario de cada columna de datos."""
    types = []

    data = rows[header_row + 1:] if header_row is not None else rows

    for i in range(len(names)):
        seen = set()
        sample = 0

        for row in data:
            if sample >= 200:
                break

            value = parse_value(row[i] if i < len(row) else "", cast=True)

            if value is None:
                continue

            sample += 1

            if isinstance(value, bool):
                seen.add("boolean")
            elif isinstance(value, (int, float)):
                seen.add("number")
            else:
                seen.add("text")

        if sample == 0:
            types.append("empty")
        elif len(seen) == 1:
            types.append(seen.pop())
        else:
            types.append("mixed")

    return types


# -------------------------------------------------
# Análisis (detección + estadísticas + preview)
# -------------------------------------------------

def analyze(path, encoding=None, delimiter=None, quotechar=None,
            header_row=None):
    """Analiza el CSV y devuelve detecciones, estadísticas y preview."""
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(f"No existe el archivo: {path}")

    encoding = encoding or detect_encoding(path)

    if delimiter is None:
        delimiter, quotechar = detect_dialect(path, encoding)
    elif quotechar is None:
        quotechar = '"'

    rows = read_rows(path, encoding, delimiter, quotechar)

    if header_row is None:
        header_row = detect_header_row(rows)

    if header_row is not None and header_row >= len(rows):
        header_row = None

    if header_row is not None:
        raw_names = rows[header_row]
        data_rows = rows[header_row + 1:]
    else:
        width = max((len(r) for r in rows), default=0)
        raw_names = [f"col_{i + 1}" for i in range(width)]
        data_rows = rows

    names = make_unique([clean_header(n) for n in raw_names])
    types = _column_types(rows, header_row, names)

    preview = []
    for row in data_rows[:_PREVIEW_ROWS]:
        preview.append([
            (str(cell)[:_PREVIEW_CELL] + "…")
            if len(str(cell)) > _PREVIEW_CELL else str(cell)
            for cell in row[:len(names)]
        ])

    return {
        "file": str(path),
        "name": path.name,
        "size": path.stat().st_size,
        "encoding": encoding,
        "delimiter": delimiter,
        "quotechar": quotechar,
        "header_row": header_row,
        "n_cols": len(names),
        "n_rows": len(data_rows),
        "columns": [
            {"name": names[i], "type": types[i]}
            for i in range(len(names))
        ],
        "preview": preview,
        "truncated": len(data_rows) > _PREVIEW_ROWS,
    }


# -------------------------------------------------
# Conversión a formatos genéricos
# -------------------------------------------------

def _to_objects(rows, names, cast):
    records = []

    for row in rows:
        record = {}

        for i, name in enumerate(names):
            record[name] = parse_value(row[i] if i < len(row) else "", cast)

        if any(v is not None for v in record.values()):
            records.append(record)

    return records


def _to_columns(rows, names, cast):
    columns = {name: [] for name in names}

    for row in rows:
        for i, name in enumerate(names):
            columns[name].append(
                parse_value(row[i] if i < len(row) else "", cast)
            )

    return columns


def _to_raw(rows, cast):
    return [
        [parse_value(cell, cast) for cell in row]
        for row in rows
    ]


def convert_rows(rows, header_row, fmt, cast=True):
    """Convierte filas crudas ya leídas al formato solicitado."""
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(f"Formato no soportado: {fmt}")

    if fmt == "ansi":
        if header_row is None:
            raise ValueError(
                "El modo ANSI necesita fila de encabezados "
                "(tamaños de pipe en columnas)."
            )
        return convert_ansi(rows, header_row)

    if header_row is not None:
        names = make_unique([clean_header(n) for n in rows[header_row]])
        data = rows[header_row + 1:]
    else:
        width = max((len(r) for r in rows), default=0)
        names = make_unique([f"col_{i + 1}" for i in range(width)])
        data = rows

    if fmt == "objects":
        return _to_objects(data, names, cast)

    if fmt == "columns":
        return _to_columns(data, names, cast)

    return _to_raw(data, cast)


def write_json(records, output_path, indent=4):
    """Escribe el JSON al disco y devuelve la ruta y el tamaño final."""
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if indent == "tab":
        indent_str = "\t"
    elif isinstance(indent, int) and indent > 0:
        indent_str = indent
    else:
        indent_str = None

    with open(output_path, "w", encoding="utf8") as f:
        json.dump(records, f, indent=indent_str, ensure_ascii=False)

    return str(output_path), output_path.stat().st_size


def convert(path, fmt="objects", encoding=None, delimiter=None,
            quotechar=None, header_row=None, cast=True, indent=4,
            output=None):
    """
    Pipeline completo: lee, convierte y (si hay `output`) escribe el JSON.

    Devuelve un resumen con el conteo de registros y los metadatos usados.
    """
    path = Path(path)

    encoding = encoding or detect_encoding(path)

    if delimiter is None:
        delimiter, quotechar = detect_dialect(path, encoding)

    rows = read_rows(path, encoding, delimiter, quotechar)

    if header_row is None:
        header_row = detect_header_row(rows)

    records = convert_rows(rows, header_row, fmt, cast=cast)

    result = {
        "file": str(path),
        "format": fmt,
        "encoding": encoding,
        "delimiter": delimiter,
        "header_row": header_row,
        "count": len(records),
    }

    if output is not None:
        out_path, size = write_json(records, output, indent)
        result["output"] = out_path
        result["size"] = size

    return result
