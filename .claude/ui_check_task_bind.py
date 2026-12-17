"""UI验证：任务编辑对话框的Webhook绑定全链路（Playwright）"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"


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

        # 打开自动化任务页
        page.goto(f"{BASE}/automation/tasks", wait_until="networkidle")
        page.wait_for_timeout(1000)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_tasks.png")

        # 打开第一个任务的编辑对话框
        rows = page.locator('button:has-text("编辑")')
        count = rows.count()
        print("任务行数（编辑按钮）:", count)
        if count == 0:
            print("无任务可编辑，跳过编辑验证")
            browser.close()
            return
        rows.first.click()
        page.wait_for_timeout(800)

        body = page.inner_text("body")
        print("CI触发区块存在:", "CI 自动触发" in body)
        print("Webhook绑定字段存在:", "Webhook配置" in body)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_task_webhook_bind.png")

        # 展开多选下拉看配置选项
        page.click('.el-dialog .el-select:has-text("选择绑定")')
        page.wait_for_timeout(600)
        dropdown = page.inner_text("body")
        has_gitea = "Gitea" in dropdown or "gitea" in dropdown
        print("下拉含已有配置:", has_gitea)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_task_bind_dropdown.png")
        page.keyboard.press("Escape")

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
