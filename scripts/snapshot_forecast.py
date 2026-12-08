# 记录当天的最终预测：打开网站（本地起一个静态服务器），调用页面里的 snapshotRows()，
# 把还没记录过的日子追加到 data/forecast_log.csv。已经记下的行永远不改。
# 用法：python scripts/snapshot_forecast.py [--source backfill]
import csv, datetime as dt, functools, http.server, os, sys, threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, 'data', 'forecast_log.csv')
FIELDS = ['day', 'date', 'recorded_at', 'mean', 'lo', 'hi', 'base_cum', 'proj7', 'source']


def main():
    forced = sys.argv[sys.argv.index('--source') + 1] if '--source' in sys.argv else None
    have = []
    if os.path.exists(LOG):
        with open(LOG, newline='') as f:
            have = [int(r['day']) for r in csv.DictReader(f) if r.get('day')]
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    handler = functools.partial(Quiet, directory=ROOT)
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/index.html?lang=zh')
        pg.wait_for_function('typeof EST !== "undefined" && EST.length > 0 && typeof window.snapshotRows === "function"', timeout=60000)
        rows = pg.evaluate('(have) => window.snapshotRows(have)', have)
        b.close()
    srv.shutdown()
    if not rows:
        print('没有新的日子需要记录')
        return
    latest = max(r['day'] for r in rows)
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec='seconds')
    new = not os.path.exists(LOG)
    with open(LOG, 'a', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        for r in sorted(rows, key=lambda r: r['day']):
            # 当天的记录是 live；如果漏了前几天（比如某天运行失败），补记的标 late
            r['source'] = forced or ('live' if r['day'] == latest else 'late')
            r['recorded_at'] = now
            w.writerow({k: r.get(k, '') for k in FIELDS})
    print('记录了第', ', '.join(str(r['day']) for r in rows), '天')
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a') as f:
            f.write(f'snap=预测记录 第{latest}天\n')


if __name__ == '__main__':
    main()
