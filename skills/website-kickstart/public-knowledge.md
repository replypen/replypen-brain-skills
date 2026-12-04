# Public knowledge lives on the tenant's website

**Best practice:** every fact anyone may know without being a customer goes on the tenant's own website:
hours, locations, parking, team, prices the tenant publishes, policies, FAQ. Every channel then reads that one
copy: the anonymous website chat, and the logged-in mail, phone and chat agents. Only facts that need a
customer relationship, plus behaviour switches, stay in the tenant profile or tenant brain.

```mermaid
flowchart LR
  subgraph site["Tenant website (site repo, tenant approves edits)"]
    pages["pages + data file"] -->|build| kb["/replypen-kb.json"]
  end
  kb -->|"project KB<br/>(flat public project)"| pub["Website chat<br/>anonymous, /kb only"]
  kb -->|"tenant KB<br/>/kb/tenant/"| main["Main project run<br/>mail · phone · in-app chat"]
  brain["Project brain<br/>shared playbooks"] --> main
  profile["Tenant profile + tenant brain<br/>customer-only facts, switches"] --> main
  mirror["Source mirror<br/>the SaaS code"] --> main
```

| Source | Holds | Read by |
|---|---|---|
| **Tenant website → KB bundle** | public facts and FAQ, in the tenant's own words | the website chat (its only source) and every main-project run of that tenant |
| Project brain | how to handle a case, the same for all tenants | main-project runs |
| Tenant profile / tenant brain | what only customers may know or what changes behaviour (fees and their rules, booking links, routing, urgency rules) | main-project runs |
| Source mirror | how the product really works | main-project runs |

- **Move, don't copy.** Once a public fact is on the site and synced, delete it from the profile or tenant
  brain. The project brain's playbook reads `/kb/tenant/` whenever a profile field is empty. Two copies drift: the
  first De Kies check found one fact only in the profile and one link different in each.
- **Keep a field in the profile when a playbook or script branches on it** (a fee amount the late-cancel script
  computes, an urgency number the urgency flow quotes). Behaviour is data in the profile; prose is on the site.
  When such a value is also public and visitors ask for it, show it on the site too, as a data-file value whose
  comment names the profile key ("also in `latecancel_amount`: change both"). That is the one allowed copy.
- **Find the gaps once per tenant:** list the profile keys a visitor could ask about (contact, hours, access,
  emergency, fees, new patients) and check each against the site. Internal leniency (a first cancellation free,
  exceptions staff apply) stays internal.
- **The website wins for public facts.** When the site and the profile disagree, fix the profile; edit the site
  only with the tenant's OK on the preview.
- **Order for a move:**
  1. the site change, merged after the tenant's OK;
  2. `rp … knowledge sync run --wait` (the tenant KB) shows it;
  3. clear the profile field.

  The agent is never left without the fact.

## Attach a site to a tenant (operator, once)

```bash
# the main project's tenant reads the same bundle as the public chat (hourly + after each site deploy)
docker exec rootcause-server-1 rc-admin set-kb --project <p> --tenant <t> --provider bundle \
  --base-url https://www.<domain>/replypen-kb.json          # on the box: replypen scripts/prod_status.py --command-file
rp --project <p> --tenant <t> --scope tenant project knowledge sync run --wait    # article_total = site pages, ok
rp --project <p> --tenant <t> ask --simulation "<a question only the site answers>"  # the draft cites the page
```

The bundle itself and the public chat: [chat.md](chat.md). First use: DentAI De Kies (2026-12).
