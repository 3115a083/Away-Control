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
            """<base href="https://away-control.test/"><style>body{margin:0;--primary-color:#0087a5;--primary-background-color:#eee;--card-background-color:#fff;--primary-text-color:#151515;--secondary-text-color:#444;--divider-color:#bbb;--secondary-background-color:#eee}@media(prefers-color-scheme:dark){body{--primary-background-color:#111;--card-background-color:#222;--primary-text-color:#fafafa;--secondary-text-color:#ddd;--divider-color:#666;--secondary-background-color:#333}}</style><away-control-panel></away-control-panel>"""
        )
        page.route(
            "**/away_control/*/*icon.png",
            lambda route: route.fulfill(
                path=str(PANEL.parent / "brand" / route.request.url.rsplit("/", 1)[-1]),
                content_type="image/png",
            ),
        )
        page.add_script_tag(path=str(PANEL))
        page.evaluate(
            """() => {
              const profile={id:'one',name:'Wohnung',scope:'household',people:['person.a']};
              const imported={id:'import_one', name:'Migriert',scope:'area',enabled:false,people:['person.a'],sensors:[],guards:[],guests:[],away_actions:[],home_actions:[],timed_actions:[],absence_delay:180,inactivity_delay:1200,evidence_policy:'all'};
              document.querySelector('away-control-panel').hass={language:'de',
                states:{'person.a':{attributes:{friendly_name:'Test Person'}},'automation.occupancy':{attributes:{id:'123',friendly_name:'Area Occupancy Manager'}}},
                callApi:async(method,path)=>{if(method!=='GET'||path!=='config/automation/config/123')throw Error('wrong endpoint');return {alias:'Migriert',use_blueprint:{path:'owner/area_occupancy_manager.yaml',input:{tracked_entities:['person.a']}}};},
                callWS:async(msg)=>msg.type==='away_control/import_preview'?{profile:imported,warnings:[{field:'occupancy_helper',reason:'native_replacement'}]}:{profiles:[profile],dry_run:true,revision:0,status:{one:{mode:'home',reason:'occupied'}},activity:[],simulation:{}}};
            }"""
        )
        page.get_by_role("heading", name="Wohnung").wait_for()
        assert page.get_by_text("v0.1.0-beta.2").is_visible()
        assert (
            page.get_by_role("button", name="Automatisch").get_attribute("aria-pressed")
            == "true"
        )
        assert page.get_by_text("Anwesenheit erkannt").is_visible()
        page.wait_for_function(
            "document.querySelector('away-control-panel').shadowRoot.querySelector('img.header-logo')?.naturalWidth === 256"
        )
        assert page.locator(".header-logo").count() == 1
        if width == 390:
            page.evaluate(
                "window.menuOpened=false;document.addEventListener('hass-toggle-menu',()=>window.menuOpened=true)"
            )
            page.get_by_role("button", name="HA-Menü").click()
            assert page.evaluate("window.menuOpened")

        for tab in [
            "Profile",
            "Anwesenheit",
            "Urlaub",
            "Simulation",
            "Aktivität",
            "Einstellungen",
            "Import",
            "Übersicht",
        ]:
            page.locator("nav").get_by_role("button", name=tab, exact=True).click()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= innerWidth"
            ), (width, tab)
        page.get_by_role("button", name="Blueprint importieren", exact=True).click()
        page.get_by_label("Bestehende Automation auswählen").select_option(
            "automation.occupancy"
        )
        page.get_by_role("button", name="Automation laden und prüfen").click()
        page.get_by_role("heading", name="Migriert").wait_for()
        assert page.get_by_text("occupancy_helper:", exact=False).is_visible()
        page.get_by_role("button", name="Als deaktiviertes Profil übernehmen").click()
        assert page.get_by_role("heading", name="Migriert").is_visible()
        assert page.get_by_label("Aktiv", exact=True).last.is_checked() is False
        page.get_by_role("button", name="Import", exact=True).click()
        page.get_by_label("Automation als YAML").fill(
            "use_blueprint: {path: area_occupancy_manager.yaml}"
        )
        page.get_by_role("button", name="Importvorschau prüfen").click()
        page.get_by_role("heading", name="Migriert").wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator("nav").get_by_role("button", name="Profile", exact=True).focus()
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
