/* ── Blackjack game ── */

const BJ_SUITS  = ['♠','♥','♦','♣'];
const BJ_RANKS  = ['2','3','4','5','6','7','8','9','10','J','Q','K','A'];
const BJ_VALUES = { '2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':10,'Q':10,'K':10,'A':11 };

const BJ_BROKE_KEY = 'bj_broke_since';
const BJ_WAIT_MS   = 10 * 60 * 1000; // 10 minutes

let bj_deck        = [];
let bj_chips       = 0;
let bj_bet         = 0;
let bj_phase       = 'betting';
let bj_player      = [];
let bj_split       = [];
let bj_dealer      = [];
let bj_active      = 'main';
let bj_initialised = false;
let bj_broke_timer = null;
let bj_lb_opted_in = false;
let bj_lb_interval = null;

const sleep = ms => new Promise(r => setTimeout(r, ms));

// ── Deck ─────────────────────────────────────────

function bjBuildDeck() {
  const d = [];
  for (const s of BJ_SUITS)
    for (const r of BJ_RANKS)
      d.push({ rank: r, suit: s, red: s === '♥' || s === '♦' });
  return d;
}

function bjShuffle(d) {
  for (let i = d.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [d[i], d[j]] = [d[j], d[i]];
  }
}

function bjDraw() {
  if (bj_deck.length < 15) { bj_deck = bjBuildDeck(); bjShuffle(bj_deck); }
  return bj_deck.pop();
}

// ── Hand value ────────────────────────────────────

function bjValue(hand) {
  let total = 0, aces = 0;
  for (const c of hand) {
    total += BJ_VALUES[c.rank];
    if (c.rank === 'A') aces++;
  }
  while (total > 21 && aces > 0) { total -= 10; aces--; }
  return total;
}

function bjIsBlackjack(hand) {
  return hand.length === 2 && bjValue(hand) === 21;
}

// ── Rendering ─────────────────────────────────────

function bjCardHtml(card, faceDown = false, delay = 0) {
  const style = delay > 0 ? ` style="animation-delay:${delay}ms"` : '';
  if (faceDown) return `<div class="bj-card face-down"${style}></div>`;
  const cls = card.red ? 'red' : 'black';
  return `<div class="bj-card ${cls}"${style}><span class="bj-rank">${card.rank}</span><span class="bj-suit">${card.suit}</span></div>`;
}

function bjAppendCard(card, elId, faceDown = false, delay = 0) {
  const el = document.getElementById(elId);
  if (el) el.insertAdjacentHTML('beforeend', bjCardHtml(card, faceDown, delay));
}

function bjRenderHand(hand, elId, hideSecond = false) {
  const el = document.getElementById(elId);
  if (!el) return;
  el.innerHTML = hand.map((c, i) => bjCardHtml(c, hideSecond && i === 1)).join('');
}

function bjRenderTotal(elId, hand, hide = false) {
  const el = document.getElementById(elId);
  if (!el) return;
  if (hide || !hand.length) { el.textContent = ''; el.className = 'bj-total'; return; }
  const v = bjValue(hand);
  el.textContent = v;
  el.className = 'bj-total' + (v > 21 ? ' bust' : v === 21 ? ' bj21' : '');
}

function bjRenderChips() {
  const el = document.getElementById('bj-chips');
  if (el) el.textContent = bj_chips.toLocaleString();
}

function bjShowPhase(phase) {
  document.getElementById('bj-bet-phase').classList.toggle('hidden', phase !== 'bet');
  document.getElementById('bj-play-phase').classList.toggle('hidden', phase !== 'play');
}

function bjShowResult(show) {
  document.getElementById('bj-actions').classList.toggle('hidden', show);
  document.getElementById('bj-in-round-result').classList.toggle('hidden', !show);
}

function bjUpdateActions() {
  const hand      = bj_active === 'main' ? bj_player : bj_split;
  const firstTwo  = hand.length === 2;
  const canDouble = firstTwo && bj_chips >= bj_bet;
  const canSplit  = firstTwo
    && hand[0].rank === hand[1].rank
    && bj_split.length === 0
    && bj_chips >= bj_bet;

  document.getElementById('bj-double-btn').disabled = !canDouble;
  document.getElementById('bj-split-btn').classList.toggle('hidden', !canSplit);
}

