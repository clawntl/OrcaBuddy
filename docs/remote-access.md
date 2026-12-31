# Remote access and HTTPS

The plugin needs only the address you open Bambuddy at. On your LAN or through a VPN there is nothing
to set up here. This page is for:

- [Cloudflare Access](#cloudflare-access)
- [Another reverse proxy](#another-reverse-proxy) that asks for a login or a header
- [HTTPS with your own certificate](#https-with-your-own-certificate)

After changing any of these, press **Save** and **Test connection**. If the address changed too, follow
[Change the Bambuddy address](getting-started.md#change-the-bambuddy-address).

## Cloudflare Access

The plugin cannot use a login page, so it needs a *service token*.

1. In the Cloudflare Zero Trust dashboard open **Access > Service Auth > Service Tokens** and choose
   **Create Service Token**. Copy the **Client ID** and **Client Secret**.
2. Open **Access > Applications**, edit the application that protects Bambuddy, and add a policy with
   the action **Service Auth** that **includes** the token. Keep your Allow policy for browser logins.
3. In the plugin's **Setup** tick **Cloudflare Access**, enter the Client ID and Client Secret, and save.

The names of Cloudflare's menus change now and then; look for *Service Auth* if yours differ.

**Uploads over 100 MB:** Cloudflare's free plan rejects them, so the plugin stops such a file before
uploading. If your plan allows more, raise **Upload limit (MB)** in Setup.

## Another reverse proxy

If your proxy lets clients through with a header (a token in Authentik or Authelia, a shared secret
checked by nginx, Caddy or Traefik, HTTP basic authentication), enter it in **Setup** under **Extra HTTP
headers**, one per line:

```
X-Proxy-Token: 0123456789abcdef
Authorization: Basic dXNlcjpwYXNzd29yZA==
```

- The headers go with every request, and only to your Bambuddy address.
- After saving, only the names are shown. Leave the field empty to keep the headers, type new lines to
  replace all of them, or tick **Forget the saved extra headers**.
- `Authorization` is free for your proxy: the plugin signs in to Bambuddy with `X-API-Key`.
- These headers cannot be replaced: `X-API-Key`, `Accept`, `Content-Type`, `Content-Length`,
  `Transfer-Encoding`, `Host`, `Connection`, and the two `CF-Access-*` headers, which have
  [their own setting](#cloudflare-access).

These headers are for the plugin's own requests. The Device (Web) tab is a browser: there you sign in on
your proxy's login page.

## HTTPS with your own certificate

With a certificate that is self-signed or comes from your own certificate authority (CA), two parts have
to trust it, and each looks in a different place.

**1. The plugin.** In **Setup** enter the path of the certificate (PEM) in **CA file** and save. For your
own CA, use the root certificate. Unticking **Verify the server certificate** works as well, but then
nothing protects the API key from another server that poses as Bambuddy.

**2. The Device (Web) tab** uses the operating system's certificate store. Until the CA is in it, the tab
shows *Your connection isn't private*. On Windows, import it for your user in PowerShell:

```powershell
Import-Certificate -FilePath "C:\path\to\root-ca.crt" -CertStoreLocation Cert:\CurrentUser\Root
```

On macOS add it to the keychain and set it to *Always Trust*. Then restart OrcaSlicer.

> [!WARNING]
> Every program that uses this store then trusts the CA. Import only one that you run yourself.
