# Settings

All settings are on the **Setup** page of the Bambuddy tab. Those on its **Connection** card are also in
**Plugins > orca-bambuddy > Config** (select *Bambuddy printer agent*); library folder, cost centre and
power are on the **Send defaults** card. Saved secrets are never shown
again: leave the field empty to keep one, or tick **Forget the saved ...** to remove it.

## Connection

| Setting | Default | Meaning |
|---|---|---|
| Bambuddy URL | empty | the address you open Bambuddy at. Required; [restart after changing it](getting-started.md#change-the-bambuddy-address) |
| API key | empty | required unless authentication is off in Bambuddy |
| Cloudflare Access | off | send a [service token](remote-access.md#cloudflare-access) |
| Extra HTTP headers | empty | for [other reverse proxies](remote-access.md#another-reverse-proxy) |
| Verify the server certificate | on | check Bambuddy's HTTPS certificate |
| CA file | empty | PEM file of [your own certificate](remote-access.md#https-with-your-own-certificate) |
| Timeout (s) | 15 | for each request; uploads may pause for up to 120 s |
| Upload limit (MB) | 0 | 0 means no limit, or 100 MB behind Cloudflare |
| Status refresh (s) | 5 | how often the Bambuddy tab refreshes while visible |

## Sending

| Setting | Default | Meaning |
|---|---|---|
| Default action | Print now | the action preselected for **Print**. **Send** never preselects Print now |
| Ask on every send | on | show the dialog with the choices each time |
| Library folder | top level | where uploads go |
| Cost centre | none | preselected when billing is on in Bambuddy |
| Power | off | preselect *switch off when done* for printers with a smart plug |
| Identical file in library | reuse | do not upload again what Bambuddy already has from this plugin |

These apply only to the [**Send** page](printing.md#send-an-exported-file):

| Setting | Default | Meaning |
|---|---|---|
| Printer choice | preselect the best match | or always choose yourself |
| Remember printer | on | remember the printer for each printer preset |
| Export folder | `~/Downloads` | where the page looks for exported files. Restart after changing it |

## Where everything is stored

`<data>` is OrcaSlicer's data folder: `%APPDATA%\OrcaSlicer` on Windows,
`~/Library/Application Support/OrcaSlicer` on macOS, `~/.config/OrcaSlicer` on Linux.

| What | Where |
|---|---|
| Settings, **with the API key, Cloudflare secret and extra headers in plain text** | `<data>/orca_plugins/config.json` |
| Remembered printers, hashes of uploaded files, a copy of the URL and export folder | `<data>/orca_plugins/plugin_data/<plugin key>/state.json` |
| Filaments exported for Bambuddy | `<data>/orca_plugins/plugin_data/<plugin key>/bambuddy-filaments.zip` |
| Permissions you granted | `<data>/orca_plugins/<plugin folder>/.install_state.json` |
| Access codes you typed | OrcaSlicer's own `OrcaSlicer.conf` |
| Log, in lines starting with `[bambuddy]` | `<data>/log/python_*.log` |

For an install from OrcaCloud, the plugin's folder is
`<data>/orca_plugins/plugin_data/_subscribed/<user>/<plugin key>`.

> [!IMPORTANT]
> OrcaSlicer 2.5 has no encrypted storage for plugins. Anyone who can read this folder can read the API
> key, so give the key only [the permissions it needs](getting-started.md#2-create-an-api-key-in-bambuddy).
> Remove `config.json` before you share the folder. Secrets are not written to the log or shown in
> notifications.
