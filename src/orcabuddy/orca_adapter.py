"""Everything that touches OrcaSlicer's plugin API (the embedded ``orca`` module).

Verified against OrcaSlicer v2.5.0-alpha (git 3880f2c, 2026-10-16): src/slic3r/plugin/*,
the printerAgent and pages capability bindings, and plugin/host/PluginHostUi.cpp; the
permission model also against v2.5.0-beta, and the camera against IPrinterAgent.hpp and
MediaPlayCtrl.cpp of all three. v2.5.0-rc (af2ffb8c) has the beta's plugin sources unchanged.
The plugin API is alpha; keep calls to it in this file.
"""

from __future__ import annotations

# Codecs the stdlib imports on first use: socket.getaddrinfo needs idna (and stringprep),
# zipfile needs cp437. Import them while the plugin loads. On the plugin's threads,
# OrcaSlicer 2.5.0-beta refuses the bytecode-cache write of a first import and queues a
# permission prompt for a target-less "open" (see NOTES.md).
import base64
import encodings.cp437  # noqa: F401
import encodings.idna  # noqa: F401
import json
import logging
import os
import subprocess
import sys
import threading
import time
import webbrowser

import orca

from . import bambu_dialect as bd
from . import custom_filaments, filament_export, printer_presets
from . import service as svc
from . import ui
from .camera_relay import RELAY_ORIGIN

__version__ = "0.8.0"
AGENT_CAPABILITY = "OrcaBuddy printer agent"
PAGE_CAPABILITY = "OrcaBuddy"
# Up to 0.7.0 this plugin was orca-bambuddy: its settings are stored under this name.
OLD_AGENT_CAPABILITY = "Bambuddy printer agent"
AGENT_NOT_STARTED = (
    "OrcaBuddy: OrcaSlicer selected this printer preset before the OrcaBuddy printer agent was "
    "ready, so the Device tab does not list your Bambuddy printers. Select another printer "
    "preset and then this one again."
)

OLD_PRESET_SELECTED = (
    "OrcaBuddy: this printer preset still uses the plugin's old name. Open the OrcaBuddy tab, Setup, press "
    "Create or update presets, and restart OrcaSlicer."
)

OWN_FILAMENTS_TTL_S = 30  # how often OrcaSlicer's presets are read again for the slots' filament ids

log = logging.getLogger("orcabuddy")
if not log.handlers:
    # stderr is teed into OrcaSlicer's data_dir()/log/python_*.log
    _handler = logging.StreamHandler(sys.stderr)
    _handler.setFormatter(logging.Formatter("[orcabuddy] %(levelname)s %(message)s"))
    log.addHandler(_handler)
    log.setLevel(logging.INFO)


class Host:
    """The slicer side of service.Service. Every method may be called from any thread."""

    # OrcaSlicer fades Regular/PrintInfo after 10 s and Important after 20 s; Warning and
    # Error stay until dismissed (NotificationManager::get_standard_duration). After a print
    # OrcaSlicer jumps to the Device tab, so anything shorter than Important is easily missed.
    LEVELS = {
        "info": "ImportantNotificationLevel",
        "success": "ImportantNotificationLevel",
        "warning": "WarningNotificationLevel",
        "error": "ErrorNotificationLevel",
    }

    def __init__(self):
        self.page = None  # OrcaBuddyPage capability, once loaded

    def post_page(self, message: dict) -> None:
        page = self.page
        if page is not None:
            try:
                page.post_message(message)  # marshalled to the UI thread by the host
            except Exception:  # noqa: BLE001 - the page may be gone
                log.debug("post_message failed", exc_info=True)

    def notify(self, level: str, text: str, link_text: str = "", on_click=None) -> None:
        lvl = getattr(orca.host.ui.NotificationLevel, self.LEVELS.get(level, "RegularNotificationLevel"))

        def clicked():
            if on_click and not RUNTIME.stopped:
                on_click()
            return True

        try:
            orca.host.ui.push_notification(lvl, text, hyper_text=link_text or "", on_click=clicked if on_click else None)
        except Exception:  # noqa: BLE001 - e.g. no plater yet during startup
            log.warning("Notification not shown: %s", text)

    def open_url(self, url: str) -> None:
        # One process with one fixed command line (see launch_command). No DEVNULL redirects:
        # opening os.devnull is a file access OrcaSlicer would ask about too.
        command, _ = launch_command(url)
        try:
            if command is None:
                os.startfile(url)  # noqa: S606
            else:
                subprocess.Popen(command, start_new_session=True)  # noqa: S603
        except FileNotFoundError:
            webbrowser.open(url)  # no xdg-open: let Python look for a browser
        except OSError as e:
            log.warning("Could not open %s: %s", url, e)
            self.notify("warning", f"OrcaBuddy: could not open the browser ({e}). Open {url} yourself.")


