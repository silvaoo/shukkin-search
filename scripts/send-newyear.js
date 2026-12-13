/* =========================================================
   新年のごあいさつ（2027年1月1日 0:00 ちょうどに、通知を受け取る設定の全員へ）

   2026-12-13 つとむーんTさんより
   「年が明けた瞬間に、通知受け取りONの端末全てに新年のご挨拶を。
     バナーを押したら年賀状の画像も出したい」
   → 通知を1回だけ送る。タップするとアプリが '?ny=2027' 付きで開き、年賀状（images/newyear-2027.jpg）を出す。

   【0時ちょうどにする工夫】
   年明け前に押すと、0:00:00 まで待ってから送る（Actions が動き出すまでの数十秒を気にしなくてよい）。

   【動き方（MODE）】
   draft     … 手動。宛先の人数と文を見るだけ。送らない
   now       … 手動。CONFIRM=true の時だけ送る。12/31 23:00〜0:00 に押すと 0:00:00 まで待って送る。年明け後はすぐ送る
   scheduled … 自動実行用（2026-12-13 手動で送ることにしたので、ワークフローからは外した）
   ========================================================= */

const crypto = require('crypto');

const PROJECT_ID = 'shukkin-notify';
const FS_ROOT = `https://firestore.googleapis.com/v1/projects/${PROJECT_ID}/databases/(default)/documents`;

const TARGET = Date.parse('2027-01-01T00:00:00+09:00');   // 送る時刻
const EARLY  = 60 * 60 * 1000;          // 自動実行は、これより早く動いても送らない
const LATE   = 3 * 60 * 60 * 1000;      // 自動実行は、これより遅れたら送らない
const TITLE  = '🎍 2027年 あけましておめでとう！';
const BODY   = '去年も使ってくれてありがとう。今年も出退勤検索くんをよろしく！健康第一・安全運転でいきましょう🚌（タップで年賀状）';
const LINK   = '?ny=2027';              // タップした時にアプリに付ける印（firebase-messaging-sw.js が受け取る）

const APP_NAMES = { a: '学園前Ａ', ikoma: '生駒', ba: '北大和Ｂ', c: '北大和Ｃ', yobi: '予備', all: 'スペシャル' };

const jst = (t) => new Date(t + 9 * 3600 * 1000).toISOString().replace('T', ' ').slice(0, 19) + '（日本時間）';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/* ---------- Google の認証（send-news.js と同じ） ---------- */
async function getAccessToken(sa) {
  const now = Math.floor(Date.now() / 1000);
  const b64 = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
  const unsigned = b64({ alg: 'RS256', typ: 'JWT' }) + '.' + b64({
    iss: sa.client_email,
    scope: 'https://www.googleapis.com/auth/firebase.messaging'
         + ' https://www.googleapis.com/auth/datastore',
    aud: 'https://oauth2.googleapis.com/token',
    iat: now, exp: now + 3600
  });
  const sig = crypto.createSign('RSA-SHA256').update(unsigned).sign(sa.private_key, 'base64url');
  const res = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({
      grant_type: 'urn:ietf:params:oauth:grant-type:jwt-bearer',
      assertion: unsigned + '.' + sig
    })
  });
  const j = await res.json();
  if (!j.access_token) throw new Error('認証に失敗しました: ' + JSON.stringify(j));
  return j.access_token;
}

/* ---------- 登録一覧を読む（send-news.js と同じ） ---------- */
async function loadTargets(at) {
  const out = [];
  let pageToken = '';
  for (let guard = 0; guard < 20; guard++) {
    const url = `${FS_ROOT}/pushTokens?pageSize=300`
              + (pageToken ? `&pageToken=${encodeURIComponent(pageToken)}` : '');
    const res = await fetch(url, { headers: { Authorization: `Bearer ${at}` } });
    if (!res.ok) throw new Error('登録一覧を読めません: ' + res.status);
    const j = await res.json();
    for (const d of (j.documents || [])) {
      const f = d.fields || {};
      const id = d.name.split('/').pop();
      const app = f.app && f.app.stringValue;
      const token = f.token && f.token.stringValue;
      if (app && token) out.push({ id, app, token });
    }
    pageToken = j.nextPageToken || '';
    if (!pageToken) break;
  }
  return out;
}

async function deleteTarget(at, id) {
  try {
    await fetch(`${FS_ROOT}/pushTokens/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${at}` } });
  } catch (e) { /* 消せなくても困らない */ }
}

/* 1件送る。表示は端末側の firebase-messaging-sw.js に任せる（link はタップした時の印） */
async function sendOne(at, token) {
  const res = await fetch(`https://fcm.googleapis.com/v1/projects/${PROJECT_ID}/messages:send`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${at}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message: {
        token,
        data: { title: TITLE, body: BODY, tag: 'shukkin-newyear', link: LINK },
        webpush: { headers: { Urgency: 'high', TTL: '86400' } }
      }
    })
  });
  return { ok: res.ok, status: res.status, body: await res.text() };
}

