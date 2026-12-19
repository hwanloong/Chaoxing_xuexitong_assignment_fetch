"""List unsubmitted assignments from currently open Chaoxing courses.

Install: python -m pip install playwright
         Microsoft Edge must be installed
Run:     python chaoxing_homework.py
"""

import re
import sys
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


HOME = "https://i.chaoxing.com/"
PENDING = re.compile(r"待提交|未提交|未完成|待完成|待做|未做|To be Submitted|Uncompleted", re.I)


def get_courses(page):
    frame = page.frame_locator("#frame_content")
    links = frame.locator("h3 a[href*='stucoursemiddle']")
    links.first.wait_for(timeout=120_000)
    courses = []
    seen = set()
    for link in links.all():
        href = link.get_attribute("href")
        if not href or href in seen:
            continue
        # The site groups closed courses under this container.
        closed = link.evaluate("el => !!el.closest('#isState, .isState')")
        if closed:
            continue
        seen.add(href)
        name = link.locator("[title]").first.get_attribute("title") if link.locator("[title]").count() else link.inner_text()
        courses.append((name.replace("Pin", "").strip(), href))
    return courses


def get_homework(page, url):
    page.goto(url, wait_until="domcontentloaded", timeout=45_000)
    page.get_by_role("link", name="作业", exact=True).click(timeout=30_000)
    frame = page.frame_locator("#frame_content-zy")
    frame.locator("#workFocus").wait_for(state="attached", timeout=30_000)
    # Read the full list: the site's filter may update asynchronously.
    page.wait_for_timeout(1000)
    results = []
    seen_pages = set()
    for _ in range(100):
        rows = frame.locator("li[role='link']:has(p.status)")
        if not rows.count():
            body = frame.locator("body").inner_text()
            if not re.search(r"No assignment yet|暂无作业|没有作业", body, re.I):
                raise RuntimeError("无法确认作业列表是否加载完成，请到网页核对")
        found = []
        for row in rows.all():
            text = row.inner_text().strip()
            if PENDING.search(text):
                found.append(" | ".join(line.strip() for line in text.splitlines() if line.strip()))
        signature = tuple(found)
        if signature in seen_pages:
            break
        seen_pages.add(signature)
        results.extend(found)
        # Do not claim complete coverage when the site exposes pagination.
        next_button = frame.get_by_text(re.compile(r"^(下一页|Next|>)$", re.I), exact=True)
        if not next_button.count() or not next_button.first.is_visible() or not next_button.first.is_enabled():
            if frame.get_by_text("2", exact=True).count():
                print("  注意：检测到数字分页，请在网页核对其他页。", file=sys.stderr)
            break
        next_button.first.click()
        page.wait_for_timeout(800)
    return results


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=False)
        context = browser.new_context()
        home = context.new_page()
        home.goto(HOME, wait_until="domcontentloaded")
        input("请在打开的浏览器中登录，进入课程列表后按回车继续：")
        try:
            courses = get_courses(home)
        except PlaywrightTimeoutError:
            print("未找到课程列表，请确认已登录且已打开课程页面。", file=sys.stderr)
            return 1
        if not courses:
            print("没有找到课程，页面可能已发生变化。", file=sys.stderr)
            return 1
        print(f"找到 {len(courses)} 门课程。\n")
        failures = []
        worker = context.new_page()
        for name, url in courses:
            print(f"【{name}】")
            try:
                items = get_homework(worker, url)
                print("\n".join(f"  - {item}" for item in items) if items else "  未发现待提交作业")
            except Exception as exc:
                failures.append(name)
                print(f"  读取失败：{exc}")
            print()
        browser.close()
        if failures:
            print("以下课程未能检查：" + "、".join(failures), file=sys.stderr)
            return 1
        return 0


if __name__ == "__main__":
    sys.exit(main())
