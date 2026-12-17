"""UI验证：计划创建对话框测试类型单选 + 列表类型列"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"
OUT = "C:/MyProject/test_platform/.claude/"


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(f"{BASE}/login", wait_until="networkidle")
        page.fill('input[type="text"]', "admin")
        page.fill('input[type="password"]', "Admin@2026")
        page.click('button:has-text("登录")')
        page.wait_for_url("**/dashboard", timeout=10000)

        page.goto(f"{BASE}/testplans", wait_until="networkidle")
        page.wait_for_timeout(1200)
        body = page.inner_text("body")
        print("列表有计划类型列:", "计划类型" in body)
        print("列表有用例构成列:", "用例构成" in body)

        # 打开新增对话框
        page.click('button:has-text("新增计划")')
        page.wait_for_timeout(600)
        body = page.inner_text("body")
        print("创建对话框有测试类型:", "测试类型" in body)
        print("三个选项:", all(x in body for x in ["手动测试", "自动化测试", "手动+自动化"]))
        page.screenshot(path=OUT + "shot_plan_mode.png")
        page.keyboard.press("Escape")
        browser.close()


run()
