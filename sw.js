/* =========================================================
   出退勤検索くん (北大和・学園前 Aダイヤ) - Service Worker
   目的:
   1. PWAとして「インストール可能」にする(Android Chromeの
      インストールバナー/プロンプトは、有効なfetchハンドラを持つ
      Service Workerが登録されていることが条件のひとつ)
   2. オフラインでも開けるように主要ファイルをキャッシュする
   3. デプロイ更新時に「新しいバージョンがあります」を検知できるようにする
   ========================================================= */

// キャッシュ名にバージョンを入れておき、更新のたびにこの値を変えることで
// 新しいService Workerが「更新あり」と判定されるようにする
const CACHE_VERSION = 'a-shukkin-v421';
const CACHE_FILES = [
    './',
    './index.html',
    './logs.html',      // 更新履歴。別ファイルに分けてある
    './dia-a.json',        // ダイヤのデータ。圏外でも使えるよう控えておく
    './trips-a.json',     // 今日のナビの行程。圏外でも使えるよう控えておく
    './mascot.png',
    './images/newyear-2027.jpg',   // 年賀状。圏外でも絵が出るように（2027/1/4 以降に外す）
    './icons/icon-192.png',
    './manifest.json',
    './qr.js',          // QRコードの部品。圏外でも共有画面が出せるように
    './lp.html'         // 共有したときに開く紹介ページ
];

// インストール時: 主要ファイルをキャッシュに保存
self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_VERSION).then((cache) =>
            // addAll は1つでも取れないと全部が入らない。
            // アプリによって置いていないファイルがあるので、1つずつ入れて失敗は見送る。
            Promise.all(CACHE_FILES.map((f) => cache.add(f).catch(() => null)))
        )
    );
    /* 新しい版をすぐ有効にする。
       以前は待機させて、利用者がバナーを押すまで切り替えていなかった。
       そのため index.html が古いまま控えから返され続け、
       ダイヤ改正をしても端末に新しいコードが届かなかった（2026-10-01）。
       更新のお知らせは別の仕組みで出しているので、待機させる必要はない。 */
    self.skipWaiting();
    // 以前の考え方（参考）:
    // 呼ぶと新しい版が即座に切り替わってしまい、更新バナーや通知を出す間がなくなるため。
    // 利用者がバナーをタップした時に SKIP_WAITING メッセージで切り替える。
});

// 有効化時: 古いバージョンのキャッシュを削除
self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((keys) =>
            Promise.all(keys.filter((k) => k !== CACHE_VERSION).map((k) => caches.delete(k)))
        )
    );
    self.clients.claim();
});

// fetch時: キャッシュを優先しつつ、なければネットワークから取得(オフライン対応)
self.addEventListener('fetch', (event) => {
    if (event.request.method !== 'GET') return;
    // 外部ドメイン(Googleドライブのお知らせ画像など)は一切キャッシュしない。
    // ここを通すと古い画像が端末に残り続け、差し替えや削除が反映されなくなるため。
    if (new URL(event.request.url).origin !== self.location.origin) return;
    // Service Worker本体(sw.js / firebase-messaging-sw.js)はキャッシュしない。
    // 古い版が残ると、更新したのに反映されないという分かりにくい不具合になるため。
    if (/-?sw\.js$/.test(new URL(event.request.url).pathname)) return;
    /* 画面そのもの（HTML）は毎回ネットワークを先に見る。
       控えを先に返すと、アプリを直しても古い画面が出続ける。
       圏外のときだけ控えを使う。 */
    const _p = new URL(event.request.url).pathname;
    if (event.request.mode === 'navigate' || /\.html$/i.test(_p) || _p.endsWith('/')) {
        event.respondWith(
            fetch(event.request)
                .then((res) => {
                    /* 時間外先取り検索のリンク（?xt=…）のように ? の付いた画面は控えを取らない。
                       リンクごとに別の控えができて、端末の容量を食うため（2026-11-23） */
                    if (res && res.status === 200 && !new URL(event.request.url).search) {
                        const c = res.clone();
                        caches.open(CACHE_VERSION).then((cache) => cache.put(event.request, c));
                    }
                    return res;
                })
                .catch(() => caches.match(event.request, {ignoreSearch:true}).then((c) => c || caches.match('./index.html')))
        );
        return;
    }
    // ダイヤのデータも毎回ネットワークを先に見る。
    // 控えを先に返すと、ダイヤ改正をしても古いダイヤが出続けてしまう。
    // 圏外のときだけ、控えてあるものを使う。
    // 今日のナビの行程（trips-*.json）も同じ。系統・経由の直しがすぐ届くように（2026-10-15）
    if (/(dia|trips)-[a-z0-9-]*\.json$/i.test(new URL(event.request.url).pathname)) {
        event.respondWith(
            fetch(event.request)
                .then((res) => {
                    if (res && res.status === 200) {
                        const c = res.clone();
                        caches.open(CACHE_VERSION).then((cache) => cache.put(event.request, c));
                    }
                    return res;
                })
                .catch(() => caches.match(event.request))
        );
        return;
    }
    // PDFは毎回ネットワークを先に見る。
    // ダイヤ改正で差し替えても、端末に残った古い資料が出続けてしまうため。
    // 圏外のときだけ、控えてあるものを使う。
    if (/\.pdf$/i.test(new URL(event.request.url).pathname)) {
        event.respondWith(
            fetch(event.request)
                .then((res) => {
                    if (res && res.status === 200) {
                        const c = res.clone();
                        caches.open(CACHE_VERSION).then((cache) => cache.put(event.request, c));
                    }
                    return res;
                })
                .catch(() => caches.match(event.request))
        );
        return;
    }
    event.respondWith(
        caches.match(event.request).then((cached) => {
            const networkFetch = fetch(event.request)
                .then((res) => {
                    // 取得できたら最新版をキャッシュに保存し直す(次回更新検知のため)
                    if (res && res.status === 200) {
                        const resClone = res.clone();
                        caches.open(CACHE_VERSION).then((cache) => cache.put(event.request, resClone));
                    }
                    return res;
                })
                .catch(() => cached);
            return cached || networkFetch;
        })
    );
});

// index.html側からの「新バージョンをすぐ有効化して」という指示を受け取る
self.addEventListener('message', (event) => {
    if (event.data === 'SKIP_WAITING') {
        self.skipWaiting();
    }
});

// 通知をタップしたらアプリを開く(既に開いていればそれを前面に出す)
self.addEventListener('notificationclick', (event) => {
    event.notification.close();
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true }).then((list) => {
            for (const c of list) {
                if ('focus' in c) return c.focus();
            }
            if (clients.openWindow) return clients.openWindow('./');
        })
    );
});
