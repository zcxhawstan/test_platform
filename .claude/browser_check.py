"""用 Playwright 无头浏览器访问部署在 WSL 的测试平台并截图验证"""
from playwright.sync_api import sync_playwright

BASE = "http://localhost:8000"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 900})

    # 收集网络请求和控制台错误
    requests = []
    console_errors = []
    page.on("request", lambda r: requests.append(f"{r.method} {r.url}"))
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

    # 1. 访问首页
    page.goto(BASE, wait_until="networkidle", timeout=30000)
    page.screenshot(path="C:/MyProject/test_platform/.claude/shot_home.png")

    print("=== 首页加载 ===")
    print("title:", page.title())
    print("页面可见文本(前150字):", page.inner_text("body")[:150].replace("\n", " | "))
    print("请求数:", len(requests))
    print("失败请求:", [r for r in requests if "favicon" not in r][:5])

    # 2. 登录页
    page.goto(f"{BASE}/login", wait_until="networkidle", timeout=30000)
    page.screenshot(path="C:/MyProject/test_platform/.claude/shot_login.png")
    print("\n=== 登录页 ===")
    print("可见文本(前200字):", page.inner_text("body")[:200].replace("\n", " | "))

    # 3. 尝试真实登录
    try:
        page.fill('input[placeholder*="用户名"], input[type="text"]', "admin", timeout=5000)
        page.fill('input[type="password"]', "Admin@2026", timeout=5000)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_login_filled.png")
        page.click('button:has-text("登录")', timeout=5000)
        page.wait_for_url("**/dashboard", timeout=10000)
        page.wait_for_load_state("networkidle", timeout=15000)
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_dashboard.png")
        print("\n=== 登录成功，进入仪表盘 ===")
        print("URL:", page.url)
        print("页面文本(前200字):", page.inner_text("body")[:200].replace("\n", " | "))
        print("登录后请求数:", len([r for r in requests if "api" in r]))
        print("API请求:", [r for r in requests if "/api/" in r][:8])
    except Exception as e:
        print("\n=== 登录流程失败 ===")
        print(type(e).__name__, str(e)[:200])
        page.screenshot(path="C:/MyProject/test_platform/.claude/shot_login_fail.png")

    if console_errors:
        print("\n控制台错误:", console_errors[:5])
    else:
        print("\n控制台无错误")

    browser.close()