class Runtime:
    """Shared state of the plugin's capabilities: one service, one config holder."""

    def __init__(self):
        self.host = Host()
        self.service: svc.Service | None = None
        self.agent = None  # the capability that stores the settings
        self.users = 0
        self.network_grant: str | None = None  # see declare_permissions()
        self.inactive_reported = False  # see OrcaBuddyAgent._check_live()
        self.own_ids_read = 0.0

    @property
    def stopped(self) -> bool:
        return self.service is None or self.service.stopped

    def attach(self) -> svc.Service:
        if self.service is None:
            storage = None
            try:
                storage = orca.host.plugin.storage()
            except Exception:  # noqa: BLE001
                log.warning("No plugin storage folder; remembered printers will not persist")
            self.service = svc.Service(self.host, storage)
            self.service.network_grant = self.network_grant
        self.users += 1
        return self.service

    def detach(self) -> None:
        self.users -= 1
        if self.users <= 0 and self.service is not None:
            self.service.stop()
            self.service = None

    def reload_config(self) -> None:
        """Re-read the stored settings (call on the UI thread)."""
        if self.agent is None or self.service is None:
            return
        try:
            stored = json.loads(self.agent.get_config() or "{}")
        except ValueError:
            stored = {}
        if svc.merge_settings(stored) != self.service.cfg:
            self.service.configure(stored)

    def refresh_own_filaments(self, max_age: float = 0.0) -> None:
        """Tell the service which filaments the user has made (call on the UI thread)."""
        now = time.monotonic()
        if self.service is None or (max_age and self.own_ids_read and now - self.own_ids_read < max_age):
            return
        self.own_ids_read = now
        try:
            self.service.own_filament_ids = custom_filaments.slot_ids(user_filaments())
        except Exception:  # noqa: BLE001 - slots then sync as without own filaments
            log.warning("OrcaSlicer's user filaments not read", exc_info=True)

    def save_settings(self, update: dict) -> tuple[bool, str]:
        if self.agent is None or self.service is None:
            return False, f"Enable the '{AGENT_CAPABILITY}' capability in the Plugins dialog; it stores the settings."
        try:
            cfg = svc.apply_settings_update(self.service.cfg, update)
        except ValueError as e:
            return False, str(e)
        if not self.agent.save_config(json.dumps(cfg)):
            return False, "OrcaSlicer could not save the settings."
        self.service.configure(cfg)
        return True, ""


RUNTIME = Runtime()


def launch_command(url: str) -> tuple[list[str] | None, str]:
    """How Host.open_url starts the browser: (command, or None for os.startfile; the target
    OrcaSlicer's audit hook reports for it).

    One system opener instead of webbrowser, which runs xdg-settings and then tries browser
    after browser: on 2.5.0-beta every attempt is a permission prompt for that exact command
    line. The target is what declare_permissions asks for, so it must match verbatim:
    str(args) for subprocess.Popen, the path for os.startfile.
    """
    if sys.platform == "win32":
        return None, url
    command = ["open", url] if sys.platform == "darwin" else ["xdg-open", url]
    return command, str(command)


def plugin_location(module_file: str = __file__) -> tuple[str, str, str] | None:
    """(orca_plugins folder, plugin key, storage folder) of this installation.

    Found from this file's path, because orca.host.plugin.storage() is not available while
    the plugin loads (2.5.0-beta). A local wheel is extracted to
    orca_plugins/<key>.whl/__whl_extracted__/ (key: the wheel's stem), an OrcaCloud one to
    orca_plugins/_subscribed/<user>/<key>/__whl_extracted__/ (key: its UUID). Their storage
    folders are plugin_data/<key> and plugin_data/_subscribed/<user>/<key>
    (PluginManager::get_storage_dir).
    """
    parts = os.path.normpath(os.path.abspath(module_file)).split(os.sep)
    if "__whl_extracted__" not in parts:
        return None
    i = parts.index("__whl_extracted__")
    if i >= 3 and parts[i - 3] == "_subscribed":
        root, key = parts[: i - 3], parts[i - 1]
        storage = [*root, "plugin_data", "_subscribed", parts[i - 2], key]
    else:
        folder = parts[i - 1]
        root, key = parts[: i - 1], folder[: -len(".whl")] if folder.endswith(".whl") else folder
        storage = [*root, "plugin_data", key]
    return os.sep.join(root), key, os.sep.join(storage)


def saved_agent_settings(plugins_dir: str, key: str) -> tuple[dict | None, str | None]:
    """(settings, plugin key they belong to) from OrcaSlicer's plugin config store.

    This installation's own settings, or, while it has none, those of another installation
    of this plugin: a local wheel and an OrcaCloud subscription have different plugin keys,
    so switching between them would otherwise start from empty settings. Of several, the one
    under the current name before the old one, with the highest plugin version, saved last. (None, None) when there are
    none. Raises OSError or ValueError when the store cannot be read.
    """
    with open(os.path.join(plugins_dir, "config.json"), encoding="utf-8") as f:
        entries = [e for e in json.load(f).get("config") or [] 
                   if e.get("capability") in (AGENT_CAPABILITY, OLD_AGENT_CAPABILITY)]
    own = [e for e in entries if e.get("plugin_key") == key]
    if own:
        return own[-1].get("cap_config") or {}, key
    others = [(n, e) for n, e in enumerate(entries) if isinstance(e.get("cap_config"), dict) and e["cap_config"].get("base_url")]
    if not others:
        return None, None

    def rank(item):
        n, entry = item
        version = tuple(int(p) if p.isdigit() else 0 for p in str(entry.get("plugin_version") or "").split("."))
        return entry.get("capability") == AGENT_CAPABILITY, version, n

    best = max(others, key=rank)[1]
    return best["cap_config"], best.get("plugin_key")


