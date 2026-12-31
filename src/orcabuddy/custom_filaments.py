"""The user's own filaments: which ones an AMS slot can sync to, and making new ones that can.

OrcaSlicer's "Sync filaments" selects a preset by the slot's filament_id, and only among base
presets: system presets and user presets that inherit from nothing (PresetBundle::sync_ams_list,
get_preset_base(f) == &f). So a user filament syncs when it stands alone and has an id of its own,
as one made with OrcaSlicer's "Create Filament" does. A "Save as" copy inherits, shares its
parent's id and is never selected.

make() turns a copy, a .3mf project or an exported preset file into such a stand-alone filament:
one preset per nozzle size of the user's printers, named "<name> @<printer preset>" and sharing
one filament_id, the way CreatePresetsDialog.cpp does it. OrcaSlicer then lists it once and
switches between the presets with the nozzle size (PresetCollection::set_custom_preset_alias cuts
the name of a root filament preset at "@"; PreferedFilamentsProfileMatch prefers the same alias).
They are files in <data dir>/user/<user id>/filament/base/ (PresetCollection::path_from_name with
detach), read at OrcaSlicer's next start.

Pure functions; orca_adapter.py collects the presets on the UI thread and calls these.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Callable

from .filament_export import filament_name, json_value, library_filament_id, preset_json
from .filament_library import CONFIG_KINDS

VERSION = "2.5.0.0"  # PresetCollection::load_presets refuses a file without a version
PROJECT_ENTRY = "Metadata/project_settings.config"
MAX_SETTINGS_BYTES = 20_000_000
# What fits the printer's tray_info_idx ("P" + 7 hex digits, "OF" + 6, "GFSNL03").
_FILAMENT_ID = re.compile(r"[A-Za-z0-9]{3,8}")
_BAD_NAME = re.compile(r'[<>:"/\\|?*@;\x00-\x1f]')
_NOZZLE = re.compile(r"(?<![\d.])(\d\.\d+)\s*(?:mm\s*)?nozzle", re.I)

# Never taken over from a source: identity, and what follows the printer.
IDENTITY_KEYS = frozenset((
    "name", "from", "type", "version", "inherits", "instantiation", "is_custom_defined", "description",
    "filament_id", "filament_settings_id", "filament_ids", "setting_id", "base_id", "user_id", "updated_time",
    "compatible_printers", "compatible_printers_condition", "compatible_prints", "compatible_prints_condition",
    "filament_extruder_variant", "filament_self_index", "default_filament_colour", "renamed_from", "include",
))
PRESSURE_ADVANCE_KEYS = frozenset((
    "enable_pressure_advance", "pressure_advance", "adaptive_pressure_advance", "adaptive_pressure_advance_model",
    "adaptive_pressure_advance_overhangs", "adaptive_pressure_advance_bridges",
))
# Tuned for one nozzle size: other sizes keep the values of OrcaSlicer's own preset for that size
# (24 mm3/s from a 0.4 nozzle would ask a 0.2 nozzle for some twenty times what it can melt).
NOZZLE_KEYS = PRESSURE_ADVANCE_KEYS | {
    "filament_max_volumetric_speed", "filament_adaptive_volumetric_speed", "volumetric_speed_coefficients",
}
GCODE_KEYS = frozenset(("filament_start_gcode", "filament_end_gcode"))  # may name one printer's fans


class FilamentError(ValueError):
    """A problem with a message for the user."""


# ---- the filaments OrcaSlicer has -------------------------------------------------------------


@dataclass
class UserFilament:
    """One of the user's filament presets, as OrcaSlicer holds it or as a file it loads later."""

    name: str
    inherits: str = ""
    filament_id: str = ""  # its own, from the preset file; "" for one that inherits
    is_compatible: bool = False  # with the selected printer preset
    compatible_printers: list[str] = field(default_factory=list)
    read_config: Callable[[], dict] | None = None  # option -> serialized value
    data: dict | None = None  # the preset file, for one OrcaSlicer has not loaded yet

    @property
    def syncs(self) -> bool:
        return not self.inherits and bool(_FILAMENT_ID.fullmatch(self.filament_id))


