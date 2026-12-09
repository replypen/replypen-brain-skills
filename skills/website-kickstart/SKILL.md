---
name: website-kickstart
description: Moved to replypen/replypen-skills (skills/website-kickstart). This stub keeps ReplyPen's fleet file (hosting account per customer GitHub org, company credit lines) and the old script paths, which forward there with that file. Use for "maak een website voor deze praktijk/dit kamp", "new tenant site", "teaser/demo site", "zet de website op het eigen domein": read the moved skill.
---

# website-kickstart (moved)

The skill, its playbook and every script live in
[replypen/replypen-skills `skills/website-kickstart`](https://github.com/replypen/replypen-skills/tree/main/skills/website-kickstart)
(local: `~/code/replypen/replypen-skills/skills/website-kickstart`). Start at its
[playbook.md](https://github.com/replypen/replypen-skills/blob/main/skills/website-kickstart/playbook.md).

What stays here is ReplyPen's fleet data and the old entry points:

- [`fleet.json`](fleet.json): `hosting` (one ReplyPen-managed Cloudflare account per customer GitHub org) and
  `credit_lines` (a company's fixed line under its sites, by ReplyPen project prefix). A new customer account or
  credit line is added here ([fleet file](https://github.com/replypen/replypen-skills/blob/main/skills/website-kickstart/provisioning.md#the-fleet-file)).
- `scripts/kickstart_site.py`, `made_by.py`, `publish_report.py`: same arguments as before, except that
  `made_by.py` needs `--company <prefix>` (it used to default to kampadmin). Each runs the moved
  script from `~/code/replypen/replypen-skills` (fast-forwarded first; cloned when missing) and adds
  `--fleet fleet.json`. Customer team members' self-service command keeps working unchanged:

```bash
git -C ~/code/replypen/replypen-brain-skills pull --no-rebase -q || gh repo clone replypen/replypen-brain-skills ~/code/replypen/replypen-brain-skills
KS=~/code/replypen/replypen-brain-skills/skills/website-kickstart/scripts/kickstart_site.py
uv run -q $KS <org> <slug> --self-service --project <rp project> --tenant <rp tenant> --name "<name on the site>"
```

Tests (forwarding + fleet shape): `./scripts/test-skills.sh website-kickstart`.
