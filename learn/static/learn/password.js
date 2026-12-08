/* Rough brute-force estimate. Runs only in the browser; the password is never sent anywhere. */
(function () {
  "use strict";
  var input = document.getElementById("pw"), bar = document.getElementById("pwBar");
  var label = document.getElementById("pwLabel"), tips = document.getElementById("pwTips");
  var COMMON = ["password", "123456", "qwerty", "letmein", "welcome", "admin", "iloveyou", "monkey", "dragon", "abc123", "football", "login"];
  var GUESSES_PER_SECOND = 1e10;  // a fast offline attack against a weak hash

  function pool(pw) {
    var size = 0;
    if (/[a-z]/.test(pw)) size += 26;
    if (/[A-Z]/.test(pw)) size += 26;
    if (/[0-9]/.test(pw)) size += 10;
    if (/[^a-zA-Z0-9]/.test(pw)) size += 33;
    return size;
  }

  function human(seconds) {
    if (seconds < 1) return "instantly";
    var units = [["year", 31557600], ["day", 86400], ["hour", 3600], ["minute", 60], ["second", 1]];
    if (seconds > 31557600 * 1e9) return "longer than the age of the universe";
    for (var i = 0; i < units.length; i++) {
      if (seconds >= units[i][1]) {
        var n = Math.round(seconds / units[i][1]);
        return n.toLocaleString() + " " + units[i][0] + (n === 1 ? "" : "s");
      }
    }
    return "instantly";
  }

  function update() {
    var pw = input.value;
    tips.textContent = "";
    if (!pw) { bar.style.width = "0%"; label.textContent = "Start typing…"; return; }
    var lower = pw.toLowerCase();
    var common = COMMON.some(function (word) { return lower.indexOf(word) !== -1; });
    var bits = pw.length * Math.log2(Math.max(pool(pw), 1));
    if (common) bits = Math.min(bits, 20);
    if (/^(.)\1+$/.test(pw)) bits = Math.min(bits, 10);
    var seconds = Math.pow(2, bits) / 2 / GUESSES_PER_SECOND;
    var score = Math.max(4, Math.min(100, Math.round(bits * 100 / 80)));
    bar.style.width = score + "%";
    var verdict = bits < 36 ? "Very weak" : bits < 52 ? "Weak" : bits < 64 ? "Okay" : bits < 80 ? "Strong" : "Very strong";
    label.textContent = verdict + ": roughly " + human(seconds) + " to guess offline";
    function tip(text) { var li = document.createElement("li"); li.textContent = text; tips.appendChild(li); }
    if (common) tip("Contains a very common password or word. Attackers try these first.");
    if (pw.length < 12) tip("Longer is better: aim for 14+ characters, or a passphrase of 4+ random words.");
    if (!/[A-Z]/.test(pw) || !/[0-9]/.test(pw)) tip("Mixing letter case and digits helps a little, but length helps much more.");
    if (!tips.children.length) tip("Looks good. Make it unique per site and keep it in a password manager.");
  }
  input.addEventListener("input", update);
})();
