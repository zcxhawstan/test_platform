"""UI验证：计划页筛选表单 + 测试类型展示"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"
OUT = "C:/MyProject/test_platform/.claude/"


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        console_errors = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

        page.goto(f"{BASE}/login", wait_until="networkidle")
        page.fill('input[type="text"]', "admin")
        page.fill('input[type="password"]', "Admin@2026")
        page.click('button:has-text("登录")')
        page.wait_for_url("**/dashboard", timeout=10000)

        page.goto(f"{BASE}/testplans", wait_until="networkidle")
        page.wait_for_timeout(1200)
        body = page.inner_text("body")
        print("筛选表单存在:", "计划名称" in body and "测试类型" in body and "关联版本" in body)
        print("查询/重置按钮:", "查询" in body and "重置" in body)
        print("列表计划类型列:", "计划类型" in body)
        page.screenshot(path=OUT + "shot_plan_filter.png")

        # 展开测试类型下拉看选项
        page.click('.filter-form .el-select')
        page.wait_for_timeout(400)
        body = page.inner_text("body")
        print("类型选项(手动/自动化/混合):",
              "手动测试" in body and "自动化测试" in body and "手动+自动化" in body)
        page.keyboard.press("Escape")

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
