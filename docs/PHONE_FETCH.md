# Phone fetch helper (Termux)

The phone downloads one allowed source video and uploads it as a GitHub release
asset. The runner then processes it on Sunday.

## Manual run

```sh
cd ~/recap-channel
git pull
python tools/phone/recap_fetch.py
```

Optional, only if a download fails because of missing formats:

```sh
pkg install -y deno
```

## Auto-run every Sunday (Termux)

The phone must be on and connected to the internet at the run time.

### Option A: cronie (exact Sunday time, recommended)

```sh
pkg install cronie termux-services
sv-enable crond
export EDITOR=nano
crontab -e
```

Add this line (Sunday 10:00 local time):

````
0 10 * * 0 /data/data/com.termux/files/home/recap-channel/tools/phone/run_weekly.sh
````

Then make sure the daemon is running:

```sh
crond
```

### Option B: termux-job-scheduler (no exact time; needs Termux:API)

This needs the *Termux:API* add-on app from F-Droid (same source as Termux)
plus the package:

```sh
pkg install termux-api
termux-job-scheduler --job-id 10 \
  --script "$HOME/recap-channel/tools/phone/run_weekly.sh" \
  --period-ms 604800000 \
  --persisted true \
  --network any
```

Android batches jobs, so the run time is approximate. The minimum period is
15 minutes (900000 ms).

## Cleanup and retry

`tools/phone/recap_fetch.py` uploads to a draft release first, then publishes it.
If the upload fails, the mp4 and sidecar stay in `phone_downloads/` and the next
run uploads them instead of downloading again. The folder is cleared only after
the release is published, so old mp4, sidecar and `.art` files do not pile up.
