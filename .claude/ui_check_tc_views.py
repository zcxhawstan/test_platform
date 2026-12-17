"""UI验证：测试用例页侧边栏基线/版本双视图"""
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

        page.goto(f"{BASE}/testcases", wait_until="networkidle")
        page.wait_for_timeout(1500)
        body = page.inner_text("body")
        print("左侧树存在:", "用例视图" in body)
        print("基线用例节点:", "基线用例" in body)
        # 用户的产品AGIC/A510/v1.0应出现在侧边栏
        print("版本节点(AGIC/v1.0):", "AGIC" in body and "v1.0" in body)
        print("基线工具按钮:", "下载导入模板" in body and "新增用例" in body)
        page.screenshot(path=OUT + "shot_tc_baseline_view.png")

        # 切到版本视图（点击v1.0节点）
        tree_node = page.locator('.el-tree-node__content:has-text("v1.0")')
        if tree_node.count():
            tree_node.first.click()
            page.wait_for_timeout(1200)
            body = page.inner_text("body")
            print("版本视图标题:", "版本用例 -" in body)
            print("版本视图按钮(从基线导入/新建/同步):",
                  "从基线导入用例" in body and "从其他版本同步" in body)
            print("版本提示条(基线统计):", "基线" in body and "未执行" in body)
            page.screenshot(path=OUT + "shot_tc_version_view.png")
        else:
            print("未找到v1.0版本节点，跳过版本视图验证")

        if console_errors:
            print("控制台错误:", console_errors[:3])
        else:
            print("控制台无错误")
        browser.close()


run()
