#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CLI de csv2json: convierte CSV a JSON desde la terminal.

No interactivo:
  python3 -m csv2json.cli entrada.csv -o salida.json --format ansi
  python3 -m csv2json.cli entrada.csv --format objects --out-dir ~/datos

Interactivo (sin argumentos):
  python3 -m csv2json.cli
"""

import argparse
import json
import sys
from pathlib import Path

from .core import analyze, convert_rows, detect_dialect, detect_encoding, \
    detect_header_row, read_rows, write_json, SUPPORTED_FORMATS

FORMAT_HELP = {
    "objects": "array de objetos (encabezados como claves)",
    "ansi": "registros ANSI pipe aplanados (inch + mm)",
    "columns": "objeto por columnas {columna: [valores]}",
    "raw": "arrays crudos, fidelidad total al CSV",
}


def do_convert(args, path):
    """Convierte `path` según los argumentos y devuelve el resumen."""
    path = Path(path).expanduser()

    if not path.exists():
        print(f"✗ No existe el archivo: {path}")
        sys.exit(1)

    encoding = args.encoding or detect_encoding(path)

    if args.delimiter:
        delimiter, quotechar = args.delimiter, '"'
    else:
        delimiter, quotechar = detect_dialect(path, encoding)

    rows = read_rows(path, encoding, delimiter, quotechar)

    header_row = args.header_row
    if header_row is None:
        header_row = detect_header_row(rows)

    records = convert_rows(
        rows, header_row, args.format, cast=not args.no_cast
    )

    indent = "tab" if args.indent == "tab" else int(args.indent)

    if args.output:
        output = Path(args.output).expanduser()
    else:
        out_dir = Path(args.out_dir or ".").expanduser()
        output = out_dir / f"{path.stem}.json"

    out_path, size = write_json(records, output, indent)

    result = {
        "input": str(path),
        "output": out_path,
        "format": args.format,
        "encoding": encoding,
        "delimiter": delimiter,
        "header_row": header_row,
        "count": len(records),
        "size": size,
    }

    if args.quiet:
        print(out_path)
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))

    return result


def interactive():
    """Asistente paso a paso cuando no se pasan argumentos."""
    print("=" * 52)
    print(" csv2json · asistente de conversión CSV → JSON")
    print("=" * 52)

    raw = input("\nRuta del archivo CSV: ").strip().strip('"').strip("'")
    path = Path(raw).expanduser()

    if not path.exists():
        print(f"✗ No existe: {path}")
        sys.exit(1)

    info = analyze(path)
    header = info["header_row"]

    print()
    print(f"  Archivo    : {info['name']} ({info['size'] / 1024:.1f} KB)")
    print(f"  Encoding   : {info['encoding']}")
    print(f"  Separador  : {info['delimiter']!r}")
    print(f"  Encabezados: "
          f"fila {header}" if header is not None else "  Encabezados: no detectados")
    print(f"  Dimensiones: {info['n_rows']} filas × {info['n_cols']} columnas")
    print()

    print("  Formatos disponibles:")
    for i, fmt in enumerate(SUPPORTED_FORMATS, 1):
        print(f"    {i}. {fmt:8s} — {FORMAT_HELP[fmt]}")

    choice = input("\nFormato [1]: ").strip() or "1"

    try:
        fmt = SUPPORTED_FORMATS[int(choice) - 1]
    except (ValueError, IndexError):
        fmt = "objects"

    default_name = f"{path.stem}.json"
    name = input(f"Nombre de salida [{default_name}]: ").strip() or default_name
    if not name.endswith(".json"):
        name += ".json"

    out_dir = input(
        "Carpeta de destino [misma del CSV]: "
    ).strip() or str(path.parent)

    args = argparse.Namespace(
        format=fmt,
        output=None,
        out_dir=out_dir,
        indent="4",
        no_cast=False,
        header_row=None,
        encoding=None,
        delimiter=None,
        quiet=False,
    )

    target = Path(out_dir).expanduser() / name

    if target.exists():
        overwrite = input(
            f"⚠ {target} ya existe. ¿Sobrescribir? [s/N]: "
        ).strip().lower()
        if overwrite not in ("s", "si", "sí", "y", "yes"):
            print("Cancelado.")
            sys.exit(0)
        args.output = target

    print()
    do_convert(args, path)


def main():
    parser = argparse.ArgumentParser(
        prog="csv2json",
        description="Convertidor universal CSV → JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "formatos:\n" +
            "\n".join(f"  {k:8s} {v}" for k, v in FORMAT_HELP.items())
        ),
    )

    parser.add_argument("input", nargs="?",
                        help="archivo CSV de entrada (omitir para asistente)")
    parser.add_argument("-o", "--output",
                        help="ruta completa del JSON de salida")
    parser.add_argument("--out-dir",
                        help="carpeta de salida (usa <stem>.json como nombre)")
    parser.add_argument("--format", default="objects",
                        choices=SUPPORTED_FORMATS,
                        help="formato de salida (default: objects)")
    parser.add_argument("--indent", default="4",
                        help="indentación: número o 'tab' (default: 4)")
    parser.add_argument("--header-row", type=int, default=None,
                        help="índice de la fila de encabezados (default: auto)")
    parser.add_argument("--encoding", default=None,
                        help="encoding del CSV (default: auto con chardet)")
    parser.add_argument("--delimiter", default=None,
                        help="separador: , ; | o tab (default: auto)")
    parser.add_argument("--no-cast", action="store_true",
                        help="no inferir tipos (todo como texto)")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="imprimir solo la ruta de salida")

    args = parser.parse_args()

    if args.input is None:
        interactive()
    else:
        do_convert(args, args.input)


if __name__ == "__main__":
    main()
