// AI RMF Question Kit: the interactive layer.
// - Answers (owner, status, notes) are saved in this browser only (localStorage). The page's
//   security policy blocks every network request, so nothing can be sent anywhere.
// - Filters by function, status and Generative AI risk.
// - CSV export, with spreadsheet-formula protection.
// The page is fully readable without JavaScript; this only adds the worksheet.
(function () {
  "use strict";
  var KEY = "ai-rmf-question-kit:v1";
  var STATUSES = ["Not started", "In progress", "Answered", "Not applicable"];
  var data = JSON.parse(document.getElementById("kit-data").textContent);
  var store = load();

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { return {}; }
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(store)); } catch (e) { /* private mode: still works for this visit */ }
  }
  function entry(id) { return store[id] || { owner: "", status: "Not started", notes: "" }; }

  // A cell starting with = + - @ (or a tab/CR) can run as a formula when the CSV is opened in a
  // spreadsheet. Prefix it with ' so it is shown as text. Then quote every cell.
  function csvCell(v) {
    var s = v == null ? "" : String(v);
    if (/^[=+\-@\t\r]/.test(s)) s = "'" + s;
    return '"' + s.replace(/"/g, '""') + '"';
  }

  function toCsv() {
    var head = ["control_id", "framework", "function", "question", "why_we_ask", "typical_owner",
      "good_evidence", "red_flag", "owner", "status", "notes", "nist_text_1_0", "si_rmf_2_0_draft_text",
      "source", "date"];
    var today = new Date().toISOString().slice(0, 10);
    var rows = [head.map(csvCell).join(",")];
    data.questions.forEach(function (q) {
      var e = entry(q.id);
      rows.push([q.id, "NIST AI RMF 1.0", q.function, q.question, q.why, q.owner, q.evidence, q.red_flag,
        e.owner, e.status, e.notes, q.v1, q.v2, data.source, today].map(csvCell).join(","));
    });
    return "\ufeff" + rows.join("\r\n") + "\r\n"; // BOM so Excel reads UTF-8
  }

  function download() {
    var blob = new Blob([toCsv()], { type: "text/csv;charset=utf-8" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "ai-rmf-question-kit-" + new Date().toISOString().slice(0, 10) + ".csv";
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 0);
  }

  function el(tag, attrs, text) {
    var n = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); });
    if (text != null) n.textContent = text;
    return n;
  }

  // ---- worksheet fields on each card ----
  var cards = Array.prototype.slice.call(document.querySelectorAll(".card[data-id]"));
  cards.forEach(function (card) {
    var id = card.getAttribute("data-id");
    var e = entry(id);
    var box = el("div", { "class": "work" });
    var owner = el("input", { type: "text", maxlength: "120", placeholder: "e.g. Head of IT", "aria-label": "Owner for " + id });
    var status = el("select", { "aria-label": "Status for " + id });
    STATUSES.forEach(function (s) { var o = el("option", { value: s }, s); status.appendChild(o); });
    var notes = el("textarea", { rows: "2", maxlength: "2000", placeholder: "Evidence you have, link, gaps, next step", "aria-label": "Notes for " + id });
    owner.value = e.owner; status.value = STATUSES.indexOf(e.status) >= 0 ? e.status : "Not started"; notes.value = e.notes;

    var l1 = el("label", {}, "Owner"); l1.appendChild(owner);
    var l2 = el("label", {}, "Status"); l2.appendChild(status);
    var l3 = el("label", { "class": "wide" }, "Evidence / notes"); l3.appendChild(notes);
    box.appendChild(l1); box.appendChild(l2); box.appendChild(l3);
    card.querySelector(".slot").appendChild(box);

    function update() {
      store[id] = { owner: owner.value.trim(), status: status.value, notes: notes.value };
      card.setAttribute("data-status", status.value);
      save(); refresh();
    }
    owner.addEventListener("input", update);
    notes.addEventListener("input", update);
    status.addEventListener("change", update);
    card.setAttribute("data-status", status.value);
  });

  // ---- toolbar ----
  var bar = document.getElementById("toolbar");
  bar.hidden = false;
  var fFunction = document.getElementById("f-function");
  var fStatus = document.getElementById("f-status");
  var fRisk = document.getElementById("f-risk");
  var progress = document.getElementById("progress");
  var fill = document.getElementById("pfill");
  var shown = document.getElementById("shown");

  STATUSES.forEach(function (s) { fStatus.appendChild(el("option", { value: s }, s)); });
  data.risks.forEach(function (r) { fRisk.appendChild(el("option", { value: r }, r)); });

  function refresh() {
    var done = 0, visible = 0;
    cards.forEach(function (card) {
      var st = card.getAttribute("data-status");
      if (st === "Answered" || st === "Not applicable") done++;
      var risks = (card.getAttribute("data-risks") || "").split("|");
      var ok = (!fFunction.value || card.getAttribute("data-function") === fFunction.value) &&
        (!fStatus.value || st === fStatus.value) &&
        (!fRisk.value || risks.indexOf(fRisk.value) >= 0);
      card.hidden = !ok;
      if (ok) visible++;
    });
    document.querySelectorAll(".fn").forEach(function (sec) {
      sec.hidden = !sec.querySelector(".card:not([hidden])");
    });
    progress.textContent = done + " of " + cards.length + " answered";
    fill.style.width = Math.round(100 * done / cards.length) + "%";
    shown.textContent = visible === cards.length ? "" : "Showing " + visible + " of " + cards.length;
  }
  [fFunction, fStatus, fRisk].forEach(function (s) { s.addEventListener("change", refresh); });

  document.getElementById("export").addEventListener("click", download);
  var reset = document.getElementById("reset");
  var armed = false;
  reset.addEventListener("click", function () {
    // Two clicks instead of a confirm() dialog.
    if (!armed) { armed = true; reset.textContent = "Click again to clear all answers"; setTimeout(function () { armed = false; reset.textContent = "Clear my answers"; }, 4000); return; }
    store = {}; save();
    cards.forEach(function (card) {
      card.querySelector("input").value = "";
      card.querySelector("textarea").value = "";
      card.querySelector("select").value = "Not started";
      card.setAttribute("data-status", "Not started");
    });
    armed = false; reset.textContent = "Clear my answers"; refresh();
  });
  refresh();
})();
