/* ── Blackjack game ── */

const BJ_SUITS  = ['♠','♥','♦','♣'];
const BJ_RANKS  = ['2','3','4','5','6','7','8','9','10','J','Q','K','A'];
const BJ_VALUES = { '2':2,'3':3,'4':4,'5':5,'6':6,'7':7,'8':8,'9':9,'10':10,'J':10,'Q':10,'K':10,'A':11 };

let bj_deck     = [];
let bj_chips    = 0;
let bj_bet      = 0;
let bj_phase    = 'betting'; // betting | playing | split-playing | result
let bj_player   = [];        // main hand
let bj_split    = [];        // split hand (empty unless split was used)
let bj_dealer   = [];
let bj_active   = 'main';   // 'main' | 'split' — which hand is being played
let bj_initialised = false;

// ── Deck ───────────────────────────────────────────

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
  if (bj_deck.length < 15) {
    bj_deck = bjBuildDeck();
    bjShuffle(bj_deck);
  }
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

function bjCardHtml(card, faceDown = false) {
  if (faceDown) return `<div class="bj-card face-down">?</div>`;
  const cls = card.red ? 'red' : 'black';
  return `<div class="bj-card ${cls}"><span class="bj-rank">${card.rank}</span><span class="bj-suit">${card.suit}</span></div>`;
}

function bjRenderHand(hand, elId, hideSecond = false) {
  const el = document.getElementById(elId);
  if (!el) return;
  el.innerHTML = hand.map((c, i) => bjCardHtml(c, hideSecond && i === 1)).join('');
}

function bjRenderTotal(elId, hand, hide = false) {
  const el = document.getElementById(elId);
  if (!el) return;
  if (hide) { el.textContent = ''; el.className = 'bj-total'; return; }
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
  document.getElementById('bj-result-phase').classList.toggle('hidden', phase !== 'result');
}

function bjUpdateActions() {
  const hand = bj_active === 'main' ? bj_player : bj_split;
  const firstTwo = hand.length === 2;
  const canDouble = firstTwo && bj_chips >= bj_bet;
  const canSplit  = firstTwo
    && hand[0].rank === hand[1].rank
    && bj_split.length === 0
    && bj_chips >= bj_bet;

  document.getElementById('bj-double-btn').disabled = !canDouble;
  const splitBtn = document.getElementById('bj-split-btn');
  splitBtn.classList.toggle('hidden', !canSplit);
}

// ── Chip persistence ──────────────────────────────

async function bjLoadChips() {
  try {
    const res = await fetch('/blackjack/chips');
    if (!res.ok) return;
    const data = await res.json();
    bj_chips = data.chips;
    bjRenderChips();
    if (bj_chips < 10) bjShowRefill();
  } catch (_) {}
}

async function bjSaveChips() {
  try {
    await fetch('/blackjack/chips', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': CSRF_TOKEN },
      body:    JSON.stringify({ chips: bj_chips })
    });
  } catch (_) {}
}

function bjShowRefill() {
  const el = document.getElementById('bj-refill-wrap');
  if (el) el.classList.remove('hidden');
}

// ── Betting ───────────────────────────────────────

function placeBet(amount) {
  if (bj_phase !== 'betting') return;
  bj_bet = amount;
  document.getElementById('bj-current-bet').textContent = amount;
  document.getElementById('bj-deal-btn').disabled = (bj_chips < bj_bet || bj_bet === 0);
  // highlight active bet button
  document.querySelectorAll('.bj-bet-btns button').forEach(b => {
    b.classList.toggle('active', parseInt(b.textContent) === amount);
  });
}

// ── Deal ──────────────────────────────────────────

function dealHand() {
  if (bj_chips < bj_bet || bj_bet === 0) return;
  bj_chips -= bj_bet;
  bjRenderChips();

  bj_player = [bjDraw(), bjDraw()];
  bj_dealer = [bjDraw(), bjDraw()];
  bj_split  = [];
  bj_active = 'main';

  bjShowPhase('play');
  document.getElementById('bj-split-hand-wrap').classList.add('hidden');
  bjRenderHand(bj_dealer, 'bj-dealer-hand', true);
  bjRenderTotal('bj-dealer-total', bj_dealer, true);
  bjRenderHand(bj_player, 'bj-player-hand');
  bjRenderTotal('bj-hand-total', bj_player);

  bj_phase = 'playing';
  bjUpdateActions();

  if (bjIsBlackjack(bj_player)) {
    bjStand();
  }
}

// ── Player actions ────────────────────────────────

function bjHit() {
  if (bj_phase !== 'playing') return;
  const hand = bj_active === 'main' ? bj_player : bj_split;
  const handEl = bj_active === 'main' ? 'bj-player-hand' : 'bj-split-hand';
  const totalEl = bj_active === 'main' ? 'bj-hand-total' : 'bj-split-total';

  hand.push(bjDraw());
  bjRenderHand(hand, handEl);
  bjRenderTotal(totalEl, hand);
  bjUpdateActions();

  if (bjValue(hand) > 21) {
    // bust on this hand
    if (bj_active === 'main' && bj_split.length > 0) {
      bjSwitchToSplit();
    } else {
      dealerPlay();
    }
  }
}

function bjStand() {
  if (bj_phase !== 'playing') return;
  if (bj_active === 'main' && bj_split.length > 0) {
    bjSwitchToSplit();
  } else {
    dealerPlay();
  }
}

