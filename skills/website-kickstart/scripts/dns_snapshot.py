"""Public DNS snapshot of a customer's domains before we take over their DNS (Markdown to stdout).

Usage: python3 -I dns_snapshot.py <domain> [<domain> ...] [--names extra1,extra2] > dns-snapshot-<date>.md

Sweeps the apex record types plus common mail (M365, Google, Postmark, newsletter) and hosting names. Add the
names only you know with --names, e.g. the DKIM selector of the SaaS's own mail sender (`<timestamp>pm._domainkey`
for Postmark, read from a mail the tenant sent through it: Authentication-Results `header.s=`). A random-name probe filters wildcard noise.
Only the system resolver works from a sandboxed Mac: `dig @server` times out, so no direct authoritative queries.
This sees only names we guess: always compare with the export from the old DNS host's panel before switching.
"""
import argparse, datetime, subprocess, uuid

APEX_TYPES = ["SOA", "NS", "A", "AAAA", "MX", "TXT", "CAA", "DS", "DNSKEY"]
NAMES = [
    "www", "mail", "webmail", "smtp", "imap", "pop", "ftp", "shop", "blog", "dev", "test", "staging", "old", "new",
    "login", "portal", "intranet", "cloud", "files", "vpn",
    "autodiscover", "lyncdiscover", "sip", "msoid", "enterpriseregistration", "enterpriseenrollment",
    "_autodiscover._tcp", "_sip._tls", "_sipfederationtls._tcp",
    "selector1._domainkey", "selector2._domainkey", "google._domainkey", "default._domainkey", "k1._domainkey",
    "k2._domainkey", "mc._domainkey", "s1._domainkey", "s2._domainkey", "pm._domainkey", "pm-bounces",
    "_dmarc", "em", "bounce", "email", "news", "nieuwsbrief", "_acme-challenge",
]
TYPES = ["CNAME", "A", "AAAA", "TXT", "MX", "SRV"]


def dig(name, rtype):
    out = subprocess.run(["dig", "+short", "+time=3", "+tries=1", name, rtype], capture_output=True, text=True).stdout
    return [line for line in out.strip().splitlines() if line and not line.startswith(";")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("domains", nargs="+")
    ap.add_argument("--names", default="", help="extra comma-separated names, e.g. 20190330092520pm._domainkey")
    args = ap.parse_args()
    names = NAMES + [n for n in args.names.split(",") if n]
    print(f"# DNS-snapshot {', '.join(args.domains)}, {datetime.datetime.now().astimezone():%Y-%m-%d %H:%M %Z}\n")
    print("Van buitenaf gezien (gewone resolver, gekende namen). Vergelijk met de export uit het paneel van de oude")
    print("DNS-host vóór de nameserverwissel.\n")
    for d in args.domains:
        print(f"## {d}\n")
        wild = {t: v for t in ("A", "CNAME", "TXT", "MX") if (v := dig(f"{uuid.uuid4().hex[:10]}.{d}", t))}
        print("Wildcard: " + (", ".join(f"`*` {t} {' '.join(v)}" for t, v in wild.items()) if wild else "geen") + "\n")
        print("| Naam | Type | Waarde |\n|---|---|---|")
        for t in APEX_TYPES:
            for v in dig(d, t):
                print(f"| `@` | {t} | `{v}` |")
        for n in names:
            seen_cname = False
            for t in TYPES:
                vals = dig(f"{n}.{d}", t)
                if not vals or wild.get(t) == vals or (seen_cname and t != "CNAME"):
                    continue  # empty, wildcard noise, or only the answer behind a CNAME
                seen_cname = seen_cname or t == "CNAME"
                for v in vals:
                    print(f"| `{n}` | {t} | `{v}` |")
        print()


if __name__ == "__main__":
    main()
