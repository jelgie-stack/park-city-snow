"""Save share.png, the forecast picture that shows when someone shares a link to the page.

Opens index.html?card in headless Chrome (already on GitHub's runners) and keeps what the page draws,
so the headline and numbers always match the site. Run it after build.py:  python preview.py
"""
import functools, http.server, os, shutil, subprocess, sys, tempfile, threading
from PIL import Image

W, H = 1200, 630
ROOT = os.path.dirname(os.path.abspath(__file__))
MAC = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    chrome = shutil.which('google-chrome') or shutil.which('chromium') or (MAC if os.path.exists(MAC) else None)
    if not chrome:
        sys.exit('Chrome not found')
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        shot = os.path.join(tmp, 'shot.png')
        cmd = [chrome, '--headless=new', '--hide-scrollbars', '--force-device-scale-factor=1', '--no-first-run',
               f'--user-data-dir={tmp}/profile', f'--window-size={W},{H + 200}', '--virtual-time-budget=10000',
               f'--screenshot={shot}', f'http://127.0.0.1:{srv.server_port}/index.html?card']
        if os.environ.get('CI'):
            cmd.insert(1, '--no-sandbox')   # runners may not allow Chrome's sandbox; it only opens our own page
        subprocess.run(cmd, check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        im = Image.open(shot).convert('RGB').crop((0, 0, W, H))
    # the card has its own paper colour in the corner, a black rule across the top and blue bars; anything else is not the card
    blue = sum(n for n, c in im.getcolors(W * H) if c == (31, 80, 245))
    if im.getpixel((2, 2)) != (248, 250, 254) or im.getpixel((W // 2, 88)) != (10, 13, 18) or blue < 500:
        sys.exit('The page did not draw the card; keeping the last share.png')
    # few flat colours, so a small palette keeps the file (and the repo) small
    im.quantize(64, dither=Image.Dither.NONE).save(os.path.join(ROOT, 'share.png'), optimize=True)
    print('share.png', os.path.getsize(os.path.join(ROOT, 'share.png')), 'bytes')


if __name__ == '__main__':
    main()
