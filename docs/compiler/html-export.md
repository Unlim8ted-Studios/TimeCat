# Browser exports

The HTML target uses Pygbag's CPython/Pygame WebAssembly runtime. The game, content,
audio and developer tools are embedded in one HTML file. The Python/Pygame runtime
is fetched from the pinned Pygbag CDN at startup, so this is **not an offline
executable**. Serve the file over HTTP or HTTPS for reliable browser storage and
downloads. No companion game files are needed.

Install the normal project dependencies and FFmpeg. The optional `web` extra pins
the Pygbag tooling:

```powershell
python -m pip install -e ".[web]"
python -m compiler --target html --output dist/TimeCat.html
python -m compiler --target html --dev --output dist/TimeCat-dev.html
python -m compiler --target html --playtest --output dist/TimeCat-playtest.html
python -m http.server 8000 --directory dist
```

Open `http://localhost:8000/TimeCat-dev.html`. From the desktop editor, choose
**More tools → Export HTML** for the same three export modes. The export runs in
the background; progress and errors are written to `.timecat/html-export.log`.
The standalone Nuitka build remains the default `python -m compiler` target.

Additional options:

- `--scene boss`: start at a particular checkpoint instead of the forest.
- `--project PATH`: export a different project.
- `--all-fonts`: include the optional Japanese and Chinese editor fonts. The
  default browser editor uses the smaller Latin font set.
- `--firebase-config PATH`: configure the optional public Firebase web settings
  for a playtest build. Omit it to keep all diagnostics local.

Audio is converted to Ogg Vorbis and cached in `.cache/web-audio`. Original audio
files are left untouched. Playback uses gesture-unlocked Web Audio, with bounded
sound concurrency and handled decoding failures. Browser game/editor loops yield
to the browser each frame; desktop decoder threads are not started.

## Developer builds

**Open level editor** opens the existing world/node editor in the same canvas.
Normal save/playtest controls work in the browser's virtual filesystem.
**Export level changes** downloads `TimeCat-changes.zip`, including unsaved
inspector changes, edited definitions, new levels and deleted files. Changes are
also saved to browser storage when possible. Downloads are the durable backup:
clearing site data or exceeding browser storage limits can remove local drafts.

The archive uses normal `content/levels/`, `content/entities/` and
`content/project.timecat` paths. Review its `changes.json` before applying it to
the desktop project. The safe importer validates every content path and document
before writing:

```python
from pathlib import Path
from engine.web.edits import import_changes
import_changes(Path.cwd(), Path("TimeCat-changes.zip").read_bytes())
```

## Playtester builds

The menu and persistent header label the export as a browser demo. The menu
explains that community levels and Workshop features are absent, and that browser
performance/audio can differ from the store version. Developer editing controls
are unavailable in this mode.

Diagnostics record checkpoint transitions and dwell time, deaths and reasons,
respawns, boss phases, timeline changes and attempts, movement/idle samples,
mechanism changes, aggregate gameplay actions, frame-time statistics and runtime
errors. Raw keys, typed text and account information are not recorded. Event
buffers are bounded. **Download playtest log** saves a JSON report. With no
Firebase configuration, no diagnostics upload or authentication request occurs.

## Firebase setup for a later hosted build

Create an Authentication/Firestore project and enable anonymous Authentication.
Use a JSON file containing only the public web values:

```json
{"apiKey":"YOUR_PUBLIC_WEB_API_KEY","projectId":"YOUR_PROJECT_ID"}
```

Never put service-account credentials or private keys in an export. The builder
rejects unknown Firebase configuration fields. Build with `--playtest
--firebase-config PATH`. Uploading requires the player's opt-in checkbox, and
network/auth failures retain the in-memory queue with bounded exponential retry.
Downloads remain available when uploading fails. Closing the tab can interrupt
pending uploads; the last diagnostic report is saved locally when possible.

Batches are written under
`playtests/{anonymousUid}/sessions/{sessionId}/batches/{batchId}`. Each contains
`buildId`, `sessionId`, `eventCount`, `createdAt` and `eventsJson`. Owner access to
the Firebase console supplies analysis; the playtester client needs no read access.
An example restrictive ruleset is in `compiler/web/firestore.rules.example`.
Configure appropriate quotas and retention before public hosting.

The adapter uses Firebase's documented [anonymous sign-in REST API](https://firebase.google.com/docs/reference/rest/auth#section-sign-in-anonymously)
and [Firestore document API](https://firebase.google.com/docs/firestore/reference/rest/v1/projects.databases.documents/patch).
The browser loop follows [Pygbag's asynchronous loop requirements](https://pygame-web.github.io/wiki/pygbag-code/).