function showCount(all) {
  console.log('宛先の内訳:');
  for (const a of Object.keys(APP_NAMES)) {
    console.log(`  ${APP_NAMES[a].padEnd(6, '　')} ${String(all.filter((t) => t.app === a).length).padStart(4)} 件`);
  }
  console.log(`  合計 ${all.length} 件\n`);
}

async function sendAll(sa) {
  const at = await getAccessToken(sa);      // 待っている間に期限が切れないよう、送る直前に取り直す
  const all = await loadTargets(at);
  showCount(all);
  let sent = 0, failed = 0;
  // 0時に近いうちに全員へ届くよう、20件ずつまとめて送る
  for (let i = 0; i < all.length; i += 20) {
    const part = all.slice(i, i + 20);
    const rs = await Promise.all(part.map((t) => sendOne(at, t.token).catch((e) => ({ ok: false, status: 0, body: String(e) }))));
    for (let k = 0; k < part.length; k++) {
      const r = rs[k], t = part[k];
      if (r.ok) { sent++; continue; }
      failed++;
      console.log(`❌ [${APP_NAMES[t.app] || t.app}] ${t.id.slice(0, 14)}… 失敗 (${r.status})`);
      if (r.status === 404 || (r.status === 400 && /registration-token|INVALID_ARGUMENT/i.test(r.body))) {
        await deleteTarget(at, t.id);
        console.log('    → 使えない宛先だったので登録から削除しました');
      }
    }
  }
  console.log(`\n${jst(Date.now())} 送信 ${sent} 件 / 失敗 ${failed} 件`);
}

/* 0:00:00 まで待つ。長く寝ると少しずれるので、最後の1分は細かく待つ */
async function waitUntilTarget() {
  const wait = TARGET - Date.now();
  if (wait <= 0) return;
  console.log(`0:00 まで ${Math.round(wait / 1000)} 秒待ちます…`);
  if (wait > 60000) await sleep(wait - 60000);
  while (Date.now() < TARGET) await sleep(Math.min(500, TARGET - Date.now()));
}

/* ---------- 本体 ---------- */
(async function main() {
  const mode = (process.env.MODE || 'draft').trim();
  const confirm = (process.env.CONFIRM || '').trim() === 'true';
  const now = Date.now();

  console.log('=== 新年のごあいさつ ===\n');
  console.log('今        :', jst(now));
  console.log('送る時刻  :', jst(TARGET));
  console.log('タイトル  :', TITLE);
  console.log('本文      :', BODY);
  console.log('タップ    : アプリが ' + LINK + ' 付きで開き、年賀状を出す');
  console.log('動き方    :', mode, '\n');

  const saRaw = process.env.FIREBASE_SA;
  if (!saRaw) throw new Error('FIREBASE_SA が設定されていません');
  const sa = JSON.parse(saRaw);

  if (mode === 'scheduled') {
    if (now < TARGET - EARLY) { console.log('■ まだ早いので送りません（自動実行が想定より早く動いた）'); return; }
    if (now > TARGET + LATE)  { console.log('■ 送る時刻を3時間以上過ぎたので送りません（ほかの年の自動実行など）'); return; }
    // 先に認証と宛先を確かめておく（0時になってから失敗に気づかないように）
    showCount(await loadTargets(await getAccessToken(sa)));
    await waitUntilTarget();
    await sendAll(sa);
    return;
  }

  if (mode === 'now') {
    if (!confirm) { console.log('■ 「本当に送る」にチェックが無いので、送りません（下書き確認だけ）'); showCount(await loadTargets(await getAccessToken(sa))); return; }
    if (now < TARGET - EARLY) { console.log('■ 早すぎるので送りません（12/31 23:00 から押せます。押すのは 23:50 ごろがおすすめ）'); return; }
    // 年明け前に押した時は、0:00:00 まで待ってから送る（2026-12-13 手動で送ることにした）
    if (now < TARGET) {
      showCount(await loadTargets(await getAccessToken(sa)));   // 先に認証と宛先を確かめておく
      await waitUntilTarget();
    }
    await sendAll(sa);
    return;
  }

  // draft：見るだけ
  showCount(await loadTargets(await getAccessToken(sa)));
  console.log('■ これは下書きの確認です。送っていません。');
  console.log(`  0:00 まであと ${Math.max(0, Math.round((TARGET - now) / 60000))} 分。12/31 23:50 ごろに now ＋「本当に送る」で押すと、0:00 ちょうどに送ります。`);
})().catch((e) => {
  console.error('エラー:', e.message);
  process.exit(1);
});
