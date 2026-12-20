import os
import tempfile
import uuid
import zipfile
from datetime import datetime

from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template_string,
    request,
    send_file,
    send_from_directory,
    url_for,
)
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

app = Flask(__name__)

# Use an absolute path so the folder is the same no matter where the app is started from.
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100 MB per request


def load_secret_key():
    """Use SECRET_KEY env var if set; otherwise persist a random key so flashes survive restarts."""
    env_key = os.environ.get("SECRET_KEY")
    if env_key:
        return env_key
    key_file = os.path.join(BASE_DIR, ".secret_key")
    try:
        with open(key_file, "rb") as fh:
            data = fh.read()
            if data:
                return data
    except OSError:
        pass
    key = os.urandom(24)
    try:
        with open(key_file, "wb") as fh:
            fh.write(key)
    except OSError:
        pass
    return key


app.config["SECRET_KEY"] = load_secret_key()  # needed for flash messages


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>File Upload and Download</title>
    <style>
        :root {
            --bg: #f4f6fb;
            --surface: #ffffff;
            --text: #1f2430;
            --muted: #6b7280;
            --border: #e2e6ef;
            --accent: #2563eb;
            --accent-dark: #1d4ed8;
            --danger: #dc2626;
            --ok-bg: #e8f7ee;
            --ok-text: #166534;
            --err-bg: #fdecec;
            --err-text: #991b1b;
        }
        @media (prefers-color-scheme: dark) {
            :root {
                --bg: #12151c;
                --surface: #1b1f29;
                --text: #e8eaf0;
                --muted: #9aa3b5;
                --border: #2b3140;
                --accent: #5b8def;
                --accent-dark: #7aa2f7;
                --danger: #f87171;
                --ok-bg: #12301f;
                --ok-text: #86efac;
                --err-bg: #3a1717;
                --err-text: #fca5a5;
            }
        }
        * { box-sizing: border-box; }
        body {
            font-family: system-ui, -apple-system, "Segoe UI", Roboto, Arial, sans-serif;
            margin: 0;
            padding: 24px 16px 48px;
            background: var(--bg);
            color: var(--text);
            display: flex;
            flex-direction: column;
            align-items: center;
        }
        main { width: 100%; max-width: 640px; }
        h1 { font-size: 1.6rem; margin: 8px 0 20px; }
        h2 { font-size: 1.1rem; margin: 0; }
        .card {
            background: var(--surface);
            border: 1px solid var(--border);
            border-radius: 10px;
            padding: 18px;
            margin-bottom: 20px;
        }
        label { display: block; font-weight: 600; margin-bottom: 10px; }
        input[type="file"] {
            width: 100%;
            padding: 10px;
            border: 1px dashed var(--border);
            border-radius: 8px;
            margin-bottom: 14px;
            background: transparent;
            color: var(--text);
        }
        .btn {
            display: inline-block;
            background: var(--accent);
            color: #fff;
            border: none;
            padding: 9px 16px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 0.95rem;
            text-decoration: none;
        }
        .btn:hover { background: var(--accent-dark); text-decoration: none; }
        .btn:disabled { opacity: .6; cursor: wait; }
        .btn-small { padding: 6px 12px; font-size: 0.85rem; }
        .btn-link {
            background: none;
            color: var(--danger);
            padding: 6px 8px;
        }
        .btn-link:hover { background: none; text-decoration: underline; }
        .btn:focus-visible { outline: 3px solid var(--accent); outline-offset: 2px; }
        .flash { padding: 10px 14px; border-radius: 8px; margin-bottom: 12px; font-size: 0.95rem; }
        .flash.success { background: var(--ok-bg); color: var(--ok-text); }
        .flash.error { background: var(--err-bg); color: var(--err-text); }
        .list-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 12px;
            gap: 12px;
        }
        ul { list-style: none; padding: 0; margin: 0; }
        li {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            padding: 12px 0;
            border-top: 1px solid var(--border);
        }
        li:first-child { border-top: none; }
        .file-info { min-width: 0; }
        .file-name { font-weight: 600; word-break: break-all; }
        .file-meta { color: var(--muted); font-size: 0.82rem; margin-top: 2px; }
        .actions { display: flex; align-items: center; gap: 4px; flex-shrink: 0; }
        .actions form { margin: 0; }
        .empty { color: var(--muted); text-align: center; padding: 18px 0 6px; }
        a { color: var(--accent); }
    </style>
