#!/usr/bin/env python3
"""Read-only Visual Workbench for Novel Studio (v2.0.0).

Strictly reuses existing Markdown & JSON project files (no duplicate story DB).
Provides 4 interactive views with direct source-file & line evidence navigation:
  1. Chapter Workflow (author confirmations, drafts, review, sign-off, archive gaps)
  2. Character Relationship & Knowledge Graph (with per-chapter cognition slider)
  3. Dual Timeline (narrative chapter order vs. story chronological order, flagging flashbacks)
  4. Foreshadowing & Subplot Board (filterable by status, showing payoff windows)

Data-level spoiler isolation:
  --mode author   Full author workbench (all states, truths, unrevealed lore)
  --mode reader   Spoiler-free reader view up to --through-chapter N; unrevealed
                  outlines, hidden subplot truths, future chapters, and internal
                  workflow states are physically stripped before rendering HTML/JSON.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_archive import FIVE_ARCHIVE_KEYS  # noqa: E402
from track_foreshadowing import parse_foreshadowing  # noqa: E402
from track_knowledge_impact import build_snapshot, parse_knowledge_matrix  # noqa: E402


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def parse_ch_num(text: str) -> int | None:
    m = re.search(r"ch(\d+)", text, re.I)
    if m:
        return int(m.group(1))
    m2 = re.search(r"第\s*(\d+)\s*章", text)
    return int(m2.group(1)) if m2 else None


def get_excerpt(project: Path, rel_path: str, line: int = 1, radius: int = 4) -> dict[str, Any]:
    target = (project / rel_path).resolve()
    try:
        target.relative_to(project.resolve())
    except ValueError:
        return {"ok": False, "error": "Path escapes project directory"}
    if not target.is_file():
        return {"ok": False, "error": f"File not found: {rel_path}"}
    lines = target.read_text(encoding="utf-8").splitlines()
    start = max(1, line - radius)
    end = min(len(lines), line + radius)
    snippet = [
        {"line": idx, "text": lines[idx - 1]}
        for idx in range(start, end + 1)
    ]
    return {"ok": True, "path": rel_path, "focus_line": line, "snippet": snippet}


def collect_workflow(project: Path, max_chapter: int | None) -> list[dict[str, Any]]:
    ch_dir = project / "chapters"
    state_dir = project / "state"
    nums: set[int] = set()
    if ch_dir.is_dir():
        for p in ch_dir.glob("*.md"):
            n = parse_ch_num(p.name)
            if n is not None:
                nums.add(n)
    if state_dir.is_dir():
        for p in state_dir.glob("ch*.json"):
            n = parse_ch_num(p.name)
            if n is not None:
                nums.add(n)

    items: list[dict[str, Any]] = []
    for n in sorted(nums):
        if max_chapter is not None and n > max_chapter:
            continue
        ch_rel = f"chapters/ch{n:03d}.md"
        st_rel = f"state/ch{n:03d}.json"
        ch_exists = (project / ch_rel).is_file()
        st_path = project / st_rel
        st = json.loads(read_text(st_path)) if st_path.is_file() else {}
        done = st.get("archive_done", [])
        pending = st.get("archive_pending", [k for k in FIVE_ARCHIVE_KEYS if k not in done])
        outline_rev = st.get("outline_revision", 0)
        confirmed_rev = st.get("author_confirmed_revision")
        needs_confirm = outline_rev > 0 and confirmed_rev != outline_rev
        items.append(
            {
                "chapter": n,
                "stage": st.get("stage", "drafted" if ch_exists else "planned"),
                "outline_revision": outline_rev,
                "author_confirmed_revision": confirmed_rev,
                "needs_author_confirmation": needs_confirm,
                "draft_revision": st.get("draft_revision", 1 if ch_exists else 0),
                "approved_revision": st.get("approved_revision"),
                "review_status": st.get("review_status", "unknown"),
                "archive_done": done,
                "archive_pending": pending,
                "source_path": ch_rel if ch_exists else st_rel,
                "source_line": 1,
                "state_path": st_rel if st_path.is_file() else None,
            }
        )
    return items


def collect_characters(project: Path, mode: str, max_chapter: int | None) -> list[dict[str, Any]]:
    path = project / "codex/characters.md"
    text = read_text(path)
    if not text:
        return []
    chars: list[dict[str, Any]] = []
    lines = text.splitlines()
    current: dict[str, Any] | None = None
    for idx, raw in enumerate(lines, start=1):
        m = re.match(r"^##\s+(.+)", raw.strip())
        if m:
            if current:
                chars.append(current)
            current = {
                "name": m.group(1).strip(),
                "role": "",
                "location": "",
                "items": "",
                "relations": [],
                "source_path": "codex/characters.md",
                "source_line": idx,
            }
            continue
        if not current:
            continue
        s = raw.strip()
        if "定位" in s:
            current["role"] = s.split("：", 1)[-1].split(":", 1)[-1].strip()
        elif "位置" in s:
            current["location"] = s.split("：", 1)[-1].split(":", 1)[-1].strip()
        elif "持有" in s:
            val = s.split("：", 1)[-1].split(":", 1)[-1].strip()
            if mode == "reader" and max_chapter is not None:
                ref_ch = parse_ch_num(val)
                if ref_ch is not None and ref_ch > max_chapter:
                    val = ""
            current["items"] = val
        elif "人际关系" in s or "关系" in s:
            rel_val = s.split("：", 1)[-1].split(":", 1)[-1].strip()
            if rel_val:
                current["relations"].append(rel_val)
    if current:
        chars.append(current)
    return chars


def collect_timeline(project: Path, mode: str, max_chapter: int | None) -> list[dict[str, Any]]:
    path = project / "codex/timeline.md"
    text = read_text(path)
    if not text:
        return []
    events: list[dict[str, Any]] = []
    prev_story_order = -1
    for idx, raw in enumerate(text.splitlines(), start=1):
        s = raw.strip()
        if not s.startswith("|") or s.startswith("| :---") or "关键事件" in s:
            continue
        cols = [c.strip() for c in s.strip("|").split("|")]
        if len(cols) < 4:
            continue
        story_time = cols[0]
        location = cols[1]
        event = cols[2]
        people = cols[3]
        ref_col = cols[-1]
        ch_num = parse_ch_num(ref_col) or 0
        if mode == "reader" and max_chapter is not None and ch_num > max_chapter:
            continue
        day_m = re.search(r"第\s*(\d+)\s*天", story_time)
        story_order = int(day_m.group(1)) if day_m else idx
        is_flashback = prev_story_order >= 0 and story_order < prev_story_order
        prev_story_order = max(prev_story_order, story_order)
        ch_file = f"chapters/ch{ch_num:03d}.md" if ch_num > 0 and (project / f"chapters/ch{ch_num:03d}.md").is_file() else "codex/timeline.md"
        events.append(
            {
                "story_time": story_time,
                "story_order": story_order,
                "narrative_chapter": ch_num,
                "location": location,
                "event": event,
                "people": people,
                "is_flashback": is_flashback,
                "source_path": ch_file,
                "source_line": 1 if ch_file.startswith("chapters/") else idx,
            }
        )
    return events


def collect_foreshadowing(project: Path, mode: str, max_chapter: int | None) -> list[dict[str, Any]]:
    raw_items = parse_foreshadowing(project)
    out: list[dict[str, Any]] = []
    for it in raw_items:
        cols = it["raw_cols"]
        if it["kind"] == "subplot":
            origin_ch = parse_ch_num(cols[4]) if len(cols) > 4 else 0
            public_clue = cols[3] if len(cols) > 3 else ""
            payoff_window = cols[6] if len(cols) > 6 else ""
            truth = cols[2] if len(cols) > 2 else ""
            if mode == "reader":
                # Strip hidden subplot truths & unrevealed subplots from reader view
                if not public_clue or "尚未露头" in public_clue or (max_chapter is not None and (origin_ch or 0) > max_chapter):
                    continue
                detail = f"公开线索：{public_clue}"
            else:
                detail = f"幕后真相：{truth} | 公开线索：{public_clue}"
        else:
            origin_ch = parse_ch_num(cols[2]) if len(cols) > 2 else 0
            payoff_window = cols[3] if len(cols) > 3 else ""
            detail = cols[2] if len(cols) > 2 else ""
            if mode == "reader" and max_chapter is not None and (origin_ch or 0) > max_chapter:
                continue

        ch_file = (
            f"chapters/ch{origin_ch:03d}.md"
            if origin_ch and (project / f"chapters/ch{origin_ch:03d}.md").is_file()
            else "codex/foreshadowing.md"
        )
        out.append(
            {
                "id": it["id"],
                "kind": it["kind"],
                "title": it["title"],
                "status": it["status"],
                "last_chapter": origin_ch or 0,
                "payoff_window": payoff_window if mode == "author" else "",
                "detail": detail,
                "source_path": ch_file,
                "source_line": 1,
            }
        )
    return out


def collect_knowledge_snapshots(project: Path, mode: str, max_chapter: int) -> dict[str, Any]:
    facts, events = parse_knowledge_matrix(project)
    chapters = sorted({e["chapter"] for e in events if e["chapter"] <= max_chapter} | {max_chapter})
    by_chapter: dict[str, Any] = {}
    for ch in chapters:
        snap = build_snapshot(project, ch)
        filtered_facts = []
        for f in snap["facts"]:
            if mode == "reader":
                reader_state = f["subjects"].get("读者", {}).get("state", "未知")
                if reader_state == "未知" or not f["subjects"]:
                    # Completely strip facts the reader does not yet know!
                    continue
                filtered_facts.append(
                    {
                        "fact_id": f["fact_id"],
                        "objective_truth": f["objective_truth"],
                        "subjects": f["subjects"],
                        "source_path": "codex/knowledge_matrix.md",
                        "source_line": 1,
                    }
                )
            else:
                filtered_facts.append(
                    {
                        "fact_id": f["fact_id"],
                        "objective_truth": f["objective_truth"],
                        "subjects": f["subjects"],
                        "source_path": "codex/knowledge_matrix.md",
                        "source_line": 1,
                    }
                )
        by_chapter[str(ch)] = filtered_facts
    return {"chapters": chapters, "by_chapter": by_chapter}


def collect_workbench_data(
    project: Path, mode: str = "author", through_chapter: int | None = None
) -> dict[str, Any]:
    ch_dir = project / "chapters"
    existing_nums = sorted(
        n for p in (ch_dir.glob("*.md") if ch_dir.is_dir() else []) if (n := parse_ch_num(p.name)) is not None
    )
    max_ch = through_chapter if through_chapter is not None else (existing_nums[-1] if existing_nums else 1)

    data: dict[str, Any] = {
        "schema_version": 1,
        "mode": mode,
        "through_chapter": max_ch,
        "project_name": project.name,
        "workflow": collect_workflow(project, max_ch) if mode == "author" else [],
        "characters": collect_characters(project, mode, max_ch),
        "knowledge": collect_knowledge_snapshots(project, mode, max_ch),
        "timeline": collect_timeline(project, mode, max_ch),
        "foreshadowing": collect_foreshadowing(project, mode, max_ch),
        "sources": {},
    }

    # Pre-bundle read-only source excerpts ONLY for files legitimately referenced in this view
    referenced: set[str] = set()
    for bucket in (data["workflow"], data["characters"], data["timeline"], data["foreshadowing"]):
        for row in bucket:
            if row.get("source_path"):
                referenced.add(row["source_path"])
    for rel in sorted(referenced):
        # In reader mode, never bundle codex internal files that might contain spoilers outside filtered rows
        if mode == "reader" and not rel.startswith("chapters/"):
            continue
        data["sources"][rel] = get_excerpt(project, rel, line=1, radius=20)

    return data


def render_html(data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(f"Novel Studio Workbench — {data['project_name']} ({data['mode']})")
    proj_name = html.escape(data["project_name"])
    mode_badge = html.escape(
        "作者全视图（含未公开设定）"
        if data["mode"] == "author"
        else f"无剧透读者视图（截至第 {data['through_chapter']} 章）"
    )
    tpl = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
  :root { --bg:#0f172a; --card:#1e293b; --muted:#94a3b8; --fg:#f8fafc; --acc:#38bdf8; --warn:#f59e0b; --ok:#34d399; --bad:#f87171; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--fg); }
  header { display:flex; justify-content:space-between; align-items:center; padding:14px 20px; border-bottom:1px solid #334155; }
  .badge { padding:4px 10px; border-radius:999px; font-size:12px; background:#334155; color:var(--acc); }
  nav { display:flex; gap:8px; padding:12px 20px; border-bottom:1px solid #1e293b; flex-wrap:wrap; }
  nav button { background:#1e293b; color:var(--fg); border:1px solid #334155; padding:8px 14px; border-radius:8px; cursor:pointer; }
  nav button.active { background:var(--acc); color:#0f172a; font-weight:600; }
  main { display:grid; grid-template-columns:1fr 360px; gap:16px; padding:16px 20px; }
  @media (max-width:960px) { main { grid-template-columns:1fr; } }
  .panel { background:var(--card); border:1px solid #334155; border-radius:12px; padding:16px; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { text-align:left; padding:8px; border-bottom:1px solid #334155; vertical-align:top; }
  .pill { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; background:#334155; margin-right:4px; }
  .pill.warn { background:#78350f; color:#fde68a; }
  .pill.ok { background:#064e3b; color:#a7f3d0; }
  .link-btn { background:none; border:none; color:var(--acc); cursor:pointer; padding:0; text-decoration:underline; font-size:12px; }
  pre { background:#020617; padding:12px; border-radius:8px; overflow:auto; font-size:12px; line-height:1.5; white-space:pre-wrap; }
  .controls { display:flex; gap:10px; align-items:center; margin-bottom:12px; flex-wrap:wrap; }
</style>
</head>
<body>
<header>
  <div><strong>Novel Studio 只读工作台</strong> · __PROJECT_NAME__</div>
  <span class="badge">__MODE_BADGE__</span>
</header>
<nav id="tabs"></nav>
<main>
  <section class="panel" id="view"></section>
  <aside class="panel" id="inspector">
    <h3 style="margin-top:0">原文与证据定位（只读）</h3>
    <p style="color:var(--muted);font-size:12px">点击左侧任一条目的「定位原文」查看对应文件与片段。</p>
    <div id="evidence"></div>
  </aside>
</main>
<script>
const DATA = __PAYLOAD__;
const tabs = [];
if (DATA.mode === "author") tabs.push(["workflow", "章节工作流"]);
tabs.push(["characters", "人物与认知图"], ["timeline", "双时间线"], ["foreshadowing", "伏笔看板"]);
let activeTab = tabs[0][0];
let timelineOrder = "narrative";
let fsFilter = "ALL";
let selectedChap = DATA.knowledge.chapters[DATA.knowledge.chapters.length - 1] || DATA.through_chapter;

function showEvidence(path, line) {
  const box = document.getElementById("evidence");
  const src = DATA.sources[path];
  if (src && src.ok) {
    const text = src.snippet.map(s => `${String(s.line).padStart(3,' ')} | ${s.text}`).join("\\n");
    box.innerHTML = `<div style="font-size:12px;color:#38bdf8;margin-bottom:6px">${path}#L${line}</div><pre>${text.replace(/</g,'&lt;')}</pre>`;
  } else {
    box.innerHTML = `<div style="font-size:12px;color:#38bdf8">${path}#L${line}</div><p style="color:#94a3b8;font-size:12px">可在本地编辑器直接打开该相对路径查看全文。</p>`;
  }
}

function renderTabs() {
  const nav = document.getElementById("tabs");
  nav.innerHTML = tabs.map(([id, label]) =>
    `<button class="${id===activeTab?'active':''}" onclick="activeTab='${id}';render()">${label}</button>`
  ).join("");
}

function renderWorkflow() {
  if (!DATA.workflow.length) return "<p>暂无章节状态记录。</p>";
  return `<h3>章节工作流</h3><table><thead><tr><th>章</th><th>阶段</th><th>细纲确认</th><th>终审</th><th>归档缺口</th><th>证据</th></tr></thead><tbody>` +
    DATA.workflow.map(w => `<tr>
      <td>第 ${w.chapter} 章</td>
      <td><span class="pill">${w.stage}</span></td>
      <td>${w.needs_author_confirmation ? '<span class="pill warn">待作者确认</span>' : (w.author_confirmed_revision ? '<span class="pill ok">v'+w.author_confirmed_revision+'</span>' : '-')}</td>
      <td>${w.approved_revision ? '<span class="pill ok">v'+w.approved_revision+'</span>' : '<span class="pill warn">未签发</span>'}</td>
      <td>${w.archive_pending.length ? '<span class="pill warn">缺 '+w.archive_pending.join(', ')+'</span>' : '<span class="pill ok">5/5 齐备</span>'}</td>
      <td><button class="link-btn" onclick="showEvidence('${w.source_path}',${w.source_line})">定位原文</button></td>
    </tr>`).join("") + `</tbody></table>`;
}

function renderCharacters() {
  const chs = DATA.knowledge.chapters;
  const facts = DATA.knowledge.by_chapter[String(selectedChap)] || [];
  const slider = chs.length ? `<div class="controls"><label>回看认知时间点：<strong>截至第 ${selectedChap} 章</strong></label>
    <select onchange="selectedChap=Number(this.value);render()">${chs.map(c=>`<option value="${c}" ${c===selectedChap?'selected':''}>第 ${c} 章</option>`).join("")}</select></div>` : "";
  const charTable = `<h3>人物状态</h3><table><thead><tr><th>人物</th><th>定位</th><th>位置</th><th>持有物</th><th>证据</th></tr></thead><tbody>` +
    DATA.characters.map(c => `<tr><td><strong>${c.name}</strong></td><td>${c.role}</td><td>${c.location}</td><td>${c.items}</td>
      <td><button class="link-btn" onclick="showEvidence('${c.source_path}',${c.source_line})">定位档案</button></td></tr>`).join("") + `</tbody></table>`;
  const kTable = `<h3>第 ${selectedChap} 章认知快照</h3>` + (facts.length ? `<table><thead><tr><th>事实</th><th>客观情况</th><th>各主体认知</th></tr></thead><tbody>` +
    facts.map(f => `<tr><td>${f.fact_id}</td><td>${f.objective_truth}</td><td>${Object.entries(f.subjects).map(([k,v])=>`<span class="pill">${k}: ${v.state}</span>`).join("")}</td></tr>`).join("") + `</tbody></table>` : "<p style='color:#94a3b8'>当前时间点暂无已公开认知记录。</p>");
  return slider + charTable + kTable;
}

function renderTimeline() {
  const list = [...DATA.timeline];
  if (timelineOrder === "story") list.sort((a,b)=>a.story_order - b.story_order);
  else list.sort((a,b)=>a.narrative_chapter - b.narrative_chapter);
  return `<div class="controls">
    <button onclick="timelineOrder='narrative';render()">按叙事顺序（章节）</button>
    <button onclick="timelineOrder='story';render()">按故事实际时间</button>
  </div><table><thead><tr><th>叙事章</th><th>故事时间</th><th>地点</th><th>事件</th><th>标记</th><th>证据</th></tr></thead><tbody>` +
    list.map(e => `<tr><td>第 ${e.narrative_chapter} 章</td><td>${e.story_time}</td><td>${e.location}</td><td>${e.event}</td>
      <td>${e.is_flashback ? '<span class="pill warn">倒叙/插叙</span>' : '<span class="pill">顺叙</span>'}</td>
      <td><button class="link-btn" onclick="showEvidence('${e.source_path}',${e.source_line})">定位原文</button></td></tr>`).join("") + `</tbody></table>`;
}

function renderForeshadowing() {
  const statuses = ["ALL", "[未填]", "[推进中]", "[已回收]", "[已废弃]"];
  const list = DATA.foreshadowing.filter(f => fsFilter === "ALL" || f.status.includes(fsFilter));
  return `<div class="controls">${statuses.map(s=>`<button onclick="fsFilter='${s}';render()">${s}</button>`).join("")}</div>
    <table><thead><tr><th>编号</th><th>标题</th><th>状态</th><th>最近推进</th><th>建议回收</th><th>详情</th><th>证据</th></tr></thead><tbody>` +
    list.map(f => `<tr><td><strong>${f.id}</strong></td><td>${f.title}</td><td><span class="pill">${f.status}</span></td><td>第 ${f.last_chapter} 章</td><td>${f.payoff_window||'-'}</td><td>${f.detail}</td>
      <td><button class="link-btn" onclick="showEvidence('${f.source_path}',${f.source_line})">定位原文</button></td></tr>`).join("") + `</tbody></table>`;
}

function render() {
  renderTabs();
  const view = document.getElementById("view");
  if (activeTab === "workflow") view.innerHTML = renderWorkflow();
  else if (activeTab === "characters") view.innerHTML = renderCharacters();
  else if (activeTab === "timeline") view.innerHTML = renderTimeline();
  else view.innerHTML = renderForeshadowing();
}
render();
</script>
</body>
</html>
"""
    return (
        tpl.replace("__TITLE__", title)
        .replace("__PROJECT_NAME__", proj_name)
        .replace("__MODE_BADGE__", mode_badge)
        .replace("__PAYLOAD__", payload)
    )