def load_permission_targets() -> dict:
    """The Bambuddy URL and export folder, before the capabilities exist: from the plugin
    config store (see saved_agent_settings), else from the copy the service keeps in
    state.json."""
    location = plugin_location()
    if location is None:
        return {}
    plugins_dir, key, storage = location
    try:
        cfg, _ = saved_agent_settings(plugins_dir, key)
        if cfg is not None:
            cfg = svc.merge_settings(cfg)
            return {"base_url": cfg["base_url"], "export_folder": svc.export_folder(cfg)}
    except (OSError, ValueError, AttributeError) as e:
        log.info("Plugin config store not readable at load (%s); using state.json", e)
    return svc.StateStore(storage).data.get("permission_targets") or {}


def adopt_settings_of_other_installation(agent) -> None:
    """Save another installation's settings as this one's while it has none of its own,
    the same ones load_permission_targets used for the permission request."""
    location = plugin_location()
    if location is None:
        return
    plugins_dir, key, _ = location
    try:
        cfg, source = saved_agent_settings(plugins_dir, key)
    except (OSError, ValueError, AttributeError):
        return
    if cfg is None or source == key:
        return
    if agent.save_config(json.dumps(svc.merge_settings(cfg))):
        log.info("Settings copied from the plugin installation %s", source)
        RUNTIME.host.notify("info", "OrcaBuddy: settings copied from the other installation of this plugin.")


def declare_permissions() -> str | None:
    """Ask OrcaSlicer for what the plugin's threads need, while the plugin loads.

    OrcaSlicer 2.5.0-beta audits threads a plugin starts, and refuses a first access made
    off the UI thread. Grants made at runtime are exact paths and URLs, which never match
    the next job's temp file or the next status URL. Only a load-time request gives folder
    trees ("<dir>/*") and a whole host (scheme://host). See NOTES.md.

    Returns the host granted ("" for none), or None on 2.5.0-alpha, whose request_permissions()
    takes only fs_read and whose plugin threads are not audited.
    """
    targets = {}
    try:
        targets = load_permission_targets()
    except Exception:  # noqa: BLE001
        log.warning("Settings not readable at load; asking only for the default folders", exc_info=True)
    folders = [svc.orca_model_temp_dir(), targets.get("export_folder") or svc.export_folder({})]
    origin = svc.network_origin(targets.get("base_url", ""))
    # The links to Bambuddy all start this one command (Service.open_bambuddy).
    process = [launch_command(svc.dashboard_url(targets["base_url"]))[1]] if origin else []
    # The camera relay listens on 127.0.0.1: a socket.bind the audit matches against a
    # scheme://host grant (PluginAuditManager.cpp, network_permission_matches).
    network = list(dict.fromkeys([origin, RELAY_ORIGIN])) if origin else []
    try:
        orca.request_permissions(
            fs_read=[os.path.join(f, "*") for f in folders],
            threading=True,
            network=network,
            process=process,
        )
    except TypeError:
        return None
    log.info("Permissions requested: %s, network %s, process %s", folders, network or "none", process)
    return origin


def selected_printer_agent() -> str:
    """The printer agent id the selected printer preset asks for ("" for the default)."""
    try:
        return orca.host.preset_bundle().full_config_value("printer_agent") or ""
    except Exception:  # noqa: BLE001
        return ""


def slicer_context() -> dict:
    """Printer preset name and print host, for remembering and matching (UI thread)."""
    ctx = {}
    try:
        bundle = orca.host.preset_bundle()
        ctx["printer_preset"] = bundle.current_printer_preset().name
        ctx["print_host"] = bundle.full_config_value("print_host") or ""
    except Exception:  # noqa: BLE001
        pass
    return ctx


def library_filament_candidates() -> list[filament_export.Candidate]:
    """The system filament presets ticked in OrcaSlicer for the selected printer (UI thread).

    is_visible is the tick of OrcaSlicer's filament selection dialog, is_compatible is
    relative to the selected printer preset. The values come resolved through "inherits", as
    the plugin API serializes them (PluginHostPresets.cpp: Preset.config_keys, config_value,
    config_value_or_none -> ConfigBase::opt_serialize). Present in 2.5.0-alpha to 2.5.3.
    """
    filaments = orca.host.preset_bundle().filaments
    found = []
    for i in range(filaments.size()):
        preset = filaments.preset(i)
        if not (preset.is_system and preset.is_visible and preset.is_compatible):
            continue

        def read_config(preset=preset):
            return {key: preset.config_value(key) for key in preset.config_keys()}

        found.append(filament_export.Candidate(preset.name, read_config))
    return found


_FILE_IDS: dict[str, tuple[float, str]] = {}  # preset file -> (mtime, filament_id)


def _preset_file_id(path: str) -> str:
    """The filament_id in a user preset's file. The plugin API has no accessor for
    Preset::filament_id; Preset::save writes it for a preset that inherits from nothing."""
    try:
        mtime = os.stat(path).st_mtime
        known = _FILE_IDS.get(path)
        if known is None or known[0] != mtime:
            data = custom_filaments.read_preset_file(path)
            known = _FILE_IDS[path] = (mtime, custom_filaments.file_filament_id(data))
        return known[1]
    except OSError:
        return ""


