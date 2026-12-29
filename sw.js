// ホーム画面に追加していても、いつも最新版になるように、毎回サーバーに確かめてから使う。
// 変わっていないファイルはサーバーが「同じ」と答えるので、取り直しにはならない。
addEventListener("install", () => skipWaiting());
addEventListener("activate", e => e.waitUntil(clients.claim()));
addEventListener("fetch", e => {
  const r = e.request;
  if (r.method !== "GET" || new URL(r.url).origin !== location.origin || r.headers.has("range")) return;
  e.respondWith(fetch(r.url, { cache: "no-cache", credentials: "same-origin" })
    .then(res => r.mode === "navigate" && res.redirected ? Response.redirect(res.url) : res)
    .catch(() => fetch(r)));      // つながらない時は、いつもの読み込みに任せる
});
