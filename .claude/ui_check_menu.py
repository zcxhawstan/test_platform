"""验证菜单顺序：产品项目在用户管理之后"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(f"{BASE}/login", wait_until="networkidle")
    page.fill('input[type="text"]', "admin")
    page.fill('input[type="password"]', "Admin@2026")
    page.click('button:has-text("登录")')
    page.wait_for_url("**/dashboard", timeout=10000)
    page.wait_for_timeout(800)

    items = page.locator('.el-menu-item').all_inner_texts()
    items = [i.strip() for i in items]
    print("菜单顺序:", items)
    assert items.index("产品项目") == items.index("用户管理") + 1, "产品项目不在用户管理之后"
    print("验证通过：产品项目紧跟用户管理之后")
    browser.close()