@dataclass
class SystemFilament:
    name: str
    compatible_printers: Callable[[], list[str]]
    read_config: Callable[[], dict]


def name_key(name: str) -> str:
    return filament_name(str(name or "")).casefold()


def slot_ids(filaments: list[UserFilament]) -> dict[str, str]:
    """Filament name (name_key) -> the filament_id OrcaSlicer knows it by.

    For a slot Bambuddy says was set to that preset, whatever id the printer reports: Configure
    AMS Slot and K profiles put a generic one there (see bambu_dialect.slot_filament_ids). A copy
    gets its parent's id: OrcaSlicer then selects the parent, or keeps the copy where it is
    selected already (synced_preset_name, 2.5.0-rc and later) instead of a generic filament.
    """
    by_name = {f.name: f for f in filaments}
    ids: dict[str, str] = {}
    for f in sorted(filaments, key=lambda f: (not f.is_compatible, f.name)):
        if f.syncs:
            ids.setdefault(name_key(f.name), f.filament_id)
    for f in filaments:
        if f.syncs or name_key(f.name) in ids:
            continue
        parent, seen = f.inherits, set()
        while parent and parent not in seen:
            seen.add(parent)
            user = by_name.get(parent)
            if user is None:
                found = library_filament_id(parent)
                if found:
                    ids[name_key(f.name)] = found
                break
            if user.syncs:
                ids[name_key(f.name)] = user.filament_id
                break
            parent = user.inherits
    return ids


def nozzle_of(text: str) -> str:
    """'Bambu Lab P1S 0.4 nozzle' -> '0.4' ('' when it names none)."""
    match = _NOZZLE.search(text or "")
    return match.group(1) if match else ""


def nozzles_of(names: list[str]) -> list[str]:
    return sorted({n for n in map(nozzle_of, names) if n}, key=float)


def overview(filaments: list[UserFilament]) -> list[dict]:
    """The user's filaments for the OrcaBuddy tab, one row per name.

    state: "ready" (syncs), "restart" (written, not loaded by OrcaSlicer yet) or "copy" (cannot
    sync); ``preset`` is the preset to make a stand-alone filament from.
    """
    groups: dict[str, list[UserFilament]] = {}
    for f in filaments:
        groups.setdefault(name_key(f.name), []).append(f)
    rows = []
    for members in groups.values():
        good = [f for f in members if f.syncs]
        shown = good or members
        rows.append({
            "name": filament_name(shown[0].name),
            "preset": shown[0].name,
            "suggest": suggest_name(shown[0].name),
            "state": "copy" if not good else "ready" if any(f.data is None for f in good) else "restart",
            "parent": filament_name(shown[0].inherits),
            "nozzles": nozzles_of([p for f in shown for p in f.compatible_printers]),
        })
    return sorted(rows, key=lambda r: r["name"].casefold())


def export_presets(filaments: list[UserFilament]) -> tuple[list[dict], list[str], set[str]]:
    """(presets for Bambuddy, names that cannot sync, options of unknown kind).

    One preset per filament name: Bambuddy lists every imported preset separately, and the id and
    the name are what the slot needs. Of several nozzle sizes the one for the selected printer,
    else 0.4 mm, gives the values; the printers of all of them are listed, because Configure AMS
    Slot hides a preset whose compatible_printers lack the slot's nozzle (slicerPrinterMatch.ts).
    """
    groups: dict[str, list[UserFilament]] = {}
    for f in filaments:
        if f.syncs:
            groups.setdefault(name_key(f.name), []).append(f)
    presets, unknown_keys = [], set()
    for members in groups.values():
        members.sort(key=lambda f: (not f.is_compatible, "0.4" not in map(nozzle_of, f.compatible_printers), f.name))
        best = members[0]
        name = filament_name(best.name)
        if best.data is not None:
            data = {**best.data, "name": name, "filament_settings_id": [name]}
        else:
            data, unknown = preset_json(name, best.filament_id, best.read_config())
            unknown_keys |= unknown
        printers = {p for f in members for p in f.compatible_printers}
        data["compatible_printers"] = sorted(printers) if all(f.compatible_printers for f in members) else []
        presets.append(data)
    copies = sorted({filament_name(f.name) for f in filaments if name_key(f.name) not in groups}, key=str.casefold)
    return sorted(presets, key=lambda d: d["name"].casefold()), copies, unknown_keys


