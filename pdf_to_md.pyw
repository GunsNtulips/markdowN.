# -*- coding: utf-8 -*-
"""PDF -> Markdown 변환 (탐색기 우클릭 메뉴 "마르크다운"에서 실행)

- 선택한 PDF와 같은 폴더에 같은 이름의 .md 파일을 만듭니다.
- 같은 이름의 .md가 이미 있으면 "이름_1.md", "이름_2.md" ... 로 만듭니다.
- 변환하는 동안 진행률(%)과 1000 마르크(Tausend Deutsche Mark) 지폐가
  인쇄되는 그림을 팝업으로 보여 주고, 완성되면 지폐 위에 반투명 COPY 를 찍은 뒤
  팝업을 저절로 닫습니다. (그림은 실제 지폐가 아닌 가상의 도안)
- 변환 중 [중단]·Esc·창 닫기(X) 로 멈출 수 있습니다. (.md 는 만들지 않음)
- 속도: 표가 있을 만한 쪽(가로·세로 선이 여러 개인 쪽)에서만 표를 찾습니다.
- 글자가 없는 스캔(이미지) PDF는 내용이 비어 있다고 안내합니다. (OCR은 하지 않음)
- 엣지/크롬 확장에서 "mdconv:<PDF 주소>" 로 불리면
    · 내 PC 파일(file:///...)은 그 PDF 옆에 .md 를 만들고
    · 인터넷 PDF(https://...)는 다운로드 폴더에 PDF 를 받은 뒤 그 옆에 .md 를 만듭니다.
"""
import base64
import ctypes
import math
import os
import sys
import threading
import traceback

# pythonw 는 콘솔이 없어 sys.stdout/stderr 가 None 입니다.
# 라이브러리가 여기에 글을 쓰면 오류로 멈추므로 빈 출력으로 바꿔 둡니다.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

TITLE = "마르크다운"


class Cancelled(Exception):
    """사용자가 [중단] 을 누름"""


def popup(text, error=False, timeout_ms=3000):
    """잠깐 떴다가 저절로 닫히는 알림 (오류는 직접 닫을 때까지 유지)"""
    flags = 0x10 if error else 0x40          # MB_ICONERROR / MB_ICONINFORMATION
    flags |= 0x40000                         # MB_TOPMOST
    try:
        if error:
            ctypes.windll.user32.MessageBoxW(0, text, TITLE, flags)
        else:
            ctypes.windll.user32.MessageBoxTimeoutW(0, text, TITLE, flags, 0, timeout_ms)
    except Exception:
        pass


def unique_path(path):
    if not os.path.exists(path):
        return path
    base, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(f"{base}_{n}{ext}"):
        n += 1
    return f"{base}_{n}{ext}"


# ---------------------------------------------------------------- 변환 ----
def looks_like_table(page):
    """가로선 3개·세로선 3개 이상이면 (2행×2열 표부터) 표가 있을 수 있는 쪽으로 봄.
    칸마다 네모로 그린 표도 있으므로 네모 하나는 가로선·세로선 하나씩으로 셈."""
    import pymupdf
    h = v = 0
    for d in page.get_cdrawings():
        for it in d.get("items", ()):
            if it[0] == "l":
                p1, p2 = it[1], it[2]
                if abs(p1[1] - p2[1]) < 1 and abs(p1[0] - p2[0]) > 5:
                    h += 1
                elif abs(p1[0] - p2[0]) < 1 and abs(p1[1] - p2[1]) > 5:
                    v += 1
            elif it[0] == "re":
                r = pymupdf.Rect(it[1])
                if r.height < 2.5 and r.width > 5:
                    h += 1
                elif r.width < 2.5 and r.height > 5:
                    v += 1
                elif r.width > 5 and r.height > 5:
                    h += 1
                    v += 1
            if h >= 3 and v >= 3:
                return True
    return False


