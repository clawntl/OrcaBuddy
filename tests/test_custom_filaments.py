"""The user's own filaments: making stand-alone ones, exporting them, and syncing slots to them."""

import base64
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
import zlib
from unittest import mock

from fakes import FakeHost, FakeServer, bambuddy_routes
from test_filament_export import candidate, serialize
from test_permissions import fake_orca

from orca_bambuddy import bambu_dialect as bd
from orca_bambuddy import custom_filaments as cf
from orca_bambuddy import filament_export as fe
from orca_bambuddy import service as svc
from orca_bambuddy.bambuddy import BambuddyClient, Connection

SIZES = ("0.2", "0.4", "0.6", "0.8")
P1S = [f"Bambu Lab P1S {n} nozzle" for n in SIZES]
PRINTERS = [{"parent": p, "variant": n} for p, n in zip(P1S, SIZES)]


def config(printers, speed, **more):
    """A resolved filament preset as OrcaSlicer holds it for a printer with two nozzle types."""
    return {
        "compatible_printers": printers, "compatible_printers_condition": "", "inherits": "x @base",
        "filament_type": ["PETG"], "filament_vendor": ["SUNLU"], "filament_settings_id": [""],
        "filament_extruder_variant": ["Direct Drive Standard", "Direct Drive High Flow"],
        "nozzle_temperature": ["245", "245"], "hot_plate_temp": ["60"], "filament_flow_ratio": ["0.95", "0.95"],
        "filament_max_volumetric_speed": [speed, speed], "enable_pressure_advance": ["0", "0"],
        "pressure_advance": ["0.02", "0.02"], "adaptive_pressure_advance": ["0", "0"],
        "filament_start_gcode": ["; start P1S\n"], "filament_notes": [""], **more,
    }


SYSTEM = {
    "SUNLU PETG @BBL X1C 0.2 nozzle": config([P1S[0]], "1"),
    "SUNLU PETG @BBL X1C": config([P1S[1], "Bambu Lab X1 Carbon 0.4 nozzle"], "14"),
    "SUNLU PETG @BBL X1C 0.8 nozzle": config([P1S[2], P1S[3]], "16"),
    "Generic PETG @BBL X1C 0.2 nozzle": config([P1S[0]], "1.5", filament_vendor=["Generic"]),
    "Generic PETG @BBL X1C": config(P1S[1:], "12", filament_vendor=["Generic"]),
    "Elegoo Rapid PETG @System": config([], "20", filament_vendor=["Elegoo"]),
}


def serialized(values):
    return {k: serialize(k, v) for k, v in values.items()}


def system():
    return [cf.SystemFilament(n, lambda v=v: v["compatible_printers"], lambda v=v: serialized(v)) for n, v in SYSTEM.items()]


def own(name, inherits="", filament_id="", printers=(P1S[1],), compatible=True, **values):
    values = {**SYSTEM["SUNLU PETG @BBL X1C"], "inherits": inherits, "compatible_printers": list(printers), **values}
    return cf.UserFilament(name, inherits, filament_id, compatible, list(printers), lambda: serialized(values))


# What Bambu Studio puts into a project made for an A1 mini (one nozzle type), two filaments.
PROJECT = {
    "name": "project_settings", "print_settings_id": "0.20mm", "printer_settings_id": "Bambu Lab A1 mini 0.4 nozzle",
    "printer_model": "Bambu Lab A1 mini", "nozzle_diameter": ["0.4"], "layer_height": "0.2",
    "filament_settings_id": ["Fast PETG", "Bambu PLA Basic @BBL A1M"],
    "inherits_group": ["", "SUNLU PETG @BBL A1M 0.4 nozzle", "", ""],
    "different_settings_to_system": [
        "reduce_crossing_wall",
        "enable_pressure_advance;pressure_advance;nozzle_temperature;filament_max_volumetric_speed;filament_start_gcode;"
        "studio_only_option;default_filament_colour", "", ""],
    "filament_type": ["PETG", "PLA"], "nozzle_temperature": ["255", "220"], "filament_max_volumetric_speed": ["24", "21"],
    "enable_pressure_advance": ["1", "0"], "pressure_advance": ["0.026", "0.02"], "hot_plate_temp": ["99", "55"],
    "filament_start_gcode": ["; start A1 mini\n", ";"], "studio_only_option": ["1", "1"],
    "default_filament_colour": ["#000000", ""], "filament_self_index": ["1", "2"],
}