function bjDouble() {
  if (bj_phase !== 'playing') return;
  const hand = bj_active === 'main' ? bj_player : bj_split;
  if (hand.length !== 2 || bj_chips < bj_bet) return;

  bj_chips  -= bj_bet;
  bj_bet    *= 2;
  bjRenderChips();

  const handEl  = bj_active === 'main' ? 'bj-player-hand' : 'bj-split-hand';
  const totalEl = bj_active === 'main' ? 'bj-hand-total' : 'bj-split-total';
  hand.push(bjDraw());
  bjRenderHand(hand, handEl);
  bjRenderTotal(totalEl, hand);

  if (bj_active === 'main' && bj_split.length > 0) {
    bjSwitchToSplit();
  } else {
    dealerPlay();
  }
}

function bjSplit() {
  if (bj_phase !== 'playing' || bj_player.length !== 2) return;
  if (bj_player[0].rank !== bj_player[1].rank) return;
  if (bj_chips < bj_bet) return;

  bj_chips -= bj_bet;
  bjRenderChips();

  bj_split  = [bj_player.pop()];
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

// ── Dealer ────────────────────────────────────────

function dealerPlay() {
  bj_phase = 'dealer';
  bjRenderHand(bj_dealer, 'bj-dealer-hand', false);
  bjRenderTotal('bj-dealer-total', bj_dealer, false);

  while (bjValue(bj_dealer) < 17) {
    bj_dealer.push(bjDraw());
  }

  bjRenderHand(bj_dealer, 'bj-dealer-hand', false);
  bjRenderTotal('bj-dealer-total', bj_dealer, false);

  resolveRound();
}

// ── Resolution ────────────────────────────────────

function resolveHand(hand, initialBet) {
  const dv   = bjValue(bj_dealer);
  const pv   = bjValue(hand);
  const bust = pv > 21;
  const dbust = dv > 21;
  const bj   = bjIsBlackjack(hand) && bj_split.length === 0; // BJ only counts on unsplit hand

  if (bust)               return { result: 'lose', payout: 0 };
  if (bj && !dbust)       return { result: 'win',  payout: initialBet * 2.5 }; // BJ pays 3:2
  if (dbust || pv > dv)   return { result: 'win',  payout: initialBet * 2 };
  if (pv === dv)          return { result: 'push', payout: initialBet };
  return                         { result: 'lose', payout: 0 };
}

function resolveRound() {
  const perHandBet = bj_split.length > 0 ? bj_bet / 2 : bj_bet;

  const main  = resolveHand(bj_player, perHandBet);
  const split = bj_split.length > 0 ? resolveHand(bj_split, perHandBet) : null;

  bj_chips += Math.round(main.payout);
  if (split) bj_chips += Math.round(split.payout);
  bjRenderChips();
  bjSaveChips();

  bj_phase = 'result';
  bjShowPhase('result');

  const el = document.getElementById('bj-result-msg');
  el.className = 'bj-result-msg';

  if (split) {
    const lines = [
      `Hand 1: ${main.result === 'win' ? '🎉 Win' : main.result === 'push' ? 'Push' : 'Lose'}`,
      `Hand 2: ${split.result === 'win' ? '🎉 Win' : split.result === 'push' ? 'Push' : 'Lose'}`,
      `Chips: ${bj_chips.toLocaleString()}`
    ];
    el.textContent = lines.join('  ·  ');
    if (main.result === 'win' || split.result === 'win') el.classList.add('win');
    else if (main.result === 'push' && split.result === 'push') el.classList.add('push');
  } else {
    const pv  = bjValue(bj_player);
    const dv  = bjValue(bj_dealer);
    const bj  = bjIsBlackjack(bj_player);
    if (main.result === 'win') {
      el.classList.add('win');
      el.textContent = bj ? `Blackjack! 🎉  +${Math.round(perHandBet * 1.5)} chips` : `You win! 🎉  +${perHandBet} chips`;
    } else if (main.result === 'push') {
      el.classList.add('push');
      el.textContent = `Push — bet returned`;
    } else {
      el.textContent = pv > 21 ? `Bust. Dealer wins.` : `Dealer wins (${dv} vs ${pv}).`;
    }
  }

  if (bj_chips < 10) bjShowRefill();
}

// ── Refill ────────────────────────────────────────

async function bjRefill() {
  bj_chips = 1000;
  bjRenderChips();
  await bjSaveChips();
  document.getElementById('bj-refill-wrap').classList.add('hidden');
}

// ── Next round ────────────────────────────────────

function bjNextRound() {
  bj_phase  = 'betting';
  bj_bet    = 0;
  bj_player = [];
  bj_split  = [];
  bj_dealer = [];
  bj_active = 'main';

  document.getElementById('bj-current-bet').textContent = '0';
  document.getElementById('bj-deal-btn').disabled = true;
  document.getElementById('bj-split-hand-wrap').classList.add('hidden');
  document.getElementById('bj-refill-wrap').classList.add('hidden');
  document.querySelectorAll('.bj-bet-btns button').forEach(b => b.classList.remove('active'));

  bjRenderHand([], 'bj-player-hand');
  bjRenderHand([], 'bj-dealer-hand');
  bjRenderTotal('bj-hand-total', []);
  bjRenderTotal('bj-dealer-total', []);

  bjShowPhase('bet');
}

// ── Tab open hook ─────────────────────────────────

window.bjTabOpened = function () {
  if (!bj_initialised) {
    bj_initialised = true;
    bj_deck = bjBuildDeck();
    bjShuffle(bj_deck);
    bjShowPhase('bet');
    bjLoadChips();
  }
};
