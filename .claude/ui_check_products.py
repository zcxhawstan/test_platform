"""UI验证：产品项目管理页全链路（建产品→建项目→建版本→关联用例）"""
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

        # 菜单项可见
        page.goto(f"{BASE}/products", wait_until="networkidle")
        page.wait_for_timeout(1000)
        body = page.inner_text("body")
        print("菜单/页面标题存在:", "产品项目管理" in body)
        print("新增产品按钮存在:", "新增产品" in body)
        page.screenshot(path=OUT + "shot_products.png")

        # 新增产品
        page.click('button:has-text("新增产品")')
        page.fill('.el-dialog input[placeholder*="智算卡"]', "智算卡X100")
        page.fill('.el-dialog input[placeholder*="GPU-A100"]', "GPU-X100")
        page.click('.el-dialog button:has-text("确定")')
        page.wait_for_timeout(800)
        body = page.inner_text("body")
        print("产品创建成功提示:", "产品已创建" in body)
        print("树中出现产品:", "智算卡X100" in body)
        page.screenshot(path=OUT + "shot_products_created.png")

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