def make(source, name="Fast PETG", **kw):
    made = cf.make(source, name, kw.pop("printers", PRINTERS), kw.pop("system", system()), kw.pop("existing", []), **kw)
    return made, {cf.nozzle_of(p["name"]): p for p in made.presets}


class SourceTest(unittest.TestCase):
    def test_project_filaments(self):
        first, second = cf.parse_sources(json.dumps(PROJECT).encode())
        self.assertEqual((first.name, first.parent, first.nozzles, first.printers, first.filament_type),
                         ("Fast PETG", "SUNLU PETG @BBL A1M 0.4 nozzle", ["0.4"], ["Bambu Lab A1 mini 0.4 nozzle"], "PETG"))
        self.assertEqual(first.settings["nozzle_temperature"], ["255"])
        self.assertIn("nozzle_temperature", first.changed)
        self.assertEqual((second.parent, second.changed), ("Bambu PLA Basic @BBL A1M", []))  # used as it is

    def test_project_with_a_value_per_nozzle_type(self):
        data = dict(PROJECT, filament_self_index=["1", "1", "2"], nozzle_temperature=["255", "250", "220"])
        first, second = cf.parse_sources(json.dumps(data).encode())
        self.assertEqual((first.settings["nozzle_temperature"], second.settings["nozzle_temperature"]), (["255", "250"], ["220"]))

    def test_preset_file(self):
        data = {"name": "Mine @P1S", "inherits": "SUNLU PETG @BBL X1C", "filament_settings_id": ["Mine @P1S"],
                "nozzle_temperature": ["240"], "version": "2.3.0.0"}
        source, = cf.parse_sources(json.dumps(data).encode())
        self.assertEqual((source.name, source.parent, source.changed), ("Mine", "SUNLU PETG @BBL X1C", ["nozzle_temperature"]))

    def test_not_a_filament(self):
        for content in (b"", b"[]", b"\xff\xfe", b'{"type": "process", "name": "x"}', b'{"name": "x", "layer_height": "0.2"}'):
            with self.subTest(content=content), self.assertRaises(cf.FilamentError):
                cf.parse_sources(content)

    def test_entry_from_the_page(self):
        packer = zlib.compressobj(wbits=-15)
        raw = packer.compress(b"{}") + packer.flush()
        self.assertEqual(cf.inflate_entry(raw, 8), b"{}")
        self.assertEqual(cf.inflate_entry(b"{}", 0), b"{}")
        for raw, method in ((b"\x07garbage", 8), (b"", 12)):
            with self.assertRaises(cf.FilamentError):
                cf.inflate_entry(raw, method)
        packer = zlib.compressobj(wbits=-15)
        bomb = packer.compress(b"0" * (cf.MAX_SETTINGS_BYTES + 10)) + packer.flush()
        with self.assertRaises(cf.FilamentError):
            cf.inflate_entry(bomb, 8)

    def test_file_by_path(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "a.3mf")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("3D/3dmodel.model", "")
        with self.assertRaisesRegex(cf.FilamentError, "no slicer settings"):
            cf.read_file(path)
        with zipfile.ZipFile(path, "a") as zf:
            zf.writestr(cf.PROJECT_ENTRY, json.dumps(PROJECT))
        self.assertEqual(len(cf.parse_sources(cf.read_file(path))), 2)
        with self.assertRaises(cf.FilamentError):
            cf.read_file(os.path.join(folder, "state.txt"))


