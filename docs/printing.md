# Printing

There are two ways to send a plate to Bambuddy:

| | Use it when |
|---|---|
| [OrcaSlicer's Print and Send buttons](#print-with-orcaslicers-buttons) | you have done [step 4 of Getting started](getting-started.md#4-turn-on-the-print-and-send-buttons). This is the usual way |
| [The Send page of the OrcaBuddy tab](#send-an-exported-file) | you don't want to turn on printer agents, or want *any printer of this model* |

Either way Bambuddy gets the sliced file (`.gcode.3mf`) with its pictures, plates and filaments.

## Print now, add to queue or store only

| Action | What Bambuddy does |
|---|---|
| **Print now** | puts the job in its queue and starts it as soon as the printer is free |
| **Add to queue** | puts the job in its queue, where it waits until you press **Start** |
| **Store only** | saves the file in its library; nothing is printed |

## Print with OrcaSlicer's buttons

1. Select a *… - Bambuddy* printer preset and slice.
2. Press **Print plate**. OrcaSlicer's print dialog opens with the selected Bambuddy printer. It maps
   your filaments to the AMS slots and offers its usual options.
3. Press **Send**.
4. Choose the action and options, and press **Send to Bambuddy**.

<img src="images/print-dialog.png" alt="The plugin's dialog with the action, library folder and power options" width="520">

The upload progress shows in OrcaSlicer's dialog. A notification with an **Open in Bambuddy** link
follows.

The Print button's menu also has **Send** (*send to printer storage*). It works the same way, with
**Add to queue** preselected.

### Options in the dialog

| Option | Shown when |
|---|---|
| **Library folder** | Bambuddy has library folders |
| **Cost centre** | billing is on in Bambuddy |
| **Switch the printer off when the print is done** | Bambuddy has a smart plug for the printer |
| **Don't ask again; use these choices** | always |

**Don't ask again** makes your choices the defaults and skips the dialog from then on. To get it back,
tick **Ask on every send** in **Setup** and save. With billing on and no default cost centre, the dialog
still appears, because Bambuddy refuses a print without one.

### While the printer is busy

You can send the next job while the printer is still printing. The dialog tells you that the printer is
busy and preselects **Add to queue**:

<img src="images/print-dialog-busy.png" alt="The dialog for a busy printer: it says how long the current print takes and preselects Add to queue" width="520">

- **Add to queue**: the job waits until you press **Start** on the [Queue](monitoring.md#the-print-queue) page.
- **Print now**: the job starts by itself when Bambuddy considers the printer free. Remove the finished
  print in time, or let Bambuddy wait for you with its setting that requires a cleared plate.

If you ticked **Don't ask again**, your saved choice is used here too. The AMS mapping is the one you see
when you send the job, so check the queue if you swap spools before it starts.

### When the plate is not marked as clear

If Bambuddy is set to wait for a cleared plate after each print, it starts nothing until you confirm that the
plate is empty. The dialog then shows **Plate not Clear** and Bambuddy's button to confirm it:

<img src="images/print-dialog-plate.png" alt="The dialog with the label Plate not Clear and the yellow button Mark plate as cleared" width="520">

1. Take the finished print off the plate.
2. Press **Mark plate as cleared**, then click again to confirm. If another job is already waiting to start, Bambuddy
   may start it now.
3. Choose the action and press **Send to Bambuddy**.

You can also send without confirming; the job then waits. The button needs the **Control Printer** permission
on the API key. When the plate can be confirmed, the dialog appears even if you ticked **Don't ask again**,
unless your saved choice is **Store only**.

### Print options and filament mapping

Bed levelling, flow and vibration calibration, timelapse, layer inspection and the AMS mapping from
OrcaSlicer's dialog are passed on to Bambuddy. When the printer is offline, OrcaSlicer may not
see its AMS; Bambuddy then maps the filaments when it starts the job.

If the plate was sliced for another printer model, OrcaSlicer warns you, and the plugin refuses a model
Bambuddy cannot run.

## Send an exported file

![The Send page with a loaded file, the action, the printer and the plate](images/send.png)

1. Slice, then choose **File > Export > Export plate sliced file** (or **Export all plate sliced
   file**) and save into your export folder. That is `~/Downloads` unless you change it in **Setup**.
2. In the **OrcaBuddy** tab open **Send** and pick the file under **Recent exports**. For a file elsewhere,
   enter its path and press **Load**.
3. Check the printer the plugin chose. It takes the one you used last with this printer preset, then the
   only matching printer, then one that is idle.
4. Choose the action, the plate and the other options, and press **Send to Bambuddy**. **All plates**
   makes one queue item for each plate.

With two or more printers of the same model you can also choose, for example, **Any X1C (first free)**.
Bambuddy then uses whichever is free first. A printer of another model cannot be chosen, and an offline one gives a
warning.

## After sending

The plugin follows each job for up to 24 hours while OrcaSlicer is open and
[notifies you](monitoring.md#notifications) of its progress. You can watch and change the job on the
[Queue](monitoring.md#the-print-queue) page.