# ---- where a new filament comes from ----------------------------------------------------------


@dataclass
class Source:
    name: str  # suggested name
    parent: str  # the preset it was made from, "" when unknown
    settings: dict  # option -> value as in a preset file
    changed: list[str] | None  # the options that differ from the parent; None: not known
    nozzles: list[str] = field(default_factory=list)  # the nozzle sizes it was tuned for
    printers: list[str] = field(default_factory=list)  # the printer presets it was made for
    filament_type: str = ""


def _first(value) -> str:
    if isinstance(value, list):
        value = value[0] if value else ""
    return str(value or "")


def _clean(settings: dict) -> dict:
    """Only option values of the two shapes a preset file has: a string, or a list of strings."""
    out = {}
    for key, value in settings.items():
        if key in IDENTITY_KEYS or not isinstance(key, str):
            continue
        if isinstance(value, str) or (isinstance(value, list) and all(isinstance(v, str) for v in value)):
            out[key] = value
    return out


def inflate_entry(raw: bytes, method: int) -> bytes:
    """A zip entry the page cut out of the .3mf (the page cannot tell the plugin a file's path)."""
    if method == 0:
        data = raw
    elif method == 8:
        inflater = zlib.decompressobj(-15)
        try:
            data = inflater.decompress(raw, MAX_SETTINGS_BYTES + 1)
        except zlib.error as e:
            raise FilamentError(f"The project settings in this file are damaged ({e}).") from None
    else:
        raise FilamentError("This file is compressed in a way the plugin cannot read.")
    if len(data) > MAX_SETTINGS_BYTES:
        raise FilamentError("The settings in this file are too large.")
    return data


def read_file(path: str) -> bytes:
    """The settings of a .3mf project or a .json preset file."""
    if not path.lower().endswith((".3mf", ".json")):
        raise FilamentError("Choose a .3mf project or a .json filament preset.")
    try:
        if path.lower().endswith(".json"):
            with open(path, "rb") as f:
                return f.read(MAX_SETTINGS_BYTES + 1)
        with zipfile.ZipFile(path) as zf, zf.open(PROJECT_ENTRY) as f:
            return f.read(MAX_SETTINGS_BYTES + 1)
    except KeyError:
        raise FilamentError("This .3mf holds no slicer settings (only the model).") from None
    except zipfile.BadZipFile:
        raise FilamentError("This is not a valid .3mf file.") from None


def parse_sources(content: bytes) -> list[Source]:
    """The filaments in a project's settings, or the one in a preset file."""
    if len(content) > MAX_SETTINGS_BYTES:
        raise FilamentError("The settings in this file are too large.")
    try:
        data = json.loads(content.decode("utf-8-sig"))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise FilamentError("The settings in this file cannot be read.") from None
    if not isinstance(data, dict):
        raise FilamentError("The settings in this file cannot be read.")
    if isinstance(data.get("filament_settings_id"), list) and ("print_settings_id" in data or "printer_settings_id" in data):
        sources = _project_sources(data)
    else:
        sources = [_preset_source(data)]
    return sources


def _project_sources(data: dict) -> list[Source]:
    """project_settings.config: every filament option holds the values of all filaments in a row,
    one per filament, or one per filament and nozzle type (filament_self_index then names the
    filament of each). different_settings_to_system and inherits_group are [process, filament 1,
    ..., printer] (PresetBundle::full_fff_config)."""
    names = [str(n) for n in data["filament_settings_id"]]
    count = len(names)
    if not count:
        raise FilamentError("This project has no filaments.")
    owners = [str(i) for i in data.get("filament_self_index") or []]
    different, parents = data.get("different_settings_to_system"), data.get("inherits_group")
    printer = _first(data.get("printer_settings_id"))
    model = _first(data.get("printer_model"))
    nozzle = _first(data.get("nozzle_diameter"))

    def values(key, value, n):
        if not isinstance(value, list):
            return value
        if owners and len(value) == len(owners) != count:
            return [v for v, owner in zip(value, owners) if owner == str(n + 1)]
        return [value[n]] if len(value) == count else value

    sources = []
    for n, name in enumerate(names):
        # The process and printer options in here are ignored later: make() takes only options the
        # base filament preset has.
        settings = _clean({k: values(k, v, n) for k, v in data.items()})
        listed = different[n + 1] if isinstance(different, list) and len(different) == count + 2 else None
        parent = str(parents[n + 1] or "") if isinstance(parents, list) and len(parents) == count + 2 else ""
        # An empty parent means the project uses that system preset itself.
        sources.append(Source(
            filament_name(name), parent or name, settings,
            [k for k in str(listed).split(";") if k] if listed is not None else None,
            [nozzle] if nozzle else [], [printer or model] if printer or model else [], _first(settings.get("filament_type")),
        ))
    return sources


