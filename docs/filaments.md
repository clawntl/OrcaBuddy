# Filaments

**Sync filaments**, the sync button of OrcaSlicer's filament list, picks a preset for each AMS slot. This
guide makes it pick the right one instead of *Generic PLA*.

## How sync finds a preset

Each slot in Bambuddy is set to a filament preset, and each preset has an id. OrcaSlicer selects the
preset with the same id. If it has none, the slot becomes a Generic filament. So the preset in the slot
must be one that **both** programs know:

| Your filament | What to do |
|---|---|
| Built into Bambuddy (Bambu, Generic, SUNLU, PolyTerra, PolyLite, eSUN PLA+, Overture and others) | nothing, it syncs |
| In OrcaSlicer's library only (Elegoo, FilAr, COEX, addnorth and others) | [send it to Bambuddy](#send-your-filaments-to-bambuddy) |
| Your own, or from a MakerWorld project | [add it](#add-a-filament-of-your-own), then send it to Bambuddy |
| A "Save as" copy of another preset | press [**Make it sync**](#add-a-filament-of-your-own), then send it to Bambuddy |
| Made in OrcaSlicer as a **new** filament and synced through OrcaCloud | nothing, it syncs |
| A Bambu Studio preset from Bambu Cloud | import it into OrcaSlicer: **File > Import > Import Configs** |

## Send your filaments to Bambuddy

![The Filaments page: your filaments with their state, and the form to add one](images/filaments.png)

1. In OrcaSlicer select your Bambuddy printer preset, and tick the filaments you use in OrcaSlicer's
   filament selection. Your own filaments are always included.
2. In the **OrcaBuddy** tab open **Filaments** and press **Send to Bambuddy**. The plugin writes the file
   `bambuddy-filaments.zip`. **Show the file in its folder** opens its folder.
3. In Bambuddy open **Profiles > Local Profiles**, choose **Import Profiles**, and add that file.
4. Tell Bambuddy what is in the AMS: set each slot with **Configure AMS Slot**, or give your spools these
   presets and assign the spools to the slots.
5. In OrcaSlicer press the sync button of the filament list.

**Why the extra step 3?** Bambuddy does not let API keys add presets. The import needs a login with the
*Settings* permission. If authentication is off in Bambuddy, the plugin imports the file itself and you
skip step 3.

Good to know:

- Filaments that Bambuddy already has built in are left out.
- Bambuddy skips names it already has. After ticking more filaments, send and import again. To replace a
  preset, delete it in Bambuddy first.
- A library filament newer than your plugin version is listed as not exported.
- Bambuddy only needs the preset's name and id. OrcaSlicer slices with its own presets. The file holds
  one preset per filament, for the selected nozzle size (or 0.4 mm) in the case of your own.

## Add a filament of your own

OrcaSlicer's sync selects only presets that stand on their own. A "Save as" copy depends on the preset it
was copied from, so it is never selected. The **Filaments** page shows the state of yours:

| State | Meaning |
|---|---|
| **Syncs** | ready |
| **Restart OrcaSlicer** | added, but not loaded yet |
| **Cannot sync** | a copy: press **Make it sync** to create a stand-alone one |

To add one:

1. Under **Add a filament** choose a MakerWorld project (`.3mf`) or an exported filament preset
   (`.json`), or pick a preset OrcaSlicer has.
2. Give it a name and press **Add filament**.
3. Restart OrcaSlicer.
4. [Send your filaments to Bambuddy](#send-your-filaments-to-bambuddy).

If the file button does nothing, open **The file button does nothing?** below it and enter the path.

The plugin writes a preset for every nozzle size of your Bambuddy printer models. OrcaSlicer shows them as
one filament. Each starts from OrcaSlicer's own preset for that printer and nozzle and takes over only what
the profile changed, so a profile made for another printer model can be used. Presets you have are never
replaced.

| Value | What happens |
|---|---|
| Maximum volumetric speed | used for the nozzle size the profile was made for; the other sizes keep OrcaSlicer's own limit |
| Pressure advance | off, so the K profile set in Bambuddy applies. **Use the value in the profile** keeps it, and it then overrides the K profile |
| Start and end G-code | left out when written for another printer model |

> [!NOTE]
> Adding your own filaments is new in 0.7.0. It was tested with OrcaSlicer 2.5.5's profiles and
> Bambuddy 1.4.1, but not yet inside OrcaSlicer itself.

## A slot still comes in as Generic

- **The slot has a K profile of another filament.** The printer stores calibrations by filament, so the
  K profile replaces the slot's id. For a built-in or Bambu Cloud preset, pick a K profile of the same
  filament, or none. For library filaments and your own, the plugin corrects this.
- **The preset is not in both programs.** Check the table [above](#how-sync-finds-a-preset). In OrcaSlicer
  the filament must also be ticked in the filament selection.
- **A "Save as" copy** set with **Configure AMS Slot** comes in as the preset it was copied from. Use
  **Make it sync**.

## No filament system was found

When sync says *… is connected, but no filament system … was found on it*, Bambuddy has no AMS data for the printer. It keeps the last AMS of a printer that is off only until
Bambuddy itself restarts. Switch the printer on, wait until Bambuddy shows it online, and sync again.
