const registerForm    = document.getElementById("registerForm");
const message         = document.getElementById("message");
const passwordInput   = document.getElementById("password");
const checklist       = document.getElementById("pw-checklist");
const checkLength     = document.getElementById("check-length");
const checkCapital    = document.getElementById("check-capital");
const checkSpecial    = document.getElementById("check-special");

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
    const result = evalPassword(pw);
    applyCheck(checkLength,  result.length);
    applyCheck(checkCapital, result.capital);
    applyCheck(checkSpecial, result.special);
}

passwordInput.addEventListener("input", updateChecklist);

registerForm.addEventListener("submit", function (event) {
    const firstName       = document.getElementById("firstName").value.trim();
    const lastName        = document.getElementById("lastName").value.trim();
    const email           = document.getElementById("email").value.trim();
    const username        = document.getElementById("username").value.trim();
    const password        = passwordInput.value;
    const confirmPassword = document.getElementById("confirmPassword").value;

    if (!firstName || !lastName || !email || !username || !password || !confirmPassword) {
        event.preventDefault();
        message.textContent = "Please fill in all fields.";
        return;
    }

    if (!email.includes("@")) {
        event.preventDefault();
        message.textContent = "Please enter a valid email address.";
        return;
    }

    const result = evalPassword(password);
    if (!result.length || !result.capital || !result.special) {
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
