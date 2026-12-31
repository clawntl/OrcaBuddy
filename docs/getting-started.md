# Getting started

From nothing to a first print through Bambuddy. Allow about ten minutes; OrcaSlicer has to restart
a few times, because it loads plugins, permissions and presets only when it starts.

1. [Install the plugin](#1-install-the-plugin)
2. [Create an API key in Bambuddy](#2-create-an-api-key-in-bambuddy)
3. [Connect the plugin](#3-connect-the-plugin)
4. [Turn on the Print and Send buttons](#4-turn-on-the-print-and-send-buttons)
5. [Select your printer](#5-select-your-printer)
6. [Print something](#6-print-something)

**Before you start** you need:

- OrcaSlicer 2.5 (see [Compatibility](../README.md#compatibility)).
- A running Bambuddy server with your printer added, and the address you open it at, for example
  `http://192.168.1.50:8000`.
- A Bambuddy login that may create API keys.

## 1. Install the plugin

1. Download `orcabuddy_any.whl` from the
   [latest release](https://github.com/clawntl/orca-bambuddy/releases/latest). Keep the file name:
   OrcaSlicer files your settings under it.
2. In OrcaSlicer open the menu (the small arrow next to **File**) and choose **Plugins**. On macOS it is
   in the **File** menu.
3. Open the arrow next to **Install plugin**, choose **Install local plugin**, and pick the file.
4. Tick **Activate** next to *OrcaBuddy*.
5. Restart OrcaSlicer. It asks for permissions: answer **Yes**.

**Check:** a **OrcaBuddy** tab appears next to Prepare, Preview, Device and Project.

<details>
<summary>What the permissions are for</summary>

The plugin does its network and file work in the background, so the slicer never freezes. OrcaSlicer
asks about that once, and remembers the answer until you install a new version.

**2.5.0-alpha** asks only whether the plugin may create a thread. **2.5.0-beta and later** ask for:

| Permission | Why |
|---|---|
| Creating threads | background work |
| Reading OrcaSlicer's temporary folder (`<temp>/orcaslicer_<uid>/orcaslicer_model`) | OrcaSlicer puts the sliced file there for Print and Send |
| Reading your export folder (default `~/Downloads`) | the **Send** page lists your exports |
| Network access to your Bambuddy host | everything |
| Network access to `http://127.0.0.1` | the camera in the Device tab, see [Camera](monitoring.md#camera) |
| Running `xdg-open <your Bambuddy URL>` (`open` on macOS) | the **Open Bambuddy** links |

If you answer **No**, the plugin does not load.

</details>

## 2. Create an API key in Bambuddy

1. In Bambuddy open **Settings > API Keys** and choose **Create Key**.
2. Name it, for example *OrcaSlicer*.
3. Tick these permissions and leave the rest unticked:

   | Permission | Needed for |
   |---|---|
   | **Read Status** | printers, their status, the queue, the camera |
   | **Manage Queue** | **Print now** and **Add to queue** |
   | **Manage Library** | uploading the sliced file |
   | **Control Printer** (optional) | **Mark plate as cleared** (OrcaBuddy tab and send dialog) and the smart plug switch; without it they are hidden |

4. Copy the key now. Bambuddy shows it only once.

You can also limit the key to some printers. In the queue, the key can do what its owner may do:
reordering and resuming the queue need permission for every item, as an administrator has. Starting,
cancelling and moving a job need permission for that job.

If authentication is turned off in Bambuddy, the plugin works without a key.

## 3. Connect the plugin

1. In OrcaSlicer open the **OrcaBuddy** tab, then **Setup**.
2. **Bambuddy URL**: the address you open Bambuddy at, without `/api/v1`.
3. **API key**: paste the key.
4. Press **Save** below the connection settings.
5. **Restart OrcaSlicer** and answer **Yes** again. It now asks for network access to your Bambuddy
   host, which it could not know before.
6. Open the **OrcaBuddy** tab and press **Test connection**.

![The Setup page after a successful connection test, with the connection settings below](images/setup-connection.png)

**Check:** every line has a tick, and **Printers** shows your printers. A missing permission is named
as Bambuddy names it. For anything else, see [Troubleshooting](troubleshooting.md#connection).

Is Bambuddy behind Cloudflare Access, another reverse proxy, or your own certificate? See
[Remote access and HTTPS](remote-access.md).

## 4. Turn on the Print and Send buttons

OrcaSlicer can hand a print to a *printer agent* instead of a printer. This plugin is one.

1. Open **Preferences > Developer** and tick **Use printer agents instead of print hosts**.
2. In the **OrcaBuddy** tab open **Setup**, scroll to **OrcaSlicer's Print and Send buttons**, and press
   **Create or update presets**.
3. Restart OrcaSlicer.
4. Select the new printer preset for your printer and nozzle, for example
   *Bambu Lab P1S 0.4 nozzle - Bambuddy*.

![The preset table on the Setup page: one preset for each nozzle size, with its state](images/setup-presets.png)

There is one preset for each nozzle size of each printer model you have in Bambuddy. Each inherits
OrcaSlicer's own preset and changes only the printer agent and the web interface. They also add the
[Device (Web)](monitoring.md#bambuddy-in-the-device-web-tab) tab.

| State | Meaning |
|---|---|
| **Ready** | loaded, you can select it |
| **Restart OrcaSlicer** | written, but not loaded yet |
| **Missing** | not created yet: press **Create or update presets** |
| **Update** | made for another Bambuddy address or by an older plugin version: press **Create or update presets** |
| **Name taken** | another preset has this name; the plugin does not touch it |

**Remove the plugin's presets** deletes the ones the plugin wrote. A preset you have saved in
OrcaSlicer since then counts as yours and is never changed or deleted.

<details>
<summary>Use a printer preset of your own instead</summary>

1. Select your Bambu Lab printer preset and open its settings with the pencil icon.
2. Switch to **Advanced** mode.
3. In **Basic information > Advanced** set **Printer Agent** to **OrcaBuddy**.
4. Leave the **print host** address empty. With one set, OrcaSlicer connects to that address instead
   of a Bambuddy printer.
5. Save the preset, then restart OrcaSlicer or select another preset and this one again.

You need one such preset for each printer model. OrcaSlicer's nozzle size switch looks for a preset
with the same name and the new size, so from a single preset of your own it falls back to the system
preset, which has no OrcaBuddy agent. The presets the plugin creates avoid that.

</details>

## 5. Select your printer

1. Open the **Device** tab and open its printer list. Your Bambuddy printers are in it.
2. Select one. The first time, OrcaSlicer asks for an **access code**. The plugin does not use it, so
   type anything, for example `bambuddy`. OrcaSlicer remembers it for that printer.

**Check:** the Device tab shows the printer's temperatures, progress and AMS.

**Why are my printers listed again?** OrcaSlicer keeps a separate printer list for each printer agent.
While a Bambuddy preset is selected, you see the printers Bambuddy reports. Printers you added through
Bambu Lab's own connection come back when you select a preset without the OrcaBuddy agent.

## 6. Print something

1. Slice a plate and press **Print plate**.
2. In OrcaSlicer's print dialog check the printer and the filament mapping, then press **Send**.
3. Choose what Bambuddy should do, and press **Send to Bambuddy**.

<img src="images/print-dialog.png" alt="The plugin's dialog: Print now, Add to queue or Store only, library folder and power" width="520">

**Print now** starts the job as soon as the printer is free. To try it without printing, choose
**Store only**: the file goes to Bambuddy's library and nothing starts. See
[Printing](printing.md) for all the choices.

## Update the plugin

1. Download the new `orcabuddy_any.whl` and install it as in [step 1](#1-install-the-plugin). Your
   settings stay.
2. Restart OrcaSlicer and answer **Yes** to the permission request.
3. Open **Setup**. If a preset shows **Update**, press **Create or update presets** and restart again.

OrcaSlicer keeps a local install and one from OrcaCloud apart, each with its own settings. When you
switch, the new one takes over the old one's settings the first time it starts, and says so.
Deactivate or remove the old one afterwards.

## Switch from orca-bambuddy (0.7.0 or older)

OrcaBuddy is the new name of this plugin. OrcaSlicer sees it as a different plugin, so install it once by
hand:

1. Install `orcabuddy_any.whl` as in [step 1](#1-install-the-plugin), and untick **Activate** next to
   *orca-bambuddy*.
2. Restart OrcaSlicer and answer **Yes** to the permission request. OrcaBuddy takes over your settings and
   says so.
3. In the **OrcaBuddy** tab open **Setup** and press **Create or update presets**. Your *… - Bambuddy*
   presets keep their names. In a preset you made yourself under another name, set **Printer Agent** to
   **OrcaBuddy**.
4. Restart OrcaSlicer. It may ask for the printer's access code again: type anything.
5. When all works, remove *orca-bambuddy* in **Plugins**.

## Change the Bambuddy address

1. Enter the new address in **Setup** and press **Save**.
2. Press **Create or update presets**: the presets show **Update**, because the Device (Web) tab still
   points to the old address.
3. Restart OrcaSlicer and answer **Yes** to the permission request for the new host.

## Next

- [Make filament sync pick the right presets](filaments.md)
- [Watch printers and manage the queue](monitoring.md)
