# Website chat knowledge: append to the site's build.sh (after Eleventy). ReplyPen's own validator; errors fail the
# build so a broken bundle never goes live, an unreachable check only warns. Kit: website-kickstart/chat/.
bundle=_site/replypen-kb.json
if resp=$(curl -sS --max-time 30 -w '\n%{http_code}' -H 'Content-Type: application/json' --data-binary "@$bundle" \
    https://app.replypen.com/kb-bundle/check 2>&1); then
  code=${resp##*$'\n'}; body=${resp%$'\n'*}
else
  code=000; body=$resp
fi
if [ "$code" != 200 ]; then
  echo "warning: ReplyPen KB bundle check unavailable (HTTP $code), skipped" >&2
else
  KB_CHECK=$body node --input-type=module -e '
    let r; try { r = JSON.parse(process.env.KB_CHECK); } catch { console.error("warning: ReplyPen KB bundle check answered non-JSON, skipped"); process.exit(0); }
    for (const p of r.problems || []) console.error(`${p.level}: ${p.article || "(bundle)"}: ${p.message}`);
    console.error(`ReplyPen KB bundle check: ${r.ok ? "ok" : "FAILED"} (${r.articles} articles)`);
    process.exit(r.ok === false ? 1 : 0);'
fi
