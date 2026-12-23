"""Standalone panel rendering smoke checks; HA backend/selectors are stubbed."""

from pathlib import Path
import os
from playwright.sync_api import sync_playwright

PANEL = Path(__file__).parents[1] / "custom_components/away_control/panel.js"
with sync_playwright() as p:
    browser = p.chromium.launch(
        headless=True,
        executable_path=os.environ.get("CHROMIUM_EXECUTABLE"),
        args=["--no-sandbox"],
    )
    for width, scheme in [(1200, "light"), (390, "dark")]:
        page = browser.new_page(
            viewport={"width": width, "height": 900}, color_scheme=scheme
        )
        failures = []
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.set_content(
            """<style>body{margin:0;--primary-color:#0087a5;--primary-background-color:#eee;--card-background-color:#fff;--primary-text-color:#151515;--secondary-text-color:#444;--divider-color:#bbb;--secondary-background-color:#eee}@media(prefers-color-scheme:dark){body{--primary-background-color:#111;--card-background-color:#222;--primary-text-color:#fafafa;--secondary-text-color:#ddd;--divider-color:#666;--secondary-background-color:#333}}</style><away-control-panel></away-control-panel>"""
        )
        page.add_script_tag(path=str(PANEL))
        page.evaluate(
            """() => {document.querySelector('away-control-panel').hass={language:'de',states:{'person.a':{attributes:{friendly_name:'Test Person'}}},callWS:async()=>({profiles:[{id:'one',name:'Wohnung',scope:'household',people:['person.a']}],dry_run:true,revision:0,status:{one:{mode:'home',reason:'occupied'}},activity:[],simulation:{}})};}"""
        )
        page.get_by_role("heading", name="Wohnung").wait_for()
        for tab in [
            "Profile",
            "Anwesenheit",
            "Urlaub",
            "Simulation",
            "Aktivität",
            "Einstellungen",
            "Übersicht",
        ]:
            page.get_by_role("button", name=tab, exact=True).click()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), (width, tab)
        page.get_by_role("button", name="Profile", exact=True).focus()
        page.keyboard.press("Enter")
        page.get_by_role("button", name="Profil hinzufügen").click()
        page.get_by_label("Name", exact=True).last.fill("Test <img>")
        assert page.get_by_label("Name", exact=True).last.input_value() == "Test <img>"
        assert not failures, failures
        page.close()
    browser.close()
print(
    "Panel standalone desktop/light and mobile/dark navigation, input and keyboard smoke passed."
)
