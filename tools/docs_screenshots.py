"""Render the screenshots of the docs: python3 tools/docs_screenshots.py [name ...]

Writes docs/images/*.png from the plugin's own pages (ui.py) with the sample data below, so the
pictures match the code and hold no real printer, server or key. Needs Chrome, Edge or Chromium;
set BROWSER to its path when it is not found. OrcaSlicer is not needed: a stand-in for its
window.orca bridge answers the page, and the theme variables and element defaults are the ones
OrcaSlicer injects (WebViewHostDialog.cpp, GUI_App.cpp).
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from orca_bambuddy import service, ui  # noqa: E402

OUT = ROOT / "docs" / "images"
SCALE = 1.6
BROWSERS = (
    "google-chrome", "chromium", "chromium-browser", "microsoft-edge", "chrome", "msedge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)
THEMES = {
    "dark": {"bg": "#2b2b2b", "fg": "#fafafa", "muted": "#b2b3b5", "border": "#36363b", "accent": "#00675b"},
    "light": {"bg": "#ffffff", "fg": "#363636", "muted": "#363636", "border": "#f1f1f1", "accent": "#009688"},
}
ELEMENT_DEFAULTS = (
    "html,body{background:var(--orca-bg);color:var(--orca-fg);font-family:var(--orca-font);font-size:13px}body{margin:0}"
    "button{font:inherit;color:#fff;background:var(--orca-accent);border:1px solid var(--orca-accent);border-radius:4px;padding:5px 14px}"
    "input,select,textarea{font:inherit;color:var(--orca-fg);background:var(--orca-bg);border:1px solid var(--orca-border);border-radius:4px;padding:4px 8px}"
    "th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--orca-border)}th{color:var(--orca-muted);font-weight:600}"
    "::-webkit-scrollbar{display:none}"
)


def slot(label, name="", color=None, kind="PLA", active=False):
    return {"label": label, "empty": not name, "color": color, "type": kind if name else "", "name": name, "active": active}


def printer(pid, name, model, location, state="IDLE", **more):
    base = {"id": pid, "name": name, "model": model, "location": location, "online": True, "state": state, "stage": None,
            "job": None, "progress": None, "layer": None, "layers": None, "remaining_min": None, "errors": [],
            "awaiting_plate_clear": False, "can_clear_plate": False, "can_switch_power": True, "nozzle_temp": 26, "bed_temp": 25,
            "slots": [], "power": None}
    return {**base, **more}


def plug(pid, name, state, watts):
    return {"id": pid, "name": name, "state": state, "power_w": watts, "reachable": True, "controllable": True}


def item(iid, name, status, printer_name, hours, grams, filament, shape, **more):
    return {"id": iid, "name": name, "status": status, "printer": printer_name, "time_s": hours * 3600, "weight_g": grams,
            "filament": filament, "owner": "alex", "batch": None, "power_off": False, "finished": None, "error": "", "waiting": "",
            "progress": None, "plate": None, "manual_start": False, "controls": ["cancel"], "targets": [], "model": None,
            "shape": shape, **more}


SETTINGS = service.public_settings({
    **service.DEFAULT_SETTINGS, "base_url": "http://192.168.1.50:8000", "api_key": "sample", "folder_id": 2,
})
SETTINGS_URL = SETTINGS["base_url"]
OPTIONS = {
    "folders": [{"id": 1, "label": "Functional parts"}, {"id": 2, "label": "OrcaSlicer"}, {"id": 3, "label": "OrcaSlicer / Prototypes"}],
    "billing": {"enabled": False, "cost_centers": []}, "plug": True,
}
P1S = "Bambu Lab P1S"
REPLIES = {
    "ready": [
        {"type": "init", "settings": SETTINGS, "export_folder": "~/Downloads", "focus": None, "jobs": [
            {"id": 41, "label": "Cable clips", "target": "P1S Workshop", "milestones": ["first_layer", "queued", "started"]},
            {"id": 42, "label": "Headphone stand", "target": "X1C Office", "milestones": ["staged"]}]},
        {"type": "printers", "error": "", "focus": None, "printers": [
            printer(1, "P1S Workshop", "P1S", "Workshop", "RUNNING", job="Cable clips", progress=63, layer=88, layers=140,
                    remaining_min=47, nozzle_temp=220, bed_temp=55, power=plug(1, "P1S plug", "ON", 131),
                    slots=[slot("A1", "Elegoo PLA Basic", "#1f1f1f", active=True), slot("A2", "SUNLU PLA Matte", "#d9c7a3"),
                           slot("A3", "Bambu PETG HF", "#2f6fde", "PETG"), slot("A4")]),
            printer(2, "X1C Office", "X1C", "Office", "FINISH", job="Desk organiser", nozzle_temp=41, bed_temp=33,
                    awaiting_plate_clear=True, can_clear_plate=True, power=plug(2, "X1C plug", "ON", 12),
                    slots=[slot("A1", "Bambu PLA Basic", "#f2f2f2"), slot("A2", "Bambu PLA Basic", "#c12e1f"),
                           slot("A3", "Bambu ABS", "#00ae42", "ABS"), slot("A4", "Bambu PLA Matte", "#e8a33d")]),
            printer(3, "A1 mini", "A1 Mini", "Desk", slots=[slot("Ext", "Generic TPU", "#8a5cd6", "TPU")]),
        ]},
    ],
    "queue": [{"type": "queue", "error": "", "token": "x", "can_reorder": True, "items": [
        item(1, "Cable clips", "printing", "P1S Workshop", 2.1, 38, "PLA", "#4db6ac", progress=63, controls=["stop"]),
        item(2, "Headphone stand", "pending", "X1C Office", 5.6, 164, "PLA", "#e8a33d", manual_start=True,
             controls=["start", "move", "cancel"], targets=[{"printer_id": 4, "label": "X1C Garage"}], model="X1C", plate=2),
        item(3, "Drawer divider", "pending", "P1S Workshop", 1.4, 52, "PETG", "#2f6fde", power_off=True),
        item(4, "Phone holder", "pending", "Any P1S", 0.8, 21, "PLA", "#c12e1f"),
    ]}],
    "send_options": [{"type": "send_options", **OPTIONS}],
    "list_exports": [
        {"type": "exports", "folder": "~/Downloads", "files": ["~/Downloads/Headphone stand.gcode.3mf"]},
        {"type": "file", "path": "~/Downloads/Headphone stand.gcode.3mf", "file": {
            "filename": "Headphone stand.gcode.3mf", "sliced_model": "X1C", "printer_preset": "Bambu Lab X1 Carbon 0.4 nozzle",
            "plates": [1, 2], "prediction_s": 20160, "weight_g": 164}},
        {"type": "targets", "selected": "p2", "reason": "Last printer used with this printer preset.", "default_action": "queue", "targets": [
            {"id": "p2", "label": "X1C Office", "model": "X1C", "location": "Office", "online": True, "state": "IDLE", "printer_id": 2}]},
    ],
    "filaments": [
        {"type": "filaments", "error": "", "rows": [
            {"name": "SUNLU Rapid PETG", "state": "ready", "nozzles": ["0.2", "0.4", "0.6", "0.8"], "parent": "", "preset": "a"},
            {"name": "Polymaker PLA Pro", "state": "restart", "nozzles": ["0.2", "0.4", "0.6", "0.8"], "parent": "", "preset": "b"},
            {"name": "My matte PLA", "state": "copy", "nozzles": ["0.4"], "parent": "Bambu PLA Matte @BBL P1S", "preset": "c",
             "suggest": "My matte PLA"}],
         "sources": [{"preset": "Generic PETG @BBL P1S", "group": "system", "suggest": "Generic PETG"}]},
        {"type": "filaments_remote", "names": ["sunlu rapid petg"]},
    ],
    "presets": [{"type": "presets", "error": "", "message": "", "owned": True, "rows": [
        {"model": "P1S", "variant": v, "name": f"{P1S} {v} nozzle - Bambuddy", "state": s}
        for v, s in (("0.2", "ready"), ("0.4", "ready"), ("0.6", "restart"), ("0.8", "missing"))]}],
    "test": [{"type": "test", "ok": True, "lines": [
        ["ok", f"Reached Bambuddy 1.4.1 at {SETTINGS_URL}."], ["ok", "API key accepted (owner: alex)."],
        ["ok", "The key has every permission the plugin needs."], ["ok", "3 printer(s) visible."]]}],
}

# The stand-in for OrcaSlicer's bridge, and small drawn plate pictures for the queue.
BRIDGE = """
const REPLIES = %s;
function plate(color) {
  const c = document.createElement("canvas"); c.width = c.height = 104; const g = c.getContext("2d");
  const face = (pts, light) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath();
    g.fillStyle = color; g.fill(); g.fillStyle = light; g.fill(); };
  face([[52, 22], [84, 40], [52, 58], [20, 40]], "rgba(255,255,255,.18)"); face([[20, 40], [52, 58], [52, 88], [20, 70]], "rgba(0,0,0,.1)");
  face([[52, 58], [84, 40], [84, 70], [52, 88]], "rgba(0,0,0,.32)");
  return c.toDataURL("image/png");
}
for (const m of REPLIES.queue) for (const i of m.items) i.thumbnail = plate(i.shape);
let handler = null;
window.orca = {onMessage: fn => handler = fn, submit: () => {}, postMessage: m => {
  for (const r of REPLIES[m.type] || []) setTimeout(() => handler(r), 0);
}};
"""

# name: (page, width, height, script run once the page has settled)
ONLY = "document.querySelectorAll('%s').forEach(e => e.style.display = 'none');"
SHOTS = {
    "printers": ("tab", 1080, 474, ""),
    "queue": ("tab", 1080, 452, "show('queue');"),
    "send": ("tab", 1080, 520, "show('send');"),
    "filaments": ("tab", 1080, 690, "show('filaments');"),
    "setup-connection": ("tab", 1080, 684, "show('setup'); document.getElementById('btn-test').click();"),
    "setup-presets": ("tab", 1080, 470, "show('setup');" + ONLY % "#view-setup > h3:not(:nth-of-type(3)), #view-setup > .card:not(:nth-of-type(3))"),
    "print-dialog": ("chooser", 520, 262, ""),
    "print-dialog-busy": ("busy", 520, 322, ""),
    "print-dialog-plate": ("plate", 520, 306, ""),
}
LIGHT_TOO = ("printers",)


def html(page: str, theme: str, script: str) -> str:
    v = THEMES[theme]
    head = (
        f"<style>:root{{{''.join(f'--orca-{k}:{c};' for k, c in v.items())}--orca-accent-fg:#fff;"
        f"--orca-font:'Segoe UI','Noto Sans',system-ui,sans-serif;color-scheme:{theme}}}{ELEMENT_DEFAULTS}</style>"
        f"<script>document.documentElement.setAttribute('data-orca-theme','{theme}');{BRIDGE % json.dumps(REPLIES)}</script>"
    )
    if page == "tab":
        source = ui.PAGE_HTML
    else:
        busy = {"progress": 63, "remaining_min": 47} if page == "busy" else None
        source = ui.chooser_html({"file": "Cable clips", "target": "P1S Workshop", "default": "queue" if busy else "print",
                                  "preset": {"folder_id": 2}, "busy": busy,
                                  "plate": {"can_clear": True} if page == "plate" else None, **OPTIONS})
    source = source.replace("<meta charset='utf-8'>", "<meta charset='utf-8'>" + head, 1)
    return source.replace("</body>", f"<script>setTimeout(() => {{ {script} }}, 100);</script></body>")


def browser() -> str:
    for name in (os.environ.get("BROWSER"), *BROWSERS):
        found = name and (shutil.which(name) or (name if os.path.isfile(name) else None))
        if found:
            return found
    sys.exit("No Chrome, Edge or Chromium found; set BROWSER to its path.")


def shoot(exe: str, name: str, theme: str) -> str:
    page, width, height, script = SHOTS[name]
    target = OUT / f"{name}{'-light' if theme == 'light' else ''}.png"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        source = pathlib.Path(tmp, "page.html")
        source.write_text(html(page, theme, script), encoding="utf-8")
        subprocess.run(
            [exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}/profile", "--no-first-run",
             f"--force-device-scale-factor={SCALE}", f"--window-size={width},{height}", "--virtual-time-budget=1500",
             f"--screenshot={target}", source.as_uri()],
            check=True, capture_output=True, timeout=60,
        )
    return f"{target.relative_to(ROOT).as_posix()} ({target.stat().st_size // 1024} KB)"


def main() -> None:
    names = sys.argv[1:] or list(SHOTS)
    OUT.mkdir(parents=True, exist_ok=True)
    exe = browser()
    jobs = [(n, t) for n in names for t in ("dark", "light") if t == "dark" or n in LIGHT_TOO]
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(lambda job: shoot(exe, *job), jobs):
            print(line)


if __name__ == "__main__":
    main()
