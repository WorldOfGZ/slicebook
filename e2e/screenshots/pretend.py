"""A pretend Spoolman (7912) and a pretend printer (7125), for the pictures of the documentation.

Run inside of the container that is photographed, so that nothing real is ever asked.
"""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

# Name, material, colour, grams left, place, days since it was used. Several colours come
# one after the other with a comma, and run side by side with a plus.
SPOOLS = [
    ("Signal Yellow", "PETG", "F0B010", 640, "Shelf 1", 1),
    ("Deep Blue", "PETG", "2F6F8F", 815, "Shelf 1", 40),
    ("Graphite", "PETG", "3B3F45", 58, "Shelf 1", 3),
    ("Graphite", "PETG", "3B3F45", 1000, "Shelf 2", None),
    ("Silk Red", "PLA", "B3202C", 385, "Shelf 2", 120),
    ("Matte White", "PLA", "E8E6E0", 720, "Shelf 2", 9),
    ("Silk Moss", "PLA", "4F7F5F+D9B65A", 910, "Shelf 2", 200),
    ("Rust", "PLA", "CF5A2B", 270, "Dry box", 14),
    ("Silk Dawn Lilac", "PLA", "9A86B8,E9A6B3,F3D9A0", 540, "Dry box", 60),
    ("Natural", "TPU", "D9D2C0", 95, "Dry box", 30),
]
# Made once the printer is known: a print that ended before is not proposed.
ENDED_ALREADY = Path("/tmp/ended")  # noqa: S108 - in a container of its own
PRICES = {"PETG": 24.0, "PLA": 21.0, "TPU": 32.0}
ON_SALE = {"Graphite": 19.9}
LIBRARY = Path("/library")
# The names in another language, when there are some.
WORDS = Path("/tmp/words.json")  # noqa: S108 - the same
# What is printed now, and what ended a moment ago.
NOW = ("arm_PETG_2h18m.gcode", "arm.gcode/v001_arm.gcode")
ENDED = ("gear_PETG_1h38m.gcode", "gear.gcode/v001_gear.gcode")


def found(file):
    """In whichever project it is: a folder follows the title, which the films translate."""
    return next(LIBRARY.glob(f"*/{file}"))


def colors(color):
    for mark, direction in ((",", "longitudinal"), ("+", "coaxial")):
        if mark in color:
            several = color.replace(mark, ",")
            return {"multi_color_hexes": several, "multi_color_direction": direction}
    return {"color_hex": color}


def spool(number, about, words):
    name, material, color, left, place, days = about
    used = None if days is None else f"2026-12-{max(1, 22 - days):02d}T10:00:00"
    filament = {
        "name": words.get(name, name),
        "vendor": {"name": "Halden"},
        "material": material,
        "price": ON_SALE.get(name, PRICES[material]),
        "weight": 1000,
        **colors(color),
    }
    return {
        "id": number,
        "registered": "2026-01-05T10:00:00Z",
        "filament": filament,
        "remaining_weight": left,
        "location": words.get(place, place),
        "last_used": used,
    }


def spoolman(path, _query):
    if path == "/api/v1/info":
        return {"version": "0.27.1", "db_type": "sqlite"}
    if path == "/api/v1/spool":
        words = json.loads(WORDS.read_text()) if WORDS.exists() else {}
        return [spool(number, about, words) for number, about in enumerate(SPOOLS, 1)]
    return {}


def about(file, seconds, grams, material, color):
    return {
        "size": found(file).stat().st_size,
        "slicer": "OrcaSlicer",
        "estimated_time": seconds,
        "filament_total": 1000.0,
        "filament_type": material,
        "filament_colour": color,
        "filament_weight": [grams],
    }


def printer(path, query):
    known = {
        NOW[0]: lambda: about(NOW[1], 8280, 38.4, "PETG", "#F0B010"),
        ENDED[0]: lambda: about(ENDED[1], 5880, 22.4, "PETG", "#E8E6E0"),
    }
    if path == "/server/info":
        return {"result": {"klippy_connected": True}}
    if path == "/printer/objects/query":
        stats = {"state": "printing", "filename": NOW[0]}
        return {"result": {"status": {"print_stats": stats, "virtual_sdcard": {"progress": 0.62}}}}
    if path == "/server/files/metadata":
        return {"result": known[query["filename"][0]]()}
    if path == "/server/history/list":
        job = {
            "job_id": "00002A",
            "filename": ENDED[0],
            "status": "completed",
            "end_time": time.time() - 1200,
            "print_duration": 5920,
            "filament_used": 1000.0,
            "metadata": known[ENDED[0]](),
        }
        return {"result": {"jobs": [job] if ENDED_ALREADY.exists() else []}}
    name = unquote(path.removeprefix("/server/files/gcodes/"))
    return found({NOW[0]: NOW[1], ENDED[0]: ENDED[1]}[name]).read_bytes()


def serve(port, answer):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parts = urlsplit(self.path)
            said = answer(parts.path, parse_qs(parts.query))
            content = said if isinstance(said, bytes) else json.dumps(said).encode()
            self.send_response(200)
            self.send_header("content-length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


threading.Thread(target=serve, args=(7912, spoolman)).start()
serve(7125, printer)
