#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""学习通（超星）收件箱 —— 用 cookie 登录，不需要账号密码，自动翻页拉全部。

用法（Alpine / Linux 终端）：
  python3 xxt_inbox.py                            # 看收件箱列表（自动翻页，全部）
  python3 xxt_inbox.py --unread                   # 只看未读
  python3 xxt_inbox.py --content 3                # 看第 3 条的正文
  python3 xxt_inbox.py --pages 1                  # 只拉第一页
  python3 xxt_inbox.py --json > inbox.json        # 存原始 JSON

cookie 文件是从浏览器导出的 Netscape 格式 cookies.txt（--cookie 默认 /shared/cookies.txt）。
"""

import argparse
import json
import re
import urllib.error
import urllib.parse
import urllib.request

API = "https://notice.chaoxing.com/pc/notice/getNoticeList"
REFERER = "https://notice.chaoxing.com/pc/notice/myNotice"
UA = ("Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")


def load_cookie(path):
    """解析 Netscape 格式 cookies.txt，拼成 Cookie 请求头。"""
    pairs = []
    try:
        fh = open(path, encoding="utf-8", errors="ignore")
    except FileNotFoundError:
        raise SystemExit(f"找不到 cookie 文件: {path}")
    with fh:
        for line in fh:
            line = line.rstrip("\r\n")
            if line.startswith("#HttpOnly_"):
                line = line[len("#HttpOnly_"):]
            if not line or line.startswith("#"):
                continue
            p = line.split("\t")
            if len(p) >= 7:
                pairs.append(f"{p[5]}={p[6]}")
    if not pairs:
        raise SystemExit(f"cookie 文件 {path} 里没有可用的 cookie（需要 Netscape 格式）")
    return "; ".join(pairs)


def post_api(cookie, payload=None):
    """POST 表单（urlencoded）到收件箱接口，返回解析后的 JSON。"""
    data = urllib.parse.urlencode(payload or {}).encode("utf-8")
    req = urllib.request.Request(API, data=data, headers={
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "Cookie": cookie,
        "User-Agent": UA,
        "Referer": REFERER,
        "X-Requested-With": "XMLHttpRequest",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read().decode("utf-8", "replace")
            final_url = r.geturl()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"请求失败: HTTP {e.code} {e.reason}")
    except urllib.error.URLError as e:
        raise SystemExit(f"网络错误: {e.reason}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        if "passport2" in final_url or "用户登录" in raw:
            raise SystemExit("cookie 已过期：服务器跳到了登录页，请在浏览器重新登录后导出 cookies.txt")
        raise SystemExit(f"返回不是 JSON：{raw[:120]!r}")


def fetch_all(cookie, max_pages=0):
    """按 lastValue 游标循环翻页，直到 lastPage=1 / 空列表 / 没有新数据。"""
    items, seen, tops = [], set(), []
    last, page = "", 0
    while True:
        payload = {"lastValue": last} if last else {}
        resp = post_api(cookie, payload)
        if not resp.get("status"):
            raise SystemExit("接口返回 status=false —— cookie 可能已过期，请重新登录后导出 cookies.txt")
        if page == 0:
            tops = resp.get("topNotices") or []
        n = resp.get("notices") or {}
        lst = n.get("list") or []
        fresh = 0
        for x in lst:
            k = x.get("idCode") or x.get("uuid")
            if k in seen:
                continue
            seen.add(k)
            items.append(x)
            fresh += 1
        page += 1
        if n.get("lastPage") or not lst or fresh == 0:
            break
        nxt = n.get("lastGetId") or ""
        if not nxt or nxt == last:
            break
        last = nxt
        if max_pages and page >= max_pages:
            break
    return items, tops, page


def merge_top(items, tops):
    """把置顶通知并进来（按 idCode 去重，同标题同时间的可能是不同课程的不同通知）。"""
    topcodes = {x.get("idCode") for x in tops}
    seen, merged = set(), []
    for x in tops + items:
        k = x.get("idCode") or x.get("uuid") or x.get("title")
        if k in seen:
            continue
        seen.add(k)
        if k in topcodes:
            x["top"] = 1
        merged.append(x)
    merged.sort(key=lambda x: (x.get("top") or 0, x.get("sendTime") or ""), reverse=True)
    return merged


def strip_html(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", str(s))
    s = s.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">")
    return re.sub(r"\s+", " ", s).strip()


def show_list(items, only_unread=False, limit=0):
    n = 0
    for x in items:
        if only_unread and str(x.get("isread")) == "1":
            continue
        n += 1
        if limit and n > limit:
            break
        flag = "★" if x.get("top") else " "
        unread = "未读" if str(x.get("isread")) != "1" else "已读"
        print(f"{n:>2}. {flag} {x.get('sendTime', '')}  [{unread}]  {x.get('title', '')}")
        print(f"      发件人: {x.get('createrName', '')}")
    if n == 0:
        print("（没有消息）")


def main():
    ap = argparse.ArgumentParser(description="学习通收件箱（cookie 登录，自动翻页）")
    ap.add_argument("--cookie", default="/shared/cookies.txt", help="cookies.txt 路径")
    ap.add_argument("--json", action="store_true", help="打印原始 JSON（每页一个对象）")
    ap.add_argument("--unread", action="store_true", help="只看未读")
    ap.add_argument("--content", type=int, metavar="N", help="打印第 N 条的正文")
    ap.add_argument("--limit", type=int, default=0, help="最多显示几条")
    ap.add_argument("--pages", type=int, default=0, help="最多翻几页（0=全部）")
    args = ap.parse_args()

    cookie = load_cookie(args.cookie)
    items, tops, pages = fetch_all(cookie, max_pages=args.pages)
    merged = merge_top(items, tops)

    if args.json:
        print(json.dumps({"count": len(merged), "pages": pages, "items": merged}, ensure_ascii=False, indent=2))
        return

    if args.content:
        if not (1 <= args.content <= len(merged)):
            raise SystemExit(f"序号超范围（共 {len(merged)} 条）")
        x = merged[args.content - 1]
        print(f"标题: {x.get('title', '')}")
        print(f"发件人: {x.get('createrName', '')}")
        print(f"时间: {x.get('sendTime', '')}")
        print("-" * 40)
        print(strip_html(x.get("content", "")))
        att = x.get("attachment") or ""
        if att and att != "[]":
            try:
                for a in json.loads(att):
                    w = (a.get("att_web") or {})
                    print(f"\n附件: {w.get('title', '')} -> {w.get('url', '')}")
            except Exception:
                pass
        return

    print(f"共 {len(merged)} 条（{pages} 页）")
    show_list(merged, only_unread=args.unread, limit=args.limit)


if __name__ == "__main__":
    main()
