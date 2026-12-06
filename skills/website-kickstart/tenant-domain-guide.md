# Connecting your own domain to your new website

Send to the tenant (or whoever manages its DNS) once the site is ready, translated to their language.
Replace `<domain>` and `<target>` (`rp … project site domain add` prints it).

**Your domain stays where it is.** No transfer, no new provider, your email keeps working.

At your current DNS provider (GoDaddy, Combell, one.com, Cloudflare, …), DNS settings:

1. **`www`**: one CNAME record `www` → `<target>`. If a `www` record already exists (e.g. to Webflow or
   Wix), replace it. DNS on Cloudflare? Turn the orange cloud off (*DNS only*).
2. **Without www** (`<domain>`): set up *forwarding* to `https://www.<domain>` (301, permanent). If your
   provider can't, leave it and tell us.
3. **Don't touch**: MX, SPF, DKIM and other TXT records (your email).

Tell us when it's done. Within minutes to an hour `https://www.<domain>` is live with a valid
certificate; your old website is then no longer online.

<details><summary>For whoever builds the site</summary>

- Order and commands: [playbook.md § A](playbook.md#a-tenant-keeps-its-dns-cname-default) (run `domain add`
  first, it prints `<target>`). The bare domain can't point at us directly (apex proxying needs Cloudflare
  Enterprise), hence the forwarding.
- Until the certificate is issued (HTTP validation, starts only after the CNAME) `www` can briefly show a
  certificate error: switch outside peak hours.
</details>
