# CombatQuant Studio · Local UI

**Mac quick start** — Download the UI branch ZIP, extract it and open **Launch-CombatQuant.command**. Setup instructions and a one-time fallback for unsigned scripts are in [START-HERE.txt](START-HERE.txt).

Choose or drop one video to start analysis. Switch between synchronized overlay, skeleton and comparison views. Download a single MP4 or a ZIP of all three. The latest 25 runs appear in Recent sessions. All exports persist in ~/Movies/CombatQuant until removed manually. Processing happens on this machine. Use trusted personal recordings only.

### Development

On macOS or Linux with FFmpeg and Python 3.11 or 3.12, activate a virtual environment and run

```sh
python -m pip install . -r studio/requirements.txt
python -m unittest discover -s tests -v
python -m studio.app
```

The local HTTP server binds exclusively to 127.0.0.1 on a dynamically selected port. No external database, hosted inference or API credentials are needed. CQ_HOME overrides the output directory. CQ_HEADLESS=1 suppresses browser launch. Each session uses a separate output directory. A single worker runs the unmodified CLI and exposes only verified exports. Source copies are removed after each job. Abrupt termination can leave temporary files. The app is intended for a single local user and must not be exposed to the public internet.

Limits include 512 MB per upload and one analysis at a time. Videos are silent. A new clip may take longer than its playback time to process. The launcher needs internet on first use, plus an existing compatible Python and FFmpeg installation. The baseline command-line documentation follows.

# CombatQuant Engine · v0.2.0

Offline video review for one standing athlete. Follow a pose through a recording, isolate it against a dark background, or compare the original and overlay at matching timestamps. All three views share a timeline with the CSV and JSON exports.

## Run locally

Use Python 3.12 and a system FFmpeg installation with ffprobe, zscale and tonemap. On Ubuntu install ffmpeg, libgl1 and libportaudio2. Use a dedicated environment because the pinned MediaPipe release depends on NumPy 1.x.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install .
combatquant analyze first.MOV -o results/shadow
combatquant analyze second.MOV -o results/bag
```

Each call verifies all outputs before publishing a new folder. Open the MP4s directly. Keep each session in its own directory. To repeat verification independently, run `python -m combatquant.verify first.MOV results/shadow`. The engine is a local CLI and Python package. No server, uploads or viewer are required.

## Reading a session

- **overlay.mp4** draws anatomical left in cyan and right in amber. The model can swap sides under occlusion.
- **skeleton.mp4** isolates the tracked pose. Gaps reflect unavailable observations.
- **comparison.mp4** places the displayed source on the left and overlay on the right.
- **landmarks.csv** stores 33 rows per frame. Frame indices start at zero. Coordinates x and y are normalized by display width and height. Depth z is model-relative. Visibility is screened for black padding. Filter on usable before analysis. Missing poses leave coordinates blank.
- **metrics.json** contains timestamped coverage and motion. The twelve tracked body joints are shoulder, elbow, wrist, hip, knee and ankle on each side. H/s is median 2D displacement in frame heights per second among at least four jointly visible landmarks across adjacent frames. Missing motion is null. Camera movement and zoom affect this number.

## Design and limits

FFprobe reads displayed timestamps. FFmpeg applies rotation and tone maps HLG/PQ footage to SDR. MediaPipe Pose Full runs on RGB frames scaled to a maximum edge of 960 pixels. Screening drops inverted torsos, isolated joints without visible neighbors and joints in dark border rows. These heuristics can suppress genuine movement. The renderer uses a 0.5 visibility cutoff. PyAV writes silent H.264 exports with fast start, fitting the full image within a 1280-pixel long edge (1080 for comparisons), preserving frame times relative to the first frame. A nominal last-frame duration may shift the endpoint slightly.

Use an upright, unobstructed single subject and an even-sized frame. Avoid fast camera movement, cuts and heavy cropping. No identity tracking, technique scoring or physical speed estimation. Coverage measures availability only. Check overlays visually before using the data.

## Engineering checks

```sh
python -m unittest discover -s tests -v
```

The suite includes a blank-scene encode/decode round trip, motion units, rendering, visibility, letterboxing and inverted detections. The independent verifier checks display size, frame counts, timestamps, duration, full decoding, CSV shape and timeline alignment. CI uses synthetic footage only. Keep recordings and derived data outside source control. Share footage only with permission.

## Integration contract

The command exits successfully only after verifying all three MP4s, landmarks.csv and metrics.json. A future UI can call the executable with separate arguments and consume the folder after exit. Each clip gets a fresh tracker. The source width and height in metrics.json describe the upright input. Use normalized coordinates to map joints onto a resized panel.

A partial overlay can contain just the upper body or a supported leg segment. Both endpoints must be visible in the active picture in the current frame. The engine does not fill gaps using the previous frame. A missing overlay means no supported pose was retained. The underlying single-person detector may miss isolated limbs and can misidentify occluded joints. No pose confidence is equivalent to ground truth.

### Release checklist

1. Run the test suite in a clean environment and confirm the installed CLI resolves.
2. Process one upright session and one edited or cropped session. Check timing, orientation, re-entry of visible limbs and absence of joints in padding.
3. Inspect fast motion and occlusion in the comparison video. Record failures separately from detection coverage.
4. Keep all personal footage and per-frame data outside Git. Use a separate private delivery channel for results.