// ── Broke logic ───────────────────────────────────

function bjCheckBroke() {
  const controlsEl = document.getElementById('bj-bet-controls');
  const brokeEl    = document.getElementById('bj-bet-broke');

  if (bj_chips >= 10) {
    controlsEl.classList.remove('hidden');
    brokeEl.classList.add('hidden');
    clearInterval(bj_broke_timer);
    bj_broke_timer = null;
    return;
  }

  if (!localStorage.getItem(BJ_BROKE_KEY)) {
    localStorage.setItem(BJ_BROKE_KEY, Date.now().toString());
  }

  controlsEl.classList.add('hidden');
  brokeEl.classList.remove('hidden');
  bjUpdateBrokeDisplay();

  if (!bj_broke_timer) {
    bj_broke_timer = setInterval(bjUpdateBrokeDisplay, 1000);
  }
}

function bjUpdateBrokeDisplay() {
  const since     = parseInt(localStorage.getItem(BJ_BROKE_KEY) || '0');
  const remaining = BJ_WAIT_MS - (Date.now() - since);
  const msgEl     = document.getElementById('bj-broke-msg');
  const btnEl     = document.getElementById('bj-refill-btn');
  if (!msgEl) return;

  if (remaining <= 0) {
    msgEl.textContent = "Okay, I'll let you have your chips back. Don't let it happen again.";
    btnEl.classList.remove('hidden');
    clearInterval(bj_broke_timer);
    bj_broke_timer = null;
  } else {
    const mins = Math.floor(remaining / 60000);
    const secs = Math.floor((remaining % 60000) / 1000);
    msgEl.innerHTML = `You're broke. Go study. Come back in <strong>${mins}:${secs.toString().padStart(2, '0')}</strong>.`;
    btnEl.classList.add('hidden');
  }
}

// ── Chip persistence ──────────────────────────────

let bj_loaded = false;

async function bjLoadChips() {
  try {
    const res  = await fetch('/blackjack/chips');
    if (!res.ok) return;
    const data = await res.json();
    bj_chips   = data.chips;
    bj_loaded  = true;
    bjRenderChips();
    bjCheckBroke();
  } catch (_) {}
}

async function bjSaveChips() {
  // never write a balance we never read — a stale/bfcache-restored page with
  // bj_chips still 0 must not stomp the server value (chips buy themes now)
  if (!bj_loaded) return;
  try {
    await fetch('/blackjack/chips', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
      body:    JSON.stringify({ chips: bj_chips })
    });
    bjLoadLeaderboard(); // instant leaderboard refresh after your own chips save
  } catch (_) {}
}

async function bjRefill() {
  const since = parseInt(localStorage.getItem(BJ_BROKE_KEY) || '0');
  if (Date.now() - since < BJ_WAIT_MS) return;
  bj_chips = 1000;
  localStorage.removeItem(BJ_BROKE_KEY);
  bjRenderChips();
  await bjSaveChips();
  bjCheckBroke();
}

// ── Betting ───────────────────────────────────────

function bjSetBet(amount) {
  bj_bet = amount;
  document.getElementById('bj-current-bet').textContent = bj_bet.toLocaleString();
  document.getElementById('bj-deal-btn').disabled = bj_bet <= 0;
}

function addBet(amount) {
  if (bj_phase !== 'betting') return;
  if (bj_bet + amount > bj_chips) return;
  bjSetBet(bj_bet + amount);
}

function bjMaxBet() {
  if (bj_phase !== 'betting') return;
  bjSetBet(bj_chips);
}

function bjClearBet() {
  if (bj_phase !== 'betting') return;
  bjSetBet(0);
}

// ── Deal ──────────────────────────────────────────