class MakeTest(unittest.TestCase):
    def setUp(self):
        self.source = cf.parse_sources(json.dumps(PROJECT).encode())[0]

    def test_one_preset_per_nozzle_size_with_one_id(self):
        made, by_size = make(self.source)
        self.assertEqual([p["name"] for p in made.presets], [f"Fast PETG @{p}" for p in P1S])
        self.assertEqual({p["filament_id"] for p in made.presets}, {made.filament_id})
        self.assertRegex(made.filament_id, r"^P[0-9a-f]{7}$")
        data = by_size["0.6"]
        # What PresetCollection::load_presets needs of a root preset.
        self.assertEqual((data["inherits"], data["from"], data["version"], data["filament_settings_id"], data["compatible_printers"]),
                         ("", "User", "2.5.0.0", [data["name"]], [P1S[2]]))

    def test_takes_what_the_source_changed_and_nothing_else(self):
        _, by_size = make(self.source)
        for data in by_size.values():
            self.assertEqual(data["nozzle_temperature"], ["255", "255"])  # one entry per nozzle type of the P1S
            self.assertEqual(data["hot_plate_temp"], ["60"])  # 99 in the project, but not listed as changed
            self.assertNotIn("layer_height", data)
            self.assertNotIn("studio_only_option", data)

    def test_flow_limit_only_for_the_nozzle_it_was_tuned_for(self):
        _, by_size = make(self.source)
        self.assertEqual({n: d["filament_max_volumetric_speed"][0] for n, d in by_size.items()},
                         {"0.2": "1", "0.4": "24", "0.6": "16", "0.8": "16"})

    def test_pressure_advance_is_bambuddys_unless_kept(self):
        _, by_size = make(self.source)
        self.assertEqual({d["enable_pressure_advance"][0] for d in by_size.values()}, {"0"})
        self.assertEqual(by_size["0.4"]["pressure_advance"], ["0.02", "0.02"])
        _, by_size = make(self.source, keep_pressure_advance=True)
        self.assertEqual((by_size["0.4"]["enable_pressure_advance"], by_size["0.4"]["pressure_advance"]), (["1", "1"], ["0.026", "0.026"]))
        self.assertEqual(by_size["0.6"]["enable_pressure_advance"], ["0", "0"])

    def test_gcode_of_another_printer_is_left_out(self):
        made, by_size = make(self.source)
        self.assertEqual(by_size["0.4"]["filament_start_gcode"], ["; start P1S\n"])
        self.assertTrue(any("G-code" in n for n in made.notes))
        self.source.printers = [P1S[1]]
        self.assertEqual(make(self.source)[1]["0.4"]["filament_start_gcode"], ["; start A1 mini\n"])

    def test_copy_made_in_orcaslicer(self):
        copy = own("My PETG", "SUNLU PETG @BBL X1C", nozzle_temperature=["238", "238"], filament_max_volumetric_speed=["18", "18"],
                   filament_start_gcode=["; mine\n"])
        source = cf.loaded_source(copy, serialized(SYSTEM["SUNLU PETG @BBL X1C"]))
        self.assertLessEqual({"filament_max_volumetric_speed", "filament_start_gcode", "nozzle_temperature"}, set(source.changed))
        self.assertNotIn("hot_plate_temp", source.changed)
        _, by_size = make(source, "My PETG")
        self.assertEqual([(d["nozzle_temperature"][0], d["filament_max_volumetric_speed"][0], d["filament_start_gcode"][0]) for d in by_size.values()],
                         [("238", "1", "; mine\n"), ("238", "18", "; mine\n"), ("238", "16", "; mine\n"), ("238", "16", "; mine\n")])

    def test_exported_copy_takes_nozzle_and_printer_from_its_parent(self):
        source, = cf.parse_sources(json.dumps({
            "name": "Mine", "inherits": "SUNLU PETG @BBL X1C", "filament_settings_id": ["Mine"],
            "filament_max_volumetric_speed": ["18"], "filament_start_gcode": ["; mine\n"]}).encode())
        _, by_size = make(source, "Mine")
        self.assertEqual([d["filament_max_volumetric_speed"][0] for d in by_size.values()], ["1", "18", "16", "16"])
        self.assertEqual(by_size["0.2"]["filament_start_gcode"], ["; mine\n"])

    def test_unknown_parent_starts_from_generic_and_takes_all(self):
        self.source.parent = "Nobody's PETG @BBL A1M"
        made, by_size = make(self.source)
        self.assertEqual(by_size["0.4"]["hot_plate_temp"], ["99"])
        self.assertEqual(by_size["0.2"]["filament_max_volumetric_speed"], ["1.5", "1.5"])
        self.assertTrue(any("Generic PETG" in n for n in made.notes))
        self.source.filament_type = "PPS"
        with self.assertRaisesRegex(cf.FilamentError, "no Nobody's PETG or Generic PPS preset"):
            make(self.source)

    def test_library_preset_for_any_printer_gets_the_nozzles_flow_limit(self):
        self.source.parent = "Elegoo Rapid PETG @System"
        _, by_size = make(self.source)
        self.assertEqual([d["filament_max_volumetric_speed"][0] for d in by_size.values()], ["1.5", "24", "12", "12"])
        self.assertEqual(by_size["0.2"]["compatible_printers"], [P1S[0]])

    def test_ids(self):
        first, _ = make(self.source)
        again, _ = make(self.source, existing=[own(f"Fast PETG @{P1S[1]}", filament_id="Pabc1234")])
        self.assertEqual(again.filament_id, "Pabc1234")  # more nozzle sizes of the same filament
        other, _ = make(self.source, existing=[own("Other", filament_id=first.filament_id)])
        self.assertNotEqual(other.filament_id, first.filament_id)

    def test_names(self):
        for name in ("", "  ", "a@b", "a/b", "a;b", "x" * 81, "end.", "SUNLU PETG", "Elegoo PLA Basic"):
            with self.subTest(name=name), self.assertRaises(cf.FilamentError):
                make(self.source, name)
        self.assertEqual(cf.suggest_name("SUNLU PETG @BBL X1C"), "SUNLU PETG (mine)")
        make(self.source, cf.suggest_name("SUNLU PETG @BBL X1C"))
        make(self.source, cf.suggest_name('My: "PETG"/fast @P1S'))


class FilesTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def test_never_replaces_a_preset(self):
        made, _ = make(cf.parse_sources(json.dumps(PROJECT).encode())[0])
        written, there = cf.write(self.dir, made.presets, {made.presets[0]["name"]})
        self.assertEqual((len(written), there), (3, [made.presets[0]["name"]]))
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "filament", "base"))), sorted(n + ".json" for n in written))
        self.assertEqual(cf.write(self.dir, made.presets, set())[0], [made.presets[0]["name"]])

    def test_presets_waiting_for_a_restart(self):
        made, _ = make(cf.parse_sources(json.dumps(PROJECT).encode())[0])
        written, _ = cf.write(self.dir, made.presets, set())
        waiting = cf.not_loaded(self.dir, [*written, "gone", "../../x"], {written[0]})
        self.assertEqual([f.name for f in waiting], written[1:])
        self.assertTrue(all(f.syncs for f in waiting))
        self.assertEqual([(r["name"], r["state"], r["nozzles"]) for r in cf.overview(waiting)], [("Fast PETG", "restart", ["0.4", "0.6", "0.8"])])


class ExportTest(unittest.TestCase):
    filaments = [
        own(f"Fast PETG @{P1S[0]}", filament_id="P4bbc6e6", printers=[P1S[0]], compatible=False, nozzle_temperature=["1", "1"]),
        own(f"Fast PETG @{P1S[1]}", filament_id="P4bbc6e6", nozzle_temperature=["2", "2"]),
        own("My copy", "SUNLU PETG @BBL X1C"),
    ]

    def test_one_preset_for_all_nozzle_sizes(self):
        presets, copies, _ = cf.export_presets(self.filaments)
        self.assertEqual(copies, ["My copy"])
        data, = presets
        self.assertEqual((data["name"], data["filament_id"], data["inherits"], data["type"]), ("Fast PETG", "P4bbc6e6", "", "filament"))
        self.assertEqual(data["compatible_printers"], P1S[:2])  # Configure AMS Slot offers it for both
        self.assertEqual(data["nozzle_temperature"], ["2", "2"])

    def test_own_filament_wins_over_a_library_one_of_that_name(self):
        path = os.path.join(tempfile.mkdtemp(), "x.zip")
        self.addCleanup(shutil.rmtree, os.path.dirname(path))
        result = fe.export([candidate("Elegoo PLA Basic @System")], path, [{"name": "Elegoo PLA Basic", "filament_id": "P1"}])
        self.assertEqual(result.exported, ["Elegoo PLA Basic"])
        with zipfile.ZipFile(io.BytesIO(result.content)) as zf:
            self.assertEqual(json.loads(zf.read(zf.namelist()[0]))["filament_id"], "P1")

    def test_overview(self):
        self.assertEqual([(r["name"], r["state"], r["nozzles"], r["parent"]) for r in cf.overview(self.filaments)],
                         [("Fast PETG", "ready", ["0.2", "0.4"], ""), ("My copy", "copy", ["0.4"], "SUNLU PETG")])