def _read_config(preset) -> dict:
    return {key: preset.config_value(key) for key in preset.config_keys()}


def _printers_of(preset) -> list[str]:
    return filament_export.unescape_strings(preset.config_value("compatible_printers") or "")


def _user_filament(preset) -> custom_filaments.UserFilament:
    inherits = filament_export.unescape_string(preset.config_value("inherits") or "")
    return custom_filaments.UserFilament(
        preset.name, inherits, "" if inherits or not preset.file else _preset_file_id(preset.file),
        bool(preset.is_compatible), _printers_of(preset), lambda: _read_config(preset),
    )


def user_filaments() -> list[custom_filaments.UserFilament]:
    """The filament presets the user made or imported (UI thread)."""
    filaments = orca.host.preset_bundle().filaments
    found = []
    for i in range(filaments.size()):
        preset = filaments.preset(i)
        if not (preset.is_system or preset.is_default or preset.is_project_embedded):
            found.append(_user_filament(preset))
    return found


def system_filaments() -> list[custom_filaments.SystemFilament]:
    """All of OrcaSlicer's own filament presets, ticked or not, for any printer (UI thread)."""
    filaments = orca.host.preset_bundle().filaments
    found = []
    for i in range(filaments.size()):
        preset = filaments.preset(i)
        if preset.is_system:
            found.append(custom_filaments.SystemFilament(
                preset.name, lambda preset=preset: _printers_of(preset), lambda preset=preset: _read_config(preset)))
    return found


def filament_source(name: str) -> custom_filaments.Source:
    """A filament preset OrcaSlicer has loaded, as the source of a new one (UI thread)."""
    filaments = orca.host.preset_bundle().filaments
    presets = {}
    for i in range(filaments.size()):
        preset = filaments.preset(i)
        presets.setdefault(preset.name, preset)
    preset = presets.get(name)
    if preset is None:
        raise custom_filaments.FilamentError(f"OrcaSlicer no longer has the preset {name}.")
    filament = _user_filament(preset)
    if preset.is_system:  # its own parent is a base preset OrcaSlicer does not list
        filament.inherits = ""
        parent = preset
    else:
        parent = presets.get(filament.inherits) if filament.inherits else None
    return custom_filaments.loaded_source(filament, _read_config(parent) if parent is not None else None)


def printer_preset_context() -> dict:
    """OrcaSlicer's printer presets and the user preset folder it loads them from (UI thread).

    {"presets", "user_dir"}, or {"error"}. The plugin API names no preset folder, so it is the
    folder of the user's own presets (Preset.file, in data_dir()/user/<id>/), or "default"
    when no account is signed in (GUI_App: the folder of the signed-out user). Preset.file,
    is_external and is_project_embedded are in 2.5.0-alpha to 2.5.3 (PluginHostPresets.cpp).
    """
    location = plugin_location()
    if location is None:
        return {"error": "This plugin is not installed as an OrcaSlicer plugin, so it cannot find the preset folder."}
    user_root = os.path.join(os.path.dirname(location[0]), "user")
    bundle = orca.host.preset_bundle()
    presets, users = [], set()
    for n, collection in enumerate((bundle.printers, bundle.prints, bundle.filaments)):
        for i in range(collection.size()):
            p = collection.preset(i)
            if n == 0:
                presets.append({"name": p.name, "is_system": bool(p.is_system), **{
                    key: p.config_value(key) or ""
                    for key in ("printer_model", "printer_variant", "nozzle_diameter", "printer_agent",
                                "print_host_webui")}})
            if p.is_system or p.is_external or p.is_project_embedded or not p.file:
                continue
            try:
                rel = os.path.relpath(os.path.abspath(p.file), user_root)
            except ValueError:  # another drive
                continue
            parts = rel.split(os.sep)
            if parts[0] != ".." and len(parts) >= 3:
                users.add(parts[0])
    if not users:
        info = orca.host.app_info()
        if info.get("is_signed_in") is False and info.get("is_bambu_signed_in") is False:
            users.add("default")
    if len(users) != 1:
        return {"error": "Could not tell which preset folder OrcaSlicer uses. Save any preset of your own once "
                         "(for example a copy of a process preset), then try again."}
    return {"presets": presets, "user_dir": os.path.join(user_root, users.pop())}


