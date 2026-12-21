# CombatQuant Engine · v0.2.1 development branch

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

### Experimental partial tracking

Use baseline/v0.2.0 for stable runs. During a gap of up to 0.8 seconds, the experimental tracker rejects sudden shoulder jumps and suppresses the lower chain when projected torso height collapses. A second detector searches near the last reliable shoulder position. It must recover more supported joints to replace the primary estimate. With a single visible shoulder the retry retains only upper-body observations. Abrupt cuts and deep bends can cause false pauses.

Each timeline entry labels the method as primary, regional or paused. Compare both versions on identical clips before merging. Review the last second of cropped footage for identity switches and confirm full-body outputs remain stable.
