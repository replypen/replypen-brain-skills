// Website chat for a static site: ReplyPen's anonymous public chat. Answers from the site's own pages
// (/replypen-kb.json). Shared copy: replypen-brain-skills website-kickstart/chat/chat.js (edit there, re-copy).
// Config = data attributes on #rp-chat (chat.html): data-project (required), data-brand (hex), data-name (panel
// header), data-locale. The site's own button (.rp-chat-btn) opens it; ReplyPen's bubble stays hidden.
// Tokens: POST app.replypen.com/chat/v1/public-token with a random visitor id and, unless a still-valid previous
// token re-mints, a Turnstile token from ReplyPen's fleet widget. Fails closed: destroys the embed and shows
// .rp-chat-down (the site's own contact line). Same-origin links in answers open in this tab, chat reopened.
(function () {
  "use strict";
  var root = document.getElementById("rp-chat");
  if (!root || !root.dataset.project || !window.fetch || !window.crypto) return;
  var RP = "https://app.replypen.com";
  var PROJECT = root.dataset.project;
  var MINT_URL = RP + "/chat/v1/public-token?project=" + encodeURIComponent(PROJECT);
  var SITEKEY = "0x4AAAAAAFlC2YxmVg2JbUFF"; // ReplyPen's fleet Turnstile widget (public; site host must be on it)
  var VISITOR_KEY = "rp-visitor", TOKEN_KEY = "rp-token:" + PROJECT;
  var VISITOR_RE = /^[A-Za-z0-9_-]{22,64}$/;
  var btn = root.querySelector(".rp-chat-btn");

  function get(kind, k) { try { return window[kind].getItem(k); } catch (e) { return null; } }
  function set(kind, k, v) { try { if (v === null) window[kind].removeItem(k); else window[kind].setItem(k, v); return true; } catch (e) { return false; } }

  var memVisitor = "";
  function visitorId() {
    var v = get("localStorage", VISITOR_KEY) || get("sessionStorage", VISITOR_KEY);
    if (v && VISITOR_RE.test(v)) return v;
    if (memVisitor) return memVisitor;
    var b = crypto.getRandomValues(new Uint8Array(24)), s = "";
    for (var i = 0; i < b.length; i++) s += String.fromCharCode(b[i]);
    v = btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    if (!set("localStorage", VISITOR_KEY, v)) set("sessionStorage", VISITOR_KEY, v);
    return (memVisitor = v);
  }
  function tokenExp(t) {
    try { return Number(JSON.parse(atob(t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/"))).exp) || 0; } catch (e) { return 0; }
  }
  function storedToken() {
    var t = get("sessionStorage", TOKEN_KEY);
    return t && tokenExp(t) * 1000 > Date.now() + 15000 ? t : null;
  }

  // ---- Turnstile: one explicit widget, executed on demand, reset after each (single-use) token ----
  var tsLoad, widget, waiter;
  function loadTurnstile() {
    if (window.turnstile) return Promise.resolve(window.turnstile);
    if (!tsLoad) tsLoad = new Promise(function (ok, fail) {
      var s = document.createElement("script");
      s.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
      s.async = true;
      s.onload = function () { window.turnstile ? ok(window.turnstile) : fail(new Error("turnstile missing")); };
      s.onerror = function () { fail(new Error("turnstile load")); };
      document.head.appendChild(s);
    });
    return tsLoad;
  }
  function settle(token, err) { var w = waiter; waiter = null; if (w) token ? w.ok(token) : w.fail(err || new Error("turnstile")); }
  function turnstileToken() {
    return loadTurnstile().then(function (ts) {
      var box = document.getElementById("rp-turnstile");
      if (!box) { box = document.createElement("div"); box.id = "rp-turnstile"; document.body.appendChild(box); }
      return new Promise(function (ok, fail) {
        var timer = setTimeout(function () { settle(null, new Error("turnstile timeout")); }, 60000);
        waiter = { ok: function (t) { clearTimeout(timer); ok(t); }, fail: function (e) { clearTimeout(timer); fail(e); } };
        if (widget === undefined) widget = ts.render(box, {
          sitekey: SITEKEY, action: "replypen-chat", appearance: "interaction-only", execution: "execute",
          callback: function (t) { settle(t); },
          "before-interactive-callback": function () { box.classList.add("open"); },
          "after-interactive-callback": function () { box.classList.remove("open"); },
          "error-callback": function (code) { console.error("Website chat: Turnstile error " + code); settle(null, new Error("turnstile " + code)); return true; },
          "expired-callback": function () { settle(null, new Error("turnstile expired")); },
          "timeout-callback": function () { settle(null, new Error("turnstile timeout")); }
        });
        ts.execute(widget);
      }).finally(function () { box.classList.remove("open"); ts.reset(widget); });
    });
  }

  // ---- token minting (the loader's refreshToken hook) ----
  function post(previous, turnstile) {
    var headers = { "Content-Type": "application/json" };
    if (previous) headers.Authorization = "Bearer " + previous;
    var body = { visitor: visitorId() };
    if (turnstile) body.turnstile = turnstile;
    var ctl = new AbortController(), timer = setTimeout(function () { ctl.abort(); }, 10000);
    return fetch(MINT_URL, { method: "POST", headers: headers, body: JSON.stringify(body), credentials: "omit", mode: "cors", signal: ctl.signal })
      .then(function (r) { return r.text().then(function (txt) {
        var d = {}; try { d = JSON.parse(txt); } catch (e) {}
        return { status: r.status, token: typeof d.token === "string" ? d.token : null, code: (d.error && d.error.code) || "" };
      }); })
      .catch(function () { return { status: 0, code: "NETWORK" }; })
      .finally(function () { clearTimeout(timer); });
  }
  function needsChallenge(r) { return !r || r.status === 401 || (r.status === 403 && r.code === "CHALLENGE"); }
  function fail(status, code, fatal) { var e = new Error(code || "mint " + status); e.fatal = fatal; return e; }
  function mintOnce() {
    var previous = storedToken(), tries = 0;
    function challenge(r) {
      if (!needsChallenge(r) || tries >= 2) return r;
      tries++;
      return turnstileToken().then(function (t) { return post(null, t).then(challenge); },
        function (e) { throw fail(0, e.message, true); });
    }
    return (previous ? post(previous) : Promise.resolve(null)).then(function (r) {
      if (r && needsChallenge(r)) set("sessionStorage", TOKEN_KEY, null);
      return challenge(r);
    }).then(function (r) {
      if (r.status === 200 && r.token) { set("sessionStorage", TOKEN_KEY, r.token); return r.token; }
      throw fail(r.status, r.code, [401, 403, 404, 405, 503].indexOf(r.status) >= 0);
    });
  }
  var failures = 0, failed = false, queue = Promise.resolve();
  function refreshToken() {
    var run = queue.then(function () {
      return mintOnce().then(function (t) { failures = 0; return t; }, function (e) {
        console.warn("Website chat: token mint failed: " + e.message);
        if (e.fatal || ++failures >= 3) fallback();
        throw e;
      });
    });
    queue = run.catch(function () {});
    return run;
  }

  // ---- fail closed: no embed, the practice's own contact details ----
  function fallback() {
    if (failed) return;
    failed = true;
    set("sessionStorage", TOKEN_KEY, null);
    try { window.ReplyPen && window.ReplyPen("destroy"); } catch (e) {}
    document.documentElement.classList.remove("rp-open");
    root.classList.add("rp-failed");
  }

  // The page the visitor is on: a hint for the topic ("where do I park?" on a route page).
  function getPageContext() {
    function c(s) { return (s || "").replace(/\s+/g, " ").trim().slice(0, 300); }
    var h1 = document.querySelector("h1"), d = document.querySelector('meta[name="description"]');
    return ["The visitor is on this page of " + location.host + ":", "- Path: " + location.pathname, "- Title: " + c(document.title),
      "- Heading: " + c(h1 && h1.textContent), "- Description: " + c(d && d.content)].join("\n").slice(0, 1024);
  }

  var stub = window.ReplyPen || function () { (stub.q = stub.q || []).push([].slice.call(arguments)); };
  window.ReplyPen = stub;
  // Before 'boot': a tab that had the chat open reopens it during boot and emits 'open' right away.
  stub("on", "open", function () { document.documentElement.classList.add("rp-open"); });
  stub("on", "close", function () {
    var was = document.documentElement.classList.contains("rp-open");
    document.documentElement.classList.remove("rp-open");
    if (was) btn.focus();
  });
  btn.addEventListener("click", function () { if (!failed) window.ReplyPen("show"); });
  stub("boot", { refreshToken: refreshToken, getPageContext: getPageContext });
  var s = document.createElement("script");
  s.src = RP + "/chat/widget/v1/loader.js?v=7";
  s.async = true;
  s.dataset.rcProject = PROJECT;
  s.dataset.rcPersist = "turbo";
  s.dataset.rcScope = "public";
  s.dataset.rcLocale = root.dataset.locale || document.documentElement.lang.slice(0, 2) || "en";
  s.dataset.rcLauncher = "none";
  if (root.dataset.brand) s.dataset.rcTheme = root.dataset.brand;
  if (root.dataset.name) s.dataset.rcName = root.dataset.name;
  s.onerror = fallback;
  document.body.appendChild(s);
})();