function dealHand() {
  if (bj_chips < bj_bet || bj_bet <= 0) return;
  bj_chips -= bj_bet;
  bjRenderChips();

  bj_player = [bjDraw(), bjDraw()];
  bj_dealer = [bjDraw(), bjDraw()];
  bj_split  = [];
  bj_active = 'main';

  document.getElementById('bj-player-hand').innerHTML = '';
  document.getElementById('bj-dealer-hand').innerHTML = '';
  document.getElementById('bj-split-hand-wrap').classList.add('hidden');

  bjShowPhase('play');
  bjShowResult(false);

  // Interleaved deal: P1 → D1 → P2 → D2(face-down)
  bjAppendCard(bj_player[0], 'bj-player-hand', false, 0);
  bjAppendCard(bj_dealer[0], 'bj-dealer-hand', false, 180);
  bjAppendCard(bj_player[1], 'bj-player-hand', false, 360);
  bjAppendCard(bj_dealer[1], 'bj-dealer-hand', true,  540);

  bjRenderTotal('bj-hand-total',   bj_player);
  bjRenderTotal('bj-dealer-total', bj_dealer, true);

  bj_phase = 'playing';
  bjUpdateActions();

  if (bjIsBlackjack(bj_player)) setTimeout(bjStand, 800);
}

// ── Player actions ────────────────────────────────

function bjHit() {
  if (bj_phase !== 'playing') return;
  const hand    = bj_active === 'main' ? bj_player : bj_split;
  const handEl  = bj_active === 'main' ? 'bj-player-hand' : 'bj-split-hand';
  const totalEl = bj_active === 'main' ? 'bj-hand-total'  : 'bj-split-total';

  const card = bjDraw();
  hand.push(card);
  bjAppendCard(card, handEl);
  bjRenderTotal(totalEl, hand);
  bjUpdateActions();

  if (bjValue(hand) > 21) {
    if (bj_active === 'main' && bj_split.length > 0) bjSwitchToSplit();
    else dealerPlay();
  }
}

function bjStand() {
  if (bj_phase !== 'playing') return;
  if (bj_active === 'main' && bj_split.length > 0) bjSwitchToSplit();
  else dealerPlay();
}

function bjDouble() {
  if (bj_phase !== 'playing') return;
  const hand    = bj_active === 'main' ? bj_player : bj_split;
  const handEl  = bj_active === 'main' ? 'bj-player-hand' : 'bj-split-hand';
  const totalEl = bj_active === 'main' ? 'bj-hand-total'  : 'bj-split-total';
  if (hand.length !== 2 || bj_chips < bj_bet) return;

  bj_chips -= bj_bet;
  bj_bet   *= 2;
  bjRenderChips();

  const card = bjDraw();
  hand.push(card);
  bjAppendCard(card, handEl);
  bjRenderTotal(totalEl, hand);

  if (bj_active === 'main' && bj_split.length > 0) bjSwitchToSplit();
  else dealerPlay();
}

function bjSplit() {
  if (bj_phase !== 'playing' || bj_player.length !== 2) return;
  if (bj_player[0].rank !== bj_player[1].rank || bj_chips < bj_bet) return;

  bj_chips -= bj_bet;
  bjRenderChips();

  bj_split = [bj_player.pop()];
  bj_player.push(bjDraw());
  bj_split.push(bjDraw());

  document.getElementById('bj-split-hand-wrap').classList.remove('hidden');
  bjRenderHand(bj_player, 'bj-player-hand');
  bjRenderTotal('bj-hand-total', bj_player);
  bjRenderHand(bj_split, 'bj-split-hand');
  bjRenderTotal('bj-split-total', bj_split);
  bjUpdateActions();
}

function bjSwitchToSplit() {
  bj_active = 'split';
  bjUpdateActions();
}

// ── Dealer (async, one card at a time) ───────────

async function dealerPlay() {
  bj_phase = 'dealer';

  // Pause before revealing hole card — builds suspense
  await sleep(500);

  const faceDownEl = document.querySelector('#bj-dealer-hand .bj-card.face-down');
  if (faceDownEl) {
    faceDownEl.outerHTML = bjCardHtml(bj_dealer[1], false, 0);
  }
  bjRenderTotal('bj-dealer-total', bj_dealer, false);

  // Draw to 17, one card per second
  while (bjValue(bj_dealer) < 17) {
    await sleep(1000);
    const card = bjDraw();
    bj_dealer.push(card);
    bjAppendCard(card, 'bj-dealer-hand');
    bjRenderTotal('bj-dealer-total', bj_dealer, false);
  }

  await sleep(500);
  resolveRound();
}

// ── Resolution ────────────────────────────────────

