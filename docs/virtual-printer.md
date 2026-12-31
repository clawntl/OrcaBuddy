# Compared with Bambuddy's Virtual Printer

Bambuddy can also receive jobs through its **Virtual Printer**: it pretends to be a Bambu Lab printer on
your network, and the slicer talks to it as to a real one. This plugin uses Bambuddy's **web API** instead,
through the same address as its web page.

**Use the Virtual Printer** with Bambu Studio, with an OrcaSlicer older than 2.5, or if you want no plugin and
are on the same LAN.

**Use this plugin** when Bambuddy is reachable only over HTTP(S), such as behind a reverse proxy, a tunnel or
Cloudflare Access, or when you want to choose the printer and the action for each job.

| | Virtual Printer | This plugin |
|---|---|---|
| Slicers | Bambu Studio, any OrcaSlicer | OrcaSlicer 2.5 and later |
| What happens to a job | fixed for each virtual printer (archive, review, queue or proxy) | you choose for each job |
| Target printer | set in the virtual printer | you choose in OrcaSlicer |
| Status in the slicer | the virtual printer's; in proxy mode, the one printer behind it | all your printers, with camera |
| Finding the printer | broadcast on the same LAN; elsewhere you add the IP by hand | Bambuddy lists them |
| Reverse proxy or Cloudflare Access | no, these protocols are not HTTP; needs a VPN or port forwarding | yes |
| Ports | several, see below | one: 8000 by default, or 443 behind a proxy |

Ports of a virtual printer (Bambuddy 1.2.5.7):

| Port | Protocol | Purpose |
|---|---|---|
| 2021 | UDP | discovery (SSDP) |
| 3000, 3002 | TCP, plain and TLS | binding with the access code |
| 8883 | TCP, TLS | commands and status (MQTT) |
| 990 | TCP, TLS | file upload (FTPS) |
| 50000–50100 | TCP | file upload data (FTP passive) |
| 6000, 322 | TCP, TLS | proxy mode only: file transfer and camera |
