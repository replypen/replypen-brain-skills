# Voice format — draft font + signature block

Standalone probe, no scratch corpus needed. Persona settings carry *words*; a draft's visual shell is
two channel knobs (`channel.draft_font_css`, `channel.signature_html`), recovered from the mailbox's
own sent HTML by `scripts/voice_format_probe.py` (why and how: its module docstring). Run at
onboarding, and whenever drafts "look off" (default Arial, missing logo).

```bash
# 1. the row-export query; raw message HTML has no public rp surface yet, so request the export
#    through brain-publish
uv run --no-project python "$SKILL/scripts/voice_format_probe.py" --print-sql --mailbox info@example.com
# 2. rows in, one JSON proposal out (HEADs each signature image)
uv run --no-project python "$SKILL/scripts/voice_format_probe.py" \
  --messages "$SCRATCH/voice/rows.json" --out "$SCRATCH/voice/proposal.json"
```

The query excludes our own sent drafts (`drafts.sent_message_id`): on a send-mode mailbox they are
outbound rows too, and learning from them feeds our own default straight back.

**Never apply silently.** Read `signature_text` with the operator and check every `checks` entry. A
font `warn` means the mailbox is inconsistent: prefer unset over a wrong font. Reuse the Google-hosted
signature image URLs verbatim; never rehost them.

Apply at the scope whose staff share the signature: **mailbox** when a project has several mailboxes
with different staff, otherwise tenant or project. Unlike persona, this knob legitimately lives at
mailbox scope.

```bash
rp project mailbox ls -o json      # mailbox settings are keyed by UUID, not address
rp --project <project> project mailbox settings set <mailbox-id> \
  channel.draft_font_css="font-family:verdana,sans-serif" \
  channel.signature_html="$(jq -r .signature_html "$SCRATCH/voice/proposal.json")"
```

Side effect: with `channel.signature_html` set the agent stops writing its own sign-off. Empty
`persona.signature`, or keep it only as tone guidance ("warm, first-name close"); otherwise it
duplicates the harvested block.
