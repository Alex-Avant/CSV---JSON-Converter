#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Perfil ANSI: convierte una tabla de pipes (tamaño, OD, schedules con
"grosor\\npeso" por celda) en registros aplanados con unidades inch + mm.

Replica exactamente la lógica de python-test/data/builder.py:
  - ID   = OD - 2 * wall
  - Área = pi * (ID/2)^2 (in²) y su equivalencia en mm²
  - peso lb/ft -> kg/m
"""

import math

INCH_TO_MM = 25.4
LBFT_TO_KGM = 1.48816394


# -------------------------------------------------
# Conversiones
# -------------------------------------------------

def inch_to_mm(value):
    return round(value * INCH_TO_MM, 3)


def lbft_to_kgm(value):
    return round(value * LBFT_TO_KGM, 3)


def inside_diameter(od, wall):
    return round(od - (wall * 2), 3)


def flow_area(id_in):
    area_in = math.pi * (id_in / 2) ** 2
    area_mm = area_in * (INCH_TO_MM ** 2)

    return round(area_in, 3), round(area_mm, 3)


# -------------------------------------------------
# Lectura de celda "grosor\npeso"
# -------------------------------------------------

def parse_cell(cell):
    """
    Acepta los dos formatos habituales de celda:
      - multilínea:  "0.035\\n0.138"  (grosor y peso en líneas separadas)
      - una línea:   "0.035 0.138"   (grosor y peso separados por espacio)
    Devuelve (wall, weight) o None si la celda no contiene números.
    """
    if cell is None:
        return None

    cell = str(cell).strip()

    if cell == "":
        return None

    lines = []

    for line in cell.splitlines():
        line = line.strip()
        if line != "":
            lines.append(line)

    if len(lines) == 0:
        return None

    # Formato multilínea (compatible con builder.py original)
    try:
        wall = float(lines[0])

        weight = None
        if len(lines) > 1:
            weight = float(lines[1])

        return wall, weight
    except ValueError:
        pass

    # Formato en una línea: "wall weight" (tokens separados por espacio)
    values = []
    for token in cell.split():
        try:
            values.append(float(token))
        except ValueError:
            break

    if not values:
        return None

    wall = values[0]
    weight = values[1] if len(values) > 1 else None

    return wall, weight


# -------------------------------------------------
# Conversión principal
# -------------------------------------------------

def convert_ansi(rows, header_row):
    """
    Convierte filas crudas del CSV (formato tabla ANSI pipe chart) en
    registros aplanados.

    Estructura esperada:
      col 0 = nominal pipe size
      col 1 = OD en inches
      col 2+ = una por schedule, celda "wall\\nweight" (lb/ft)
    """
    header = rows[header_row]

    schedules = [str(s).strip() for s in header[2:]]
    records = []

    for row in rows[header_row + 1:]:
        pipe = str(row[0]).strip() if len(row) > 0 else ""

        if pipe == "" or pipe.lower() == "nan":
            continue

        try:
            od = float(str(row[1]).strip())
        except (ValueError, IndexError):
            continue

        for offset, schedule in enumerate(schedules, start=2):
            cell = row[offset] if offset < len(row) else ""
            result = parse_cell(cell)

            if result is None:
                continue

            wall, weight = result

            id_in = inside_diameter(od, wall)
            area_in, area_mm = flow_area(id_in)

            records.append({
                "pipeSize": pipe,
                "schedule": schedule,
                "outsideDiameter": {
                    "inch": round(od, 3),
                    "mm": inch_to_mm(od),
                },
                "wallThickness": {
                    "inch": round(wall, 3),
                    "mm": inch_to_mm(wall),
                },
                "insideDiameter": {
                    "inch": id_in,
                    "mm": inch_to_mm(id_in),
                },
                "flowArea": {
                    "squareInch": area_in,
                    "squareMm": area_mm,
                },
                "weight": {
                    "lbPerFt": weight,
                    "kgPerM": lbft_to_kgm(weight) if weight else None,
                },
            })

    return records
