/* Quiz runner. Questions come from the server without answers; every answer is checked
   and graded on the server. DOM is built with textContent only (no innerHTML). */
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("quiz-data").textContent);
  var csrf = document.querySelector("input[name=csrfmiddlewaretoken]").value;
  var $ = function (id) { return document.getElementById(id); };
  var reading = $("reading"), quiz = $("quiz"), result = $("result");
  var optionsBox = $("quizOptions"), feedback = $("quizFeedback"), action = $("quizAction");

  var index = 0, picked = new Set(), answers = [], checked = false, busy = false;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function post(url, body) {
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

  function showError(message) {
    feedback.hidden = false;
    feedback.className = "feedback wrong";
    feedback.textContent = message;
  }

  function render() {
    var q = data.questions[index];
    picked = new Set(); checked = false;
    $("quizPrompt").textContent = q.prompt;
    $("quizHint").textContent = q.type === "multi" ? "Select all that apply." : "Choose one answer.";
    $("quizCount").textContent = "Question " + (index + 1) + " of " + data.questions.length;
    $("quizBar").style.width = (index * 100 / data.questions.length) + "%";
    optionsBox.textContent = "";
    feedback.hidden = true;
    q.options.forEach(function (text, i) {
      var button = el("button", "option", text);
      button.type = "button";
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", function () { choose(i, button, q.type); });
      optionsBox.appendChild(button);
    });
    action.textContent = "Check";
    action.disabled = true;
  }

  function choose(i, button, type) {
    if (checked) return;
    if (type === "single") {
      picked = new Set([i]);
      Array.prototype.forEach.call(optionsBox.children, function (b) { b.classList.remove("picked"); b.setAttribute("aria-pressed", "false"); });
    } else if (picked.has(i)) { picked.delete(i); } else { picked.add(i); }
    var on = picked.has(i);
    button.classList.toggle("picked", on);
    button.setAttribute("aria-pressed", on ? "true" : "false");
    action.disabled = picked.size === 0;
  }

  function check() {
    var answer = Array.from(picked).sort(function (a, b) { return a - b; });
    busy = true; action.disabled = true;
    post("/api/check/", { course: data.course, lesson: data.lesson, index: index, answer: answer })
      .then(function (res) {
        checked = true;
        answers.push(answer);
        Array.prototype.forEach.call(optionsBox.children, function (b) { b.disabled = true; });
        // Mark what the learner picked; the answer key itself is never sent to the browser.
        answer.forEach(function (i) { optionsBox.children[i].classList.add(res.correct ? "right" : "wrong"); });
        feedback.hidden = false;
        feedback.className = "feedback " + (res.correct ? "right" : "wrong");
        feedback.textContent = (res.correct ? "Correct! " : "Not quite. ") + res.explanation;
        action.textContent = index + 1 < data.questions.length ? "Continue" : "Finish";
        action.disabled = false;
      })
      .catch(function (error) { showError(error.message); action.disabled = false; })
      .then(function () { busy = false; });
  }

  function next() {
    if (index + 1 < data.questions.length) { index += 1; render(); return; }
    busy = true; action.disabled = true; action.textContent = "Saving…";
    post("/api/finish/", { course: data.course, lesson: data.lesson, answers: answers })
      .then(showResult)
      .catch(function (error) { showError(error.message); action.textContent = "Finish"; action.disabled = false; })
      .then(function () { busy = false; });
  }

  function showResult(res) {
    quiz.hidden = true; result.hidden = false;
    $("quizBar").style.width = "100%";
    $("resultIcon").textContent = res.passed ? "🎉" : "💪";
    $("resultTitle").textContent = res.passed ? "Lesson complete!" : "Almost there";
    $("resultText").textContent = "You scored " + res.score + "% (" + res.correct + " of " + res.total + "). " +
      (res.passed ? "" : "You need " + data.passMark + "% to complete this lesson.");
    var facts = $("resultFacts"); facts.textContent = "";
    if (res.xpGained > 0) facts.appendChild(el("li", "", "+" + res.xpGained + " XP"));
    facts.appendChild(el("li", "", "Level " + res.level + " · " + res.xp + " XP total"));
    if (res.streak > 0) facts.appendChild(el("li", "", "🔥 " + res.streak + "-day learning streak"));
    facts.appendChild(el("li", "", "Course progress: " + res.coursePercent + "%"));
    var shared = $("resultShared"); shared.textContent = "";
    res.shared.forEach(function (item) {
      shared.appendChild(el("li", item.ok ? "ok" : "bad", "Streak (" + item.label + "): " + item.message));
    });
    $("retryBtn").hidden = res.passed;
    var nextBtn = $("nextBtn");
    nextBtn.hidden = !(res.passed && data.nextUrl);
    nextBtn.href = data.nextUrl || "#";
    var courseBtn = $("courseBtn");
    courseBtn.hidden = false; courseBtn.href = data.courseUrl;
    if (res.passed) confetti();
  }

  action.addEventListener("click", function () { if (busy) return; if (checked) next(); else check(); });
  $("startQuiz").addEventListener("click", function () {
    reading.hidden = true; quiz.hidden = false; index = 0; answers = []; render(); quiz.scrollIntoView();
  });
  $("retryBtn").addEventListener("click", function () {
    result.hidden = true; quiz.hidden = false; index = 0; answers = []; render();
  });

  function confetti() {
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    var canvas = $("confetti"), ctx = canvas.getContext("2d");
    canvas.width = window.innerWidth; canvas.height = window.innerHeight;
    var colors = ["#1cb0f6", "#58cc02", "#ff9600", "#ff4b4b", "#ce82ff", "#ffc800"];
    var bits = [];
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
