# TorqueLab automation v0.1

A free, local-first, private-test automotive Shorts production pipeline.
One researched batch contains exactly five original videos: facts, comparison,
engineering, history and latest news. No paid AI API, render service or music.
Code runs on your computer; ChatGPT handles research and writing separately.

## Status and limits

- Working renderer: image-based 1080×1920, 30 fps H.264/AAC, offline voice,
  timed burned-in captions plus SRT, original TorqueLab branding and sources/credits.
- Local SQLite job ledger, duplicate topic and category checks, daily IST queue,
  private-only resumable OAuth upload implementation.
- Research-to-local-file transfer is **manual in v0.1**. ChatGPT scheduled task
  generates the scripts, but no ability to push them automatically has been
  established. An opt-in Git queue reader is included for future integration. The GitHub repo is public; do not publish unpublished scripts,
  secrets or output there.
- Automatic validation checks format, declared review flags, metadata and output,
  not factual truth, semantic originality, visual accuracy or all copyright
  issues. Review the real batch/rights yourself, especially before publishing.
- Windows SAPI is the default free offline narration engine; Linux FFmpeg
  builds with flite can also render. Check the terms of your selected installed
  voice before commercial publication. No background music.
- Uploads are hardcoded **private**. OAuth is not configured by this repo.
  No public/unlisted/scheduled public upload is implemented. Never bypass
  YouTube's review, quota, audience designation or account eligibility rules.

## Windows setup

1. Use a Windows account that can install software. Open PowerShell.
   Install only what you don't have:

   ```powershell
   winget install --id Python.Python.3.12 -e
   winget install --id Gyan.FFmpeg -e
   winget install --id Git.Git -e
   ```

2. Close and reopen PowerShell; check `py -3.12 --version`, `ffmpeg -version`,
   `ffprobe -version`, `git --version`. FFmpeg needs libx264, AAC, libass,
   drawtext and a usable system font; Gyan full Windows build is suggested.
3. Clone and configure:

   ```powershell
   git clone https://github.com/hawalkhodv-crypto13/torquelab-automation.git
   cd torquelab-automation
   powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\setup.ps1
   ```

   If downloaded scripts are blocked, inspect the files and use Windows'
   Unblock-File for the reviewed scripts. Do not disable system security globally.
   If Python or FFmpeg are missing from PATH, fix that before continuing.

4. Run automated tests then a complete local test video:

   ```powershell
   .\.venv\Scripts\python.exe -m unittest discover -s tests -v
   .\.venv\Scripts\python.exe torquelab.py demo
   ```

   Open `data/demo/short.mp4` (demo deliberately not an automotive episode).
   Verify audio quality, duration, captions and readability. If speaking speed
   falls outside 30–50 seconds, adjust the SAPI Rate in scripts/speak.ps1 and/or
   the narration. No upload occurs here. On Linux, FFmpeg with flite, libass,
   drawtext and libx264 is required; run `python3 torquelab.py demo`.

5. Edit local `config.json`, set the Wikimedia User-Agent contact to your real
   email or public contact URL; never commit this file. For local artwork
   put images in `assets/`. The allowed local asset form is
   `{"type":"local","path":"my-car.jpg","license":"Owned","author":"Your name"}`.
   For CC BY 4.0, CC0 or public domain local assets, set `source` to the exact
   HTTPS file/license evidence. Only assert Owned when you genuinely own rights.
   Wikimedia metadata is fetched by exact file title: no scraped news photos,
   videos, random image search results, or generic substitution.
   The strict automated license allowlist skips uncertain and share-alike
   files instead of guessing. License metadata can be wrong or incomplete.

## Daily workflow

At 12 PM IST the existing ChatGPT task produces the research package. Use
[examples/research-prompt.md](examples/research-prompt.md) as its output contract.
Save the valid JSON to `inbox/YYYY-MM-DD.json`, date in IST. Do not save the
illustrative placeholder as a runnable batch. It deliberately fails validation.
Use this command to validate and render today's five videos:

```powershell
.\.venv\Scripts\python.exe torquelab.py validate inbox/2026-12-24.json
.\.venv\Scripts\python.exe torquelab.py run
.\.venv\Scripts\python.exe torquelab.py status
```