def convert(pdf, progress=None, cancelled=None):
    """pdf 를 .md 로 저장하고 (저장 경로, 글자 수) 를 돌려줌. progress(현재쪽, 전체쪽)
    cancelled() 가 True 가 되면 쪽 사이에서 멈추고 Cancelled 를 냄 (.md 는 만들지 않음)"""
    import pymupdf
    from pymupdf4llm.helpers import pymupdf_rag as rag
    doc = pymupdf.open(pdf)
    try:
        n = doc.page_count
        hdr = rag.IdentifyHeaders(doc)            # 제목 크기는 문서 전체 기준으로 한 번만 계산
        parts = []
        for i in range(n):
            if cancelled and cancelled():
                raise Cancelled()
            if looks_like_table(doc[i]):
                kw = {}                            # 표 찾기 (느리지만 정확)
            else:
                kw = {"ignore_graphics": True, "table_strategy": None}   # 표 없는 쪽은 빠르게
            parts.append(rag.to_markdown(doc, pages=[i], hdr_info=hdr, **kw))
            if progress:
                progress(i + 1, n)
        if cancelled and cancelled():
            raise Cancelled()
        md = "".join(parts)
    finally:
        doc.close()
    out = unique_path(os.path.splitext(pdf)[0] + ".md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(md)
    return out, len(md.strip())


# ------------------------------------------------------- 지폐 그림 ----
NOTE_W, NOTE_H = 360, 180


def note_png(p, copy=False, scale=1.0):
    """p = 0..1 인쇄 진행률. 가상의 1000 마르크 지폐 그림(PNG 바이트)."""
    import pymupdf
    W, H = NOTE_W, NOTE_H
    doc = pymupdf.open()
    pg = doc.new_page(width=W, height=H)
    paper = (0.93, 0.90, 0.80)
    ink = (0.16, 0.30, 0.36)
    ink2 = (0.55, 0.38, 0.22)
    pg.draw_rect(pg.rect, color=None, fill=paper)
    pg.draw_rect(pymupdf.Rect(6, 6, W - 6, H - 6), color=ink, width=2.2)
    pg.draw_rect(pymupdf.Rect(11, 11, W - 11, H - 11), color=ink2, width=0.8)
    cx, cy = 92, 92                                   # 동심원 무늬
    for r in range(8, 62, 4):
        pg.draw_circle((cx, cy), r, color=ink if r % 8 else ink2, width=0.5)
    for k in range(24):
        a = k * math.pi / 12
        pg.draw_line((cx, cy), (cx + 60 * math.cos(a), cy + 60 * math.sin(a)), color=ink, width=0.3)
    for row in range(5):                              # 물결선
        y0 = 132 + row * 6
        pts = [(170 + x, y0 + 2.2 * math.sin(x / 7 + row)) for x in range(0, 170, 3)]
        pg.draw_polyline(pts, color=ink2, width=0.5)
    pg.insert_text((cx - 33, cy + 14), "1000", fontsize=30, fontname="hebo", color=ink)
    pg.insert_text((170, 40), "TAUSEND", fontsize=22, fontname="hebo", color=ink)
    pg.insert_text((170, 66), "DEUTSCHE MARK", fontsize=17, fontname="hebo", color=ink2)
    pg.insert_text((170, 92), "Eintausend Mark", fontsize=11, fontname="tiro", color=ink)
    pg.insert_text((W - 64, H - 18), "1000", fontsize=20, fontname="hebo", color=ink)
    pg.insert_text((22, H - 18), "DM", fontsize=14, fontname="hebo", color=ink2)
    if p < 1:                                         # 아직 안 찍힌 부분은 흐리게 + 인쇄 헤드
        x = 6 + (W - 12) * max(0.0, min(1.0, p))
        pg.draw_rect(pymupdf.Rect(x, 0, W, H), color=None, fill=(1, 1, 1), fill_opacity=0.82)
        pg.draw_rect(pymupdf.Rect(x - 1.5, 0, x + 1.5, H), color=None, fill=(0.85, 0.2, 0.2))
    if copy:                                          # 완성 후 반투명 COPY
        pg.insert_text((70, 128), "COPY", fontsize=74, fontname="hebo",
                       color=(0.85, 0.05, 0.05), fill_opacity=0.45, stroke_opacity=0.45,
                       morph=(pymupdf.Point(W / 2, H / 2), pymupdf.Matrix(-18)))
    png = pg.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
    doc.close()
    return png


# ------------------------------------------------ 브라우저에서 받기 ----
PROTO = "mdconv:"


def parse_target(arg):
    """명령줄 인자 → ("file", 경로) / ("url", 주소) / None"""
    from urllib.parse import unquote, urlparse
    from urllib.request import url2pathname
    if not arg.lower().startswith(PROTO):
        return ("file", arg) if arg.lower().endswith(".pdf") and os.path.isfile(arg) else None
    url = unquote(arg[len(PROTO):]).strip().strip('"')
    if url.endswith("/") and url[:-1].lower().split("?")[0].endswith(".pdf"):
        url = url[:-1]
    u = urlparse(url)
    if u.scheme == "file":
        path = url2pathname(u.path)
        if u.netloc:                                   # \\서버\공유 경로
            path = "\\\\" + u.netloc + path
        return ("file", path) if os.path.isfile(path) else None
    if u.scheme in ("http", "https"):
        return ("url", url)
    return None


def download_pdf(url, report=None, cancelled=None):
    """인터넷 PDF 를 다운로드 폴더에 받아 경로를 돌려줌 (PDF 가 아니면 오류)."""
    import re
    import urllib.request
    from urllib.parse import unquote, urlparse
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        name = ""
        cd = r.headers.get("Content-Disposition", "")
        m = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I) or re.search(r'filename="?([^";]+)', cd, re.I)
        if m:
            name = unquote(m.group(1))
        if not name:
            name = unquote(os.path.basename(urlparse(url).path)) or "download.pdf"
        name = re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "download.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        total = int(r.headers.get("Content-Length") or 0)
        data = bytearray()
        while True:
            chunk = r.read(65536)
            if not chunk:
                break
            data += chunk
            if cancelled and cancelled():
                raise Cancelled()
            if report:
                report(len(data), total)
    if not bytes(data[:1024]).lstrip().startswith(b"%PDF"):
        raise ValueError("받은 파일이 PDF 가 아닙니다. (로그인이 필요한 사이트일 수 있습니다)")
    folder = os.path.join(os.path.expanduser("~"), "Downloads")
    os.makedirs(folder, exist_ok=True)
    path = unique_path(os.path.join(folder, name))
    with open(path, "wb") as f:
        f.write(data)
    return path


