"""
Shorts Intelligence Analyzer — Flask Server
=============================================
Routes, SSE streaming, and job management.
"""

import os
import json
import uuid
import queue
import threading
import time

from flask import Flask, render_template, request, jsonify, Response, send_from_directory

from pipeline import run_full_pipeline
from utils import ensure_dir

app = Flask(__name__)

# Output directory for JSON/TXT results
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
ensure_dir(OUTPUT_DIR)

# Active analysis jobs: {job_id: {"queue": Queue, "created": timestamp}}
jobs = {}


# --- Routes ---

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/start", methods=["POST"])
def start_analysis():
    """Start a new analysis job. Returns a job_id for SSE streaming."""
    data = request.get_json()
    url = (data.get("url") or "").strip()
    api_key = (data.get("api_key") or "").strip()

    if not url:
        return jsonify({"error": "YouTube Shorts URL is required"}), 400

    job_id = uuid.uuid4().hex[:8]
    q = queue.Queue()
    jobs[job_id] = {"queue": q, "created": time.time()}

    thread = threading.Thread(
        target=_run_pipeline_thread,
        args=(job_id, url, api_key, q),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id})


@app.route("/api/stream/<job_id>")
def stream(job_id):
    """SSE endpoint — streams real-time log messages for a job."""
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404

    q = job["queue"]

    def generate():
        while True:
            try:
                msg = q.get(timeout=120)
                if msg is None:
                    # Pipeline finished — end the stream
                    break
                yield f"data: {json.dumps(msg)}\n\n"
            except queue.Empty:
                # Send keepalive to prevent connection timeout
                yield f"data: {json.dumps({'type': 'keepalive'})}\n\n"

    return Response(
        generate(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@app.route("/api/download/<filename>")
def download_file(filename):
    """Serve output files for download."""
    return send_from_directory(OUTPUT_DIR, filename, as_attachment=True)


# --- Background pipeline runner ---

def _run_pipeline_thread(job_id, url, api_key, q):
    """Run the analysis pipeline in a background thread."""
    try:
        run_full_pipeline(url, api_key, q, OUTPUT_DIR)
    except Exception as e:
        q.put({"type": "error", "message": f"Pipeline failed: {e}"})
    finally:
        q.put(None)  # Signal stream end
        # Clean up job reference after 5 minutes
        def cleanup():
            time.sleep(300)
            jobs.pop(job_id, None)
        threading.Thread(target=cleanup, daemon=True).start()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