function resolveHand(hand, initialBet) {
  const dv    = bjValue(bj_dealer);
  const pv    = bjValue(hand);
  const bust  = pv > 21;
  const dbust = dv > 21;
  const bj    = bjIsBlackjack(hand) && bj_split.length === 0;

  if (bust)             return { result: 'lose', payout: 0 };
  if (bj && !dbust)     return { result: 'win',  payout: initialBet * 2.5 }; // 3:2
  if (dbust || pv > dv) return { result: 'win',  payout: initialBet * 2 };
  if (pv === dv)        return { result: 'push', payout: initialBet };
  return                       { result: 'lose', payout: 0 };
}

function resolveRound() {
  const perHandBet = bj_split.length > 0 ? bj_bet / 2 : bj_bet;
  const main       = resolveHand(bj_player, perHandBet);
  const split      = bj_split.length > 0 ? resolveHand(bj_split, perHandBet) : null;

  bj_chips += Math.round(main.payout);
  if (split) bj_chips += Math.round(split.payout);
  bjRenderChips();
  bjSaveChips();

  bj_phase = 'result';
  bjShowResult(true);

  const el = document.getElementById('bj-result-msg');
  el.className = 'bj-result-msg';

  if (split) {
    const fmt = r => r === 'win' ? '🎉 Win' : r === 'push' ? 'Push' : 'Lose';
    el.textContent = `Hand 1: ${fmt(main.result)}  ·  Hand 2: ${fmt(split.result)}`;
    if (main.result === 'win' || split.result === 'win') el.classList.add('win');
    else if (main.result === 'push' && split.result === 'push') el.classList.add('push');
  } else {
    const pv = bjValue(bj_player);
    const dv = bjValue(bj_dealer);
    if (main.result === 'win') {
      el.classList.add('win');
      el.textContent = bjIsBlackjack(bj_player)
        ? `Blackjack!  +${Math.round(perHandBet * 1.5)} chips`
        : `You win!  +${perHandBet} chips`;
    } else if (main.result === 'push') {
      el.classList.add('push');
      el.textContent = `Push — bet returned`;
    } else {
      el.textContent = pv > 21
        ? `Bust. Dealer wins.`
        : `Dealer wins  (${dv} vs ${pv})`;
    }
  }
}

// ── Next round ────────────────────────────────────

function bjNextRound() {
  bj_phase  = 'betting';
  bj_bet    = 0;
  bj_player = [];
  bj_split  = [];
  bj_dealer = [];
  bj_active = 'main';

  bjSetBet(0);

  bjShowResult(false);
  bjShowPhase('bet');
  bjCheckBroke();
}

// ── Leaderboard ───────────────────────────────────

function bjEscape(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

async function bjLoadLeaderboard() {
  try {
    const res  = await fetch('/blackjack/leaderboard');
    if (!res.ok) return;
    const data = await res.json();
    bj_lb_opted_in = data.opted_in;

    const btn = document.getElementById('bj-lb-join-btn');
    if (btn) {
      btn.textContent = bj_lb_opted_in ? 'Leave' : 'Join';
      btn.classList.toggle('bj-lb-joined', bj_lb_opted_in);
    }

    const list = document.getElementById('bj-lb-list');
    if (!list) return;

    if (!data.entries.length) {
      list.innerHTML = '<p class="bj-lb-empty">No one\'s on the board yet — be the first!</p>';
      return;
    }

    list.innerHTML = data.entries.map((e, i) => `
      <div class="bj-lb-row${e.you ? ' you' : ''}">
        <span class="bj-lb-rank">#${i + 1}</span>
        <span class="bj-lb-name">${bjEscape(e.name)}${e.you ? ' <span class="bj-lb-you">YOU</span>' : ''}</span>
        <span class="bj-lb-chips">${e.chips.toLocaleString()}</span>
      </div>`).join('');
  } catch (_) {}
}

async function bjToggleLeaderboard() {
  try {
    await fetch('/blackjack/leaderboard/join', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
      body:    JSON.stringify({ opt_in: !bj_lb_opted_in })
    });
    bjLoadLeaderboard();
  } catch (_) {}
}

// ── Tab open hook ─────────────────────────────────

window.bjTabOpened = function () {
  if (!bj_initialised) {
    bj_initialised = true;
    bj_deck = bjBuildDeck();
    bjShuffle(bj_deck);
    bjShowPhase('bet');
    bjLoadChips();
    bjLoadLeaderboard();
    bj_lb_interval = setInterval(bjLoadLeaderboard, 30_000);
  }
};
