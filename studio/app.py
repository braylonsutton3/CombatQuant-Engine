"""Loopback-only, single-user front end to the unchanged CombatQuant CLI."""

import json
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path
from zipfile import ZipFile

from flask import Flask, abort, jsonify, request, send_file
from waitress import create_server

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ("overlay.mp4", "comparison.mp4", "skeleton.mp4")
LIMIT = 512 * 1024**2


def build(folder):
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = LIMIT
    folder = Path(folder).expanduser().resolve()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    active = threading.Lock()
    token = secrets.token_urlsafe(32)

    @app.before_request
    def local():
        if not re.fullmatch(r"127\.0\.0\.1(:\d+)?", request.host):
            abort(403)
        if request.headers.get("Sec-Fetch-Site") == "cross-site":
            abort(403)
        if request.method == "POST" and request.headers.get("X-Studio") != token:
            abort(403)

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Cross-Origin-Resource-Policy": "same-origin",
                "Referrer-Policy": "no-referrer",
            }
        )
        return response

    @app.get("/")
    def index():
        return (ROOT / "studio/index.html").read_text().replace("__TOKEN__", token)

    @app.errorhandler(413)
    def large(_):
        return jsonify(error="Choose a clip smaller than 512 MB."), 413

    def run(job, source):
        out = job / "exports"
        try:
            with (
                (job / "engine.log").open("w") as log,
                subprocess.Popen(
                    [
                        sys.executable,
                        "-u",
                        "-m",
                        "combatquant",
                        "analyze",
                        str(source),
                        "-o",
                        str(out),
                    ],
                    cwd=ROOT,
                    stdout=subprocess.PIPE,
                    stderr=log,
                    text=True,
                ) as proc,
            ):
                for line in proc.stdout:
                    log.write(line)
                    if re.fullmatch(r"\d+ \d+\s*", line):
                        current, total = map(int, line.split())
                        update(job, "Tracking movement", current=current, total=total)
                    elif line.startswith("Source:"):
                        update(job, "Checking exports")
                if proc.wait():
                    raise ValueError("engine failed")
            metrics = json.loads((out / "metrics.json").read_text())
            with ZipFile(job / "videos.zip", "w") as bundle:
                for name in EXPORTS:
                    bundle.write(out / name, name)
            update(
                job,
                "Ready",
                frames=metrics["frame_count"],
                tracked=metrics["detected_frames"],
            )
        except Exception:
            app.logger.exception("Analysis failed for %s", job.name)
            update(
                job,
                "Failed",
                error="Could not process this video. Try a shorter MOV or MP4 with even pixel dimensions. See engine.log in the session folder.",
            )
        finally:
            source.unlink(missing_ok=True)
            active.release()

    def update(job, state, **info):
        tmp = job / "state.tmp"
        tmp.write_text(json.dumps(dict(id=job.name, state=state, **info)))
        tmp.replace(job / "state.json")

    def read(job):
        if not (job / "state.json").is_file():
            abort(404)
        record = json.loads((job / "state.json").read_text())
        record["name"] = (job / "label.txt").read_text()
        return record

    def locate(key):
        if not re.fullmatch("[0-9a-f]{24}", key):
            abort(404)
        return folder / key

    for old in folder.glob("*/state.json"):
        if re.fullmatch("[0-9a-f]{24}", old.parent.name) and read(old.parent)[
            "state"
        ] not in ("Ready", "Failed"):
            update(
                old.parent,
                "Failed",
                error="Session interrupted. Please choose the video again.",
            )

    @app.get("/sessions")
    def history():
        paths = sorted(
            folder.glob("*/state.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        return jsonify(
            [
                read(p.parent)
                for p in paths[:25]
                if re.fullmatch("[0-9a-f]{24}", p.parent.name)
            ]
        )

    @app.post("/sessions")
    def submit():
        upload = request.files.get("video")
        if not upload or Path(upload.filename).suffix.lower() not in (
            ".mp4",
            ".mov",
            ".m4v",
        ):
            return jsonify(error="Choose an MP4, MOV or M4V recording."), 400
        if not active.acquire(False):
            return jsonify(
                error="Another video is processing. Try again when it finishes."
            ), 409
        job = folder / secrets.token_hex(12)
        source = job / "input.mov"
        try:
            job.mkdir(mode=0o700)
            upload.save(source)
            (job / "label.txt").write_text(Path(upload.filename).name[:180])
            update(job, "Reading video")
            threading.Thread(target=run, args=(job, source), daemon=False).start()
        except Exception:
            active.release()
            source.unlink(missing_ok=True)
            raise
        return jsonify(read(job)), 202

    @app.get("/sessions/<key>")
    def status(key):
        return jsonify(read(locate(key)))

    @app.get("/sessions/<key>/<name>")
    def media(key, name):
        job = locate(key)
        if read(job)["state"] != "Ready":
            abort(404)
        if name == "videos.zip":
            return send_file(
                job / name,
                as_attachment=True,
                download_name=f"CombatQuant-{key[:6]}.zip",
            )
        if name not in EXPORTS:
            abort(404)
        return send_file(
            job / "exports" / name,
            conditional=True,
            as_attachment="download" in request.args,
            download_name=f"{key[:6]}-{name}",
        )

    return app


if __name__ == "__main__":
    # A single owner prevents two launchers competing for session state.
    import fcntl

    home = Path(os.getenv("CQ_HOME", "~/Movies/CombatQuant")).expanduser()
    home.mkdir(parents=True, exist_ok=True)
    lock = (home / ".studio").open("a+")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        time.sleep(0.5)
        lock.seek(0)
        port = int(lock.read())
        webbrowser.open(f"http://127.0.0.1:{port}/")
        sys.exit(0)
    server = create_server(
        build(home),
        host="127.0.0.1",
        port=0,
        max_request_body_size=LIMIT + 1024,
        threads=6,
    )
    port = server.effective_port
    lock.seek(0)
    lock.truncate()
    lock.write(str(port))
    lock.flush()
    url = f"http://127.0.0.1:{port}/"
    print(
        f"CombatQuant Studio  {url}\nKeep this window open during processing.",
        flush=True,
    )
    if not os.getenv("CQ_HEADLESS"):
        webbrowser.open(url)
    server.run()
