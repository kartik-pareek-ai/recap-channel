name: daily-recap-upload

on:
  schedule:
    - cron: "0 6 * * 0"   # Sunday 06:00 UTC (1/week)
  workflow_dispatch:
    inputs:
      source:
        description: "Source channel key or handle (blank = all default English channels)"
        required: false
        default: ""
        type: string
      language:
        description: "Language set"
        required: false
        default: "en"
        type: choice
        options: [en, hi, all]
      count:
        description: "Number of videos to upload"
        required: false
        default: "1"
        type: string
      dry_run:
        description: "Dry run (no download/upload)"
        required: false
        default: false
        type: boolean
      min_duration:
        description: "Min duration seconds"
        required: false
        default: "1200"
        type: string
      max_duration:
        description: "Max duration seconds"
        required: false
        default: "14400"
        type: string

jobs:
  upload:
    runs-on: ubuntu-latest
    timeout-minutes: 330
    permissions:
      contents: write
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Determine run mode
        id: mode
        run: |
          if [ "${{ github.event_name }}" = "schedule" ] && [ "$(date -u +%u)" = "7" ]; then
            echo "sunday=true" >> $GITHUB_OUTPUT
          else
            echo "sunday=false" >> $GITHUB_OUTPUT
          fi

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dependencies
        run: pip install -r requirements.txt

      - name: Install ffmpeg and fonts (for yt-dlp merge and text overlays)
        run: sudo apt-get update && sudo apt-get install -y ffmpeg fonts-dejavu-core

      - name: Install Deno (JS runtime for yt-dlp)
        run: |
          curl -fsSL https://deno.land/install.sh | DENO_INSTALL="$HOME/.deno" sh
          echo "$HOME/.deno/bin" >> $GITHUB_PATH

      - name: Start PO token provider (bgutil, free)
        run: |
          docker run -d --name bgutil-provider --init -p 127.0.0.1:4416:4416 brainicism/bgutil-ytdlp-pot-provider
          sleep 5

      - name: Verify PO token provider
        run: |
          echo "=== PO token providers (yt-dlp verbose) ==="
          yt-dlp -v --simulate --skip-download "https://www.youtube.com/watch?v=jNQXAC9IVRw" 2>&1 | grep -iE "pot|provider|PO Token" || true
          echo "=== bgutil ping ==="
          curl -s -m 5 http://127.0.0.1:4416/ping || true

      - name: Prepare cookies file (optional)
        env:
          COOKIES_CONTENT: ${{ secrets.COOKIES_CONTENT }}
        run: |
          if [ -n "$COOKIES_CONTENT" ]; then
            printf '%s' "$COOKIES_CONTENT" > cookies.txt
            echo "COOKIES_FILE=$GITHUB_WORKSPACE/cookies.txt" >> $GITHUB_ENV
          fi

      - name: Run pipeline
        if: steps.mode.outputs.sunday != 'true'
        env:
          YOUTUBE_CLIENT_ID: ${{ secrets.YOUTUBE_CLIENT_ID }}
          YOUTUBE_CLIENT_SECRET: ${{ secrets.YOUTUBE_CLIENT_SECRET }}
          YOUTUBE_REFRESH_TOKEN: ${{ secrets.YOUTUBE_REFRESH_TOKEN }}
          COOKIES_FILE: ${{ env.COOKIES_FILE }}
          PRIVACY_STATUS: ${{ vars.PRIVACY_STATUS }}
        run: |
          ARGS=""
          if [ -n "${{ github.event.inputs.source }}" ]; then ARGS="$ARGS --source ${{ github.event.inputs.source }}"; fi
          if [ -n "${{ github.event.inputs.language }}" ]; then ARGS="$ARGS --language ${{ github.event.inputs.language }}"; fi
          ARGS="$ARGS --count ${{ github.event.inputs.count || '1' }}"
          if [ "${{ github.event.inputs.dry_run }}" = "true" ]; then ARGS="$ARGS --dry-run"; fi
          if [ -n "${{ github.event.inputs.min_duration }}" ]; then ARGS="$ARGS --min-duration ${{ github.event.inputs.min_duration }}"; fi
          if [ -n "${{ github.event.inputs.max_duration }}" ]; then ARGS="$ARGS --max-duration ${{ github.event.inputs.max_duration }}"; fi
          ARGS="$ARGS --download-timeout 1800 --deadline 17400"
          python -m src.cli $ARGS

      - name: Sunday: process pending source release (if any)
        if: steps.mode.outputs.sunday == 'true'
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          YOUTUBE_CLIENT_ID: ${{ secrets.YOUTUBE_CLIENT_ID }}
          YOUTUBE_CLIENT_SECRET: ${{ secrets.YOUTUBE_CLIENT_SECRET }}
          YOUTUBE_REFRESH_TOKEN: ${{ secrets.YOUTUBE_REFRESH_TOKEN }}
          PRIVACY_STATUS: ${{ vars.PRIVACY_STATUS }}
        run: |
          TAG=$(gh release list --repo ${{ github.repository }} --json tagName --jq '[.[] | select(.tagName | startswith("source-"))] | .[0].tagName' 2>/dev/null || true)
          if [ -z "$TAG" ] || [ "$TAG" = "null" ]; then
            echo "No pending source release; exiting cleanly."
            exit 0
          fi
          echo "Processing pending release: $TAG"
          mkdir -p source_assets
          gh release download "$TAG" --repo ${{ github.repository }} --dir source_assets
          MP4=$(ls source_assets/*.mp4 | head -n 1)
          META=$(ls source_assets/*.json | head -n 1)
          export META="$META"
          python - <<'PY'
          import json, os, sys
          sys.path.insert(0, ".")
          from src.channels import find_channel, is_approved_source
          from src.downloader import is_cc_by_license
          meta = json.load(open(os.environ["META"]))
          ch = find_channel(meta.get("channel"))
          approved = is_approved_source(ch) if ch else False
          lic = meta.get("license")
          ok = is_cc_by_license(lic) or (lic is None and approved)
          print(f"sidecar license: {lic!r} -> {'OK' if ok else 'FAIL'}")
          if not ok:
              sys.exit(1)
          PY
          python -m src.cli --source-file "$MP4" --source-meta "$META" --count 1
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add state/ || true
          if git diff --cached --quiet; then
            echo "No state changes to commit"
          else
            git commit -m "chore: update seen list and upload log (phone source)"
            git push
          fi
          gh release delete "$TAG" --repo ${{ github.repository }} --yes --cleanup-tag

      - name: Commit state
        if: ${{ github.event.inputs.dry_run != 'true' && steps.mode.outputs.sunday != 'true' }}
        run: |
          git config user.name "github-actions[bot]"
          git config user.email "github-actions[bot]@users.noreply.github.com"
          git add state/ || true
          if git diff --cached --quiet; then
            echo "No state changes to commit"
          else
            git commit -m "chore: update seen list and upload log"
            git push
          fi