# ------------------------------------------------------ 진행 팝업 ----
def run_with_progress(target):
    """진행 팝업을 띄우고 변환. target = ("file", 경로) 또는 ("url", 주소). (out, size) 를 돌려줌."""
    kind, pdf = target
    import tkinter as tk
    from tkinter import ttk

    STEPS = 25
    # 변환(별도 스레드)과 그림 그리기가 겹치지 않도록 그림은 미리 모두 그려 둠
    frames_png = [note_png(k / STEPS) for k in range(STEPS + 1)]
    copy_png = note_png(1.0, copy=True)

    state = {"done": 0, "total": 0, "result": None, "error": None, "finished": False, "dl": None, "cancel": False}
    is_cancel = lambda: state["cancel"]

    def work():
        try:
            path = pdf
            if kind == "url":
                state["dl"] = (0, 0)
                path = download_pdf(pdf, lambda got, tot: state.update(dl=(got, tot)), is_cancel)
                state["dl"] = None
            state["result"] = convert(path, lambda d, t: state.update(done=d, total=t), is_cancel)
        except BaseException as e:               # noqa: BLE001
            state["error"] = e
            state["tb"] = traceback.format_exc()
        state["finished"] = True

    root = tk.Tk()
    root.title(f"{TITLE} - 변환 중")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    try:
        root.iconify(); root.deiconify()
    except Exception:
        pass
    frames = [tk.PhotoImage(data=base64.b64encode(b)) for b in frames_png]
    copy_img = tk.PhotoImage(data=base64.b64encode(copy_png))

    from urllib.parse import unquote, urlparse
    name = os.path.basename(pdf) if kind == "file" else (unquote(os.path.basename(urlparse(pdf).path)) or pdf)
    if len(name) > 46:
        name = name[:43] + "..."
    tk.Label(root, text=name, font=("맑은 고딕", 10)).pack(padx=14, pady=(12, 4))
    pic = tk.Label(root, image=frames[0], bd=0)
    pic.pack(padx=14)
    bar = ttk.Progressbar(root, length=NOTE_W, maximum=100, mode="determinate")
    bar.pack(padx=14, pady=(10, 2))
    pct = tk.Label(root, text="0%", font=("맑은 고딕", 16, "bold"))
    pct.pack()
    sub = tk.Label(root, text="준비 중...", font=("맑은 고딕", 9), fg="#555555")
    sub.pack(pady=(0, 6))

    def do_cancel():
        if not state["cancel"] and not state["finished"]:
            state["cancel"] = True
            stop_btn["state"] = "disabled"
            stop_btn["text"] = "중단하는 중..."
    stop_btn = tk.Button(root, text="중단", width=12, font=("맑은 고딕", 10), command=do_cancel)
    stop_btn.pack(pady=(0, 12))
    root.bind("<Escape>", lambda e: do_cancel())

    # 화면 오른쪽 아래에 배치
    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
    root.geometry(f"+{sw - w - 30}+{sh - h - 80}")
    root.protocol("WM_DELETE_WINDOW", do_cancel)      # 창 닫기(X)·Esc 도 [중단] 과 같음

    threading.Thread(target=work, daemon=True).start()

    def tick():
        t, d = state["total"], state["done"]
        p = (d / t) if t else 0.0
        bar["value"] = p * 100
        pct["text"] = f"{int(p * 100)}%"
        if state["dl"] is not None:
            got, tot = state["dl"]
            sub["text"] = (f"PDF 내려받는 중... {got * 100 // tot}%" if tot
                           else f"PDF 내려받는 중... {got // 1024:,} KB")
        elif t:
            sub["text"] = f"{d} / {t} 쪽"
        if state["cancel"] and not state["finished"]:
            sub["text"] = "중단하는 중... (지금 쪽을 마치면 멈춥니다)"
        pic["image"] = frames[int(p * STEPS)]
        if state["finished"]:
            if isinstance(state["error"], Cancelled):
                root.destroy()
            elif state["error"] is None:
                bar["value"] = 100
                pct["text"] = "100%"
                sub["text"] = "완성!"
                pic["image"] = copy_img
                root.after(1500, root.destroy)       # 완성 그림을 잠깐 보여 주고 닫기
            else:
                root.destroy()
            return
        root.after(120, tick)

    root.after(120, tick)
    root.mainloop()

    if state["error"] is not None:
        raise state["error"]
    return state["result"]