def _preset_source(data: dict) -> Source:
    """A filament preset file, as OrcaSlicer and Bambu Studio export it: the options that differ
    from "inherits", or all of them for a preset that inherits from nothing."""
    if _first(data.get("type")).lower() not in ("", "filament") or not (
        "filament_settings_id" in data or "filament_type" in data or "filament_id" in data
    ):
        raise FilamentError("This file is not a filament preset.")
    name = _first(data.get("name")) or _first(data.get("filament_settings_id"))
    parent = _first(data.get("inherits"))
    printers = data.get("compatible_printers")
    printers = [str(p) for p in printers] if isinstance(printers, list) else []
    settings = _clean(data)
    nozzles = nozzles_of(printers) or nozzles_of([name]) or nozzles_of([parent])
    return Source(filament_name(name), parent, settings, sorted(settings) if parent else None, nozzles, printers,
                  _first(settings.get("filament_type")))


def loaded_source(preset: UserFilament, parent_config: dict | None) -> Source:
    """A filament OrcaSlicer has. ``parent_config``: the serialized options of the preset it
    inherits from (its own for a system preset), None when there is none."""
    config = {k: json_value(k, v) for k, v in preset.read_config().items() if v is not None}
    changed = None
    if parent_config is not None:
        changed = [k for k, v in config.items()
                   if parent_config.get(k) is not None and json_value(k, parent_config[k]) != v]
    return Source(filament_name(preset.name), preset.inherits or preset.name, _clean(config), changed,
                  nozzles_of(preset.compatible_printers) or nozzles_of([preset.name]), list(preset.compatible_printers),
                  _first(config.get("filament_type")))


# ---- a stand-alone filament for every nozzle size ---------------------------------------------


@dataclass
class Made:
    name: str
    filament_id: str
    presets: list[dict] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def pick_base(system: list[SystemFilament], names: list[str], printer: str) -> tuple[SystemFilament | None, bool]:
    """OrcaSlicer's own preset of the first of these filaments that fits a printer preset.

    The second value is False for a preset that lists no printers (the library's "@System" ones):
    it fits, but its limits are not made for this nozzle size.
    """
    for name in names:
        key = name_key(name)
        loose = None
        for preset in system if key else ():
            if name_key(preset.name) != key:
                continue
            printers = preset.compatible_printers()
            if printer in printers:
                return preset, True
            if not printers and loose is None:
                loose = preset
        if loose is not None:
            return loose, False
    return None, False


def _fit(value, base):
    """A value in the shape of the base preset's: that has one entry per nozzle type where the
    printer has several (standard, high flow), and a source from another printer does not."""
    if isinstance(base, list):
        items = value if isinstance(value, list) else [value]
        if len(items) != len(base) and items and base:
            return items[:1] * len(base)
        return list(items)
    return _first(value) if isinstance(value, list) else value


def _lowest(a: list, b: list) -> list:
    try:
        limit = min(float(v) for v in b)
        return [v if float(v) <= limit else f"{limit:g}" for v in a]
    except (TypeError, ValueError):
        return a


