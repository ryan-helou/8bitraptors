"""Path of the newest installed Playwright headless shell. The renderers used to hardcode build 1234, which another
Playwright install removed on 2026-12-05 (builds and QA crashed). Import this instead of hardcoding a build number."""
import glob, os


def headless_shell():
    pat = os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-mac-arm64/chrome-headless-shell")
    c = sorted(glob.glob(pat), key=lambda x: int(x.split("chromium_headless_shell-")[1].split("/")[0]), reverse=True)
    if not c:  # fallback (2026-12-21): a Playwright reinstall removed the shell again; use any full Chromium, headless
        f = sorted(glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium-*/chrome-mac*/Chromium.app/Contents/MacOS/Chromium")), reverse=True)
        if f: return f[0]
        raise SystemExit("no Playwright headless shell installed: python3 -m playwright install chromium-headless-shell")
    return c[0]
