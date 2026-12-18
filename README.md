# Local Face Recognition System (CPU-only)

A fully local, embedding-based face recognition system. No Docker, no GPU,
no cloud APIs, and no `insightface` package (which requires a C++ compiler
to build on Windows). Faces are detected with a SCRFD ONNX model and
represented as 512-d ArcFace ONNX embeddings, run directly through
ONNX Runtime and matched against a SQLite-backed gallery using cosine
similarity.

> **College attendance web app:** the engine described below now powers a
> role-based, geofenced, mobile-responsive attendance application. See
> [College Attendance Web Application](#college-attendance-web-application).

## 1. Project overview

- **Enrollment**: register a person from a handful of images (front, angled,
  and profile shots). Each valid image produces one stored embedding.
- **Recognition**: for a webcam frame or a static image, detect every face,
  embed it, and compare it against all stored embeddings. The best match
  above a configurable threshold is reported; otherwise the face is
  `UNKNOWN`.
- **No classifier is trained.** This is *not* "one class per employee"
  classification. Identity is decided purely by nearest-neighbour cosine
  similarity in embedding space, which is what lets you add a new person
  without retraining anything.
- **No `insightface` pip package.** Detection and recognition each run as a
  plain `.onnx` file through `onnxruntime.InferenceSession`, with the
  SCRFD post-processing (anchor decode, NMS) and ArcFace face alignment
  (5-point similarity transform) implemented directly in this codebase.
  Nothing here needs Cython or a C++ compiler.
- **Four ways to use it**, all built on the same `app/` pipeline: CLI
  scripts (`scripts/`), a Streamlit admin console (`streamlit_app.py`), a
  FastAPI HTTP backend (`api/`) for any web or mobile client, and a small
  vanilla-JS web frontend (`web/`) served by that backend. See "Web +
  Mobile API" below for the last two.

## 2. Architecture

```
Image / Webcam frame
        │
        ▼
  SCRFD face detector (ONNX Runtime, det_10g.onnx)
        │  bounding box + 5-point landmarks + detection score
        │  (anchor generation, distance-decode, NMS: app/face/detector.py)
        ▼
  Face alignment: 5-point similarity transform (Umeyama) -> 112x112 crop
        │  (app/face/embedder.py: align_face)
        ▼
  ArcFace recognition model (ONNX Runtime, w600k_r50.onnx) -> 512-d embedding
        │
        ▼
  L2 normalization + basic sanity checks   (app/face/embedder.py)
        │
        ▼
  Similarity Search: cosine similarity against every stored embedding
  (or per-person averaged template, see "Aggregation strategies" below)
        │
        ▼
  Identity  (best match if similarity >= RECOGNITION_THRESHOLD, else UNKNOWN)
```

Module map:

```
app/
  config.py            All tunables (paths, thresholds, quality gates,
                         ONNX pre/post-processing constants).
  logging_setup.py      Central logging configuration.
  main.py               High-level facade used by the CLI scripts and Streamlit UI.
  database/
    db.py                SQLite connection + schema management.
    models.py            Person / embedding CRUD.
  face/
    onnx_backend.py       Shared ONNX Runtime session loader (clear errors if a
                            model file is missing).
    detector.py            SCRFD detector: preprocessing, anchor decode, NMS.
    embedder.py             5-point alignment (Umeyama) + ArcFace ONNX inference.
    enrollment.py            Per-image enrollment pipeline (quality gates, storage).
    recognition.py            Gallery loading + cosine-similarity matching engine.
  utils/
    image_utils.py         Image loading, blur/brightness checks, drawing.
    similarity.py           Cosine similarity, normalization, (de)serialization.
  ui/                       Streamlit pages (Register / Recognize / Manage).
scripts/
  enroll_person.py         CLI: enroll a person from a directory of images.
  recognize_camera.py       CLI: live webcam recognition.
  recognize_image.py         CLI: recognize faces in one image file.
streamlit_app.py              Streamlit entry point (streamlit run streamlit_app.py).
api/
  main.py                    FastAPI app + startup model loading (uvicorn api.main:app).
  deps.py                     Shared singleton state + optional API-key auth.
  schemas.py                  Pydantic request/response models.
  routers/                    health.py, persons.py (enroll/list/delete), recognize.py.
web/                            Vanilla-JS web frontend served by api/main.py at "/".
tests/                        Unit tests (no real ONNX models required; use stubs).
```

### Why detection and embedding are two separate models here

Unlike the `insightface` package's `FaceAnalysis.get()`, which bundles
detection and recognition behind one call, this project runs SCRFD and
ArcFace as two independent ONNX Runtime sessions: `FaceDetector.detect()`
returns boxes + 5-point landmarks only; `FaceEmbedder.embed()` uses those
landmarks to align the face (see `align_face`) and then runs the ArcFace
model. This is slightly more code but has no third-party face-recognition
dependency and no compiled extensions.

## 3. Requirements

- Python 3.9-3.12 (all packages below ship prebuilt Windows/Linux/macOS
  wheels for these versions -- no compiler needed).
- CPU only. No CUDA/GPU required.
- A webcam for live recognition (optional -- image-only usage works without one).
- ~500 MB free disk for the two ONNX model files + dependencies.

## 4. Python version check

```bash
python3 --version
```

If you have multiple Python versions installed, make sure the one used to
create the virtual environment below is 3.9-3.11.

## 5. Virtual environment creation

**Ubuntu / Linux / macOS:**

```bash
python3 -m venv venv
source venv/bin/activate
```

**Windows (PowerShell or cmd):**

```bat
python -m venv venv
venv\Scripts\activate
```

Conda is not required or used by this project.

## 6. Installation

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.txt` pins `onnxruntime` (the CPU build, not `onnxruntime-gpu`)
together with `numpy<2` and `opencv-python`. There is no `insightface`
package and no `Cython` -- every package here ships a prebuilt wheel for
Windows/Linux/macOS, so this install step needs no compiler and no Visual
Studio Build Tools.

## 7. First model initialization

**Models are NOT auto-downloaded.** You place two `.onnx` files manually:

1. Download the official InsightFace "buffalo_l" model pack (this is a
   verified, official release asset on the `deepinsight/insightface`
   GitHub repo -- not a third-party mirror):

   ```
   https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip
   ```

2. Extract the zip. You'll see five files; you only need two:
   - `det_10g.onnx` -- the SCRFD face detector
   - `w600k_r50.onnx` -- the ArcFace recognition model

   (`1k3d68.onnx`, `2d106det.onnx`, and `genderage.onnx` are extra
   landmark/attribute models this project doesn't use -- you can delete
   them.)

3. Copy the two files into this project at exactly these paths:

   ```
   models/
   ├── detection/
   │   └── scrfd/
   │       └── det_10g.onnx
   └── recognition/
       └── arcface/
           └── w600k_r50.onnx
   ```

That's it -- no network access is needed at runtime after this. If either
file is missing, `FaceDetector`/`FaceEmbedder` raise a `ModelInitializationError`
that repeats these exact paths and the download URL, both in the CLI
scripts and in the Streamlit app.

Do not substitute model files from untrusted/unknown sources -- always get
`det_10g.onnx` and `w600k_r50.onnx` from the official URL above.

## 8. Database initialization

The SQLite schema (`persons`, `face_embeddings` tables) is created
automatically the first time any script runs (`app.main.bootstrap()` calls
`initialize_database()`). No manual migration step is required. The
database file lives at `data/face_database.sqlite3`.

To reset everything, simply delete that file (and, if desired,
`data/faces/`) and re-run enrollment.

## 9. Enrollment instructions

Place enrollment images for each person under `data/faces/<person_code>/`,
using filenames that match a recognized pose label so angle metadata is
captured automatically:

```
data/faces/
└── EMP001/
    ├── front.jpg
    ├── left_30.jpg
    ├── right_30.jpg
    ├── left_45.jpg
    ├── right_45.jpg
    ├── left_profile.jpg
    └── right_profile.jpg
```

(Filenames that don't match a known label are still enrolled, just tagged
`angle=unspecified`.)

Then run:

```bash
python scripts/enroll_person.py
```

```
Person code: EMP001
Person name: Charan
```

Or non-interactively:

```bash
python scripts/enroll_person.py --code EMP001 --name "Charan"
```

For each image you'll see:

```
Image: front.jpg
Face detected: YES
Embedding generated: YES
Angle: front
Status: SUCCESS
```

Images are **rejected** (not silently skipped) if: no face is found, more
than one face is found, or the face fails a basic quality check (too small,
too blurry, too dark/bright, low detector confidence). The reason is
printed for every rejection.

## 10. Webcam recognition instructions

```bash
python scripts/recognize_camera.py
```

Optional flags:

```bash
python scripts/recognize_camera.py --camera 1 --threshold 0.45 --aggregation average
```

A window opens showing the live feed with bounding boxes: green + name for
known faces, red + `UNKNOWN` otherwise, each with the similarity score.
Press `q` or `Esc` to quit.

## 11. Image recognition instructions

```bash
python scripts/recognize_image.py --image path/to/photo.jpg
```

Optionally save an annotated copy:

```bash
python scripts/recognize_image.py --image photo.jpg --save-output annotated.jpg
```

## 12. Threshold calibration

`RECOGNITION_THRESHOLD = 0.50` in `app/config.py` is a **reasonable
starting point for ArcFace cosine similarities, not a validated production
value.** The right threshold depends on your cameras, lighting, and the
number of enrolled people, so calibrate it before relying on this system:

1. **Collect validation pairs.** Take a set of test images per enrolled
   person (not used for enrollment) plus some images of people who are
   *not* enrolled.
2. **Compute genuine and impostor similarity scores.**
   - *Genuine* pairs: test image of person X vs. person X's stored
     embeddings (should score high).
   - *Impostor* pairs: test image of person X vs. every other enrolled
     person's embeddings, and images of unenrolled people vs. everyone
     (should score low).
   You can do this by calling `RecognitionEngine.match_embedding()`
   directly in a small script, or by reusing
   `app.utils.similarity.cosine_similarity` on pairs of embeddings you
   extract with `FaceEmbedder.embed()`.
3. **Look at the score distributions.** Plot (or just tabulate)
   genuine vs. impostor similarity scores. There is usually a gap between
   the two distributions; a good threshold sits in that gap.
4. **Pick a threshold using your priority:**
   - Favor fewer false accepts (impostors let in) → pick a threshold
     nearer the top of the impostor distribution (higher threshold, e.g.
     0.55-0.65).
   - Favor fewer false rejects (genuine users flagged UNKNOWN) → pick a
     threshold nearer the bottom of the genuine distribution (lower
     threshold, e.g. 0.40-0.50).
   - For a formal method, compute False Accept Rate (FAR) and False Reject
     Rate (FRR) at several threshold values and choose the point that
     meets your FAR/FRR requirement (an ROC-style analysis).
5. **Re-test after enrollment changes.** More enrollment images per person
   (more angles) tends to raise genuine same-person max-similarity scores,
   which may let you raise the threshold (fewer false accepts) without
   hurting recognition of legitimate users.

Once you have a number you trust, update `RECOGNITION_THRESHOLD` in
`app/config.py`, or pass `--threshold` on the CLI scripts.

## 13. Troubleshooting

- **`ModelInitializationError: model file not found`**: you haven't placed
  `det_10g.onnx` / `w600k_r50.onnx` at the paths shown in the error message
  yet -- see "First model initialization" above. This project never
  auto-downloads models, so this is expected until you do that once.
- **`ModelInitializationError` when loading a model that *is* present**:
  the file is likely truncated/corrupted (an interrupted download). Re-extract
  it from a fresh copy of `buffalo_l.zip` and confirm the file size looks
  right (`det_10g.onnx` ~16.9 MB, `w600k_r50.onnx` ~174 MB).
- **`ImportError` for `onnxruntime`**: make sure you installed
  `onnxruntime` (CPU), not `onnxruntime-gpu`. If both are installed, the GPU
  package can shadow the CPU one and fail to load on a machine without CUDA;
  uninstall `onnxruntime-gpu` if present (`pip uninstall onnxruntime-gpu`).
- **Camera won't open (`recognize_camera.py`)**: confirm no other
  application is using the webcam, check OS camera permissions, and try a
  different `--camera` index (0, 1, 2, ...).
- **Every face is `UNKNOWN`**: verify enrollment actually succeeded
  (`SUCCESS` status printed per image) and that `RECOGNITION_THRESHOLD`
  isn't set too high for your lighting -- see "Threshold calibration".
- **"Multiple faces detected" during enrollment**: enrollment images must
  contain exactly one face; crop or retake the photo.
- **Slow first run**: the first call to `FaceDetector`/`FaceEmbedder` loads
  the ONNX models from disk into memory; subsequent detections/embeddings in
  the same process are fast. This is expected.

## 14. CPU performance considerations

- The detector input size (`DETECTOR_INPUT_SIZE` in `config.py`, default
  640x640) is the main performance/accuracy knob: smaller sizes are faster
  but may miss small/distant faces.
- `RecognitionEngine` loads the full embedding gallery into memory once and
  reuses it across frames/images; call `refresh_gallery()` only when new
  enrollments have happened, not every frame.
- The `"max"` aggregation strategy (default) is `O(#stored embeddings)` per
  probe face; the `"average"` strategy is `O(#people)`. For very large
  galleries (thousands of people), `"average"` or an approximate
  nearest-neighbour index (see "How to later add FAISS") will scale better.
- A single-threaded webcam loop calling `cv2.VideoCapture.read()` plus one
  detect+align+embed pass per frame typically runs at several FPS on a
  modern CPU with `det_size=(640, 640)`; reduce resolution/det_size if you
  need more throughput.

## 15. How to later migrate to GPU

The code is structured so GPU support is an additive change, not a rewrite:

1. `pip install onnxruntime-gpu` (uninstall the CPU `onnxruntime` package
   first to avoid provider conflicts) and ensure a compatible CUDA/cuDNN
   toolkit is installed.
2. In `app/config.py`, change:
   ```python
   ONNX_PROVIDERS = ["CUDAExecutionProvider", "CPUExecutionProvider"]
   ```
3. No other application code needs to change -- both `FaceDetector` and
   `FaceEmbedder` already read `providers` from config and pass it straight
   to `onnxruntime.InferenceSession`.

## 16. How to later migrate from SQLite to PostgreSQL

`app/database/db.py` and `app/database/models.py` are the only modules that
touch SQL directly, and every query uses plain parameterized SQL (no
SQLite-specific syntax beyond `AUTOINCREMENT` and `PRAGMA foreign_keys`).
To migrate:

1. Stand up a PostgreSQL database and translate the schema in
   `db.SCHEMA_SQL` (e.g. `SERIAL PRIMARY KEY` instead of
   `INTEGER PRIMARY KEY AUTOINCREMENT`; `BYTEA` instead of `BLOB`).
2. Replace `sqlite3.connect(...)` in `get_connection()` with a
   `psycopg`/`psycopg2` connection (or introduce SQLAlchemy for a
   database-agnostic layer if you want to support both).
3. `app/database/models.py`'s function signatures (`get_or_create_person`,
   `insert_embedding`, `get_all_embeddings`, ...) can stay the same, so
   `app/face/enrollment.py` and `app/face/recognition.py` need no changes.

## 17. Web + Mobile API (FastAPI)

Alongside the CLI scripts and the Streamlit admin console, `api/` is a
FastAPI backend that exposes the same recognition pipeline over HTTP, so
any web frontend or mobile app can call it -- no Python required on the
client side.

### Run it

```bash
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
```

- Web UI: `http://localhost:8000/` -- a small vanilla-JS console (`web/`)
  with Recognize / Register / Manage tabs, functionally the same as the
  Streamlit app, usable from any browser (including a phone's browser on
  the same network).
- Interactive API docs: `http://localhost:8000/docs` -- a Swagger UI where
  you (or a mobile developer) can see and try every endpoint's exact
  request/response shape.
- `--host 0.0.0.0` makes it reachable from other devices on your LAN
  (e.g. a phone), not just `localhost`. Use `--host 127.0.0.1` to restrict
  it to this machine only.

### Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Uptime check; no auth required. Returns person/embedding counts. |
| GET | `/api/persons` | List enrolled people with embedding counts. |
| POST | `/api/persons` | Enroll a person. Multipart form: `person_code`, `name`, one or more `files`. Name each file after its pose (`front.jpg`, `left_45.jpg`, ...) -- same convention as the CLI -- to capture angle metadata automatically. |
| GET | `/api/persons/{id}/embeddings` | List one person's stored embeddings. |
| DELETE | `/api/persons/{id}` | Delete a person and all their embeddings. |
| DELETE | `/api/embeddings/{id}` | Delete a single embedding. |
| POST | `/api/recognize` | Recognize faces in one uploaded image. Optional `?threshold=0.55` query param overrides the default per-request (thread-safe -- doesn't affect concurrent requests). Returns a bounding box, label, similarity, and detection confidence per detected face. |

### Auth

Off by default (fine for local development). Before exposing this beyond
`localhost`, set an API key:

```bash
export FRS_API_KEY="some-long-random-string"     # Linux/macOS
$env:FRS_API_KEY = "some-long-random-string"      # Windows PowerShell
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Every `/api/*` route except `/api/health` then requires a matching
`X-API-Key` header. Also set `FRS_CORS_ORIGINS` (comma-separated) to your
actual web app's origin(s) instead of the permissive `*` default once you
have one. **This is minimal auth, not a full security model** -- for any
real deployment beyond your own LAN, also put it behind HTTPS (a reverse
proxy like nginx/Caddy, or a managed platform's TLS termination), since
face images and embeddings are biometric data.

### Calling it from a mobile app

The mobile app never touches ONNX models or SQLite directly -- it just
makes normal HTTP requests, same as any REST API client. Examples:

**curl** (useful for testing from a phone's terminal app, or just to see
the exact wire format):
```bash
curl -X POST http://<server-ip>:8000/api/recognize \
  -H "X-API-Key: your-key" \
  -F "file=@photo.jpg"
```

**Flutter/Dart** (using the `http` package):
```dart
final request = http.MultipartRequest(
  'POST', Uri.parse('http://<server-ip>:8000/api/recognize'),
)
  ..headers['X-API-Key'] = apiKey
  ..files.add(await http.MultipartFile.fromPath('file', imagePath));
final response = await request.send();
```

**Swift (iOS)** / **Kotlin (Android)**: build a standard
`multipart/form-data` request with `URLSession`/`OkHttp` respectively,
same shape as the curl example -- there's nothing framework-specific about
the API itself.

For a browser-based mobile experience instead of a native app, `web/`
already works on mobile browsers via `getUserMedia`, with one caveat:
browsers require a secure context (HTTPS, or `localhost`) for camera
access, so testing the camera features from a phone over plain HTTP on
your LAN won't work -- either serve the API behind HTTPS (a reverse proxy
with a certificate, or a tool like `ngrok`/`Tailscale Funnel` for a quick
tunnel), or use the file-upload fallback (already built into both the
Recognize and Register tabs) instead of the live camera.

### Concurrency notes

`RecognitionEngine` is created once at startup and shared across every
request (see `api/main.py`'s `lifespan`). It's thread-safe: an internal
lock protects gallery reads/refreshes so a request never sees a
half-updated gallery while another request is concurrently enrolling
someone, and passing `threshold` as a per-call argument (rather than
mutating shared state) means concurrent `/api/recognize` calls with
different thresholds don't interfere with each other. ONNX Runtime
sessions are separately thread-safe for concurrent inference, so no
additional locking is needed around detection/embedding itself.

SQLite handles this fine at moderate traffic; if you outgrow it, "How to
later migrate from SQLite to PostgreSQL" above is written for exactly this
API layer too -- `api/routers/*.py` only calls `app/database/models.py`
functions, so the migration doesn't touch the API code.

## 18. How to later add FAISS

For large galleries, replace the linear scan in
`RecognitionEngine._match_max` / `_match_average` with a FAISS index:

1. `pip install faiss-cpu`.
2. Build an `IndexFlatIP` (inner product = cosine similarity, since
   embeddings are L2-normalized) or an approximate index
   (`IndexIVFFlat`/HNSW) over all stored embeddings in `refresh_gallery()`.
3. Keep a parallel array mapping FAISS row index -> `(person_id, angle)` so
   a FAISS search result can be resolved back to a `Person`.
4. Replace the per-embedding Python loop in `_match_max` with
   `index.search(probe_embedding, k)` and take the top result(s).

This is a pure performance optimization; the identity decision logic
(threshold comparison, "max" vs "average" aggregation) stays the same.

## Multiple embeddings per person: aggregation strategies

Configured via `AGGREGATION_METHOD` in `app/config.py` (`"max"` by default):

- **`"max"`**: compare a probe face against *every* stored embedding and
  take, per person, the best score. Example:
  ```
  Charan: 0.51, 0.62, 0.81, 0.74, 0.66  ->  max_similarity = 0.81
  ```
  Robust to pose variation since a side-angle probe can match its closest
  enrolled angle rather than being averaged away.
- **`"average"`**: collapse each person's embeddings into one re-normalized
  mean template, then compare once per person. Cheaper at query time;
  implemented in `app.utils.similarity.average_embeddings` and used by
  `RecognitionEngine._match_average`. Kept as an explicit alternative,
  not the default, per the project's initial design goal of pose-robust
  matching.

## Running the tests

```bash
pip install -r requirements.txt
pytest
```

The test suite (`tests/`) covers database initialization, embedding
serialization, cosine similarity, threshold/aggregation matching logic,
image quality checks, and the enrollment pipeline -- all using stub
detectors/embedders and synthetic embeddings, so it runs quickly without
downloading or loading the real ONNX models.

## CampusPresence: College Attendance Web Application

FastAPI + SQLite backend (this repository) with a React + Vite + TypeScript
client in `frontend/`. Face detection and recognition use the existing
SCRFD + ArcFace engine; no second recognition library is involved.

### Setup

```bash
git lfs pull                        # real ONNX models (or see section 7)
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
python scripts/create_admin.py --code ADMIN01 --name "Your Name" --email you@college.edu

cd frontend && npm ci && npm run build && cd ..     # Node 20.19+ or 22.12+
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Open <http://localhost:8000>. There is no default account. Database migrations
run automatically at startup (manual: `alembic upgrade head`, after the face
tables exist). Back up `data/` before upgrading an existing installation.

For frontend development run `npm run dev` in `frontend/`; `/api` is proxied
to `http://127.0.0.1:8000` (override with `VITE_API_TARGET`).

### First-time configuration (as administrator)

1. **Location & Geofence**: set the college position and radius. Attendance is
   refused until this is saved.
2. **Settings**: opening, late and closing times, weekly off days, holidays,
   GPS accuracy limit, face match threshold and retention periods.
3. **Departments**, then **Students / Faculty / Staff** (add one by one or
   import CSV; imported accounts get temporary passwords).
4. **Face Enrollment**: record consent, then capture 3 to 8 views.

### Email with Brevo

Copy `.env.example` to `.env`, then set `BREVO_API_KEY`, `EMAIL_FROM` (a sender
verified in Brevo) and `APP_URL` (used for links in emails). Restart the server
and use **Settings > Send test email**. `.env` is ignored by Git; never commit it.
Real environment variables override values in the file.

Emails are sent for check-in, check-out, manual attendance, new leave requests
(to administrators), leave decisions and password reset codes. They go out in
the background, so a mail failure never blocks attendance. Delivery status is
listed under Settings. Without a key, messages are recorded as skipped.

### Outside campus and retake

With **Settings > Accept attendance from outside campus** on (the default), a
check-in or check-out made off campus, or with GPS too weak to confirm the
position, is recorded and flagged. The face must still match and location must
be turned on. The member can retake a flagged step the same day; a retake uses
the new time, so a late retake can turn Present into Late. Records verified on
campus cannot be retaken. An administrator's correction clears the flag.

Administrators see every flagged record under **Outside campus**. Faculty see
flagged students of their own department. Turn the setting off to reject
off-campus attendance instead.

### Google Maps

Set `GOOGLE_MAPS_API_KEY` in `.env` (enable the *Maps JavaScript API*) and
restart. Browsers can read a maps key, so restrict it in Google Cloud to your
site's address. Without a key, or if Google rejects it, OpenStreetMap is used.

### Notifications

The bell in the header lists check-ins, check-outs, corrections and leave
updates. Outside-campus records also alert administrators and the faculty of the
student's department.

To receive alerts while the app is closed, open the bell and choose **Turn on
alerts on this device**. This uses Web Push:

- it needs HTTPS (or `localhost`) and `pywebpush` (in `requirements.txt`);
- on iPhone, first add the site to the Home Screen;
- the signing key is created at `data/vapid_private.pem`. Keep it private; if it
  is replaced, devices have to turn alerts on again;
- the server must be able to reach the browser vendors' push services.

Signing out turns alerts off for that device.

### Location accuracy

Check-in waits for a fix within 25 m, or for 12 seconds, and keeps the best
reading. Software cannot improve what the device reports: laptops and desktops
without GPS can be out by kilometres. Use a phone with precise location allowed.

### Windows server behind IIS (path `/face-recognition`)

`deploy/iis/web.config` forwards `https://cvvrsrailway-api.sconexsoft.com/face-recognition/...`
to the app on port 8000. On the server:

1. Install the IIS *URL Rewrite* module and *Application Request Routing*, then
   tick **Enable proxy** in ARR's Server Proxy Settings.
2. Copy `deploy/iis/web.config` into the site's root folder.
3. Build the frontend for that path:
   `cd frontend && set VITE_BASE=/face-recognition/ && npm ci && npm run build`
4. Put this in `.env` on the server, then start the app:

```
FRS_PATH_PREFIX=/face-recognition
FRS_COOKIE_SECURE=1
APP_URL=https://cvvrsrailway-api.sconexsoft.com/face-recognition
```

```
uvicorn api.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips=*
```

IIS must pass the real visitor address on (ARR does this by default), otherwise
every visitor shares one rate limit. Alerts and the service worker work under
the path too, because the site is built with `VITE_BASE`.

Open `https://cvvrsrailway-api.sconexsoft.com/face-recognition/`. Allow port 8000
in the Windows firewall only for the IIS machine if it is a different host.

### Demo data

```
python scripts/seed_demo.py                       # 25 made-up members, 31 days of attendance, leave requests
python scripts/seed_demo.py --password "Your-Pass-1"
python scripts/seed_demo.py --remove              # deletes only the DEMO- accounts and their records
```

Sign in with `DEMO-A01` (admin), `DEMO-F01` (faculty), `DEMO-T01` (staff) or
`DEMO-S01` (student); the default password is `Demo@12345`. Names and emails are
fictional (`example.edu`) and no face images are created, so demo members show in
lists and reports but cannot use the camera until a face is enrolled. Anyone who
knows the default password can sign in, so change it with `--password` on a
public server and run `--remove` before real use.

### Daily use

- **Check out:** the same camera and location check as check-in. The record
  keeps login, logout and total time.
- **Manual attendance:** Attendance > Add attendance. A reason is required and
  the entry is audit-logged and emailed to the member.
- **Leave:** members apply under Leave (in the menu); administrators approve or
  reject under Leave requests. Approved days are not counted as absences.
- **Forgot password:** a 6-digit code is emailed to the address on the account.
- **Themes:** light and dark, switched from the top bar.

### Location while on duty

For faculty and staff only, and only after they agree. Positions are recorded
between login and logout **while the app is open on their device**: web
browsers cannot track location in the background or with the screen locked.
Administrators see current positions under Live location and the day's trail
from the attendance table. Tracking can be turned off in Settings, consent can
be withdrawn, and positions are purged with the retention schedule. Tell staff
about this in your published privacy notice before enabling it.

### Phones need HTTPS

Browsers give camera and location access only to `https://` pages (or
`localhost`). Opening `http://192.168.x.x:8000` on a phone will not work. Put
the app behind a TLS reverse proxy or tunnel, or pass a certificate the phone
trusts:

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem
```

Behind a proxy, set `FRS_COOKIE_SECURE=1` and run uvicorn with
`--proxy-headers --forwarded-allow-ips=<proxy address>` so that rate limits and
logs see the real client address.

### Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `FRS_JWT_SECRET` | generated in `data/.jwt_secret` | Session signing key, 32+ characters |
| `FRS_SESSION_MINUTES` | `480` | Session lifetime |
| `FRS_COOKIE_SECURE` | `auto` | `1` forces HTTPS-only cookies |
| `FRS_MAX_UPLOAD_BYTES` | 5 MB | Largest accepted image |
| `FRS_API_KEY` | unset | Key for the original `/api/persons` and `/api/recognize` routes |
| `FRS_LEGACY_API_OPEN` | unset | `1` restores anonymous access to those routes when no key is set |

**Behaviour change:** `/api/persons` and `/api/recognize` were open when no API
key was configured. They now need a signed-in administrator or a valid
`X-API-Key`.

### How attendance is verified

The server, never the browser, decides: active account, not already marked,
within opening hours, image not submitted before, GPS accuracy within the
limit, inside the geofence (Haversine; see Outside campus below), and exactly one face matching *the
signed-in person's own* templates. One record per person per day is enforced by
a database constraint. Failed attempts are logged separately and never count as
attendance. Manual corrections require a reason and are audit-logged with the
old and new values. Times are Asia/Kolkata.

### Privacy and retention

Face templates are biometric personal data. The web app stores embeddings only
(no photos), records consent at enrollment, never returns embeddings or image
paths through the API, lets an administrator delete a person's face data, and
erases it after a configurable period of account inactivity. The original CLI
and `/api/persons` enrollment still keep image files under `data/faces/`.
Encrypt the disk holding `data/`. Meeting India's DPDP obligations also needs
organisational work: a published notice, a consent withdrawal process, a
grievance contact and breach handling.

### Limitations

- **No liveness detection.** A photograph or screen held to the camera may pass.
  Supervise check-in or add anti-spoofing before relying on it.
- **Browser location can be faked** by a determined user. The geofence is a
  deterrent, not proof of presence.
- The default match threshold (0.50) should be calibrated on your own people
  and cameras (section 12).
- Rate limits are kept in memory, so run a single server process.
- No SMS. Email needs a Brevo account; without it, administrators pass one-time
  reset links to users.
- A location trail has gaps whenever the app is closed.
- Without a Google key, map tiles come from OpenStreetMap; follow its usage policy.

### Tests

```bash
pytest
cd frontend && npm test && npm run build
```