Replace the example date with the actual date. For a past batch use
`run --batch inbox/YYYY-MM-DD.json`. Each video produces
`data/output/<id>/short.mp4`, `captions.srt` and `manifest.json` with credits and caption
timings. Source and asset attribution are included in eventual upload metadata.
An invalid batch is rejected; individual rendering failures are logged and other
valid items can continue. A successful render is reused on later runs.
Measured voice duration must be 30–50 seconds. The program will not silently
speed up or invent filler. If an ID has already been reserved with incorrect
content, review and reconcile its local ledger entry before changing it.
Do not delete the ledger to bypass duplicate protection.

## Authorize private YouTube uploads (optional, AFTER local review)

Use a Google account authorized to manage your TorqueLab channel. If you're
under 18, work with a parent/guardian to ensure account and monetization eligibility.

1. Go to https://console.cloud.google.com/, create a project and enable the
   YouTube Data API v3. Configure Google Auth Platform OAuth consent screen,
   add your account as a test user if required, create a **Desktop app** OAuth
   client and download JSON. Do not enable billing for any paid service.
2. Save the downloaded file as `secrets/client_secrets.json` (never send it to
   ChatGPT or GitHub). Find the TorqueLab **channel ID** starting UC (not
   @handle) in YouTube Studio advanced channel settings and enter it in
   local `config.json` as youtube_channel_id.
3. Authorize interactively. The program uses upload + read-only channel scopes
   and checks the authenticated channel ID before allowing any upload.

   ```powershell
   .\.venv\Scripts\python.exe torquelab.py authorize
   ```

4. Only after reviewing a real batch and its rendered files, explicitly run:

   ```powershell
   .\.venv\Scripts\python.exe torquelab.py run --upload-private
   ```

   This uploads up to five accepted videos, all private. Verify in YouTube Studio.
   A separate local OAuth token is retained in secrets/token.json for refresh;
   a test-mode authorization may expire and need re-authorization.
   If upload status is "uploading" after failure/interruption, inspect YouTube
   Studio before reconciling it; the program intentionally does not blindly
   retry a potentially completed upload. Never edit the DB to retry without
   verifying the video was not created. If private confirmation fails, review
   Studio immediately. API quotas and policy can change.

## Daily Windows scheduling

Set Windows time zone to India (IST). Install the scheduled job only after the
manual test succeeds. Runs at 12:30 PM, 2:30 PM and 6:30 PM local time (retries are idempotent), with no upload by default. Logs are under data/logs/.

```powershell
powershell -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\schedule.ps1
```

Keep your PC awake and signed in. Missing inbox batches stop safely; no fake
content is created. Rerun manually if the research file arrives late. Once
private uploads have been tested and deliberately authorized, re-register with
`-UploadPrivate` to enable the private-only upload workflow. To disable:
`Unregister-ScheduledTask -TaskName TorqueLabDaily -Confirm:$false`.

## Optional GitHub queue integration

The renderer can read `queue/YYYY-MM-DD.json` from the repository's main branch
using `run --sync-queue`. It fetches the commit and reads a single JSON file
without checking out or executing remote code, validates it, and stores it in
the ignored local inbox. Use `scripts/schedule.ps1 -SyncQueue` only after verifying
automatic delivery from your ChatGPT task. The task needs an authorized GitHub
connection and instructions to create the daily queue file following the exact
schema. Do not configure this on a public repo unless you deliberately want to
publish all scripts and source references. A private repo plus local Git
authentication is recommended; never store a PAT in scripts or command history.
This is an opt-in bridge, not proof that scheduled ChatGPT can write to GitHub.
Using both switches `-SyncQueue -UploadPrivate` is supported after separate
authorization/testing of each. Existing local inbox takes precedence.

## Zero additional cost

Python, Windows built-in voice, FFmpeg, local disk, SQLite, and the Wikimedia
API do not require an additional paid service. Existing ChatGPT plan limits,
internet, electricity and Google API quotas still apply. This version does not
promise monetization, unlimited uploads, or fully autonomous research delivery.

## Official references

- YouTube upload guide: https://developers.google.com/youtube/data/guides/uploading_a_video
- OAuth: https://developers.google.com/youtube/data/guides/authentication
- Video insert: https://developers.google.com/youtube/data/reference/rest/v3/videos/insert
- Wikimedia metadata: https://commons.wikimedia.org/wiki/Commons:Machine-readable_data
- SAPI wave output: https://learn.microsoft.com/en-us/dotnet/api/system.speech.synthesis.speechsynthesizer.setoutputtowavefile
