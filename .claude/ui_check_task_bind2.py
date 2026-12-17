"""UI验证修订版：任务表格按钮可能是图标形式而非文字按钮"""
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

        page.goto(f"{BASE}/automation/tasks", wait_until="networkidle")
        page.wait_for_timeout(2000)  # 等列表数据渲染

        # 看表格行与可点元素
        rows = page.locator('.el-table__row')
        print("表格行数:", rows.count())
        btns = page.locator('.el-table__row button')
        print("行内按钮数:", btns.count())
        if btns.count():
            print("第一个按钮文本:", repr(btns.first.inner_text()))
            # 点第一个按钮（可能是执行），编辑可能靠后
            for i in range(min(btns.count(), 8)):
                t = btns.nth(i).inner_text()
                if '编辑' in t:
                    btns.nth(i).click()
                    print("点击了编辑按钮(第%d个)" % i)
                    break
            else:
                # 试 el-dropdown（更多操作）
                page.locator('.el-table__row .el-dropdown').first.click()
                page.wait_for_timeout(500)
                item = page.locator('.el-dropdown-menu__item:has-text("编辑")')
                if item.count():
                    item.first.click()
                    print("通过下拉菜单点了编辑")
        page.wait_for_timeout(800)
        body = page.inner_text("body")
        print("对话框已打开:", "任务名称" in body and "Git仓库地址" in body)
        print("CI触发区块:", "CI 自动触发" in body)
        print("Webhook绑定字段:", "Webhook配置" in body)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_task_bind_final.png")

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
