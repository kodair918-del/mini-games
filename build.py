"""遊戯室の組み立て。

  python build.py add <slug> --title T --desc D --godot 作品フォルダー [--thumb 画像] [--controls 操作]
  python build.py add <slug> --title T --desc D --html ファイルかフォルダー [--thumb 画像]
  python build.py            全部組み立てる (Godot を .pck に書き出して games.js を作る)
  python build.py <slug>...  指定した作品だけ書き出し直す
"""
import argparse, json, shutil, subprocess, sys, tempfile, zipfile, os, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GAMES, ENGINE, FILES = ROOT / "games", ROOT / "engine", ROOT.parent
FONT = Path("C:/Windows/Fonts/BIZ-UDGothicR.ttc")  # OFL。Web には日本語フォントが無いので同梱する
# (NotoSansJP の可変フォントは既定が極細になるので使わない)
GODOT = shutil.which("godot_console") or shutil.which("godot")
VERSION = "4.7.2.stable"
TEMPLATE = Path(os.environ.get("APPDATA", "")) / "Godot/export_templates" / VERSION / "web_nothreads_release.zip"
PRESET = '''[preset.0]
name="Web"
platform="Web"
runnable=true
export_filter="all_resources"
include_filter="*.json,*.bin,*.txt,*.csv"
exclude_filter="shots/*,*.py,*.bat,*.cmd,*.md"
export_path=""

[preset.0.options]
variant/thread_support=false
'''

def engine():
    """全作品で共有するエンジン本体 (1 回だけ展開)"""
    if (ENGINE / "godot.wasm").exists():
        return
    with zipfile.ZipFile(TEMPLATE) as z:
        for n in z.namelist():
            if n == "godot.js" or n == "godot.wasm" or n.endswith(".worklet.js"):
                z.extract(n, ENGINE)

def export(slug, meta):
    src = (FILES / meta["godot"]).resolve()
    if list(src.rglob("*.cs")) and meta.get("lang") != "gdscript":
        return print(f"  {slug}: C# を含むので Web に書き出せない")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "p"  # 元の作品は触らず、コピーに設定を足す
        shutil.copytree(src, work, ignore=shutil.ignore_patterns(".godot", ".git", "build", "shots"))
        cfg = (work / "project.godot").read_text(encoding="utf-8")
        if FONT.exists():
            shutil.copy(FONT, work / "_webfont.ttc")
            line = 'theme/custom_font="res://_webfont.ttc"\n'
            cfg = cfg.replace("[gui]\n", "[gui]\n\n" + line) if "[gui]\n" in cfg else cfg + "\n[gui]\n\n" + line
            (work / "project.godot").write_text(cfg, encoding="utf-8")
        (work / "export_presets.cfg").write_text(PRESET, encoding="utf-8")
        out = GAMES / slug / "game.pck"
        subprocess.run([GODOT, "--headless", "--path", str(work), "--import"], capture_output=True, timeout=600)
        r = subprocess.run([GODOT, "--headless", "--path", str(work), "--export-pack", "Web", str(out)],
                           capture_output=True, text=True, errors="replace", timeout=600)
        ok = r.returncode == 0 and out.exists()
        if not list((GAMES / slug).glob("thumb.*")):
            thumbnail(work, Path(tmp), GAMES / slug / "thumb.png")
        print(f"  {slug}: " + (f"{out.stat().st_size / 1e6:.1f} MB" if ok else "失敗\n" + r.stderr[-1500:]))

def thumbnail(work, tmp, out):
    """数秒動かした画面をサムネにする。本物のセーブに触れないよう保存先を分ける"""
    p = work / "project.godot"
    cfg = p.read_text(encoding="utf-8").replace("[application]\n",
        '[application]\n\nconfig/use_custom_user_dir=true\nconfig/custom_user_dir_name="mini-games-thumb"\n')
    p.write_text(cfg, encoding="utf-8")
    try:
        subprocess.run([GODOT, "--path", str(work), "--resolution", "960x600", "--write-movie", str(tmp / "f.png"),
                        "--fixed-fps", "30", "--quit-after", "90"], capture_output=True, timeout=120)
    except subprocess.TimeoutExpired:
        pass
    frames = sorted(tmp.glob("f*.png"))
    if frames:
        shutil.copy(frames[-1], out)

def build(only):
    have_engine = TEMPLATE.exists() or (ENGINE / "godot.wasm").exists()
    if have_engine:
        engine()
    items = []
    for f in sorted(GAMES.glob("*/game.json")):
        slug, meta = f.parent.name, json.loads(f.read_text(encoding="utf-8"))
        kind = "godot" if "godot" in meta else "html"
        if kind == "godot" and have_engine and (not only or slug in only):
            export(slug, meta)
        ready = (f.parent / ("game.pck" if kind == "godot" else "index.html")).exists()
        thumb = next((f"games/{slug}/{t.name}" for t in f.parent.glob("thumb.*")), "")
        items.append({"shelf": bool(meta.get("shelf")), "slug": slug, "title": meta["title"], "desc": meta.get("desc", ""), "type": kind,
                      "controls": meta.get("controls", ""), "added": meta.get("added", ""), "thumb": thumb, "ready": ready})
    items.sort(key=lambda i: i["added"], reverse=True)  # 新しい順
    items.sort(key=lambda i: not i["ready"])
    (ROOT / "games.js").write_text("// build.py が作る。手で直さない\nconst GAMES = " +
                                   json.dumps(items, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")
    print(f"{len(items)} 本 (遊べる {sum(i['ready'] for i in items)} 本)" + ("" if have_engine else " / Web テンプレート未導入"))

def add(argv):
    a = argparse.ArgumentParser(prog="build.py add")
    a.add_argument("slug"); a.add_argument("--title", required=True); a.add_argument("--desc", default="")
    a.add_argument("--controls", default=""); a.add_argument("--thumb")
    g = a.add_mutually_exclusive_group(required=True); g.add_argument("--godot"); g.add_argument("--html")
    o = a.parse_args(argv)
    d = GAMES / o.slug; d.mkdir(parents=True, exist_ok=True)
    meta = {"title": o.title, "desc": o.desc, "controls": o.controls, "added": datetime.date.today().isoformat()}
    if o.godot:
        meta["godot"] = Path(os.path.relpath(Path(o.godot).resolve(), FILES)).as_posix()
    else:
        src = Path(o.html)
        if src.is_dir():
            shutil.copytree(src, d, dirs_exist_ok=True)
        elif src.resolve() != (d / "index.html").resolve():
            shutil.copy(src, d / "index.html")
    if o.thumb:
        shutil.copy(o.thumb, d / ("thumb" + Path(o.thumb).suffix.lower()))
    (d / "game.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if args[:1] == ["add"]:
        add(args[1:]); build([args[1]])
    else:
        build(args)
