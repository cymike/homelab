# Demolab tweaks — pending (Mike's list, next week)

Mike is collecting tweaks for the demolab page and will list them all after everything is built out next week. Do NOT apply anything here until he gives the full list. This file is the running record.

**Update 2026-11-23:** Mike said "start tweaking the demolab page today" — both items below are **DONE** (applied, deployed, verified live at https://demolab.adhdsystems.com/). New tweaks go below as new items.

## 1. Color direction (2026-11-17 22:35 PST)
- The page's color choices should be more like the reference image he sent: `demolab-color-reference.png` (in this same folder).
- Reference image palette (synthwave pixel art):
  - Huge hot magenta/pink sun with horizontal slats across its lower half (the dominant element)
  - Sky: deep purple at the horizon fading to dark navy blue at the top, tiny cyan/blue square stars
  - Mountains: black pyramid silhouettes with bright cyan/teal edge outlines
  - Ground: dark perspective grid, magenta/purple grid lines on a dark blue-purple floor
  - A winding glowing road/river in bright cyan/teal, snaking toward the mountains
  - Overall: saturated magenta + deep purple + dark blue + cyan. **No yellow/orange.**
- What this means vs. the current page (synthwave restyle 2026-11-17 evening: bg #0d0221, hot pink #ff2a6d, neon pink #ff71ce, purple #b967ff, yellow #f9c74f / orange #ff9e00, cyan #01cdfe):
  - Lean harder into the magenta sun and deep purple/blue; cyan stays the main accent (road/outlines).
  - The yellow/orange is the main thing to drop or mute — the image's "sunset" is pink/purple, not orange/yellow. The diagram's sunset-gradient panel (purple → magenta → pink → orange) is the place this shows up most.
- Status: **DONE 2026-11-23** — palette reworked (magenta sun #ff26d9, navy→purple→magenta diagram panel, cyan flow arrows/pulses + VM outlines, magenta flow boxes, purple warn bar, cyan hover; zero yellow/orange hex left in style.css), deployed, verified live. Layout/diagram/animation/`prefers-reduced-motion` unchanged.

## 2. Monitoring pipeline — name the F@H panels (2026-11-18)
- The Monitoring pipeline paragraph names the Batch compute dashboard but predates the F@H panels. Add one line naming the six: job active/completed, pod Running, CPUs allocated, node CPU, job elapsed.
- kube-state-metrics is already named on the page (Architecture section) — no change needed there.
- No live embeds, no internal URLs, no screenshots with hostnames or IPs — same static-text approach as the rest of the page.
- Status: **DONE 2026-11-23** — line added to the Batch compute paragraph naming the six F@H panels; deployed, verified live. (Disk snapshot also refreshed the same day: 2026-11-23 13:54 PST.)

## 3. Corporate landing + observability demo (2026-12-21, Mike's instruction)
- Status: **DONE 2026-12-21** — demolab.adhdsystems.com root is now a clean corporate landing page (HR/recruiter-friendly) with short descriptors and buttons to the two demos. Original demolab page moved unchanged to `homelab.html`; new observability demo page at `observability.html` (OTel service/collector/loadgen, SLOs, burn-rate alerts, interactive reproduction of the seven Grafana panels with representative in-browser traffic — live cluster stays private, labeled as such on the page).
- Plumbing updated so the daily refresh doesn't clobber the landing: `refresh-snapshots.py` now rewrites snapshot sections in `homelab.html`, `refresh-snapshots.sh` verifies `homelab.html` + root + `observability.html`, `deploy.sh` ships all three pages, changelog back-links point to `homelab.html`.
- Verified live: root, homelab.html, observability.html, changelog, status.json, snapshot PNG all HTTP 200.
- Mike said "we can tweak it more from there" — further tweaks await his list.
