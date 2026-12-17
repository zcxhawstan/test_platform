"""UI验证：Webhook管理页全链路（Playwright无头浏览器）"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"


def run():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        console_errors = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

        # 登录
        page.goto(f"{BASE}/login", wait_until="networkidle")
        page.fill('input[type="text"]', "admin")
        page.fill('input[type="password"]', "Admin@2026")
        page.click('button:has-text("登录")')
        page.wait_for_url("**/dashboard", timeout=10000)

        # 打开 Webhook 配置页
        page.goto(f"{BASE}/automation/webhooks", wait_until="networkidle")
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_webhooks.png")
        print("页面标题元素:", page.inner_text(".card-header")[:60])
        print("菜单项存在:", "Webhook配置" in page.inner_text("body"))
        print("指引URL显示:", "/api/automation/webhooks/git/" in page.inner_text("body"))

        # 打开新增对话框
        page.click('button:has-text("新增配置")')
        page.wait_for_timeout(500)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_webhook_dialog.png")
        body_text = page.inner_text("body")
        print("表单字段存在:", all(x in body_text for x in ["配置名称", "仓库平台", "仓库地址", "签名密钥", "分支过滤"]))
        print("Gitea选项存在:", "Gitea" in body_text)

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
