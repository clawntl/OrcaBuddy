# Troubleshooting

Start with **Test connection** in the OrcaBuddy tab: it checks the server, the API key and each permission,
and names what is wrong. The [log](settings.md#where-everything-is-stored) has more detail.

- [Installing and permissions](#installing-and-permissions)
- [Connection](#connection)
- [Printing](#printing)
- [Device tab and Device (Web)](#device-tab-and-device-web)
- [Filaments](#filaments)
- [Known limitations](#known-limitations)

## Installing and permissions

| What you see | What to do |
|---|---|
| *The plugin is not allowed to start its background threads* | Restart OrcaSlicer and answer **Yes**. If it does not ask, reinstall the plugin |
| *OrcaSlicer has not allowed the plugin to connect to … yet*, or *did not allow the plugin to connect* | Restart OrcaSlicer and answer **Yes** to network access. Needed after every change of the address |
| *The plugin may not read …* | For Print and Send, update the plugin and restart. For a file on the Send page outside the export folder, answer **Yes** and send again |

## Connection

| What you see | What to do |
|---|---|
| Connection refused, or *Host name … could not be resolved* | Check the address and port, and that Bambuddy is running |
| *… answered, but not with the Bambuddy API*, or *No Bambuddy API found* | The address belongs to something else. Use the one you open Bambuddy at, without `/api/v1` |
| The server redirected to … | Use the address it names, often `https://`. If it is a login page, your proxy [needs a header](remote-access.md#another-reverse-proxy) |
| *The API key was rejected* or *is not valid* | [Create a new key](getting-started.md#2-create-an-api-key-in-bambuddy) |
| *The key lacks 'Manage Library'* (or another permission) | Create a key with that permission |
| *Cloudflare Access returned its login page* | Set up the [service token](remote-access.md#cloudflare-access) |
| *Cloudflare Access rejected the service token* | Check the ID and secret, and that the policy's action is *Service Auth* |
| *A proxy in front of Bambuddy refused the request* | Add the header it expects under [Extra HTTP headers](remote-access.md#another-reverse-proxy), or check yours |
| *Extra header … is set by the plugin itself*, or *is not 'Name: value'* | Correct that line |
| *The TLS certificate of … is not trusted* | Set the [CA file](remote-access.md#https-with-your-own-certificate) |

## Printing

| What you see | What to do |
|---|---|
| *This plate was sliced for …* another model | Select the printer preset of the right model and slice again |
| *The printer is busy with another print job* and **Send** is grey | Update the plugin: versions up to 0.7.0 could not queue a job from this dialog while printing. If you just left the Device tab, wait a few seconds |
| A job stays in the queue although the printer is free | Bambuddy may be waiting for a cleared plate: press [**Mark plate as cleared**](printing.md#when-the-plate-is-not-marked-as-clear). Otherwise the job may be waiting for **Start** |
| *… is offline* | Nothing: the job waits in Bambuddy's queue until the printer is back |
| *… is N MB; the upload limit is 100 MB* | This is Cloudflare's free plan. See [Cloudflare Access](remote-access.md#cloudflare-access) |
| The dialog with the choices no longer appears | Tick **Ask on every send** in Setup and save |

## Device tab and Device (Web)

| What you see | What to do |
|---|---|
| Your Bambuddy printers are not listed | Select a *… - Bambuddy* printer preset, and check that **Use printer agents instead of print hosts** is on |
| A question for an access code | Type anything. The plugin does not use it |
| *Connecting...* or *Failed to connect to the printer* | The plugin gets no status from Bambuddy. A notification gives the reason |
| *This printer preset has a print host set* | Clear the print host address in the printer preset, then select the printer in the Device tab again |
| *OrcaSlicer selected this printer preset before the OrcaBuddy printer agent was ready* | Happens in 2.5.0-alpha. Select another printer preset, then this one again |
| *Bambuddy no longer has this printer* | It was deleted or turned off in Bambuddy. Select another |
| There is no Device (Web) tab, or it shows an old address | See [Bambuddy in the Device (Web) tab](monitoring.md#bambuddy-in-the-device-web-tab) |
| *Your connection isn't private* (`NET::ERR_CERT_AUTHORITY_INVALID`) | Import your CA certificate into [the operating system's store](remote-access.md#https-with-your-own-certificate) |

## Filaments

| What you see | What to do |
|---|---|
| A slot comes in as *Generic* | See [A slot still comes in as Generic](filaments.md#a-slot-still-comes-in-as-generic) |
| *… is connected, but no filament system … was found on it* | See [No filament system was found](filaments.md#no-filament-system-was-found) |
| *Cannot sync* on the Filaments page | Press [**Make it sync**](filaments.md#add-a-filament-of-your-own) |

## Known limitations

**OrcaSlicer**

- Plugins and printer agents are new and experimental. An OrcaSlicer update can break the plugin.
- Printer and filament presets the plugin writes are loaded only at the next start.
- With no printer preset of your own saved yet and an account signed in, the plugin cannot find the preset
  folder. Save any preset once.
- A plugin cannot start the export of a sliced file, so printing goes through the Print button or an
  exported file.

**Device tab**

- Pause, stop, temperatures, fans, AMS actions and the camera's recording and resolution buttons are not
  supported. Use Device (Web), or stop a queued print on the Queue page.
- While the Device tab is hidden, OrcaSlicer is told that a printing printer is idle; otherwise it would not
  let you queue a job. OrcaSlicer's multi-device page therefore shows it as idle.
- An H2C shows its two nozzles but not the nozzle rack.

**Sending**

- *Any printer of this model* is available on the Send page only.
- **Print all plates** in OrcaSlicer's dialog should make one queue item for each plate, but has not been
  tested.

**Bambuddy**

- Before 1.3 there is no queue history, and **Resume queue** does not work for jobs sent to *any printer of
  a model*.