# ------------------------------------------------------------ 실행 ----
def main():
    targets = [t for t in (parse_target(a) for a in sys.argv[1:]) if t]
    if not targets:
        popup("변환할 PDF 파일이 없습니다.", error=True)
        return
    for target in targets:
        pdf = target[1]
        try:
            try:
                out, size = run_with_progress(target)
            except ImportError as e:
                if "tkinter" in str(e) or "_tkinter" in str(e):   # 팝업을 못 띄우면 그냥 변환
                    path = download_pdf(pdf) if target[0] == "url" else pdf
                    out, size = convert(path)
                else:
                    raise
            if size == 0:
                popup(f"{os.path.basename(out)} 을(를) 만들었지만 내용이 비어 있습니다.\n"
                      "글자가 없는 스캔(이미지) PDF로 보입니다.", timeout_ms=6000)
        except Cancelled:
            popup(f"{os.path.basename(pdf)[:60]}\n변환을 중단했습니다. (.md 파일은 만들지 않았습니다)", timeout_ms=3000)
            return                                         # 여러 개를 고른 경우 나머지도 멈춤
        except ImportError:
            popup("변환 모듈(pymupdf4llm)이 설치되어 있지 않습니다.\n"
                  "PDF_MD_설치_해제.bat 을 실행해 1(설치)을 골라 주세요.", error=True)
            return
        except Exception as e:
            popup(f"{os.path.basename(pdf)[:60]} 변환 중 오류가 났습니다.\n{e}", error=True)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        popup("예상 못한 오류가 났습니다.\n" + traceback.format_exc(limit=1), error=True)