class SlotTest(unittest.TestCase):
    ids = cf.slot_ids([
        *ExportTest.filaments,
        own("Copy of mine", f"Fast PETG @{P1S[1]}"),
        own("Orphan", "Gone"),
        own("Loop", "Loop"),
        own("No id"),
    ])

    def reported(self, row, tray_id="GFG99"):
        status = {"connected": True, "state": "IDLE",
                  "ams": [{"id": 0, "tray": [{"id": 0, "tray_type": "PETG", "tray_color": "000000FF", "tray_info_idx": tray_id}]}]}
        push = json.loads(bd.push_status(status, 1, slot_presets={"0": {"ams_id": 0, "tray_id": 0, **row}}, own_ids=self.ids))
        return push["print"]["ams"]["ams"][0]["tray"][0]["tray_info_idx"]

    def test_names_to_ids(self):
        self.assertEqual(self.ids, {"fast petg": "P4bbc6e6", "copy of mine": "P4bbc6e6", "my copy": bd.library_filament_id("SUNLU PETG")})

    def test_configure_ams_slot_and_k_profiles_leave_a_generic_id(self):
        row = {"preset_id": "local_7", "preset_name": "Fast PETG", "tray_info_idx": "GFG99"}
        self.assertEqual(self.reported(row), "P4bbc6e6")
        self.assertEqual(self.reported({**row, "preset_name": "FAST PETG @Bambu Lab P1S 0.4 nozzle"}), "P4bbc6e6")

    def test_an_assigned_spool_has_the_id_itself(self):
        row = {"preset_id": "local_7", "preset_name": "Fast PETG", "tray_info_idx": "P4bbc6e6"}
        self.assertEqual(self.reported(row, "P4bbc6e6"), "P4bbc6e6")

    def test_not_after_the_spool_was_changed(self):
        row = {"preset_id": "local_7", "preset_name": "Fast PETG", "tray_info_idx": "GFG99"}
        self.assertEqual(self.reported(row, "GFA00"), bd.orca_filament_id("GFA00"))
        self.assertEqual(self.reported({**row, "preset_id": "GFSG99"}), bd.orca_filament_id("GFG99"))


