/**
 * Shorts Intelligence Analyzer — Frontend
 * Handles form submission, SSE streaming, and UI updates.
 */
(function () {
  "use strict";

  // --- DOM refs ---
  var urlInput  = document.getElementById("url");
  var keyInput  = document.getElementById("key");
  var btn       = document.getElementById("btn");
  var btnLabel  = document.getElementById("btn-label");
  var btnSpin   = document.getElementById("btn-spin");

  var logCard   = document.getElementById("log-card");
  var logBody   = document.getElementById("log-body");
  var logDot    = document.getElementById("log-dot");
  var cursor    = document.getElementById("cursor");

  var resultCard = document.getElementById("result-card");

  var evtSource = null;

  // --- Events ---
  btn.addEventListener("click", start);
  urlInput.addEventListener("keydown", function (e) { if (e.key === "Enter") start(); });
  keyInput.addEventListener("keydown", function (e) { if (e.key === "Enter") start(); });

  // --- Start analysis ---
  function start() {
    var url = urlInput.value.trim();
    var key = keyInput.value.trim();

    if (!url) { shake(urlInput); return; }

    setLoading(true);
    logCard.hidden = false;
    resultCard.hidden = true;
    clearLog();
    logDot.className = "log-dot";

    fetch("/api/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: url, api_key: key }),
    })
      .then(function (r) { return r.json(); })
      .then(function (data) {
        if (data.error) {
          appendLog(data.error, true);
          setLoading(false);
          return;
        }
        connectSSE(data.job_id);
      })
      .catch(function (err) {
        appendLog("Server connection failed: " + err.message, true);
        setLoading(false);
      });
  }

  // --- SSE stream ---
  function connectSSE(jobId) {
    if (evtSource) evtSource.close();

    evtSource = new EventSource("/api/stream/" + jobId);

    evtSource.onmessage = function (event) {
      var d = JSON.parse(event.data);

      if (d.type === "log") {
        appendLog(d.message);
      } else if (d.type === "done") {
        onDone(d.result);
      } else if (d.type === "error") {
        appendLog(d.message, true);
        logDot.className = "log-dot error";
        setLoading(false);
        evtSource.close();
      }
      // keepalive — ignore silently
    };

    evtSource.onerror = function () {
      evtSource.close();
      // Only reset if we haven't already shown results
      if (resultCard.hidden) setLoading(false);
    };
  }

  // --- Done handler ---
  function onDone(result) {
    evtSource.close();
    logDot.className = "log-dot done";
    cursor.hidden = true;

    setLoading(false);
    btnLabel.textContent = "Done";
    btn.classList.add("done");

    var s = result.stats;
    document.getElementById("m-cuts").textContent   = s.cuts_detected;
    document.getElementById("m-words").textContent  = s.words_transcribed;
    document.getElementById("m-frames").textContent = s.frames_analyzed;
    document.getElementById("m-time").textContent   = s.processing_time + "s";

    document.getElementById("dl-json").href = "/api/download/" + result.json_file;
    document.getElementById("dl-json").setAttribute("download", result.json_file);
    document.getElementById("dl-txt").href  = "/api/download/" + result.txt_file;
    document.getElementById("dl-txt").setAttribute("download", result.txt_file);

    resultCard.hidden = false;

    // Scroll result into view
    setTimeout(function () {
      resultCard.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 100);

    // Reset button after a few seconds
    setTimeout(function () {
      btnLabel.textContent = "Analyze";
      btn.classList.remove("done");
    }, 4000);
  }

  // --- Log helpers ---
  function appendLog(msg, isError) {
    if (cursor.parentNode === logBody) logBody.removeChild(cursor);

    var line = document.createElement("div");
    line.className = "log-line" + (isError ? " err" : "");

    // Highlight [MM:SS] timestamps
    line.innerHTML = msg.replace(
      /\[(\d{2}:\d{2})\]/,
      '<span class="ts">[$1]</span>'
    );

    logBody.appendChild(line);
    logBody.appendChild(cursor);
    cursor.hidden = false;
    logBody.scrollTop = logBody.scrollHeight;
  }

  function clearLog() {
    logBody.innerHTML = "";
    cursor.hidden = false;
    logBody.appendChild(cursor);
  }

  // --- UI state ---
  function setLoading(on) {
    btn.disabled = on;
    btnLabel.textContent = on ? "Analyzing..." : "Analyze";
    btnSpin.hidden = !on;
  }

  function shake(el) {
    el.classList.remove("shake");
    void el.offsetWidth;          // reflow
    el.classList.add("shake");
    el.focus();
  }
})();
