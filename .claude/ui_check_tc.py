"""UI验证：测试用例页模板下载按钮 + 导入全链路"""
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

        page.goto(f"{BASE}/testcases", wait_until="networkidle")
        page.wait_for_timeout(1500)
        body = page.inner_text("body")
        print("模板下载按钮存在:", "下载导入模板" in body)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_tc_ui.png")

        # 下载模板（browser context 处理下载）
        with page.expect_download() as dl_info:
            page.click('button:has-text("下载导入模板")')
        download = dl_info.value
        download.save_as("C:/MyProject/test_platform/.claude/downloaded_template.xlsx")
        print("模板已下载:", download.suggested_filename)

        # 后端接口直接验证（浏览器内fetch拿状态码）
        code = page.evaluate("""async () => {
            const resp = await fetch('/api/testcases/import_template/', {method: 'GET'});
            return resp.status;
        }""")
        print("模板接口HTTP:", code)

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
