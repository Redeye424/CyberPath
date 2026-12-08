/* Simulated terminal for the puzzles. Commands run on the server against a fake file system,
   answers are checked on the server, and everything is written with textContent only. */
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("puzzle-data").textContent);
  var csrf = document.querySelector("input[name=csrfmiddlewaretoken]").value;
  var $ = function (id) { return document.getElementById(id); };
  var out = $("termOut"), input = $("termIn"), promptEl = $("termPrompt");
  var cwd = data.home, history = [], historyPos = 0, busy = false, solved = data.solved;
  var MAX_LINES = 400;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function post(url, body) {
    body.puzzle = data.puzzle; body.mode = data.mode;
    return fetch(url, {
      method: "POST", credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrf },
      body: JSON.stringify(body)
    }).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (json) {
        if (!response.ok) throw new Error(json.error || "Something went wrong. Try again.");
        return json;
      });
    });
  }

  function shortCwd() {
    return cwd === data.home ? "~" : (cwd.indexOf(data.home + "/") === 0 ? "~" + cwd.slice(data.home.length) : cwd);
  }
  function setPrompt() { promptEl.textContent = "agent@lab:" + shortCwd() + "$"; }

  function print(text, cls) {
    if (text === "") return;
    out.appendChild(el("div", "term_text " + (cls || ""), text.replace(/\n$/, "")));
    while (out.children.length > MAX_LINES) out.removeChild(out.firstChild);
    out.scrollTop = out.scrollHeight;
  }

  function clearScreen() { out.textContent = ""; }

  function runCommand(line) {
    print("agent@lab:" + shortCwd() + "$ " + line, "term_cmd");
    var lower = line.trim().toLowerCase();
    if (lower === "hint") { return revealHint(); }
    if (lower.indexOf("submit") === 0 && (lower.length === 6 || /\s/.test(lower.charAt(6)))) {
      var answer = line.trim().slice(6).trim();
      if (!answer) { print("usage: submit <your answer>", "term_note"); return Promise.resolve(); }
      return submitAnswer(answer);
    }
    return post("/api/terminal/", { command: line, cwd: cwd }).then(function (res) {
      if (res.clear) clearScreen();
      print(res.output || "");
      cwd = res.cwd; setPrompt();
    }).catch(function (error) { print(error.message, "term_error"); });
  }

  /* hints */
  function showHint(text, index) {
    var li = el("li", "", text);
    $("hintList").appendChild(li);
    updateHintNote();
  }
  function updateHintNote() {
    var note = $("hintNote"), btn = $("hintBtn");
    if (data.hintsUsed >= data.totalHints) {
      btn.disabled = true; btn.textContent = "No more hints";
      note.textContent = "";
    } else if (solved) {
      note.textContent = "Already solved, so hints are free now.";
    } else {
      note.textContent = "Revealing the next hint costs " + (data.xpNow - data.xpNext) + " XP (worth " + data.xpNow + " XP now).";
    }
    $("xpNow").textContent = data.xpNow;
  }
  function revealHint() {
    return post("/api/puzzle/hint/", {}).then(function (res) {
      if (!res.hint) { print(res.error || "No more hints.", "term_note"); return; }
      data.hintsUsed = res.hintsUsed; data.xpNow = res.xpNow; data.xpNext = res.xpNext;
      showHint(res.hint);
      print("Hint " + res.hintsUsed + ": " + res.hint, "term_note");
    }).catch(function (error) { print(error.message, "term_error"); });
  }

  /* answers */
  function showResult(message, good) {
    var box = $("answerResult");
    box.hidden = false;
    box.className = "answer_result " + (good ? "right" : "wrong");
    box.textContent = "";
    box.appendChild(el("div", "", message));
    return box;
  }
  function submitAnswer(answer) {
    return post("/api/puzzle/submit/", { answer: answer }).then(function (res) {
      if (!res.correct) {
        showResult("Not quite. Keep investigating, or use a hint.", false);
        print("Answer not correct yet.", "term_error");
        return;
      }
      solved = true;
      var message = res.alreadySolved ? "Correct! You'd already solved this difficulty, so no new XP."
        : "Correct! +" + res.xpGained + " XP (level " + res.level + ", " + res.xp + " XP total).";
      var box = showResult(message, true);
      print(message, "term_good");
      if (res.streak > 0) box.appendChild(el("div", "small", "🔥 " + res.streak + "-day learning streak. Course progress: " + res.coursePercent + "%"));
      (res.shared || []).forEach(function (item) {
        box.appendChild(el("div", "small", "Streak (" + item.label + "): " + item.message));
      });
      var link = null;
      if (res.nextMode) {
        link = el("a", "button small", "Try " + res.nextMode + " mode");
        link.href = "/puzzles/" + data.puzzle + "/?mode=" + res.nextMode;
      } else {
        link = el("a", "button small", "All modes solved! Back to puzzles");
        link.href = data.listUrl;
      }
      box.appendChild(link);
      if (!res.alreadySolved) confetti();
      updateHintNote();
    }).catch(function (error) { showResult(error.message, false); });
  }

  /* wiring */
  $("termForm").addEventListener("submit", function (event) {
    event.preventDefault();
    var line = input.value;
    input.value = "";
    if (busy) return;
    if (line.trim()) { history.push(line); }
    historyPos = history.length;
    busy = true;
    runCommand(line).then(function () { busy = false; input.focus(); });
  });
  input.addEventListener("keydown", function (event) {
    if (event.key === "ArrowUp") {
      if (historyPos > 0) { historyPos -= 1; input.value = history[historyPos]; }
      event.preventDefault();
    } else if (event.key === "ArrowDown") {
      if (historyPos < history.length - 1) { historyPos += 1; input.value = history[historyPos]; }
      else { historyPos = history.length; input.value = ""; }
      event.preventDefault();
    } else if (event.key === "l" && event.ctrlKey) {
      clearScreen(); event.preventDefault();
    }
  });
  $("terminal").addEventListener("click", function () { if (!window.getSelection().toString()) input.focus(); });
  $("answerForm").addEventListener("submit", function (event) {
    event.preventDefault();
    var value = $("answerIn").value.trim();
    if (!value) return;
    submitAnswer(value);
  });
  $("hintBtn").addEventListener("click", revealHint);

  data.hints.forEach(function (text) { showHint(text); });
  updateHintNote();
  setPrompt();
  print("CyberPath lab terminal. Type 'help' to see the commands, 'hint' for a hint, 'submit <answer>' when you've got it.", "term_note");
  print("Try:  ls   then   cat README.txt", "term_note");
  input.focus();

  function confetti() {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var canvas = $("confetti"), ctx = canvas.getContext("2d");
    canvas.width = window.innerWidth; canvas.height = window.innerHeight;
    var colors = ["#1cb0f6", "#58cc02", "#ff9600", "#ff4b4b", "#ce82ff", "#ffc800"], bits = [];
    for (var n = 0; n < 140; n++) {
      bits.push({ x: canvas.width / 2, y: canvas.height / 3, vx: (Math.random() - 0.5) * 14, vy: -Math.random() * 12 - 2,
        s: 5 + Math.random() * 6, c: colors[n % colors.length], r: Math.random() * 6, vr: (Math.random() - 0.5) * 0.4 });
    }
    var frames = 0;
    (function tick() {
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      bits.forEach(function (b) {
        b.vy += 0.35; b.x += b.vx; b.y += b.vy; b.r += b.vr;
        ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.r);
        ctx.fillStyle = b.c; ctx.fillRect(-b.s / 2, -b.s / 2, b.s, b.s * 0.6); ctx.restore();
      });
      if (++frames < 130) requestAnimationFrame(tick); else ctx.clearRect(0, 0, canvas.width, canvas.height);
    })();
  }
})();