def choose_action(file_label: str, target_label: str, default: str, options: dict, cancelled) -> dict | None:
    """Ask what to do with the plate, from OrcaSlicer's job thread: the action, and where
    Bambuddy has them, the library folder, the cost centre and "power off when done".
    ``options`` come from Service.send_options. None means cancel."""
    done = threading.Event()
    answer: dict = {}
    window = None

    def on_message(data):
        if isinstance(data, dict) and data.get("type") == "clear_plate":
            options["clear_plate"](lambda ok, message: window.post({"type": "plate", "ok": ok, "message": message}))

    def on_submit(data):
        answer.update(data if isinstance(data, dict) else {})
        if answer.get("dont_ask") and answer.get("action") in svc.ACTIONS:
            saved = {"ask_action": False, "default_action": answer["action"], "folder_id": svc.choice_folder(answer),
                     "auto_off_after": answer.get("auto_off_after") is True}
            if type(answer.get("cost_center_id")) is int:
                saved["cost_center_id"] = answer["cost_center_id"]
            RUNTIME.save_settings(saved)
        done.set()

    def on_close():
        done.set()

    folders = options.get("folders") or []
    billing = options.get("billing") or {}
    context = {
        "file": file_label, "target": target_label, "default": default, "preset": options.get("preset") or {},
        "folders": folders, "billing": billing, "plug": bool(options.get("plug")),
        "busy": options.get("busy"), "plate": options.get("plate"),
    }
    rows = sum(map(bool, (folders, billing.get("enabled"), options.get("plug"), options.get("busy"), options.get("plate"))))
    window = orca.host.ui.create_window(
        html=ui.chooser_html(context), title="Send to Bambuddy", width=540, height=340 + 46 * rows,
        on_message=on_message, on_close=on_close, style=orca.host.ui.WINDOW_MODAL, on_submit=on_submit,
    )
    while not done.wait(0.2):
        if cancelled():
            return None
    return answer if answer.get("action") in svc.ACTIONS else None


