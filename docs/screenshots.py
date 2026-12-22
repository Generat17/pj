"""Снимки запущенного локального Streamlit для README."""
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
readme = root / "README.md"
marker = "<!-- screenshots -->"
gallery = """![Демонстрационная панель мониторинга](docs/dashboard.png)

![Результаты проверки YAMNet на ESC-50](docs/research.png)"""

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": 1440, "height": 1450})
    page.set_default_timeout(60000)
    page.goto("http://localhost:8501")
    page.get_by_text("Отчёт HTML", exact=True).wait_for()
    page.locator(".vega-embed canvas, .vega-embed svg").first.wait_for()
    page.screenshot(path=root / "docs/dashboard.png", animations="disabled")
    page.get_by_text("Исследование", exact=True).click()
    page.get_by_text("Скачать решения CSV", exact=True).wait_for()
    page.get_by_text("95,12%", exact=True).wait_for()
    page.screenshot(path=root / "docs/research.png", animations="disabled")
    browser.close()

content = readme.read_text(encoding="utf-8-sig")
if marker in content:
    readme.write_text(content.replace(marker, gallery), encoding="utf-8")
