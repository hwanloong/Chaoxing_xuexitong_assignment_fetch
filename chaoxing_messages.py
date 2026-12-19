"""Export messages visible in Chaoxing's web chat; see README limitations below.

Requires: python -m pip install playwright
Run: python -X utf8 chaoxing_messages.py
The export may mark conversations as read. It does not send messages.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto("https://i.chaoxing.com/", wait_until="domcontentloaded")
        input("请登录学习通并进入个人空间，然后在此处按回车：")
        page.locator("#first1167408").click(timeout=30000)
        chat = page.frame_locator("#frame_content")
        chat.locator(".conversation-list").wait_for(timeout=30000)
        page.wait_for_timeout(3000)
        names = chat.locator(".conversation-item .name").all_text_contents()
        result = {"exported_at": datetime.now().astimezone().isoformat(),
                  "scope": "网页聊天会话；历史完整性未验证，不含收件箱和附件文件", "conversations": []}
        for name in names:
            print(f"正在读取：{name}", flush=True)
            item = {"name": name, "messages": [], "warning": None}
            result["conversations"].append(item)
            try:
                matches = chat.locator(".conversation-item").filter(has=chat.locator(".name").get_by_text(name, exact=True))
                if matches.count() != 1:
                    raise RuntimeError("会话名称不唯一，无法安全区分")
                matches.click()
                area = chat.locator(".message-area")
                area.wait_for(timeout=30000)
                page.wait_for_timeout(1500)
                collected = {}
                unchanged = 0
                for _ in range(200):
                    snapshot = area.evaluate("""area => {
                        let time = '';
                        return Array.from(area.children).flatMap(el => {
                          if (el.classList.contains('time-stamp')) { time = el.innerText; return []; }
                          if (!el.classList.contains('message-row')) return [];
                          const content = el.querySelector('.bubble');
                          const cards = [...el.querySelectorAll('attachment-item')].map(x =>
                            x.shadowRoot ? x.shadowRoot.querySelector('.attach-item')?.innerText || '' : '');
                          return [{id: el.getAttribute('data-msg-id'), time,
                            sender: el.querySelector('.sender-name')?.innerText || '',
                            text: content?.innerText || '', cards,
                            media: [...el.querySelectorAll('.bubble img, .bubble video, .bubble audio')].map(x => ({type:x.tagName, url:x.getAttribute('src')}))}];
                        });
                    }""")
                    before = len(collected)
                    for message in snapshot:
                        if message["id"]:
                            collected[message["id"]] = message
                    unchanged = unchanged + 1 if before == len(collected) else 0
                    if unchanged >= 3:
                        break
                    area.evaluate("el => { el.scrollTop = 0; el.dispatchEvent(new Event('scroll')); }")
                    page.wait_for_timeout(1200)
                item["messages"] = list(collected.values())
                item["warning"] = "网页未提供可验证的历史结束标记，不能保证完整；附件仅记录页面可见信息。"
                print(f"  读取 {len(collected)} 条，历史完整性未确认。", flush=True)
            except Exception as exc:
                item["warning"] = str(exc)
                print(f"  读取失败：{exc}", file=sys.stderr, flush=True)
        dest = Path.cwd() / ("chaoxing_messages_" + datetime.now().strftime("%Y%m%d_%H%M%S") + ".json")
        dest.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已保存：{dest}")
        print("收件箱通知及附件文件未导出；不能保证全部历史消息均已读取。")
        browser.close()


if __name__ == "__main__":
    main()
