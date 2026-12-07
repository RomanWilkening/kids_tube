import hmac
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

from flask import (
    Flask, abort, flash, redirect, render_template, request, send_from_directory,
    session, url_for,
)

data = Path(os.environ.get("DATA_DIR", "/data")).resolve()
data.mkdir(parents=True, exist_ok=True)
password = os.environ.get("ADMIN_PASSWORD", "")
if not password:
    raise RuntimeError("ADMIN_PASSWORD muss gesetzt sein.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=secrets.token_hex(32),
    MAX_CONTENT_LENGTH=8192,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=2),
)
thread_wakeup = threading.Event()
login_lock = threading.Lock()
login_attempts = {}
video_id_pattern = re.compile(r"[A-Za-z0-9_-]{11}")
video_order = "sort_order IS NULL, sort_order, added_at DESC, rowid DESC"


@contextmanager
def database():
    connection = sqlite3.connect(data / "library.sqlite")
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


with database() as db:
    db.execute("BEGIN IMMEDIATE")
    db.execute("""CREATE TABLE IF NOT EXISTS videos (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, state TEXT NOT NULL,
        duration INTEGER, height INTEGER, error TEXT,
        added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    if "sort_order" not in {column["name"] for column in db.execute("PRAGMA table_info(videos)")}:
        db.execute("ALTER TABLE videos ADD COLUMN sort_order INTEGER")
    db.execute("UPDATE videos SET state = 'queued' WHERE state = 'running'")


def youtube_id(value):
    try:
        link = urlsplit(value.strip())
        if link.scheme not in {"https", "http"} or link.username or link.password:
            return None
        parts = link.path.strip("/").split("/")
        if link.hostname in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
            if parts == ["watch"]:
                candidate = parse_qs(link.query).get("v", [""])[0]
            elif len(parts) == 2 and parts[0] in {"shorts", "live", "embed"}:
                candidate = parts[1]
            else:
                return None
        elif link.hostname == "youtu.be" and len(parts) == 1:
            candidate = parts[0]
        else:
            return None
        return candidate if video_id_pattern.fullmatch(candidate) else None
    except ValueError:
        return None


def run_media(command, timeout):
    return subprocess.run(
        command, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, timeout=timeout,
    ).stdout


def extract_poster(source, destination, seconds):
    run_media([
        "ffmpeg", "-nostdin", "-v", "error", "-ss", f"{seconds:.6f}",
        "-i", str(source), "-map", "0:v:0", "-frames:v", "1",
        "-vf", "scale=640:-2", "-update", "1", str(destination),
    ], 30)
    return destination.exists() and destination.stat().st_size > 0


def import_video(video_id):
    work = data / f".import-{video_id}"
    target = data / video_id
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    try:
        run_media([
            "yt-dlp", "--ignore-config", "--no-cache-dir", "--no-playlist", "--no-color",
            "--no-progress", "--no-warnings", "--match-filter", "!is_live & !is_upcoming",
            "--js-runtimes", "node", "--socket-timeout", "20",
            "-f", "bv*+ba/b", "--merge-output-format", "mkv",
            "--write-info-json", "-o", str(work / "source.%(ext)s"),
            f"https://www.youtube.com/watch?v={video_id}",
        ], 7200)
        metadata = json.loads((work / "source.info.json").read_text())
        source, = [file for file in work.glob("source.*") if file.suffix != ".json"]
        probe = json.loads(run_media([
            "ffprobe", "-v", "error", "-show_streams", "-of", "json", str(source),
        ], 30))
        video = next(stream for stream in probe["streams"] if stream["codec_type"] == "video")
        codec = ["-c:v", "copy"] if (
            video["codec_name"] == "h264" and video.get("pix_fmt") == "yuv420p"
        ) else ["-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
                "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2"]
        run_media([
            "ffmpeg", "-nostdin", "-v", "error", "-i", str(source),
            "-map", "0:v:0", "-map", "0:a:0?", *codec,
            "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
            str(work / "video.mp4"),
        ], 14400)
        if not (work / "video.mp4").stat().st_size:
            raise RuntimeError("Die Videodatei ist leer.")
        with (work / "video.mp4").open("rb") as file:
            os.fsync(file.fileno())
        if not extract_poster(work / "video.mp4", work / "poster.jpg",
                              min(5, (metadata.get("duration") or 0) / 4)):
            if not extract_poster(work / "video.mp4", work / "poster.jpg", 0):
                raise RuntimeError("Das Vorschaubild konnte nicht erstellt werden.")
        (work / "source.info.json").unlink()
        source.unlink()
        shutil.rmtree(target, ignore_errors=True)
        work.rename(target)
        with database() as db:
            db.execute(
                "UPDATE videos SET state='ready', title=?, duration=?, height=? WHERE id=?",
                (metadata.get("title") or video_id, metadata.get("duration"), video["height"], video_id),
            )
    finally:
        shutil.rmtree(work, ignore_errors=True)


def worker():
    while True:
        thread_wakeup.clear()
        with database() as db:
            row = db.execute(
                """UPDATE videos SET state='running' WHERE id=(
                    SELECT id FROM videos WHERE state='queued' ORDER BY added_at, rowid LIMIT 1
                ) RETURNING id"""
            ).fetchone()
        if not row:
            thread_wakeup.wait(5)
            continue
        try:
            import_video(row["id"])
        except Exception as error:
            message = getattr(error, "stderr", None) or str(error)
            app.logger.warning("Import %s: %s", row["id"], message[-1000:])
            with database() as db:
                db.execute(
                    "UPDATE videos SET state='error', error=? WHERE id=?",
                    (message.strip()[-1000:], row["id"]),
                )


@app.context_processor
def template_context():
    return {"csrf": lambda: session.setdefault("csrf", secrets.token_urlsafe(32))}


@app.template_filter()
def runtime(seconds):
    if seconds is None:
        return ""
    minutes, seconds = divmod(int(seconds), 60)
    if minutes >= 60:
        hours, minutes = divmod(minutes, 60)
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


@app.before_request
def protect_forms():
    if request.method == "POST":
        token = session.get("csrf")
        if not token or not hmac.compare_digest(token.encode(), request.form.get("csrf", "").encode()):
            abort(400)


@app.after_request
def headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'"
    )
    if request.path.startswith("/admin"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/service-worker.js")
def service_worker():
    return send_from_directory(app.static_folder, "service-worker.js", max_age=0)


@app.get("/healthz")
def health():
    return "ok"


@app.get("/")
def library():
    with database() as db:
        videos = db.execute(
            f"SELECT * FROM videos WHERE state='ready' ORDER BY {video_order}"
        ).fetchall()
    return render_template("library.html", videos=videos)


def ready_video(video_id):
    with database() as db:
        video = db.execute("SELECT * FROM videos WHERE id=? AND state='ready'", (video_id,)).fetchone()
    if not video:
        abort(404)
    return video


@app.get("/video/<video_id>")
def watch(video_id):
    return render_template("watch.html", video=ready_video(video_id))


@app.get("/media/<video_id>/<filename>")
def media(video_id, filename):
    ready_video(video_id)
    if filename not in {"video.mp4", "poster.jpg"}:
        abort(404)
    return send_from_directory(data / video_id, filename, conditional=True, max_age=0)


@app.route("/admin", methods=["GET", "POST"])
def admin():
    if request.method == "POST":
        now = time.monotonic()
        client = request.remote_addr
        with login_lock:
            for address, (start, _) in list(login_attempts.items()):
                if now - start >= 300:
                    del login_attempts[address]
            start, attempts = login_attempts.get(client, (now, 0))
            if attempts >= 8:
                return render_template("login.html", error="Bitte versuche es in ein paar Minuten erneut."), 429
            if not hmac.compare_digest(password.encode(), request.form.get("password", "").encode()):
                login_attempts[client] = (start, attempts + 1)
                return render_template("login.html", error="Das Passwort stimmt nicht."), 401
            login_attempts.pop(client, None)
        session.clear()
        session.permanent = True
        session["admin"] = True
        return redirect(url_for("admin"), code=303)
    if not session.get("admin"):
        return render_template("login.html")
    with database() as db:
        videos = db.execute(
            f"SELECT * FROM videos ORDER BY state='ready', {video_order}"
        ).fetchall()
    return render_template("admin.html", videos=videos)


@app.get("/admin/status")
def status():
    if not session.get("admin"):
        abort(401)
    with database() as db:
        rows = db.execute("SELECT id, state FROM videos").fetchall()
    return {row["id"]: row["state"] for row in rows}


@app.post("/admin/videos")
def add_video():
    if not session.get("admin"):
        abort(403)
    video_id = youtube_id(request.form.get("url", ""))
    if not video_id:
        flash("Bitte füge den Link zu einem einzelnen YouTube-Video ein.", "error")
    else:
        with database() as db:
            changed = db.execute(
                "INSERT OR IGNORE INTO videos (id, title, state) VALUES (?, ?, 'queued')",
                (video_id, video_id),
            ).rowcount
        if changed:
            thread_wakeup.set()
            flash("Video zum Import vorgemerkt.")
        else:
            flash("Dieses Video steht bereits in der Liste.")
    return redirect(url_for("admin"), code=303)


@app.route("/admin/videos/<video_id>/edit", methods=["GET", "POST"])
def edit_video(video_id):
    if not session.get("admin"):
        abort(403)
    video = ready_video(video_id)
    if request.method == "GET":
        return render_template("edit.html", video=video, title=video["title"])

    title = request.form.get("title", "").strip()
    timestamp = request.form.get("poster_time", "")
    if not title or len(title) > max(200, len(video["title"])):
        return render_template("edit.html", video=video, title=title,
                               error="Bitte gib einen gültigen Titel ein."), 400
    try:
        seconds = float(timestamp) if timestamp else None
        if seconds is not None and (not math.isfinite(seconds) or seconds < 0):
            raise ValueError
    except ValueError:
        return render_template("edit.html", video=video, title=title,
                               error="Die Position im Video ist ungültig."), 400

    folder = data / video_id
    try:
        if seconds is None:
            with database() as db:
                updated = db.execute(
                    "UPDATE videos SET title=? WHERE id=? AND state='ready'", (title, video_id)
                ).rowcount
                if not updated:
                    abort(404)
        else:
            with TemporaryDirectory(prefix=".poster-", dir=folder) as temp:
                poster = Path(temp) / "poster.jpg"
                if not extract_poster(folder / "video.mp4", poster, seconds):
                    return render_template("edit.html", video=video, title=title,
                                           error="An dieser Stelle ist kein Bild verfügbar."), 422
                with database() as db:
                    updated = db.execute(
                        "UPDATE videos SET title=? WHERE id=? AND state='ready'", (title, video_id)
                    ).rowcount
                    if not updated:
                        abort(404)
                    poster.replace(folder / "poster.jpg")
    except (OSError, subprocess.SubprocessError) as error:
        app.logger.warning("Vorschaubild %s: %s", video_id, error)
        return render_template("edit.html", video=video, title=title,
                               error="Das Vorschaubild konnte nicht gespeichert werden."), 422
    return redirect(url_for("admin"), code=303)


@app.post("/admin/videos/<video_id>/move")
def move_video(video_id):
    if not session.get("admin"):
        abort(403)
    direction = request.form.get("direction")
    if direction not in {"up", "down", "before", "after"}:
        abort(400)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        ids = [row["id"] for row in db.execute(
            f"SELECT id FROM videos WHERE state='ready' ORDER BY {video_order}"
        )]
        if video_id not in ids:
            abort(404)
        index = ids.index(video_id)
        if direction in {"before", "after"}:
            target = request.form.get("target")
            if target == video_id or target not in ids:
                abort(409)
            ids.pop(index)
            destination = ids.index(target) + (direction == "after")
            ids.insert(destination, video_id)
        else:
            destination = index + (-1 if direction == "up" else 1)
            if 0 <= destination < len(ids):
                ids[index], ids[destination] = ids[destination], ids[index]
            else:
                destination = index
        if destination != index:
            db.executemany("UPDATE videos SET sort_order=? WHERE id=?", enumerate(ids))
    return redirect(url_for("admin", _anchor=f"video-{video_id}"), code=303)


@app.post("/admin/videos/<video_id>/<action>")
def manage_video(video_id, action):
    if not session.get("admin"):
        abort(403)
    if not video_id_pattern.fullmatch(video_id):
        abort(404)
    with database() as db:
        if action == "retry":
            db.execute("UPDATE videos SET state='queued', error=NULL WHERE id=? AND state='error'", (video_id,))
        elif action == "delete":
            # Hold the write transaction until the old files are removed.
            removed = db.execute("DELETE FROM videos WHERE id=? AND state!='running'", (video_id,)).rowcount
            if removed and (data / video_id).exists():
                shutil.rmtree(data / video_id)
        else:
            abort(404)
    thread_wakeup.set()
    return redirect(url_for("admin"), code=303)


@app.post("/admin/logout")
def logout():
    session.clear()
    return redirect(url_for("library"), code=303)


threading.Thread(target=worker, daemon=True, name="video-import").start()
