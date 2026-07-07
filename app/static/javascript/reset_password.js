const resetForm     = document.getElementById("resetForm");
const message       = document.getElementById("message");
const passwordInput = document.getElementById("password");
const checkLength   = document.getElementById("check-length");
const checkCapital  = document.getElementById("check-capital");
const checkSpecial  = document.getElementById("check-special");

let pwTouched = false;

function evalPassword(pw) {
    return {
        length:  pw.length >= 6,
        capital: /[A-Z]/.test(pw),
        special: /[^A-Za-z0-9]/.test(pw),
    };
}

function applyCheck(el, met) {
    el.classList.remove("met", "unmet");
    if (!pwTouched) return;
    el.classList.add(met ? "met" : "unmet");
}

function updateChecklist() {
    const pw = passwordInput.value;
    if (pw.length > 0) pwTouched = true;
    const r = evalPassword(pw);
    applyCheck(checkLength,  r.length);
    applyCheck(checkCapital, r.capital);
    applyCheck(checkSpecial, r.special);
}

passwordInput.addEventListener("input", updateChecklist);

resetForm.addEventListener("submit", function (event) {
    const password        = passwordInput.value;
    const confirmPassword = document.getElementById("confirmPassword").value;

    const r = evalPassword(password);
    if (!r.length || !r.capital || !r.special) {
        event.preventDefault();
        pwTouched = true;
        updateChecklist();
        message.textContent = "Please meet all password requirements.";
        return;
    }
    if (password !== confirmPassword) {
        event.preventDefault();
        message.textContent = "Passwords do not match.";
    }
});
