"""只读检索用户指定的论文讨论样例库。"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


READING_TAGS = ("文献阅读与翻译", "文献阅读或研究问答")
PAGE_SIZE = 12
PREVIEW_LENGTH = 320


def catalog(db, title):
    if title is None:
        rows = db.execute(
            """
            SELECT c.conversation_id, c.title, c.is_excerpt FROM conversations AS c
            WHERE EXISTS (
                SELECT 1 FROM conversation_tags AS t
                WHERE t.conversation_id = c.conversation_id AND t.tag IN (?, ?)
            )
            ORDER BY c.title, c.conversation_id
            """,
            READING_TAGS,
        )
    else:
        if not title.strip():
            raise ValueError("请为 --title 提供有内容的标题片段。")
        rows = db.execute(
            """
            SELECT conversation_id, title, is_excerpt FROM conversations
            WHERE instr(lower(title), lower(?)) > 0
            ORDER BY title, conversation_id
            """,
            (title,),
        )
    return {"conversations": [
        {"id": row["conversation_id"], "title": row["title"], "is_excerpt": bool(row["is_excerpt"])}
        for row in rows
    ]}


def turns(db, conversation_id, after):
    if not db.execute(
        "SELECT 1 FROM conversations WHERE conversation_id = ?", (conversation_id,)
    ).fetchone():
        raise ValueError("没有找到这个会话。请从 catalog 输出中复制 id。")
    rows = db.execute(
        """
        SELECT id, source_order, substr(content, 1, ?) AS preview
        FROM messages
        WHERE conversation_id = ? AND role = 'USER' AND is_current_branch = 1
          AND source_order > ?
        ORDER BY source_order
        LIMIT ?
        """,
        (PREVIEW_LENGTH + 1, conversation_id, after, PAGE_SIZE + 1),
    ).fetchall()
    page = [dict(row) for row in rows[:PAGE_SIZE]]
    for turn in page:
        if len(turn["preview"]) > PREVIEW_LENGTH:
            turn["preview"] = turn["preview"][:PREVIEW_LENGTH - 1] + "…"
    next_after = page[-1]["source_order"] if len(rows) > PAGE_SIZE else None
    return {"conversation_id": conversation_id, "turns": page, "next_after": next_after}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path, help="讨论数据库文件路径")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("catalog", help="列出阅读类会话")
    listing.add_argument("--title", help="按标题字面片段搜索所有标签下的会话")
    reading = commands.add_parser("turns", help="分页查看当前分支的读者提问")
    reading.add_argument("conversation_id")
    reading.add_argument("--after", type=int, default=-1, help="仅查看该 source_order 之后的提问")
    args = parser.parse_args()
    try:
        path = args.db.resolve()
        if not path.is_file():
            raise ValueError(f"找不到数据库文件：{path}")
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            if args.command == "catalog":
                result = catalog(db, args.title)
            else:
                result = turns(db, args.conversation_id, args.after)
    except (OSError, ValueError, OverflowError, sqlite3.Error) as error:
        parser.exit(1, f"无法读取讨论样例，请检查数据库路径、表结构与查询参数。{error}\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
