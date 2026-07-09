function switchTab(btn, tabId) {
    document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(t => t.classList.remove('active'));
    btn.classList.add('active');
    const tab = document.getElementById(tabId);
    if (tab) {
        void tab.offsetWidth; // force reflow so CSS animation re-triggers on revisit
        tab.classList.add('active');
    }
    if (tabId === 'tab-blackjack') window.bjTabOpened?.();
}

const DAYS   = ['Su','Mo','Tu','We','Th','Fr','Sa'];
const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
let calYear, calMonth;

function buildCalendar() {
    const now = new Date();
    if (calYear === undefined) { calYear = now.getFullYear(); calMonth = now.getMonth(); }
    document.getElementById('cal-month-label').textContent = `${MONTHS[calMonth]} ${calYear}`;
    const firstDay    = new Date(calYear, calMonth, 1).getDay();
    const daysInMonth = new Date(calYear, calMonth + 1, 0).getDate();
    const isCurrentMonth = calYear === now.getFullYear() && calMonth === now.getMonth();

    let html = DAYS.map(d => `<div class="cal-day-header">${d}</div>`).join('');
    for (let i = 0; i < firstDay; i++) html += `<div class="cal-day empty"></div>`;
    for (let d = 1; d <= daysInMonth; d++) {
        const isToday = isCurrentMonth && d === now.getDate();
        html += `<div class="cal-day${isToday ? ' today' : ''}">${d}</div>`;
    }
    document.getElementById('cal-grid').innerHTML = html;
}

function calNav(dir) {
    calMonth += dir;
    if (calMonth > 11) { calMonth = 0; calYear++; }
    if (calMonth < 0)  { calMonth = 11; calYear--; }
    buildCalendar();
}

buildCalendar();

// copy a group invite link, with inline button feedback
function copyGroupLink(btn, code) {
    navigator.clipboard.writeText(`${location.origin}/group/join/${code}`).then(() => {
        const original = btn.textContent;
        btn.textContent = 'Copied ✓';
        setTimeout(() => { btn.textContent = original; }, 1500);
    });
}

// auto-uppercase the join code inputs as the user types
document.addEventListener('DOMContentLoaded', () => {
    document.querySelectorAll('#join-code-input, .group-code-input').forEach(input => {
        input.addEventListener('input', () => {
            const pos = input.selectionStart;
            input.value = input.value.toUpperCase();
            input.setSelectionRange(pos, pos);
        });
    });

    // deep-link a tab (e.g. /home?tab=groups after group actions)
    const tab = new URLSearchParams(location.search).get('tab');
    if (tab) {
        const btn = document.querySelector(`.nav-tab[data-tab="${tab}"]`);
        if (btn) switchTab(btn, `tab-${tab}`);
    }
});
