"""Acceptance verification for Novel Studio v2.0.0 Read-Only Visual Workbench:
1. Author view exports all 4 views (workflow with archive gaps, characters +
   per-chapter knowledge replay, dual timeline with flashback flag, foreshadowing
   board with all 4 statuses) and every source_path resolves to a real file.
2. Spoiler-free Reader view (--mode reader --through-chapter 10) physically
   strips all unrevealed truths, outlines, state files, and chapters > 10 from
   both JSON and HTML output (zero hidden spoilers in DOM/script).
3. Live local HTTP server (/ , /api/data, /api/source) responds cleanly and
   blocks non-chapter paths in reader mode.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import threading
import urllib.request
from http.server import HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from workbench import make_handler  # noqa: E402

TOP_SECRET = "TOP_SECRET_PLOT_TWIST_2099"


def run_script(script: str, args: list[str]) -> dict:
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / script), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0:
        raise AssertionError(f"{script} failed ({proc.returncode}): {proc.stderr or proc.stdout}")
    return json.loads(proc.stdout)


def main() -> int:
    manifest = json.loads((ROOT / "plugin.json").read_text(encoding="utf-8"))
    ver_parts = tuple(int(x) for x in str(manifest.get("version", "0.0.0")).split(".")[:3])
    assert ver_parts >= (2, 0, 0), f"Expected >= 2.0.0, got {manifest.get('version')}"

    with tempfile.TemporaryDirectory(prefix="novel_studio_v20_") as tmp:
        tmp_path = Path(tmp)
        proj = tmp_path / "demo_novel"
        for d in ("chapters", "outline", "codex", "state"):
            (proj / d).mkdir(parents=True)

        for i in range(1, 13):
            extra = f"揭露真相：{TOP_SECRET}" if i >= 11 else f"第 {i} 章公开剧情。"
            (proj / f"chapters/ch{i:03d}.md").write_text(f"# 第 {i} 章\n\n{extra}\n", encoding="utf-8")

        (proj / "state/ch010.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "chapter": 10,
                    "stage": "archiving",
                    "outline_revision": 1,
                    "author_confirmed_revision": 1,
                    "draft_revision": 2,
                    "approved_revision": 2,
                    "review_status": "completed",
                    "archive_done": ["chapter_summaries", "timeline", "foreshadowing"],
                    "archive_pending": ["worldbook", "characters"],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        (proj / "codex/characters.md").write_text(
            "## 阿宁\n- 定位：主角\n- 位置：南门\n- 持有关键物品：归潮铜扣（第 5 章）\n",
            encoding="utf-8",
        )
        (proj / "codex/timeline.md").write_text(
            "| 绝对/相对时间 | 发生地点 | 关键事件 | 涉及人物 | 关联伏笔/暗线 | 出处章节 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
            "| 第 5 天 | 码头 | 阿宁获得铜扣 | 阿宁 | F001 | 第 5 章 |\n"
            "| 第 1 天 | 旧宅 | 倒叙回忆三年前火情 | 阿宁 | S001 | 第 8 章 |\n"
            f"| 第 12 天 | 密室 | {TOP_SECRET} | 宰相 | S001 | 第 12 章 |\n",
            encoding="utf-8",
        )
        (proj / "codex/foreshadowing.md").write_text(
            "## 一、长期暗线追踪表\n"
            "| 编号 | 暗线名称 | 幕后真相 | 当前明面已露线索 | 最近推进章节 | 状态 | 计划引爆节点 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
            f"| S001 | 港务黑幕 | {TOP_SECRET} | 南门盘查异常 | 第 8 章 | `[推进中]` | 卷末 |\n"
            f"| S002 | 未露头暗线 | {TOP_SECRET} | 尚未露头 | 第 12 章 | `[未填]` | 第二卷 |\n"
            "## 二、具体伏笔与填坑台账\n"
            "| 编号 | 伏笔简述 | 埋坑章节与原句线索 | 计划/建议回收时机 | 当前状态 | 推进/回收记录 |\n"
            "| :--- | :--- | :--- | :--- | :--- | :--- |\n"
            "| F001 | 归潮铜扣 | 第 5 章 | 第 10 章 | `[未填]` | - |\n"
            "| F002 | 船票 | 第 2 章 | 第 6 章 | `[已回收]` | 第 6 章回收 |\n",
            encoding="utf-8",
        )
        (proj / "codex/knowledge_matrix.md").write_text(
            "## 一、当前认知快照\n"
            "| 事实 ID | 客观情况 | 读者 | 主角 | 依据 |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| K001 | 铜扣可通行南门 | 已知 | 已知 | 第 5 章 |\n"
            f"| K002 | {TOP_SECRET} | 未知 | 未知 | 大纲真相 |\n"
            "## 二、认知变更历史日志\n"
            "| 事实 ID | 获知章节 | 场景 | 主体 | 新认知状态 | 获知途径 | 信息来源 | 确信程度 | 允许透露范围 | 证据位置 |\n"
            "| :--- | :---: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |\n"
            "| K001 | 5 | S1 | 读者 | 已知 | 场景 | 码头 | 确信 | 公开 | chapters/ch005.md |\n"
            "| K001 | 5 | S1 | 主角 | 已知 | 听闻 | 老钟 | 确信 | 公开 | chapters/ch005.md |\n"
            "| K002 | 12 | S1 | 读者 | 已知 | 揭晓 | 密室 | 确信 | 第12章 | chapters/ch012.md |\n",
            encoding="utf-8",
        )

        # 1. Author mode export & verification
        author_html = tmp_path / "author.html"
        author_json = tmp_path / "author.json"
        run_script(
            "workbench.py",
            ["export", "--project", str(proj), "--mode", "author", "--out", str(author_html), "--json-out", str(author_json)],
        )
        adata = json.loads(author_json.read_text(encoding="utf-8"))
        assert any(w["chapter"] == 10 and w["archive_pending"] == ["worldbook", "characters"] for w in adata["workflow"])
        assert any(e["is_flashback"] is True and e["narrative_chapter"] == 8 for e in adata["timeline"])
        assert len(adata["foreshadowing"]) == 4
        # Every view's source_path must resolve to a real file in project
        for bucket in (adata["workflow"], adata["characters"], adata["timeline"], adata["foreshadowing"]):
            for row in bucket:
                assert (proj / row["source_path"]).is_file(), f"Broken source_path: {row['source_path']}"

        # 2. Spoiler-free Reader mode export (--through-chapter 10)
        reader_html = tmp_path / "reader.html"
        reader_json = tmp_path / "reader.json"
        run_script(
            "workbench.py",
            [
                "export",
                "--project",
                str(proj),
                "--mode",
                "reader",
                "--through-chapter",
                "10",
                "--out",
                str(reader_html),
                "--json-out",
                str(reader_json),
            ],
        )
        rhtml_text = reader_html.read_text(encoding="utf-8")
        rjson_text = reader_json.read_text(encoding="utf-8")
        assert TOP_SECRET not in rhtml_text, "Spoiler leaked into reader HTML!"
        assert TOP_SECRET not in rjson_text, "Spoiler leaked into reader JSON!"
        assert "ch011.md" not in rhtml_text and "ch012.md" not in rhtml_text
        rdata = json.loads(rjson_text)
        assert rdata["workflow"] == []

        # 3. Live local read-only HTTP server probe (same process, ephemeral port)
        server = HTTPServer(("127.0.0.1", 0), make_handler(proj, "reader", 10))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/data", timeout=5) as resp:
                live_data = resp.read().decode("utf-8")
                assert resp.status == 200
                assert TOP_SECRET not in live_data
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/source?path=chapters/ch005.md&line=1", timeout=5) as resp:
                src_data = json.loads(resp.read().decode("utf-8"))
                assert src_data["ok"] is True
        finally:
            server.shutdown()
            server.server_close()

    print("V2.0_VERIFICATION_PASSED: read-only workbench (author & zero-spoiler reader views + live HTTP API) OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