class ImportTest(unittest.TestCase):
    def setUp(self):
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        self.host = FakeHost()
        self.service = svc.Service(self.host, None)
        self.service.client = BambuddyClient(Connection(base_url=self.server.url, api_key="k"))
        self.server.route("GET", "/api/v1/local-presets/", body={"filament": [{"name": "Fast PETG"}, {"name": "X @P1S"}], "printer": []})

    def send(self, status, body):
        self.server.route("POST", "/api/v1/local-presets/import", status=status, body=body)
        self.service.send_filaments(b"PK-zip")
        return self.host.last("filaments_sent")

    def test_imported(self):
        reply = self.send(200, {"success": True, "imported": 1, "skipped": 2, "errors": []})
        self.assertEqual((reply["ok"], reply["imported"], reply["skipped"]), (True, 1, 2))
        body = next(r for r in self.server.requests if r["method"] == "POST")["body"]
        self.assertIn(b'name="file"; filename="bambuddy-filaments.zip"', body)
        self.assertIn(b"PK-zip", body)
        self.assertEqual(self.host.last("filaments_remote")["names"], ["fast petg", "x"])

    def test_an_api_key_may_not_import(self):
        reply = self.send(403, {"detail": "API keys cannot be used for administrative operations"})
        self.assertEqual((reply["ok"], reply["manual"], reply["error"]), (False, True, None))

    def test_other_failures(self):
        reply = self.send(500, {"detail": "boom"})
        self.assertTrue(reply["manual"] and reply["error"])
        reply = self.send(200, {"imported": 0, "skipped": 0, "errors": ["a.json: Invalid JSON"]})
        self.assertEqual((reply["ok"], reply["manual"], reply["error"]), (False, False, "a.json: Invalid JSON"))
        self.service.client = None
        self.service.send_filaments(b"")
        self.assertTrue(self.host.last("filaments_sent")["manual"])


class FakePreset:
    is_default = is_project_embedded = is_external = False

    def __init__(self, name, values, system=True, file="", compatible=True, visible=True):
        self.name, self.values, self.is_system, self.file = name, serialized(values), system, file
        self.is_compatible, self.is_visible = compatible, visible

    def config_keys(self):
        return list(self.values)

    def config_value(self, key):
        return self.values.get(key)


