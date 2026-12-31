<div align="center">

<img src="assets/listing.png" alt="OrcaBuddy: the OrcaSlicer logo, an arrow, and the Bambuddy logo" width="180">

# OrcaBuddy

**Print from OrcaSlicer through Bambuddy. Slice in OrcaSlicer, print through your self-hosted [Bambuddy](https://github.com/maziggy/bambuddy) server,
and watch your printers without leaving the slicer.**

[![Build](https://github.com/clawntl/orca-bambuddy/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/clawntl/orca-bambuddy/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/clawntl/orca-bambuddy)](https://github.com/clawntl/orca-bambuddy/releases/latest)
[![OrcaSlicer 2.5](https://img.shields.io/badge/OrcaSlicer-2.5-009688)](#compatibility)
[![Bambuddy 1.2.5.7+](https://img.shields.io/badge/Bambuddy-1.2.5.7%2B-00ae42)](#compatibility)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue)](LICENSE)

[**Download**](https://github.com/clawntl/orca-bambuddy/releases/latest) ·
[**Get started**](docs/getting-started.md) ·
[**Guides**](#documentation) ·
[**Troubleshooting**](docs/troubleshooting.md)

<picture>
  <source media="(prefers-color-scheme: light)" srcset="docs/images/printers-light.png">
  <img src="docs/images/printers.png" alt="The OrcaBuddy tab with three printer cards: job progress, AMS slots, temperatures and smart plugs">
</picture>

</div>

## Features

- **Print, queue or store.** OrcaSlicer's own **Print** and **Send** buttons hand the sliced plate to
  Bambuddy. Each time you choose: print now, add to the queue, or only store the file.
- **Your Bambuddy printers in OrcaSlicer.** They appear in the Device tab and the print dialog with
  live state, progress, temperatures, AMS slots and camera.
- **Filament sync.** OrcaSlicer picks the presets that match the spools set in Bambuddy, your own
  filaments included.
- **The print queue.** Start, cancel, reorder and move jobs, and print one from the history again.
- **Bambuddy itself in a Device (Web) tab**, as OrcaSlicer shows Mainsail for a Klipper printer.
- **Extras Bambuddy knows about:** library folders, cost centres, smart plugs and plate clearing.
- **Works remotely.** One HTTP(S) address and an API key are enough, also through a VPN, a reverse
  proxy or Cloudflare Access.

## Quick start

You need OrcaSlicer 2.5, a running Bambuddy server, and about ten minutes.

1. **Download** `orcabuddy_any.whl` from the
   [latest release](https://github.com/clawntl/orca-bambuddy/releases/latest).
2. **Install** it in OrcaSlicer: **Plugins > Install plugin ▾ > Install local plugin**. Tick
   **Activate**, restart, and answer **Yes** to the permission request.
3. **Connect:** create an API key in Bambuddy, enter it with Bambuddy's address in the **OrcaBuddy**
   tab under **Setup**, save, and restart OrcaSlicer once more.
4. **Turn on the Print button:** tick **Preferences > Developer > Use printer agents instead of print
   hosts**, press **Create or update presets** in **Setup**, restart, and select the new
   *… - Bambuddy* printer preset.

[Getting started](docs/getting-started.md) explains each step, with pictures.

## Documentation

| Guide | What it covers |
|---|---|
| [Getting started](docs/getting-started.md) | Install, API key, connection, printer presets, first print, updating |
| [Printing](docs/printing.md) | Print now, queue and store; print options; sending an exported file |
| [Printers and queue](docs/monitoring.md) | Device tab, camera, Device (Web), queue, notifications |
| [Filaments](docs/filaments.md) | Making **Sync filaments** pick the right presets, adding your own |
| [Remote access and HTTPS](docs/remote-access.md) | Cloudflare Access, reverse proxies, your own certificates |
| [Settings](docs/settings.md) | Every setting, and where settings and secrets are stored |
| [Troubleshooting](docs/troubleshooting.md) | Error messages and what to do, known limitations |
| [Compared with Bambuddy's Virtual Printer](docs/virtual-printer.md) | Which of the two to use |

## Compatibility

| | Version | Status |
|---|---|---|
| **OrcaSlicer** | 2.5.0-alpha, 2.5.0-beta, 2.5.0-rc | tested on Linux |
| | 2.5.3 | in use on Windows |
| | other 2.5 releases up to 2.5.5 | expected to work; not tested in the application |
| **Bambuddy** | 1.2.5.7 | tested |
| | 1.3.2 | in use; adds the queue history |
| | 1.4.1 | API reviewed, filament import tested |

The plugin needs nothing else installed. It is written for Windows, macOS and Linux, but has not been
tested on macOS.

> [!NOTE]
> OrcaSlicer's plugin system is young, and the Print and Send integration uses its experimental
> *printer agents*. An OrcaSlicer update can break the plugin. See the
> [known limitations](docs/troubleshooting.md#known-limitations).

## Security

The plugin talks only to your Bambuddy address, and to itself on `127.0.0.1` for the camera.
OrcaSlicer offers plugins no encrypted storage, so the API key is saved **in plain text** in
OrcaSlicer's data folder. Give the key only the
[permissions the plugin needs](docs/getting-started.md#2-create-an-api-key-in-bambuddy).

## Contributing

Pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to run the tests, build the
plugin and find your way around the code. Changes are listed with each
[release](https://github.com/clawntl/orca-bambuddy/releases).

## Credits and licence

This project continues [orca-bambuddy](https://github.com/nobodyguy/orca-bambuddy) by Jan Gnip, was called
*orca-bambuddy* itself up to 0.7.0, and is
maintained by [clawntl](https://github.com/clawntl). The queue, plate and smart plug controls, cost
centres, power off after a print and the per-nozzle printer presets were adapted from **BamDock**, an
MIT-licensed fork by the BamDock contributors; see [NOTICE](NOTICE).

Released under the [MIT licence](LICENSE). Please also read the note on [AI training](AI-TRAINING.md).

OrcaBuddy is an unofficial community plugin, not affiliated with OrcaSlicer, Bambuddy or Bambu Lab. The
OrcaSlicer and Bambuddy logos belong to their projects and are not covered by this plugin's licence.
