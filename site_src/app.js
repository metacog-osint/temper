/* Temper page: renders data/snapshot.json. All text from data goes through esc(). */
(function () {
  "use strict";

  var T = window.TicTime;

  function esc(v) {
    return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function when(iso) {
    if (!iso) { return ""; }
    if (T) { try { return T.format(iso, { year: true }); } catch (e) { /* fall through */ } }
    try { return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short", timeZoneName: "short" }); } catch (e) { return iso; }
  }
  function day(d) { return d ? String(d).slice(0, 10) : ""; }
  function num(n) { return n === null || n === undefined ? "–" : Number(n).toLocaleString("en-US"); }
  function times(x) { return x === null || x === undefined ? "–" : x.toFixed(1) + "×"; }
  function pct(x, dp) { return x === null || x === undefined ? "–" : (x * 100).toFixed(dp === undefined ? 1 : dp) + "%"; }
  function change(x) { return x === null || x === undefined ? "–" : (x >= 0 ? "+" : "") + Math.round(x * 100) + "%"; }
  function link(url, label) { return '<a href="' + esc(url) + '" rel="noopener">' + esc(label) + "</a>"; }
  function flag(hit, text) { return (hit ? '<span class="badge badge-warn">unusual, ' : "<span>") + esc(text) + "</span>"; }
  var KIND = { "141": "demonstrations", "142": "hunger strikes", "143": "strikes or boycotts", "144": "blockades", "145": "riots" };

  // Proposed thresholds (25 Nov 2026, not yet set), as in temper/gdelt.py, wiki.py and unhcr.py.
  function ind1(r) { return r.baseline && r.baseline.enough && r.protest_articles_7d >= 25 && r.share_ratio !== null && r.share_ratio >= 2; }
  function ind2(r) { return r.enough && r.ratio !== null && r.ratio >= 2.5 && r.views_7d >= 20000; }
  function rise(n, p) { return n !== null && p && n >= p * 1.25 && n - p >= 50000; }

  // A small line of daily values; the dashed line is the baseline's daily mean when given.
  function spark(vals, mean) {
    var v = vals.map(function (x) { return x === null || x === undefined ? 0 : x; });
    var max = Math.max.apply(null, v.concat([mean || 0, 1]));
    var w = 84, h = 18, n = v.length;
    var pts = v.map(function (x, i) { return (n > 1 ? i * w / (n - 1) : 0).toFixed(1) + "," + (h - 1 - x / max * (h - 2)).toFixed(1); }).join(" ");
    var base = mean ? '<line class="base" x1="0" x2="' + w + '" y1="' + (h - 1 - mean / max * (h - 2)).toFixed(1) + '" y2="' + (h - 1 - mean / max * (h - 2)).toFixed(1) + '"></line>' : "";
    return '<svg class="spark" viewBox="0 0 ' + w + " " + h + '" role="img" aria-label="daily values">' + base + '<polyline points="' + pts + '"></polyline></svg>';
  }

  var S, NAMES, protest = [], attention = [], displaced = [], press = [];
  // RSF writes decimal commas; the table shows the same figure with a point and changes nothing else.
  function rsfn(v) { return v === null || v === undefined || v === "" ? "–" : String(v).replace(",", "."); }
  function rsfScore(v) { var x = parseFloat(rsfn(v)); return isNaN(x) ? 1000 : x; }
  function cname(c) { return NAMES[c] || c; }

  function tiles() {
    var eg = (S.extra || {}).gdelt || {}, eu = (S.extra || {}).unhcr || {};
    document.getElementById("tiles").innerHTML = [
      ["Countries with protest reporting this week", num(protest.length)],
      ["Unusual protest share (TP-IND-1)", num(protest.filter(ind1).length)],
      ["Unusual attention (TP-IND-2)", num(attention.filter(ind2).length)],
      ["Displaced abroad, end of " + (eu.year || "–"), num(eu.displaced_abroad_total)],
      ["IDPs of concern to UNHCR", num(eu.idps_total)],
      ["Countries in RSF's " + (((S.extra || {}).rsf || {}).edition || "–") + " press-freedom index", num(press.length)],
      ["Protest articles, all countries, 7 days", num(eg.protest_articles_7d_all)]
    ].map(function (t) { return '<div class="tile"><span class="k">' + esc(t[0]) + '</span><span class="v">' + esc(t[1]) + "</span></div>"; }).join("");
  }

  function protestTable() {
    var q = document.getElementById("f-pr").value.trim().toLowerCase();
    var rows = protest.filter(function (r) {
      return !q || [cname(r.country), r.country].concat((r.places || []).map(function (p) { return p.name; })).join(" ").toLowerCase().indexOf(q) >= 0;
    }).sort(function (a, b) { return (ind1(b) - ind1(a)) || ((b.share_ratio || 0) - (a.share_ratio || 0)) || (b.protest_articles_7d - a.protest_articles_7d); });
    var head = "<thead><tr><th scope='col'>Country</th><th scope='col' class='num'>Protest articles</th><th scope='col' class='num'>Share</th><th scope='col' class='num'>Usual share</th><th scope='col' class='num'>Against usual</th><th scope='col'>Daily</th><th scope='col'>Kinds</th><th scope='col'>Places most reported</th></tr></thead>";
    document.getElementById("protest").innerHTML = rows.length ? head + "<tbody>" + rows.map(function (r) {
      var b = r.baseline || {};
      var kinds = Object.keys(r.kinds_7d || {}).sort(function (x, y) { return r.kinds_7d[y] - r.kinds_7d[x]; }).slice(0, 3)
        .map(function (k) { return esc((KIND[k] || k) + " " + r.kinds_7d[k]); }).join(", ");
      var pl = (r.places || []).slice(0, 3).map(function (p) { return esc(p.name.split(",")[0] + " " + p.protest_articles); }).join(", ");
      var meanDay = b.protest_articles_per_week ? b.protest_articles_per_week / 7 : null;
      return '<tr id="' + esc(r.id) + '"><td>' + esc(cname(r.country)) + '</td><td class="num">' + esc(num(r.protest_articles_7d)) +
        (r.riot_articles_7d ? ' <span class="muted small">' + esc(num(r.riot_articles_7d)) + " riot</span>" : "") +
        '</td><td class="num">' + esc(pct(r.protest_share_7d)) + '</td><td class="num">' + esc(b.enough ? pct(b.protest_share) : "no baseline yet") +
        '</td><td class="num">' + flag(ind1(r), times(r.share_ratio)) + "</td><td>" + spark((r.daily || []).map(function (d) { return d[1]; }), meanDay) +
        '</td><td class="small">' + kinds + '</td><td class="small">' + (pl || '<span class="muted">–</span>') + "</td></tr>";
    }).join("") + "</tbody>" : "<tbody><tr><td class='muted'>No protest counts read yet.</td></tr></tbody>";
    document.getElementById("f-pr-count").textContent = rows.length + " of " + protest.length;
  }

  function attentionTable() {
    var rows = attention.slice().sort(function (a, b) { return (b.ratio || 0) - (a.ratio || 0); });
    var head = "<thead><tr><th scope='col'>Country</th><th scope='col' class='num'>Views, 7 days</th><th scope='col' class='num'>Mean week before</th><th scope='col' class='num'>Against usual</th><th scope='col'>Last 28 days</th></tr></thead>";
    document.getElementById("attention").innerHTML = rows.length ? head + "<tbody>" + rows.map(function (r) {
      return '<tr id="' + esc(r.id) + '"><td>' + link(r.url, cname(r.country)) + '</td><td class="num">' + esc(num(r.views_7d)) + '</td><td class="num">' +
        esc(num(Math.round(r.mean_per_week))) + '</td><td class="num">' + flag(ind2(r), times(r.ratio)) + "</td><td>" +
        spark((r.daily || []).map(function (d) { return d[1]; }), r.mean_per_week / 7) + "</td></tr>";
    }).join("") + "</tbody>" : "<tbody><tr><td class='muted'>No country's article drew unusual attention this week.</td></tr></tbody>";
  }

  function displacementTable() {
    var rows = displaced.slice().sort(function (a, b) { return ((b.displaced_abroad || 0) + (b.idps || 0)) - ((a.displaced_abroad || 0) + (a.idps || 0)); });
    var y = rows.length ? rows[0].year : null;
    var head = "<thead><tr><th scope='col'>Country of origin</th><th scope='col' class='num'>Displaced abroad, " + esc(y) + "</th><th scope='col' class='num'>Change</th><th scope='col' class='num'>IDPs, " + esc(y) + "</th><th scope='col' class='num'>Change</th></tr></thead>";
    document.getElementById("displacement").innerHTML = rows.length ? head + "<tbody>" + rows.map(function (r) {
      return '<tr id="' + esc(r.id) + '"><td>' + esc(cname(r.country)) + '</td><td class="num">' + esc(num(r.displaced_abroad)) + '</td><td class="num">' +
        flag(rise(r.displaced_abroad, r.displaced_abroad_prior_year), change(r.displaced_abroad_change)) + '</td><td class="num">' + esc(num(r.idps)) +
        '</td><td class="num">' + flag(rise(r.idps, r.idps_prior_year), change(r.idps_change)) + "</td></tr>";
    }).join("") + "</tbody>" : "<tbody><tr><td class='muted'>No UNHCR figures read yet.</td></tr></tbody>";
  }

  function pressTable() {
    var rows = press.slice().sort(function (a, b) { return rsfScore(a.press_freedom.score) - rsfScore(b.press_freedom.score); });
    var y = rows.length ? rows[0].press_freedom.edition : null;
    var head = "<thead><tr><th scope='col'>Country</th><th scope='col' class='num'>Score, " + esc(y) + "</th><th scope='col' class='num'>Rank</th><th scope='col' class='num'>Score, " + esc(y ? y - 1 : "") + "</th><th scope='col' class='num'>Rank, " + esc(y ? y - 1 : "") + "</th><th scope='col' class='num'>Change in score (RSF)</th><th scope='col' class='num'>Change in rank (RSF)</th></tr></thead>";
    document.getElementById("press").innerHTML = rows.length ? head + "<tbody>" + rows.map(function (r) {
      var v = r.press_freedom;
      return '<tr id="' + esc(r.id) + '"><td>' + esc(cname(r.country)) + '</td><td class="num">' + esc(rsfn(v.score)) + '</td><td class="num">' + esc(rsfn(v.rank)) + " of " + esc(v.ranked) +
        '</td><td class="num">' + esc(rsfn(v.score_prev)) + '</td><td class="num">' + esc(rsfn(v.rank_prev)) + '</td><td class="num">' + esc(rsfn(v.score_evolution)) +
        '</td><td class="num">' + esc(rsfn(v.rank_evolution)) + "</td></tr>";
    }).join("") + "</tbody>" : "<tbody><tr><td class='muted'>No RSF edition read yet.</td></tr></tbody>";
  }

  function lanes() {
    var label = { gdelt: "GDELT Event Database 1.0 daily files", wiki: "Wikimedia page views", unhcr: "UNHCR population statistics", rsf: "RSF World Press Freedom Index" };
    var eg = (S.extra || {}).gdelt || {};
    document.getElementById("lanes").innerHTML = "<ul class='small'>" + Object.keys(S.lanes).map(function (k) {
      var l = S.lanes[k];
      var st = l.status === "ok" ? "read " + esc(when(l.fetched_at)) + ", " + esc(num(l.items)) + (l.items === 1 ? " row" : " rows") :
        l.status === "failed" ? "<strong>not read</strong> on the last run (" + esc(l.error) + ")" + (l.from_previous ? "; showing the last good copy from " + esc(when(l.fetched_at)) : "; nothing to show") : esc(l.status);
      if (k === "gdelt" && eg.baseline_window) {
        st += "; baseline " + esc(eg.baseline_window.days_read) + " of 84 days read" + (eg.days_still_missing ? ", " + esc(eg.days_still_missing) + " still to read" : "");
      }
      return "<li>" + esc(label[k] || k) + ": " + st + "</li>";
    }).join("") + "</ul>";
  }

  function render() {
    tiles(); protestTable(); attentionTable(); displacementTable(); pressTable(); lanes();
    var eg = (S.extra || {}).gdelt || {};
    if (eg.window) {
      document.getElementById("pr-h").textContent = "Protest reporting, " + day(eg.window.from) + " to " + day(eg.window.to);
    }
    document.getElementById("asof").textContent = "Collected " + when(S.generated_at) + " · method " + S.method_version;
    if (location.hash) { var el = document.getElementById(location.hash.slice(1)); if (el) { el.scrollIntoView(); } }
  }

  fetch("data/snapshot.json", { cache: "no-cache" }).then(function (r) { return r.json(); }).then(function (data) {
    S = data; NAMES = data.country_names || {};
    protest = S.items.filter(function (i) { return i.lane === "gdelt"; });
    attention = S.items.filter(function (i) { return i.lane === "wiki" && i.in_feed; });
    displaced = S.items.filter(function (i) { return i.lane === "unhcr"; });
    press = S.items.filter(function (i) { return i.lane === "rsf" && i.press_freedom; });
    document.getElementById("f-pr").addEventListener("input", protestTable);
    if (T && T.mountSettings) { T.mountSettings(document.getElementById("time-settings")); }
    if (T && T.onChange) { T.onChange(render); }
    render();
  }).catch(function (e) {
    document.getElementById("asof").textContent = "Could not load the data: " + e;
  });
})();