class OrcaBuddyAgent(orca.printer_agent.PrinterAgentBase):
    """Printer connection: Bambuddy printers in the device list, Print/Send go to Bambuddy."""

    def __init__(self):
        super().__init__()
        self.service = None

    def get_name(self):
        return AGENT_CAPABILITY

    def get_agent_info(self):
        return orca.printer_agent.AgentInfo(bd.AGENT_ID, "OrcaBuddy", __version__, "Print through a Bambuddy server")

    # -- lifecycle and settings --
    def on_load(self):
        self.service = RUNTIME.attach()
        RUNTIME.agent = self
        log.info("Filament ids from OrcaSlicer's bambu_filament_ids.json: %d", bd.load_orca_filament_ids())
        adopt_settings_of_other_installation(self)
        RUNTIME.reload_config()

    def on_unload(self):
        if RUNTIME.agent is self:
            RUNTIME.agent = None
        RUNTIME.detach()

    def get_default_config(self):
        return dict(svc.DEFAULT_SETTINGS)

    def get_filament_sync_mode(self):
        # The base answers None_ (IPrinterAgent), which hides the sidebar's filament sync button
        # for a Bambu preset with "bbl_use_printhost" on (Plater::on_config_change; the plugin's
        # presets turn it on for Device (Web), see printer_presets.py). Subscription is what
        # BBLPrinterAgent answers: the AMS list follows the status the agent pushes
        # (GUI_App's LAN message handler, DeviceManager::OnSelectedMachineChanged).
        return orca.printer_agent.FilamentSyncMode.Subscription

    def has_config_ui(self):
        return True

    def get_config_ui(self):
        return ui.CONFIG_HTML

    # -- host callbacks: store them; they may be None --
    def _store(self, key, fn):
        self.service.agent.callbacks[key] = fn
        return bd.OK

    def set_on_ssdp_msg_fn(self, fn): return self._store("ssdp", fn)
    def set_on_local_connect_fn(self, fn): return self._store("local_connect", fn)
    def set_on_local_message_fn(self, fn): return self._store("local_message", fn)
    def set_on_message_fn(self, fn): return self._store("message", fn)
    def set_on_user_message_fn(self, fn): return self._store("user_message", fn)
    def set_on_printer_connected_fn(self, fn): return self._store("printer_connected", fn)
    def set_on_subscribe_failure_fn(self, fn): return self._store("subscribe_failure", fn)
    def set_server_callback(self, fn): return self._store("server_error", fn)
    def set_queue_on_main_fn(self, fn): return self._store("queue_on_main", fn)

    # -- discovery and selection (UI thread: return at once, work on the worker) --
    def start_discovery(self, start, sending):
        RUNTIME.reload_config()
        self.service.ensure_started()
        log.info("start_discovery(start=%s)", start)
        RUNTIME.refresh_own_filaments(OWN_FILAMENTS_TTL_S)
        self.service.agent.live = bool(start)
        self.service.agent.next_announce = 0.0
        return True

    def get_user_selected_machine(self):
        return self.service.agent.selected

    def set_user_selected_machine(self, dev_id):
        self.service.agent.selected = dev_id or ""
        return bd.OK

    def connect_printer(self, params):
        RUNTIME.reload_config()
        self.service.ensure_started()
        log.info("connect_printer(%s)", params.dev_id)
        RUNTIME.refresh_own_filaments(OWN_FILAMENTS_TTL_S)
        self.service.agent.connected = params.dev_id
        self.service.submit_device(self.service.agent_connect, params.dev_id, params.password)
        return bd.OK

    def disconnect_printer(self):
        self.service.agent.connected = None
        return bd.OK

    # -- camera: the Device tab plays the URL with OrcaSlicer's own FFmpeg (MediaPlayCtrl::Play,
    # wxMediaCtrl3::PlayFfmpeg). Both are read on the UI thread at every Device tab update, and
    # a change of either stops a playing stream (MediaPlayCtrl::SetMachineObject).
    def get_camera_stream_mode(self):
        return orca.printer_agent.CameraStreamMode.HTTP  # the relay on 127.0.0.1 is plain HTTP

    def get_camera_url(self):
        try:
            return self.service.camera_url() if self.service else ""
        except Exception:  # noqa: BLE001 - called every second; an empty URL disables the camera
            log.debug("get_camera_url failed", exc_info=True)
            return ""

    def send_message(self, dev_id, json_str, qos, flag):
        return self.service.agent_command(dev_id, json_str)

    def send_message_to_printer(self, dev_id, json_str, qos, flag):
        return self.service.agent_command(dev_id, json_str)

    # -- jobs (OrcaSlicer job threads) --
    def _job(self, kind, params, update_fn, cancel_fn):
        log.info("%s job for %s: plate %s, %s", kind, params.dev_id, params.plate_index, params.filename)
        update = update_fn or (lambda *a: None)
        cancelled = cancel_fn or (lambda: False)
        target = self.service.printer_name(params.dev_id)

        def choose(default, options):
            title = self.service.agent.job_titles.get(params.dev_id)
            return choose_action(svc.job_name_from_params(params, title), target, default, options, cancelled)

        return self.service.agent_job(kind, params, update, cancelled, choose)

    def on_lifecycle_event(self, event, ctx):
        # OrcaSlicer raises these on the job thread right before start_local_print() /
        # start_send_gcode_to_sdcard(), with the job name from its print dialog. PrintParams
        # does not carry that name for MakerWorld projects (it holds the MakerWorld title).
        if event in (orca.LifecycleEvent.PrintJobStarted, orca.LifecycleEvent.SendJobStarted):
            if ctx.device_id.startswith(bd.DEV_ID_PREFIX) and ctx.name:
                self.service.agent.job_titles[ctx.device_id] = ctx.name
        elif event in (orca.LifecycleEvent.NewProject, orca.LifecycleEvent.ProjectOpened,
                       orca.LifecycleEvent.ObjectAdded, orca.LifecycleEvent.PlateSelected):
            self._check_live()

    def _check_live(self):
        # OrcaSlicer 2.5 picks the printer agent of the selected preset at startup, sometimes
        # before this plugin has registered it (the plugin loads on another thread), and does
        # not pick it again afterwards. The agent is then never started (start_discovery), and
        # the Device tab lists no Bambuddy printers. A plugin cannot select a preset, so say
        # what to do, once.
        if RUNTIME.inactive_reported or self.service is None or self.service.agent.live:
            return
        selected = selected_printer_agent()
        if selected == printer_presets.OLD_AGENT_ID:
            RUNTIME.inactive_reported = True
            RUNTIME.host.notify("warning", OLD_PRESET_SELECTED)
            return
        if selected != bd.AGENT_ID:
            return
        RUNTIME.inactive_reported = True
        log.warning("The selected printer preset uses the OrcaBuddy agent, but OrcaSlicer has not started it")
        RUNTIME.host.notify("warning", AGENT_NOT_STARTED)

    def start_send_gcode_to_sdcard(self, params, update_fn, cancel_fn, wait_fn):
        if params.project_name == "verify_job":
            return bd.OK  # OrcaSlicer's LAN check before a print; Bambuddy is checked on connect
        return self._job("send", params, update_fn, cancel_fn)

    def start_local_print(self, params, update_fn, cancel_fn):
        return self._job("print", params, update_fn, cancel_fn)

    def start_local_print_with_record(self, params, update_fn, cancel_fn, wait_fn):
        return self._job("print", params, update_fn, cancel_fn)

    def start_print(self, params, update_fn, cancel_fn, wait_fn):
        return self._job("print", params, update_fn, cancel_fn)

    def start_sdcard_print(self, params, update_fn, cancel_fn):
        return bd.ERR_NOT_SUPPORTED

    # -- binding and certificates: nothing to do, Bambuddy owns the printers --
    def bind_detect(self, dev_ip, sec_link, detect):
        detect.dev_id = dev_ip
        detect.dev_name = "Bambuddy"
        detect.connect_type = "lan"
        detect.bind_state = "free"
        return bd.OK

    def check_cert(self): return bd.OK
    def ping_bind(self, ping_code): return bd.OK
    def bind(self, dev_ip, dev_id, dev_model, sec_link, timezone, improved, update_fn): return bd.OK
    def unbind(self, dev_id): return bd.OK
    def request_bind_ticket(self): return (bd.OK, "")