</head>
<body>
<main>
    <h1>Upload and download files</h1>

    {% with messages = get_flashed_messages(with_categories=true) %}
        {% for category, message in messages %}
            <div class="flash {{ category }}" role="status">{{ message }}</div>
        {% endfor %}
    {% endwith %}

    <form class="card" id="upload-form" method="POST" action="{{ url_for('upload_file') }}" enctype="multipart/form-data">
        <label for="file">Choose files</label>
        <input type="file" id="file" name="file" multiple required>
        <button type="submit" class="btn" id="upload-btn">Upload</button>
    </form>

    <section class="card">
        <div class="list-head">
            <h2>Files ({{ files|length }})</h2>
            {% if files %}
                <a class="btn btn-small" href="{{ url_for('download_all') }}">Download all (ZIP)</a>
            {% endif %}
        </div>

        {% if files %}
        <ul>
            {% for f in files %}
            <li>
                <div class="file-info">
                    <div class="file-name">{{ f.name }}</div>
                    <div class="file-meta">{{ f.size }} &middot; {{ f.modified }}</div>
                </div>
                <div class="actions">
                    <a class="btn btn-small" href="{{ url_for('download_file', filename=f.name) }}">Download</a>
                    <form method="POST" action="{{ url_for('delete_file', filename=f.name) }}"
                          onsubmit="return confirm('Delete this file?');">
                        <button type="submit" class="btn btn-link btn-small">Delete</button>
                    </form>
                </div>
            </li>
            {% endfor %}
        </ul>
        {% else %}
            <p class="empty">No files yet. Upload one above.</p>
        {% endif %}
    </section>
</main>

<script>
    // Disable the button on submit to avoid double uploads (does not block the submit itself).
    document.getElementById('upload-form').addEventListener('submit', function () {
        var btn = document.getElementById('upload-btn');
        btn.disabled = true;
        btn.textContent = 'Uploading...';
    });