def new_filament_id(name: str, taken: dict[str, str]) -> str:
    """An id as CreatePresetsDialog.cpp's get_filament_id makes it: "P" and 7 digits of the name's
    MD5. ``taken``: id -> name of the filaments there are."""
    text = name
    while True:
        filament_id = "P" + hashlib.md5(text.encode("utf-8")).hexdigest()[:7]
        if filament_id not in taken or taken[filament_id] == name_key(name):
            return filament_id
        text += "+"


def suggest_name(preset_name: str) -> str:
    """A name check_name accepts, for a filament made from this preset."""
    name = " ".join(_BAD_NAME.sub(" ", filament_name(preset_name)).split())[:70].rstrip(" .")
    return f"{name} (mine)" if library_filament_id(name) else name


def check_name(name: str, system_names: set[str]) -> str:
    name = " ".join(str(name or "").split())
    if not name:
        raise FilamentError("Give the filament a name.")
    if _BAD_NAME.search(name) or len(name) > 80 or name.endswith("."):
        raise FilamentError('The name cannot contain @ ; < > : " / \\ | ? * or end with a dot, and has at most 80 characters.')
    if name_key(name) in system_names or library_filament_id(name):
        raise FilamentError(f"OrcaSlicer already has a filament called {name}. Choose another name, for example {name} (mine).")
    return name


def make(source: Source, name: str, printers: list[dict], system: list[SystemFilament], existing: list[UserFilament],
         keep_pressure_advance: bool = False) -> Made:
    """A stand-alone filament for each printer preset in ``printers`` ({"parent", "variant"}).

    Each starts from OrcaSlicer's own preset of the source's filament for that printer and nozzle
    size (else the generic one of its material) and takes over what the source changed.
    Pressure advance stays off unless asked for: with it on, OrcaSlicer writes M900 into the
    G-code (GCodeWriter::set_pressure_advance), which overrides the K profile set in Bambuddy.
    """
    name = check_name(name, {name_key(p.name) for p in system})
    if not printers:
        raise FilamentError("OrcaSlicer has no printer presets for your Bambuddy printers.")
    same = [f for f in existing if f.syncs and name_key(f.name) == name_key(name)]
    taken = {f.filament_id: name_key(f.name) for f in existing if f.filament_id}
    made = Made(name, same[0].filament_id if same else new_filament_id(name, taken))
    tuned_for, made_for = source.nozzles, source.printers
    if not made_for:  # an exported copy does not say; its parent does, when OrcaSlicer has it
        parent = next((p for p in system if p.name == source.parent), None)
        made_for = parent.compatible_printers() if parent else []
        tuned_for = tuned_for or nozzles_of(made_for)
    material = source.filament_type
    if not material:  # an exported copy holds only what it changed
        parent = pick_base(system, [source.parent], printers[0]["parent"])[0]
        material = _first(json_value("filament_type", parent.read_config().get("filament_type") or "")) if parent else ""
    generic = [f"Generic {material}", f"Generic {re.split(r'[-+ ]', material)[0]}"] if material else []
    left_gcode, dropped, no_base, generic_used = set(), set(), [], False
    for row in printers:
        printer, nozzle = row["parent"], row["variant"]
        base, exact = pick_base(system, [source.parent, *generic], printer)
        if base is None:
            no_base.append(printer)
            continue
        own = name_key(base.name) == name_key(source.parent)
        generic_used |= not own
        config = {k: json_value(k, v) for k, v in base.read_config().items() if v is not None}
        # Without its parent, the difference is unknown or measured against something else: take all.
        keys = source.changed if source.changed is not None and own else list(source.settings)
        for key in keys:
            if key in IDENTITY_KEYS or key not in source.settings:
                continue
            if key not in config:
                if source.changed is not None:
                    dropped.add(key)  # OrcaSlicer has no such option (a newer Bambu Studio's)
            elif key in NOZZLE_KEYS and nozzle not in tuned_for:
                continue
            elif key in PRESSURE_ADVANCE_KEYS and not keep_pressure_advance:
                continue
            elif key in GCODE_KEYS and _model(printer) not in map(_model, made_for):
                if _fit(source.settings[key], config[key]) != config[key]:
                    left_gcode.add(key)
            else:
                config[key] = _fit(source.settings[key], config[key])
        if not exact and nozzle not in tuned_for:
            limit, fits = pick_base(system, generic, printer)
            if limit is not None and fits:
                serialized = limit.read_config().get("filament_max_volumetric_speed")
                speed = config.get("filament_max_volumetric_speed")
                if serialized and isinstance(speed, list):
                    config["filament_max_volumetric_speed"] = _lowest(speed, json_value("filament_max_volumetric_speed", serialized))
        if not keep_pressure_advance:
            for key in ("enable_pressure_advance", "adaptive_pressure_advance"):
                if key in config:
                    config[key] = ["0"] * max(1, len(config[key]))
        config["compatible_printers"] = [printer]
        config["compatible_printers_condition"] = ""
        made.presets.append(_file_content(f"{name} @{printer}", made.filament_id, config))
    if not made.presets:
        what = " or ".join(dict.fromkeys(n for n in (filament_name(source.parent), *generic) if n)) or "matching"
        raise FilamentError(f"OrcaSlicer has no {what} preset for your printers to start from.")
    if generic_used:
        made.notes.append(f"OrcaSlicer has no {filament_name(source.parent) or 'known parent'} preset for every nozzle size, "
                          f"so Generic {material} fills in what the file does not say.")
    if no_base:
        made.notes.append("Left out, no preset to start from: " + ", ".join(no_base) + ".")
    others = sorted({r["variant"] for r in printers} - set(tuned_for), key=float)
    if tuned_for and others:
        made.notes.append(f"Made for a {', '.join(tuned_for)} mm nozzle. {', '.join(others)} mm keep OrcaSlicer's own flow limit.")
    elif not tuned_for:
        made.notes.append("The file does not say which nozzle size it is for, so the flow limit is OrcaSlicer's own.")
    if left_gcode:
        made.notes.append("Its start or end G-code was left out: it was written for another printer.")
    if dropped:
        made.notes.append(f"{len(dropped)} settings OrcaSlicer does not have were left out.")
    return made