class PageTest(unittest.TestCase):
    """The Filaments page against a fake OrcaSlicer: add from a file, export, restart, sync."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        self.user = os.path.join(self.dir, "user", "default")
        os.makedirs(os.path.join(self.user, "filament"))
        self.server = FakeServer()
        self.addCleanup(self.server.close)
        bambuddy_routes(self.server, printers=[{"id": 1, "name": "P1S", "model": "P1S", "serial_number": "01P", "is_active": True}])
        self.addCleanup(sys.modules.pop, "orca_bambuddy.orca_adapter", None)
        self.start()

    def start(self):
        """OrcaSlicer (re)starts: it reads the user's preset files."""
        filaments = [FakePreset(n, v) for n, v in SYSTEM.items()]
        for folder, _, files in os.walk(os.path.join(self.user, "filament")):
            for name in files:
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    data = json.load(f)
                values = {**SYSTEM.get(data["inherits"], {}), **data}
                filaments.append(FakePreset(data["name"], {k: v for k, v in values.items() if k != "filament_id"}, False,
                                            os.path.join(folder, name), P1S[1] in values["compatible_printers"]))
        printers = [FakePreset(p, {"printer_model": "Bambu Lab P1S", "printer_variant": n, "nozzle_diameter": n}) for p, n in zip(P1S, SIZES)]

        def collection(items):
            return types.SimpleNamespace(size=lambda: len(items), preset=lambda i: items[i])

        orca = fake_orca(os.path.join(self.dir, "storage"), lambda **kw: None)
        bundle = types.SimpleNamespace(filaments=collection(filaments), printers=collection(printers), prints=collection([]))
        orca.host.preset_bundle = lambda: bundle
        orca.host.app_info = lambda: {"is_signed_in": False, "is_bambu_signed_in": False}
        with mock.patch.dict(sys.modules, {"orca": orca}):
            sys.modules.pop("orca_bambuddy.orca_adapter", None)
            adapter = importlib.import_module("orca_bambuddy.orca_adapter")
        adapter.plugin_location = lambda: (os.path.join(self.dir, "orca_plugins"), "key", "")
        self.page = adapter.BambuddyPage()
        self.messages = []
        self.page.post_message = self.messages.append
        self.page.on_load()
        self.service = self.page.service
        self.service.client = BambuddyClient(Connection(base_url=self.server.url, api_key="k"))
        self.service._printers = self.service.client.printers()

    def send(self, message, kind):
        with mock.patch.object(self.service, "ensure_started"):
            self.page.on_message(message)
        return next(m for m in reversed(self.messages) if m["type"] == kind)

    def file(self, data):
        raw = base64.b64encode(json.dumps(data).encode()).decode()
        return self.send({"type": "read_filament_file", "file": "x.3mf", "method": 0, "raw": raw}, "filament_file")

    def test_add_from_a_project_then_sync(self):
        reply = self.file(PROJECT)
        self.assertEqual([f["name"] for f in reply["filaments"]], ["Fast PETG", "Bambu PLA Basic (mine)"])
        reply = self.send({"type": "add_filament", "index": 0, "name": "Fast PETG"}, "filament_added")
        self.assertEqual((reply["ok"], reply["nozzles"]), (True, list(SIZES)), reply)
        # Exported at once, before OrcaSlicer has loaded it.
        self.assertEqual(next(m for m in self.messages if m["type"] == "filaments_exported")["exported"],
                         ["Fast PETG", "Elegoo Rapid PETG"])  # and the ticked library filament
        self.assertEqual(self.send({"type": "filaments"}, "filaments")["rows"][0]["state"], "restart")
        reply = self.send({"type": "add_filament", "index": 0, "name": "Fast PETG"}, "filament_added")
        self.assertIn("already have", reply["error"])
        self.start()
        rows = self.send({"type": "filaments"}, "filaments")["rows"]
        self.assertEqual([(r["name"], r["state"], r["nozzles"]) for r in rows], [("Fast PETG", "ready", list(SIZES))])
        self.assertRegex(self.service.own_filament_ids["fast petg"], "^P[0-9a-f]{7}$")

    def test_make_a_copy_sync(self):
        with open(os.path.join(self.user, "filament", "My PETG.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "My PETG", "from": "User", "inherits": "SUNLU PETG @BBL X1C", "nozzle_temperature": ["238", "238"]}, f)
        self.start()
        row, = self.send({"type": "filaments"}, "filaments")["rows"]
        self.assertEqual((row["state"], row["suggest"]), ("copy", "My PETG"))
        self.assertEqual(self.send({"type": "export_filaments"}, "filaments_exported")["copies"], ["My PETG"])
        reply = self.send({"type": "add_filament", "preset": row["preset"], "name": row["suggest"]}, "filament_added")
        self.assertTrue(reply["ok"], reply)
        self.start()
        row, = self.send({"type": "filaments"}, "filaments")["rows"]
        self.assertEqual((row["state"], row["nozzles"]), ("ready", list(SIZES)))
        self.assertTrue(os.path.isfile(os.path.join(self.user, "filament", "My PETG.json")))  # the copy is left alone

    def test_system_filament_as_the_start(self):
        reply = self.send({"type": "add_filament", "preset": "SUNLU PETG @BBL X1C", "name": "SUNLU PETG (mine)"}, "filament_added")
        self.assertTrue(reply["ok"], reply)

    def test_errors_are_shown(self):
        self.assertIn("Choose the file again", self.send({"type": "add_filament", "index": 0, "name": "x"}, "filament_added")["error"])
        self.assertTrue(self.file({"type": "process"})["error"])
        self.assertTrue(self.send({"type": "read_filament_file", "raw": "!!"}, "filament_file")["error"])
        self.assertTrue(self.send({"type": "read_filament_file", "path": "/no/such.3mf"}, "filament_file")["error"])
        self.service._printers = []
        self.assertIn("No printers", self.send({"type": "add_filament", "preset": "x", "name": "x"}, "filament_added")["error"])


if __name__ == "__main__":
    unittest.main()
