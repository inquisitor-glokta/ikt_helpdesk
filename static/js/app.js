(function () {
  var root = document.documentElement;
  var saved = "light";
  try { saved = localStorage.getItem("theme") || "light"; } catch (e) {}
  root.setAttribute("data-bs-theme", saved);

  var audio = null, primed = false;
  function soundOn() { try { return localStorage.getItem("sound") !== "off"; } catch (e) { return true; } }

  function initAudio() {
    var wav = document.body.dataset.sound, mp3 = document.body.dataset.soundMp3;
    if (!wav || audio) return;
    audio = new Audio();
    audio.preload = "auto";
    audio.addEventListener("error", function () {
      if (audio.src.indexOf(".mp3") !== -1) { audio.src = wav; }
    });
    audio.src = mp3 || wav;
  }

  function prime() {
    if (primed || !audio) return;
    audio.muted = true;
    var p = audio.play();
    if (p && p.then) {
      p.then(function () { audio.pause(); audio.currentTime = 0; audio.muted = false; primed = true; })
       .catch(function () { audio.muted = false; });
    }
  }

  function playSound(onBlocked) {
    if (!audio || !soundOn()) return;
    audio.muted = false;
    try { audio.currentTime = 0; } catch (e) {}
    var p = audio.play();
    if (p && p.catch) { p.catch(function () { if (onBlocked) onBlocked(); }); }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.getElementById("themeToggle");
    function paint() {
      if (!btn) return;
      var dark = root.getAttribute("data-bs-theme") === "dark";
      btn.innerHTML = dark ? '<i class="bi bi-sun"></i>' : '<i class="bi bi-moon-stars"></i>';
    }
    paint();
    if (btn) {
      btn.addEventListener("click", function () {
        var next = root.getAttribute("data-bs-theme") === "dark" ? "light" : "dark";
        root.setAttribute("data-bs-theme", next);
        try { localStorage.setItem("theme", next); } catch (e) {}
        paint();
      });
    }

    document.querySelectorAll(".alert-dismissible").forEach(function (el) {
      var ms = (el.classList.contains("alert-danger") || el.classList.contains("alert-warning")) ? 10000 : 5000;
      setTimeout(function () {
        if (!document.body.contains(el)) return;
        if (window.bootstrap && bootstrap.Alert) { bootstrap.Alert.getOrCreateInstance(el).close(); }
        else { el.remove(); }
      }, ms);
    });

    if (document.body.dataset.poll !== "1") return;
    initAudio();
    ["click", "keydown", "touchstart"].forEach(function (ev) {
      document.addEventListener(ev, prime, { once: true });
    });

    var sBtn = document.getElementById("soundToggle");
    function paintSound() {
      if (!sBtn) return;
      sBtn.innerHTML = soundOn() ? '<i class="bi bi-bell-fill"></i>' : '<i class="bi bi-bell-slash"></i>';
      sBtn.title = soundOn() ? "Zvučno obaveštenje uključeno (klik za isključivanje)" : "Zvučno obaveštenje isključeno";
    }
    paintSound();
    if (sBtn) {
      sBtn.addEventListener("click", function () {
        try { localStorage.setItem("sound", soundOn() ? "off" : "on"); } catch (e) {}
        paintSound();
        if (soundOn()) { prime(); setTimeout(function () { playSound(); }, 150); }
      });
    }

    var api = document.body.dataset.api;
    var baseTitle = document.title;
    var flashTimer = null;

    function notify(maxId) {
      var box = document.getElementById("newTicketAlert");
      var txt = document.getElementById("newTicketText");
      txt.textContent = "Stigao je novi tiket (#" + maxId + ").";
      box.classList.remove("d-none");
      playSound(function () {
        txt.textContent += " Zvuk je blokiran – kliknite bilo gde na stranici da ga omogućite.";
      });
      if (!flashTimer) {
        var on = false;
        flashTimer = setInterval(function () {
          on = !on; document.title = on ? "(!) Novi tiket" : baseTitle;
        }, 1000);
      }
    }

    function refreshList() {
      var c = document.getElementById("ticketsContainer");
      if (!c || document.hidden) return;
      fetch(location.href, { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { return r.ok ? r.text() : null; })
        .then(function (html) {
          if (!html) return;
          var doc = new DOMParser().parseFromString(html, "text/html");
          var n = doc.getElementById("ticketsContainer");
          if (!n || n.innerHTML.trim() === c.innerHTML.trim()) return;
          var old = {};
          c.querySelectorAll("tr[data-id]").forEach(function (tr) { old[tr.dataset.id] = 1; });
          c.innerHTML = n.innerHTML;
          c.querySelectorAll("tr[data-id]").forEach(function (tr) {
            if (!old[tr.dataset.id]) { tr.classList.add("row-new"); }
          });
        })
        .catch(function () {});
    }

    function tick() {
      fetch(api, { credentials: "same-origin", cache: "no-store" })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d) return;
          var badge = document.getElementById("openBadge");
          if (badge) {
            if (d.open > 0) { badge.textContent = d.open; badge.classList.remove("d-none"); }
            else { badge.classList.add("d-none"); }
          }
          var last = sessionStorage.getItem("lastTicketId");
          if (last !== null && d.max_id > parseInt(last, 10)) { notify(d.max_id); }
          sessionStorage.setItem("lastTicketId", String(d.max_id));
          refreshList();
        })
        .catch(function () {});
    }
    tick();
    setInterval(tick, 10000);
  });
})();
