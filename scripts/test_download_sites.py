import json
import os
import re
import subprocess
import sys
import time

import requests

VIDEO_URL = os.environ.get("VIDEO_URL", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")
VIDEO_ID = "dQw4w9WgXcQ"
m = re.search(r"[?&]v=([A-Za-z0-9_-]{11})", VIDEO_URL)
if m:
    VIDEO_ID = m.group(1)
OUT_DIR = "/tmp/dltest"
TIMEOUT = 120

os.makedirs(OUT_DIR, exist_ok=True)

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

results = []


def record(site, ok, detail, unattended, size=None, ffprobe_ok=None, link=None):
    results.append({
        "site": site,
        "ok": bool(ok),
        "detail": str(detail)[:300],
        "unattended": bool(unattended),
        "size": size,
        "ffprobe_ok": ffprobe_ok,
        "link": (link or "")[:200],
    })
    print(f"RESULT_JSON: {json.dumps(results[-1])}", flush=True)


def find_ffprobe():
    for cand in ("ffprobe", "/usr/bin/ffprobe"):
        try:
            r = subprocess.run(["which", cand], capture_output=True)
            if r.returncode == 0:
                return cand
        except Exception:
            pass
    if os.path.exists("/usr/bin/ffprobe"):
        return "/usr/bin/ffprobe"
    return "ffprobe"


FFPROBE = find_ffprobe()


def run_ffprobe(path):
    try:
        proc = subprocess.run(
            [FFPROBE, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name,width,height:format=duration,size",
             "-of", "json", path],
            capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            return False, (proc.stderr.strip() or "ffprobe error")[:200]
        data = json.loads(proc.stdout or "{}")
        streams = data.get("streams") or []
        fmt = data.get("format") or {}
        if not streams:
            return False, "no video stream"
        s = streams[0]
        codec = s.get("codec_name")
        w = s.get("width")
        h = s.get("height")
        dur = fmt.get("duration")
        size = fmt.get("size")
        return True, f"codec={codec} {w}x{h} dur={dur}s size={size}"
    except Exception as e:
        return False, str(e)[:200]


def download_to(url, path):
    r = requests.get(url, headers={"User-Agent": UA}, timeout=TIMEOUT, stream=True, allow_redirects=True)
    r.raise_for_status()
    total = 0
    with open(path, "wb") as f:
        for chunk in r.iter_content(chunk_size=1 << 16):
            if chunk:
                f.write(chunk)
                total += len(chunk)
    return total


def try_download_link(site, url, unattended=True):
    path = os.path.join(OUT_DIR, f"{site}.mp4")
    try:
        size = download_to(url, path)
        if size < 10000:
            record(site, False, f"file too small ({size} bytes)", unattended, size=size, link=url)
            return False
        ok, info = run_ffprobe(path)
        record(site, ok, info if ok else f"ffprobe failed: {info}", unattended, size=size, ffprobe_ok=ok, link=url)
        return ok
    except Exception as e:
        record(site, False, f"download error: {str(e)[:200]}", unattended, link=url)
        return False


def test_y2mate():
    site = "y2mate"
    try:
        r = requests.post(
            "https://www.y2mate.com/mates/en68/analyze/ajax",
            data={"url": "https://youtu.be/" + VIDEO_ID, "q_auto": "0", "ajax": "1"},
            headers={
                "User-Agent": UA,
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                "X-Requested-With": "XMLHttpRequest",
                "Origin": "https://www.y2mate.com",
                "Referer": "https://www.y2mate.com/youtube/" + VIDEO_ID,
            },
            timeout=30,
        )
        print(f"[{site}] analyze status={r.status_code} len={len(r.text)}", flush=True)
        print(f"[{site}] analyze body: {r.text[:400]}", flush=True)
        try:
            data = r.json()
        except Exception:
            record(site, False, "analyze returned non-JSON", True)
            return
        html = data.get("result", "") if isinstance(data, dict) else ""
        m = re.search(r'var k__id\s*=\s*"([^"]+)"', html)
        kid = m.group(1) if m else None
        print(f"[{site}] kid={kid}", flush=True)
        if not kid:
            record(site, False, "no k__id in analyze response", True)
            return
        for q in ("1080", "720"):
            try:
                r2 = requests.post(
                    "https://www.y2mate.com/mates/en68/convert",
                    data={"type": "mp4", "v_id": VIDEO_ID, "ajax": "1", "token": "", "ftype": "mp4",
                          "fquality": q, "k__id": kid},
                    headers={
                        "User-Agent": UA,
                        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
                        "X-Requested-With": "XMLHttpRequest",
                        "Origin": "https://www.y2mate.com",
                        "Referer": "https://www.y2mate.com/youtube/" + VIDEO_ID,
                    },
                    timeout=60,
                )
                print(f"[{site}] convert {q} status={r2.status_code} len={len(r2.text)}", flush=True)
                print(f"[{site}] convert {q} body: {r2.text[:400]}", flush=True)
                try:
                    j = r2.json()
                except Exception:
                    continue
                link = None
                if isinstance(j, dict):
                    link = j.get("dlink") or j.get("url")
                    if not link and isinstance(j.get("result"), str):
                        mm = re.search(r'href="(https?://[^"]+)"', j["result"])
                        if mm:
                            link = mm.group(1)
                if isinstance(link, str) and link.startswith("http"):
                    if try_download_link(site, link):
                        return
            except Exception as e:
                print(f"[{site}] convert {q} error: {e}", flush=True)
        record(site, False, "no working download link from convert", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_snapsave():
    site = "snapsave"
    try:
        r = requests.post(
            "https://snapsave.app/action.php?lang=en",
            data={"url": VIDEO_URL},
            headers={
                "User-Agent": UA,
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://snapsave.app",
                "Referer": "https://snapsave.app/",
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        print(f"[{site}] body: {r.text[:600]}", flush=True)
        text = r.text
        links = re.findall(r'https?://[^\s"\'<>]+', text)
        mp4_links = [l for l in links if (".mp4" in l or "rapidcdn" in l or "snapcdn" in l or "googlevideo" in l)]
        print(f"[{site}] found {len(mp4_links)} candidate links", flush=True)
        for link in mp4_links[:5]:
            if try_download_link(site, link):
                return
        if "eval(function" in text:
            print(f"[{site}] packed JS detected, attempting unpack", flush=True)
            try:
                mm = re.search(r'innerHTML\s*=\s*"(.+?)"\s*;', text, re.DOTALL)
                if mm:
                    inner = mm.group(1)
                    inner_links = re.findall(r'https?://[^\s"\'<>]+', inner)
                    mp4_inner = [l for l in inner_links if ".mp4" in l or "rapidcdn" in l or "snapcdn" in l]
                    print(f"[{site}] unpacked {len(mp4_inner)} links", flush=True)
                    for link in mp4_inner[:5]:
                        if try_download_link(site, link):
                            return
            except Exception as e:
                print(f"[{site}] unpack error: {e}", flush=True)
        record(site, False, f"no working mp4 link found ({len(links)} total links)", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_yt5s():
    site = "yt5s"
    try:
        r = requests.post(
            "https://yt5s.com/api/ajaxSearch",
            data={"q": VIDEO_URL, "vt": "mp4"},
            headers={
                "User-Agent": UA,
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://yt5s.com",
                "Referer": "https://yt5s.com/",
                "X-Requested-With": "XMLHttpRequest",
            },
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        print(f"[{site}] body: {r.text[:600]}", flush=True)
        try:
            data = r.json()
        except Exception:
            record(site, False, "non-JSON response", True)
            return
        links = []
        def collect(obj):
            if isinstance(obj, str) and obj.startswith("http"):
                links.append(obj)
            elif isinstance(obj, dict):
                for v in obj.values():
                    collect(v)
            elif isinstance(obj, list):
                for v in obj:
                    collect(v)
        collect(data)
        mp4_links = [l for l in links if ".mp4" in l or "googlevideo" in l or "rapidcdn" in l]
        print(f"[{site}] found {len(mp4_links)} candidate links", flush=True)
        for link in mp4_links[:5]:
            if try_download_link(site, link):
                return
        record(site, False, f"no working mp4 link ({len(links)} total links)", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_ytmp3():
    site = "ytmp3"
    try:
        endpoints = [
            "https://ytmp3.cc/api/convert",
            "https://ytmp3.cc/dl",
            "https://ytmp3.nu/api/convert",
        ]
        for endpoint in endpoints:
            try:
                r = requests.post(
                    endpoint,
                    data={"url": VIDEO_URL, "format": "mp4"},
                    headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded"},
                    timeout=30,
                )
                print(f"[{site}] {endpoint} status={r.status_code} len={len(r.text)}", flush=True)
                print(f"[{site}] {endpoint} body: {r.text[:300]}", flush=True)
                links = re.findall(r'https?://[^\s"\'<>]+', r.text)
                mp4_links = [l for l in links if ".mp4" in l or "googlevideo" in l]
                for link in mp4_links[:3]:
                    if try_download_link(site, link):
                        return
            except Exception as e:
                print(f"[{site}] {endpoint} error: {e}", flush=True)
        record(site, False, "no working endpoint/link found", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_9xbuddy():
    site = "9xbuddy"
    try:
        r = requests.post(
            "https://9xbuddy.com/process",
            data={"url": VIDEO_URL},
            headers={
                "User-Agent": UA,
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://9xbuddy.com",
                "Referer": "https://9xbuddy.com/",
            },
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        print(f"[{site}] body: {r.text[:600]}", flush=True)
        links = re.findall(r'https?://[^\s"\'<>]+\.mp4[^\s"\'<>]*', r.text)
        print(f"[{site}] found {len(links)} mp4 links", flush=True)
        for link in links[:5]:
            if try_download_link(site, link):
                return
        try:
            r2 = requests.get(f"https://9xyoutube.com/watch?v={VIDEO_ID}", headers={"User-Agent": UA}, timeout=30)
            print(f"[{site}] 9xyoutube status={r2.status_code} len={len(r2.text)}", flush=True)
        except Exception as e:
            print(f"[{site}] 9xyoutube error: {e}", flush=True)
        record(site, False, f"no working mp4 link ({len(links)} found)", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_savefrom():
    site = "savefrom"
    try:
        r = requests.post(
            "https://en.savefrom.net/savefrom.php",
            data={"sf_url": VIDEO_URL, "sf_submit": "", "new": "2", "lang": "en",
                  "country": "us", "os": "Windows", "browser": "Chrome"},
            headers={
                "User-Agent": UA,
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://en.savefrom.net",
                "Referer": "https://en.savefrom.net/",
            },
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        print(f"[{site}] body: {r.text[:600]}", flush=True)
        links = re.findall(r'https?://[^\s"\'<>]+', r.text)
        mp4_links = [l for l in links if (".mp4" in l or "googlevideo" in l or "rapidcdn" in l)]
        print(f"[{site}] found {len(mp4_links)} mp4/googlevideo links", flush=True)
        for link in mp4_links[:5]:
            if try_download_link(site, link):
                return
        record(site, False, f"no working mp4 link ({len(links)} total links)", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_ssstik():
    site = "ssstik"
    try:
        r = requests.post(
            "https://ssstik.io/abc?url=dl",
            data={"id": VIDEO_URL, "locale": "en", "tt": ""},
            headers={
                "User-Agent": UA,
                "Content-Type": "application/x-www-form-urlencoded",
                "Origin": "https://ssstik.io",
                "Referer": "https://ssstik.io/",
            },
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        print(f"[{site}] body: {r.text[:300]}", flush=True)
        record(site, False, "ssstik is TikTok-focused, unlikely to support YouTube", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_clipconverter():
    site = "clipconverter"
    try:
        r = requests.get(
            f"https://www.clipconverter.cc/convert/?url={VIDEO_URL}",
            headers={"User-Agent": UA},
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        record(site, False, "requires browser interaction (form-based)", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_onlinevideoconverter():
    site = "onlinevideoconverter"
    try:
        r = requests.get(
            f"https://www.onlinevideoconverter.com/youtube-converter",
            headers={"User-Agent": UA},
            timeout=30,
        )
        print(f"[{site}] status={r.status_code} len={len(r.text)}", flush=True)
        record(site, False, "requires browser interaction", True)
    except Exception as e:
        record(site, False, f"error: {str(e)[:300]}", True)


def test_playwright_sites():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not available, skipping browser-based tests", flush=True)
        return

    site = "savefrom_pw"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=UA)
            page.goto("https://en.savefrom.net/1-youtube-video-downloader-4/", timeout=30000)
            page.wait_for_timeout(3000)
            try:
                inp = page.query_selector("input[name='url'], input[type='text'], #sf_url")
                if inp:
                    inp.fill(VIDEO_URL)
                    btn = page.query_selector("button[type='submit'], input[type='submit'], .btn")
                    if btn:
                        btn.click()
                        page.wait_for_timeout(8000)
                        links = page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
                        mp4_links = [l for l in links if ".mp4" in l or "googlevideo" in l or "rapidcdn" in l]
                        print(f"[{site}] found {len(mp4_links)} mp4 links via browser", flush=True)
                        for link in mp4_links[:3]:
                            if try_download_link(site, link):
                                browser.close()
                                return
            except Exception as e:
                print(f"[{site}] browser interaction error: {e}", flush=True)
            print(f"[{site}] page title: {page.title()}", flush=True)
            browser.close()
        record(site, False, "no working download link via browser", True)
    except Exception as e:
        record(site, False, f"playwright error: {str(e)[:300]}", True)


def main():
    tests = [
        test_y2mate,
        test_snapsave,
        test_yt5s,
        test_ytmp3,
        test_9xbuddy,
        test_savefrom,
        test_ssstik,
        test_clipconverter,
        test_onlinevideoconverter,
    ]
    for t in tests:
        try:
            t()
        except Exception as e:
            print(f"UNHANDLED ERROR in {t.__name__}: {e}", flush=True)
    try:
        test_playwright_sites()
    except Exception as e:
        print(f"Playwright test error: {e}", flush=True)

    print("\n===== SUMMARY =====", flush=True)
    for r in results:
        status = "OK" if r["ok"] else "FAIL"
        print(f"{r['site']}: {status} | unattended={r['unattended']} | size={r['size']} | {r['detail']}", flush=True)
    print("===== END =====", flush=True)

    with open(os.path.join(OUT_DIR, "results.json"), "w") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