</script>
</body>
</html>
"""


def human_size(num_bytes):
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{int(size)} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def list_files():
    """Return a sorted list of files (newest first) with metadata. Skips folders."""
    items = []
    try:
        entries = os.listdir(UPLOAD_FOLDER)
    except OSError:
        return items
    for name in entries:
        path = os.path.join(UPLOAD_FOLDER, name)
        if not os.path.isfile(path):
            continue
        try:
            stat = os.stat(path)
        except OSError:
            continue
        items.append(
            {
                "name": name,
                "size": human_size(stat.st_size),
                "mtime": stat.st_mtime,
                "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%d %b %Y, %H:%M"),
            }
        )
    items.sort(key=lambda x: x["mtime"], reverse=True)
    return items


def unique_name(filename):
    """Avoid overwriting an existing file by adding (1), (2), ... before the extension."""
    base, ext = os.path.splitext(filename)
    candidate = filename
    counter = 1
    while os.path.exists(os.path.join(UPLOAD_FOLDER, candidate)):
        candidate = f"{base} ({counter}){ext}"
        counter += 1
    return candidate


def safe_existing_path(filename):
    """Return the full path of an existing file directly inside UPLOAD_FOLDER, or None."""
    if not filename or os.path.basename(filename) != filename or filename in (".", ".."):
        return None
    path = os.path.join(UPLOAD_FOLDER, filename)
    return path if os.path.isfile(path) else None


@app.route("/", methods=["GET"])
def index():
    return render_template_string(HTML_TEMPLATE, files=list_files())


@app.route("/upload", methods=["POST"])
def upload_file():
    uploaded = [f for f in request.files.getlist("file") if f and f.filename]
    if not uploaded:
        flash("No file selected. Choose at least one file.", "error")
        return redirect(url_for("index"))

    saved, failed = 0, 0
    for file in uploaded:
        name = secure_filename(file.filename)
        if not name:
            # Name had only unsupported characters (e.g. non-Latin script); keep the extension.
            ext = os.path.splitext(file.filename)[1]
            ext = secure_filename(ext) or ""
            name = f"file_{uuid.uuid4().hex[:8]}" + (f".{ext.lstrip('.')}" if ext else "")
        name = unique_name(name)
        try:
            file.save(os.path.join(UPLOAD_FOLDER, name))
            saved += 1
        except OSError:
            failed += 1

    if saved:
        flash(f"Uploaded {saved} file{'s' if saved != 1 else ''}.", "success")
    if failed:
        flash(f"{failed} file{'s' if failed != 1 else ''} could not be saved.", "error")

    # Redirect after POST so refreshing the page does not re-upload the file.
    return redirect(url_for("index"))


@app.route("/download/<path:filename>")
def download_file(filename):
    path = safe_existing_path(filename)
    if path is None:
        flash("That file was not found. It may have been deleted.", "error")
        return redirect(url_for("index"))
    return send_from_directory(UPLOAD_FOLDER, os.path.basename(path), as_attachment=True)


@app.route("/download-all")
def download_all():
    files = list_files()
    if not files:
        flash("There are no files to download.", "error")
        return redirect(url_for("index"))

    # Spool to disk for big archives instead of holding everything in RAM.
    buffer = tempfile.SpooledTemporaryFile(max_size=20 * 1024 * 1024)
    added = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            try:
                zf.write(os.path.join(UPLOAD_FOLDER, f["name"]), arcname=f["name"])
                added += 1
            except OSError:
                continue  # file was deleted meanwhile
    if not added:
        buffer.close()
        flash("There are no files to download.", "error")
        return redirect(url_for("index"))
    buffer.seek(0)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return send_file(
        buffer,
        mimetype="application/zip",
        as_attachment=True,
        download_name=f"files_{stamp}.zip",
    )


@app.route("/delete/<path:filename>", methods=["POST"])
def delete_file(filename):
    path = safe_existing_path(filename)
    if path is None:
        flash("File not found.", "error")
    else:
        try:
            os.remove(path)
            flash(f"Deleted {filename}.", "success")
        except OSError:
            flash("Could not delete the file.", "error")
    return redirect(url_for("index"))


@app.errorhandler(RequestEntityTooLarge)
def too_large(_e):
    limit_mb = app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024)
    flash(f"Upload too large. The limit is {limit_mb} MB.", "error")
    return redirect(url_for("index"))


@app.route("/ping")
def ping():
    """Lightweight keep-alive endpoint for uptime pingers."""
    return "pong", 200


@app.route("/health")
def health():
    """Health check (usable as Render's Health Check Path)."""
    writable = os.path.isdir(UPLOAD_FOLDER) and os.access(UPLOAD_FOLDER, os.W_OK)
    status = "ok" if writable else "error"
    return jsonify(status=status, uploads_writable=writable), (200 if writable else 500)


@app.route("/favicon.ico")
def favicon():
    # Browsers request this automatically; answer quietly instead of triggering a 404.
    return "", 204


@app.errorhandler(404)
def not_found(_e):
    # Return a real 404. Do NOT flash + redirect here: browsers/bots request favicon.ico,
    # robots.txt, scanners probe random paths, and every one of those used to queue a
    # "not found" flash that then showed up on the next home page visit.
    return (
        "<!DOCTYPE html><meta charset='utf-8'><title>Not found</title>"
        "<p>Page not found. <a href='/'>Go to the home page</a>.</p>",
        404,
    )


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))
