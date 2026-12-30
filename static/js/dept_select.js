(function () {
  var root = document.getElementById("deptSelects");
  if (!root) return;
  var data = JSON.parse(root.dataset.tree);
  var hidden = document.getElementById("departmentId");
  var cyr = /(?:^|;\s*)script=cyr/.test(document.cookie);

  var DI = { "Lj": "Љ", "LJ": "Љ", "lj": "љ", "Nj": "Њ", "NJ": "Њ", "nj": "њ", "Dž": "Џ", "DŽ": "Џ", "dž": "џ" };
  var SG = "aабbбcцčчćћdдđђeеfфgгhхiиjјkкlлmмnнoоpпrрsсšшtтuуvвzзžжAАBБCЦČЧĆЋDДĐЂEЕFФGГHХIИJЈKКLЛMМNНOОPПRРSСŠШTТUУVВZЗŽЖ";
  var SMAP = {};
  for (var i = 0; i < SG.length; i += 2) { SMAP[SG[i]] = SG[i + 1]; }
  function tr(s) {
    if (!cyr) return s;
    s = s.replace(/Lj|LJ|lj|Nj|NJ|nj|Dž|DŽ|dž/g, function (m) { return DI[m]; });
    return s.replace(/[A-Za-zČčĆćŠšŽžĐđ]/g, function (ch) { return SMAP[ch] || ch; });
  }

  function pathOf(id) {
    var p = [];
    var guard = 0;
    while (id && guard++ < 20) { p.unshift(String(id)); id = data.parent[String(id)]; }
    return p;
  }

  function render(path) {
    root.innerHTML = "";
    for (var level = 0; level <= path.length; level++) {
      var key = level === 0 ? "0" : path[level - 1];
      var opts = data.children[key];
      if (!opts || !opts.length) break;
      root.appendChild(makeSelect(level, opts, path));
    }
    hidden.value = path.length ? path[path.length - 1] : "";
  }

  function makeSelect(level, opts, path) {
    var s = document.createElement("select");
    s.className = "form-select";
    if (level === 0) { s.required = true; }
    var first = document.createElement("option");
    first.value = "";
    first.textContent = tr(level === 0 ? "— izaberite organizacionu jedinicu —" : "— podjedinica (opciono) —");
    s.appendChild(first);
    opts.forEach(function (o) {
      var op = document.createElement("option");
      op.value = String(o.id);
      op.textContent = tr(o.name);
      if (path[level] === String(o.id)) { op.selected = true; }
      s.appendChild(op);
    });
    s.addEventListener("change", function () {
      var np = path.slice(0, level);
      if (s.value) { np.push(s.value); }
      render(np);
    });
    return s;
  }

  render(pathOf(parseInt(hidden.value || "0", 10)));
})();
