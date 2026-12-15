"""Build the de-identified README/weekly-report screenshots for the AccuHip annotation tool.

Two jobs:

1. mask-existing  — take the 4 real screenshots already captured from the delivery
   bundle (which show case codes like "CLINIC_0001_data") and paint over the case
   codes with generic "範例 CT N" labels, then save them into docs/img/.
2. capture-new    — drive the actual annotation server with Playwright and retake
   step04_mark_not_visible.png (marking a landmark as "看不到"; left list + axial view).
3. capture-export — place a few points, click "匯出全部 (.zip)" (download saved to a
   directory outside the repo), and shoot step06_export.png.
   Before every screenshot it renames case labels in the DOM and then runs a leak guard
   that aborts the capture if any case code / local path slips through (use --skip-rename
   to sabotage-test that guard).

Usage:
    python tools/capture_readme_shots.py mask-existing
    python tools/capture_readme_shots.py capture-new --url http://127.0.0.1:8877/
    python tools/capture_readme_shots.py capture-export --url http://127.0.0.1:8877/
    python tools/capture_readme_shots.py capture-new --url http://127.0.0.1:8877/ --skip-rename  # sabotage test
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "docs" / "img"
SOURCE_DIR = Path("/Users/fish/side-proj/accuhip/docs/annot_pack/img")
FONT_PATH = "/System/Library/Fonts/PingFang.ttc"

CASE_LABELS = {
    "CLINIC_0001_data": "範例 CT 1",
    "CLINIC_0039_data": "範例 CT 2",
    "CLINIC_0041_data": "範例 CT 3",
}

# Regions shared by the three in-app screenshots (step04/step05/step09): the header
# bar's "病例 CLINIC_000X_data" text, and the case <select> box's single visible line.
HEADER_RECT = (144, 14, 246, 28)
HEADER_BG = (29, 34, 41)
HEADER_FG = (170, 190, 215)

SELECT_RECT = (14, 79, 210, 101)
SELECT_BG = (255, 255, 255)
SELECT_FG = (20, 20, 20)

# step04 only: the expanded dropdown list (3 options, first one highlighted blue).
OPTION_RECTS = [
    (14, 104, 215, 128),
    (14, 130, 215, 154),
    (14, 155, 215, 179),
]
OPTION_BG = [(25, 103, 210), (255, 255, 255), (255, 255, 255)]
OPTION_FG = [(255, 255, 255), (20, 20, 20), (20, 20, 20)]

# Clip regions (CSS px) for the in-app screenshots.
NV_CLIP = {"x": 0, "y": 40, "width": 580, "height": 420}      # left landmark list + axial view
EXPORT_CLIP = {"x": 0, "y": 40, "width": 640, "height": 760}  # side panel (export buttons) + status line
DEFAULT_DOWNLOAD_DIR = Path("/private/tmp/annot_shots_out")


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size, index=0)


def _draw_label(im: Image.Image, rect, bg, fg, text: str, size: int) -> None:
    draw = ImageDraw.Draw(im)
    draw.rectangle(rect, fill=bg)
    f = _font(size)
    x0, y0, x1, y1 = rect
    bbox = draw.textbbox((0, 0), text, font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = x0 + max(2, ((x1 - x0) - tw) // 2)
    ty = y0 + max(0, ((y1 - y0) - th) // 2) - bbox[1]
    draw.text((tx, ty), text, fill=fg, font=f)


def mask_existing() -> list[Path]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written = []

    # step01: launch prompt — just crop off the terminal window's title bar
    # (it shows the Windows path C:\WINDOWS\system32\cmd...).
    src = SOURCE_DIR / "step03_launch_prompt.png"
    im = Image.open(src).convert("RGB")
    im = im.crop((0, 38, im.width, im.height))
    dst = OUT_DIR / "step01_launch.png"
    im.save(dst, optimize=True)
    written.append(dst)

    # step02: case list (dropdown expanded, showing all 3 example cases)
    src = SOURCE_DIR / "step04_case_list.png"
    im = Image.open(src).convert("RGB")
    _draw_label(im, HEADER_RECT, HEADER_BG, HEADER_FG, "範例 CT 1", 12)
    _draw_label(im, SELECT_RECT, SELECT_BG, SELECT_FG, "範例 CT 1 (0/8・未開始)", 13)
    labels = ["範例 CT 1 (0/8・未開始)", "範例 CT 2 (0/8・未開始)", "範例 CT 3 (0/8・未開始)"]
    for rect, bg, fg, label in zip(OPTION_RECTS, OPTION_BG, OPTION_FG, labels):
        _draw_label(im, rect, bg, fg, label, 14)
    dst = OUT_DIR / "step02_select_case.png"
    im.save(dst, optimize=True)
    written.append(dst)

    # step03: CT loaded, nothing annotated yet
    src = SOURCE_DIR / "step05_ct_loaded.png"
    im = Image.open(src).convert("RGB")
    _draw_label(im, HEADER_RECT, HEADER_BG, HEADER_FG, "範例 CT 1", 12)
    _draw_label(im, SELECT_RECT, SELECT_BG, SELECT_FG, "範例 CT 1 (0/8・未開始)", 13)
    dst = OUT_DIR / "step03_ct_loaded.png"
    im.save(dst, optimize=True)
    written.append(dst)

    # step05: reopen a finished case (8/8 complete). This shot shows "all done",
    # NOT the export action itself — that is step06_export.png (capture-export).
    src = SOURCE_DIR / "step09_reopen.png"
    im = Image.open(src).convert("RGB")
    _draw_label(im, HEADER_RECT, HEADER_BG, HEADER_FG, "範例 CT 1", 12)
    _draw_label(im, SELECT_RECT, SELECT_BG, SELECT_FG, "範例 CT 1 (8/8・完成)", 13)
    dst = OUT_DIR / "step05_all_done.png"
    im.save(dst, optimize=True)
    written.append(dst)

    return written


LEAK_RE = re.compile(r"CLINIC_\d|dataset6|/Users|/private|\\\\Users|C:\\\\|\.nii", re.IGNORECASE)

RENAME_JS = """
() => {
  const map = %s;
  function repl(s) { for (const [k, v] of Object.entries(map)) { s = s.split(k).join(v); } return s; }
  const si = document.querySelector('#studyInfo');
  if (si) si.textContent = repl(si.textContent);
  document.querySelectorAll('#caseSelect option').forEach(o => {
    o.textContent = repl(o.textContent);
    o.value = repl(o.value);
  });
}
""" % (
    {
        "CLINIC_0001_data": "範例CT1",
        "CLINIC_0039_data": "範例CT2",
        "CLINIC_0041_data": "範例CT3",
        "dataset6_CLINIC_0001_data": "範例CT1",
        "dataset6_CLINIC_0039_data": "範例CT2",
        "dataset6_CLINIC_0041_data": "範例CT3",
    }
)

LEAK_SCAN_JS = """
() => {
  const texts = [document.body.innerText];
  document.querySelectorAll('option,[title],input').forEach(el => {
    texts.push(el.value || '');
    texts.push(el.getAttribute('title') || '');
  });
  return texts.join('\\n');
}
"""


def _check_leak(blob: str) -> str | None:
    m = LEAK_RE.search(blob)
    return m.group(0) if m else None


def capture_new(url: str, out_path: Path, skip_rename: bool) -> int:
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(500)

        if not skip_rename:
            page.evaluate(RENAME_JS)
            page.wait_for_timeout(100)

        # select the first landmark, mark it as "not visible" with a reason
        page.click("#lmList li:first-child button")
        page.select_option("#nvReason", "品質不佳")
        page.click("#nvBtn")
        page.wait_for_timeout(600)

        if not skip_rename:
            page.evaluate(RENAME_JS)
            page.wait_for_timeout(200)
            page.evaluate(RENAME_JS)
            page.wait_for_timeout(100)

        blob = page.evaluate(LEAK_SCAN_JS)
        hit = _check_leak(blob)
        if hit:
            browser.close()
            print(f"LEAK GUARD TRIPPED: matched {hit!r} — screenshot aborted", file=sys.stderr)
            return 1

        # covers the left landmark list (with the 看不到 mark) and the axial view
        page.screenshot(path=str(out_path), clip=NV_CLIP)
        browser.close()
    print(f"wrote {out_path}")
    return 0


def capture_export(url: str, out_path: Path, download_dir: Path, skip_rename: bool) -> int:
    """Place a few points on the example CT, click 匯出全部 (.zip), and shoot the result.

    The download is saved to download_dir (outside the repo) and its name is printed so the
    README can quote the real format. The leak guard runs before the screenshot is taken.
    """
    from playwright.sync_api import sync_playwright

    out_path.parent.mkdir(parents=True, exist_ok=True)
    download_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.goto(url, wait_until="networkidle")
        page.wait_for_timeout(500)

        axial = page.locator('.view[data-view="axial"] .stage')
        box = axial.bounding_box()
        for lm, (fx, fy) in (("L_ASIS", (0.30, 0.45)), ("PUBIC_SYMPHYSIS", (0.55, 0.62)), ("R_TEARDROP", (0.42, 0.80))):
            page.click(f"#lmList li:has-text('{lm}') button")
            page.mouse.click(box["x"] + box["width"] * fx, box["y"] + box["height"] * fy)
            page.wait_for_timeout(250)

        if not skip_rename:
            page.evaluate(RENAME_JS)
            page.wait_for_timeout(100)

        with page.expect_download() as dl_info:
            page.click("text=匯出全部 (.zip)")
        download = dl_info.value
        saved = download_dir / download.suggested_filename
        download.save_as(str(saved))
        print(f"downloaded {saved.name}")

        if not skip_rename:
            page.evaluate(RENAME_JS)
            page.wait_for_timeout(200)

        blob = page.evaluate(LEAK_SCAN_JS)
        hit = _check_leak(blob)
        if hit:
            browser.close()
            print(f"LEAK GUARD TRIPPED: matched {hit!r} — screenshot aborted", file=sys.stderr)
            return 1

        # side panel with the export buttons + the status line below the views
        page.screenshot(path=str(out_path), clip=EXPORT_CLIP)
        browser.close()
    print(f"wrote {out_path}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("mask-existing")
    cn = sub.add_parser("capture-new")
    cn.add_argument("--url", required=True)
    cn.add_argument("--out", type=Path, default=OUT_DIR / "step04_mark_not_visible.png")
    cn.add_argument("--skip-rename", action="store_true", help="sabotage test: skip renaming to verify the leak guard trips")
    ce = sub.add_parser("capture-export")
    ce.add_argument("--url", required=True)
    ce.add_argument("--out", type=Path, default=OUT_DIR / "step06_export.png")
    ce.add_argument("--download-dir", type=Path, default=DEFAULT_DOWNLOAD_DIR)
    ce.add_argument("--skip-rename", action="store_true", help="sabotage test: skip renaming to verify the leak guard trips")
    args = ap.parse_args(argv)

    if args.cmd == "mask-existing":
        for p in mask_existing():
            print(f"wrote {p}")
        return 0
    if args.cmd == "capture-new":
        return capture_new(args.url, args.out, args.skip_rename)
    if args.cmd == "capture-export":
        return capture_export(args.url, args.out, args.download_dir, args.skip_rename)
    return 1


if __name__ == "__main__":
    sys.exit(main())