def make_handler(project: Path, mode: str, through_chapter: int | None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path == "/api/data":
                data = collect_workbench_data(project, mode, through_chapter)
                body = json.dumps(data, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/source":
                qs = parse_qs(parsed.query)
                rel = qs.get("path", [""])[0]
                ln = int(qs.get("line", ["1"])[0])
                if mode == "reader" and not rel.startswith("chapters/"):
                    res = {"ok": False, "error": "Blocked in spoiler-free reader mode"}
                else:
                    res = get_excerpt(project, rel, ln)
                body = json.dumps(res, ensure_ascii=False).encode("utf-8")
                self.send_response(200 if res.get("ok") else 403)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(body)
                return
            data = collect_workbench_data(project, mode, through_chapter)
            body = render_html(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser(description="Novel Studio Read-Only Visual Workbench (v2.0).")
    sub = parser.add_subparsers(dest="cmd", required=True)

    for name in ("export", "serve"):
        p = sub.add_parser(name)
        p.add_argument("--project", required=True)
        p.add_argument("--mode", choices=["author", "reader"], default="author")
        p.add_argument("--through-chapter", type=int, default=None)
        if name == "export":
            p.add_argument("--out", required=True, help="Output HTML file path")
            p.add_argument("--json-out", default=None, help="Optional JSON data dump path")
        else:
            p.add_argument("--host", default="127.0.0.1")
            p.add_argument("--port", type=int, default=8765)

    args = parser.parse_args()
    project = Path(args.project).resolve()

    if args.cmd == "export":
        data = collect_workbench_data(project, args.mode, args.through_chapter)
        out_html = Path(args.out).resolve()
        out_html.parent.mkdir(parents=True, exist_ok=True)
        out_html.write_text(render_html(data), encoding="utf-8")
        if args.json_out:
            jout = Path(args.json_out).resolve()
            jout.parent.mkdir(parents=True, exist_ok=True)
            jout.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"exported_html": str(out_html), "mode": args.mode, "through_chapter": data["through_chapter"]}, ensure_ascii=False))
        return 0

    if args.cmd == "serve":
        server = HTTPServer((args.host, args.port), make_handler(project, args.mode, args.through_chapter))
        print(f"Novel Studio Workbench ({args.mode}) listening on http://{args.host}:{args.port}")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
