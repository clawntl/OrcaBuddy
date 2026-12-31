# Printers and queue

| Where | Good for |
|---|---|
| [OrcaBuddy tab > Printers](#all-printers-at-a-glance) | all printers at a glance |
| [Device tab](#one-printer-in-the-device-tab) | one printer in detail, with live camera and filament sync |
| [Device (Web) tab](#bambuddy-in-the-device-web-tab) | everything Bambuddy can do |
| [OrcaBuddy tab > Queue](#the-print-queue) | starting, stopping and reordering jobs |

## All printers at a glance

![The Printers page with three printer cards](images/printers.png)

**Printers** in the OrcaBuddy tab shows a card for each printer: state, job, progress, layer, remaining
time, loaded filaments, temperatures and errors. The ring marks the slot in use.

- Click a card for a **camera snapshot**. **Refresh camera** takes a new one; click the picture to enlarge it.
- **Mark plate as cleared** appears when Bambuddy waits for you to empty the plate before the next job.
- The **smart plug** line shows the power use and switches the plug.

**Mark plate as cleared** and the plug's switch need the **Control Printer** permission on the API key. Below the cards are the jobs you
sent since OrcaSlicer started. The page refreshes every 5 seconds while it is visible.

## One printer in the Device tab

Select a *… - Bambuddy* preset and open OrcaSlicer's own **Device** tab. It shows the selected printer
live, refreshed every 3 seconds: state, progress, layer, remaining time, temperatures, AMS and external
spool. Printers with two nozzles (H2D, H2D Pro, H2C) show both, and which AMS feeds which.

When Bambuddy does not answer, the tab keeps the last status for 30 seconds, then shows the printer as
offline, and a notification gives the reason. It recovers by itself.

The Device tab only shows the printer. Its buttons for pause, stop, temperatures, fans and AMS do
nothing through the plugin; use Device (Web) or the Queue page.

### Camera

Press play under the camera view. The picture is Bambuddy's live stream at 10 frames per second, so it
works wherever Bambuddy is reachable. When it fails, OrcaSlicer shows *Video Stopped* and a notification
gives the reason.

OrcaSlicer's video player cannot send the API key. The plugin therefore gives it an address on this
computer (`http://127.0.0.1:<random port>/...`, not reachable from others) and forwards the stream.

## Bambuddy in the Device (Web) tab

The presets [created by the plugin](getting-started.md#4-turn-on-the-print-and-send-buttons) add a
**Device (Web)** tab next to Device, with Bambuddy itself, as in a browser. Sign in once; it remembers
you.

- **The tab is missing**: select one of the *… - Bambuddy* presets. A preset of your own has the tab only
  with **Use 3rd-party print host** on and Bambuddy's address as **Device UI**.
- **It shows an old address**: see [Change the Bambuddy address](getting-started.md#change-the-bambuddy-address).
- ***Your connection isn't private***: see
  [Your own certificate authority](remote-access.md#https-with-your-own-certificate).

## The print queue

![The Queue page with a printing job and three waiting jobs](images/queue.png)

**Queue** in the OrcaBuddy tab shows what is printing and what waits, in Bambuddy's order. Which buttons
you see depends on the job and on the API key's permissions.

| To | Do this |
|---|---|
| start a job that waits for you | **Start** |
| remove a waiting job | **Cancel**, then click again to confirm |
| stop a running print | **Stop print**, then click again to confirm |
| change the order | **▲** and **▼** (administrator's key). Copies of a batch stay together |
| use another printer | **Move to...** another printer of the same model, or any printer of that model |
| continue after a failed print | **Resume queue**, for jobs set to print *only if the previous print succeeded* |
| print a failed or cancelled job again | **History**, then **Print again** (Bambuddy 1.3 and later) |

A job that you move or print again waits for **Start**, so nothing begins unseen on another printer.
Moving also clears the slot mapping, and Bambuddy maps the filaments again.

## Notifications

After a send, OrcaSlicer notifies you when the job is queued (or waits for a manual start), starts, and
finishes its first layer, and when the job or the printer reports an error. The plugin follows each job
for up to 24 hours, and only while OrcaSlicer is open.