def _model(preset: str) -> str:
    """'Bambu Lab P1S 0.4 nozzle' -> 'bambu lab p1s'."""
    return _NOZZLE.sub("", preset or "").strip().casefold()


def _file_content(name: str, filament_id: str, config: dict) -> dict:
    data = {k: v for k, v in config.items() if k not in IDENTITY_KEYS or k in (
        "compatible_printers", "compatible_printers_condition", "filament_extruder_variant", "default_filament_colour")}
    data.update({
        "type": "filament", "name": name, "from": "User", "inherits": "", "is_custom_defined": "0", "version": VERSION,
        "filament_id": filament_id, "filament_settings_id": [name],
    })
    return dict(sorted(data.items()))


# ---- files ------------------------------------------------------------------------------------


def base_dir(user_dir: str) -> str:
    return os.path.join(user_dir, "filament", "base")


def write(user_dir: str, presets: list[dict], loaded: set[str]) -> tuple[list[str], list[str]]:
    """Write the presets OrcaSlicer does not have. Never replaces one: (written, already there)."""
    folder = base_dir(user_dir)
    os.makedirs(folder, exist_ok=True)
    written, there = [], []
    for data in presets:
        if data["name"] in loaded:
            there.append(data["name"])
            continue
        try:
            with open(os.path.join(folder, data["name"] + ".json"), "x", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, indent=4, ensure_ascii=False)
                f.write("\n")
        except FileExistsError:
            there.append(data["name"])
            continue
        written.append(data["name"])
    return written, there


def read_preset_file(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def file_filament_id(data: dict) -> str:
    value = data.get("filament_id")
    return value.strip() if isinstance(value, str) else ""


def not_loaded(user_dir: str, names: list[str], loaded: set[str]) -> list[UserFilament]:
    """The presets of these names OrcaSlicer reads at its next start."""
    found = []
    for name in names:
        if name in loaded or name != os.path.basename(name):
            continue
        data = read_preset_file(os.path.join(base_dir(user_dir), name + ".json"))
        if data.get("name") == name and not data.get("inherits"):
            printers = data.get("compatible_printers")
            found.append(UserFilament(name, "", file_filament_id(data), False,
                                      [str(p) for p in printers] if isinstance(printers, list) else [], None, data))
    return found
