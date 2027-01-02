"""Draw post pictures as JPEGs (Instagram takes only JPEG) by opening card.html in headless Chrome, as preview.py does for share.png."""
import http.server, json, os, shutil, subprocess, tempfile, threading
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
MAC = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
W, H = 1080, 1350


def render(post, out):
    chrome = shutil.which('google-chrome') or shutil.which('chromium') or (MAC if os.path.exists(MAC) else None)
    if not chrome: raise RuntimeError('Chrome not found')
    spec = json.dumps({k: post[k] for k in ('text', 'asof', 'stats', 'chart')}).encode()

    class Serve(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a): super().__init__(*a, directory=ROOT)
        def log_message(self, *a): pass
        def do_GET(self):
            if self.path != '/spec.json': return super().do_GET()
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(spec)

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Serve)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            shot = os.path.join(tmp, 'shot.png')
            cmd = [chrome, '--headless=new', '--hide-scrollbars', '--force-device-scale-factor=1', '--no-first-run', f'--user-data-dir={tmp}/profile',
                   f'--window-size={W},{H + 200}', '--virtual-time-budget=10000', f'--screenshot={shot}', f'http://127.0.0.1:{srv.server_port}/social/card.html']
            if os.environ.get('CI'): cmd.insert(1, '--no-sandbox')
            subprocess.run(cmd, check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            im = Image.open(shot).convert('RGB').crop((0, 0, W, H))
    finally: srv.shutdown(); srv.server_close()
    # the paper colour, the black rule and some blue: anything else is not the card
    blue = sum(n for n, c in im.getcolors(W * H) if c == (31, 80, 245))
    if im.getpixel((2, 2)) != (248, 250, 254) or im.getpixel((W // 2, 140)) != (10, 13, 18) or blue < 500: raise RuntimeError('the card did not draw')
    im.save(out, quality=92, subsampling=0, optimize=True)
