// The public site as ONE JSON document for the website chat's knowledge (ReplyPen `bundle` KB provider → /kb):
// /replypen-kb.json. Every public page (not noindex) becomes one article with its rendered text, so the chat
// knows exactly what the site says: a fact changed or removed here changes or disappears there on the next
// deploy. Contract (schema replypen.kb-bundle/1) lives in ReplyPen; build.sh posts the result to its check.
// Shared copy: replypen-brain-skills website-kickstart/chat/kb-bundle.js (edit there, re-copy into sites).
import { execSync } from "node:child_process";

const revision = () => {
  if (process.env.GITHUB_SHA) return process.env.GITHUB_SHA;
  try { return execSync("git rev-parse HEAD", { stdio: ["ignore", "pipe", "ignore"] }).toString().trim(); } catch { return "dev"; }
};

// Page text only: forms, scripts and HTML comments (code contracts, not copy) never reach the chat.
const clean = (html) => String(html ?? "")
  .replace(/<!--[\s\S]*?-->/g, "")
  .replace(/<(script|form|noscript)\b[\s\S]*?<\/\1>/gi, "")
  .replace(/\n\s*\n+/g, "\n")
  .trim();

const day = (d) => (d instanceof Date ? d.toISOString().slice(0, 10) : undefined);

export function kbBundle(pages, baseUrl) {
  const base = baseUrl.replace(/\/+$/, "");
  const articles = pages
    .filter((p) => p.url && !p.data.noindex && p.data.sitemap !== false)
    .map((p) => ({
      id: p.url === "/" ? "home" : p.url.replace(/^\/|\/$/g, "").replace(/\//g, "-"),
      url: new URL(p.url, base + "/").href,
      title: String(p.data.title ?? "").split(" | ")[0],
      description: p.data.description ?? "",
      updated_at: day(p.date),
      format: "html",
      body: clean(p.content),
    }));
  const problems = articles.filter((a) => !a.title || a.body.length < 40).map((a) => `${a.url}: missing title or text`);
  if (articles.length < 3) problems.push(`only ${articles.length} articles: refusing to publish a near-empty chat knowledge base`);
  if (problems.length) throw new Error(`Website chat bundle (lib/kb-bundle.js):\n  ${problems.join("\n  ")}`);
  return { schema: "replypen.kb-bundle/1", revision: revision(), generated_at: new Date().toISOString(), base_url: base, collections: [], articles };
}