class OrcaBuddyPage(orca.pages.PagesPluginCapabilityBase):
    """The OrcaBuddy tab: printer status, camera, tracked sends, manual send, settings."""

    def __init__(self):
        super().__init__()
        self.service = None
        self.file_sources = []  # the filaments of the file chosen under "Add a filament"

    def get_name(self):
        return PAGE_CAPABILITY

    def get_ui(self):
        return ui.PAGE_HTML

    def get_icon(self):
        # A 20 px tab icon in the style of OrcaSlicer's own (white strokes on the dark tab bar).
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "orcabuddy_tab.svg")

    def on_load(self):
        self.service = RUNTIME.attach()
        RUNTIME.host.page = self

    def on_unload(self):
        if RUNTIME.host.page is self:
            RUNTIME.host.page = None
        RUNTIME.detach()

    def on_message(self, data):
        # UI thread: anything slow goes to the worker.
        s = self.service
        s.ensure_started()
        kind = data.get("type") if isinstance(data, dict) else None
        if kind == "ready":
            RUNTIME.reload_config()
            self.post_message(s.page_snapshot())
            s.page_heartbeat(True)
        elif kind == "heartbeat":
            s.page_heartbeat(bool(data.get("visible")))
            if data.get("visible"):
                RUNTIME.refresh_own_filaments(OWN_FILAMENTS_TTL_S)
        elif kind == "save_settings":
            ok, error = RUNTIME.save_settings(data.get("settings") or {})
            self.post_message(
                {"type": "saved", "ok": ok, "error": error, "notice": s.client_problem, "settings": svc.public_settings(s.cfg)}
            )
            if ok:
                s.submit(s.refresh_status, True)
        elif kind == "test":
            s.submit(s.run_test)
        elif kind == "refresh":
            s.submit(s.refresh_status, True)
        elif kind == "select":
            s.focus(data.get("printer_id"))
        elif kind == "snapshot" and data.get("printer_id") is not None:
            s.submit(s.snapshot, int(data["printer_id"]))
        elif kind == "open_bambuddy":
            s.open_bambuddy()
        elif kind == "export_filaments":
            self.export_filaments()
        elif kind == "filaments":
            self.show_filaments()
        elif kind == "read_filament_file":
            self.read_filament_file(data)
        elif kind == "add_filament":
            self.add_filament(data)
        elif kind == "show_filament_export":
            s.show_filament_export()
        elif kind == "list_exports":
            s.submit(s.list_exports)
        elif kind == "describe" and data.get("path"):
            s.submit(s.describe_file, os.path.expanduser(data["path"]), slicer_context())
        elif kind == "check" and data.get("path"):
            s.submit(s.page_check, data["path"], data.get("target"), data.get("action"))
        elif kind == "send":
            s.page_send(data, slicer_context())
        elif kind == "send_options":
            pid = data.get("printer_id")
            s.submit(s.page_send_options, pid if type(pid) is int else None)
        elif kind == "queue":
            s.submit(s.queue_refresh)
        elif kind == "history":
            offset = data.get("offset")
            s.submit(s.queue_history, offset if type(offset) is int else 0)
        elif kind == "queue_action":
            s.submit(s.queue_action, data)
        elif kind == "printer_action":
            s.submit(s.printer_action, data)
        elif kind == "presets":
            self.printer_presets(data.get("action"))

    # -- the user's own filaments (custom_filaments.py). UI thread throughout: the presets are read
    # from OrcaSlicer, and its data folder may be read and written from here without a prompt
    # (PluginAuditManager.cpp, add_global_allowed_root(data_dir())).
    def own_filaments(self, user_dir=None):
        """Those OrcaSlicer has, and those the plugin wrote that it loads at its next start."""
        filaments = user_filaments()
        names = self.service.state.data.get("filaments") or []
        loaded = {f.name for f in filaments}
        waiting = [n for n in names if n not in loaded]
        if waiting:
            user_dir = user_dir or printer_preset_context().get("user_dir")
            if user_dir:
                filaments += custom_filaments.not_loaded(user_dir, waiting, loaded)
        return filaments

    def export_filaments(self):
        self.service.export_filaments(
            library_filament_candidates, lambda: custom_filaments.export_presets(self.own_filaments()))

    def show_filaments(self):
        reply = {"type": "filaments", "rows": [], "sources": [], "error": None}
        try:
            RUNTIME.refresh_own_filaments()
            reply["rows"] = custom_filaments.overview(self.own_filaments())
            filaments = orca.host.preset_bundle().filaments
            for i in range(filaments.size()):
                p = filaments.preset(i)
                if p.is_default or not (p.is_compatible or p.is_project_embedded) or (p.is_system and not p.is_visible):
                    continue
                group = "project" if p.is_project_embedded else "system" if p.is_system else "own"
                reply["sources"].append({"preset": p.name, "group": group, "suggest": custom_filaments.suggest_name(p.name)})
            self.service.submit(self.service.local_filaments)
        except Exception as e:  # noqa: BLE001 - e.g. a preset API missing in this OrcaSlicer
            log.exception("Filament list failed")
            reply["error"] = f"Could not read OrcaSlicer's filaments: {e}"
        self.post_message(reply)

    def read_filament_file(self, data):
        """The filaments of a file: the page sends the settings it cut out of it, or a path."""
        reply = {"type": "filament_file", "file": str(data.get("file") or ""), "filaments": [], "error": None}
        self.file_sources = []
        try:
            if data.get("path"):
                path = os.path.expanduser(str(data["path"]).strip().strip('"'))
                reply["file"] = os.path.basename(path)
                content = custom_filaments.read_file(path)
            else:
                raw = base64.b64decode(str(data.get("raw") or ""), validate=True)
                content = custom_filaments.inflate_entry(raw, int(data.get("method") or 0))
            self.file_sources = custom_filaments.parse_sources(content)
            reply["filaments"] = [{"name": custom_filaments.suggest_name(s.name), "parent": filament_export.filament_name(s.parent),
                                   "printer": s.printers[0] if s.printers else ""} for s in self.file_sources]
        except (OSError, ValueError) as e:  # FilamentError is a ValueError
            reply["error"] = str(e)
        self.post_message(reply)

    def add_filament(self, data):
        """Make a filament that syncs: one preset per nozzle size of the Bambuddy printers."""
        s = self.service
        reply = {"type": "filament_added", "ok": False, "error": None, "notes": []}
        try:
            models = [p.get("model") for p in s._printers if p.get("is_active", True)]
            if not models:
                raise ValueError("No printers from Bambuddy yet. Check the connection on the Printers page.")
            ctx = printer_preset_context()
            if ctx.get("error"):
                raise ValueError(ctx["error"])
            if data.get("preset"):
                source = filament_source(str(data["preset"]))
            else:
                index = data.get("index")
                if type(index) is not int or not 0 <= index < len(self.file_sources):
                    raise ValueError("Choose the file again.")
                source = self.file_sources[index]
            printers = printer_presets.plan(models, ctx["presets"], {}, set())
            existing = self.own_filaments(ctx["user_dir"])
            made = custom_filaments.make(source, data.get("name") or source.name, printers, system_filaments(), existing,
                                         keep_pressure_advance=data.get("keep_pa") is True)
            written, there = custom_filaments.write(ctx["user_dir"], made.presets, {f.name for f in existing})
            if not written:
                raise ValueError(f"You already have a filament called {made.name} for these printers. Choose another name, "
                                 "or delete it in OrcaSlicer first.")
            if s.storage_dir:
                os.makedirs(s.storage_dir, exist_ok=True)  # else state.json is not saved
            s.state.data["filaments"] = sorted({*(s.state.data.get("filaments") or []), *written})
            s.state.save()
            log.info("Filament %s (%s): %d presets written, %d there already", made.name, made.filament_id, len(written), len(there))
            if there:
                made.notes.append(f"{len(there)} nozzle size(s) existed already and were left as they are.")
            reply.update(ok=True, name=made.name, notes=made.notes,
                         nozzles=custom_filaments.nozzles_of(written))
        except (OSError, ValueError) as e:
            reply["error"] = str(e)
        except Exception as e:  # noqa: BLE001 - e.g. a preset API missing in this OrcaSlicer
            log.exception("Adding a filament failed")
            reply["error"] = f"Could not add the filament: {e}"
        self.post_message(reply)
        if reply["ok"]:
            self.show_filaments()
            self.export_filaments()

    def printer_presets(self, action=None):
        """The "- Bambuddy" printer presets (printer_presets.py). UI thread: the presets are
        read from OrcaSlicer, and files in its data folder may be written from here without a
        prompt (PluginAuditManager.cpp, add_global_allowed_root(data_dir()))."""
        s = self.service
        reply = {"type": "presets", "rows": [], "error": None, "message": None}
        models = [p.get("model") for p in s._printers if p.get("is_active", True)]
        try:
            if not models:
                raise ValueError("No printers from Bambuddy yet. Check the connection on the Printers page.")
            ctx = printer_preset_context()
            if ctx.get("error"):
                raise ValueError(ctx["error"])
            user_dir = ctx["user_dir"]
            owned = set(s.state.data.get("printer_presets") or [])
            web_url = svc.dashboard_url(s.cfg["base_url"]) if s.cfg["base_url"] else ""
            if action == "create":
                rows = printer_presets.plan(models, ctx["presets"], printer_presets.presets_on_disk(user_dir), owned,
                                            web_url)
                written = printer_presets.create(user_dir, rows, web_url)
                updated = printer_presets.update(user_dir, rows, web_url)
                owned |= set(written) | set(updated)
                changed = len(written) + len(updated)
                reply["message"] = (f"{changed} preset(s) written. Restart OrcaSlicer to use them."
                                    if changed else "Nothing to create or update.")
            elif action == "remove":
                removed, kept = printer_presets.remove(user_dir, sorted(owned))
                owned -= set(removed)
                reply["message"] = f"{len(removed)} preset(s) removed; they disappear after OrcaSlicer restarts." + (
                    f" Kept {len(kept)} you changed since." if kept else "")
            if action in ("create", "remove"):
                s.state.data["printer_presets"] = sorted(owned)
                s.state.save()
            reply["rows"] = printer_presets.plan(models, ctx["presets"], printer_presets.presets_on_disk(user_dir), owned,
                                                 web_url)
            reply["owned"] = len(owned)
        except (OSError, ValueError) as e:
            reply["error"] = str(e)
        except Exception as e:  # noqa: BLE001 - e.g. a preset API missing in this OrcaSlicer
            log.exception("Printer presets failed")
            reply["error"] = f"Could not read OrcaSlicer's presets: {e}"
        self.post_message(reply)


@orca.plugin
class OrcaBuddyPlugin(orca.base):
    def register_capabilities(self):
        RUNTIME.network_grant = declare_permissions()
        orca.register_capability(OrcaBuddyAgent)
        orca.register_capability(OrcaBuddyPage)
