// Knowledge for the website chat: every public page as one KB bundle (lib/kb-bundle.js, copied from the kit's
// website-kickstart/chat/). build.sh posts it to ReplyPen's bundle check. Needs "11ty.js" in templateFormats.
import { kbBundle } from "./lib/kb-bundle.js";

export const data = { permalink: "/replypen-kb.json", sitemap: false, eleventyExcludeFromCollections: true };

export const render = (data) => JSON.stringify(kbBundle(data.collections.all, data.site.url), null, 1);
