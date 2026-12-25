"""Standalone panel rendering smoke checks; HA backend/selectors are stubbed."""

from pathlib import Path
import os
import json
from playwright.sync_api import sync_playwright

PANEL = Path(__file__).parents[1] / "custom_components/away_control/panel.js"
version = json.loads((PANEL.parent / "manifest.json").read_text())["version"]
tag = "away-control-panel-" + version.replace(".", "-")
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
        page.evaluate("""() => {
          customElements.define('away-control-panel', class extends HTMLElement {});
        }""")
        page.route(
            "**/away_control/*/panel.js",
            lambda route: route.fulfill(
                path=str(PANEL),
                content_type="text/javascript",
                headers={"Access-Control-Allow-Origin": "*"},
            ),
        )
        page.add_script_tag(
            type="module",
            url=f"https://away-control.test/away_control/{version}/panel.js",
        )
        page.evaluate(
            """tag => {
          const panel = document.createElement(tag);
          document.querySelector("away-control-panel").replaceWith(panel);
          window.panel = panel;
        }""",
            tag,
        )
        page.set_default_timeout(4000)
        page.evaluate("""() => {
          window.calls=[];
          const panel=window.panel;
          window.panel=panel;
          let data={profiles:[],dry_run:true,revision:0,status:{},activity:[],simulation:{}};
          panel.hass={language:'de',areas:{kitchen:{name:'Küche'}},
            states:Object.fromEntries(Object.entries({'person.a':'Alex','device_tracker.guest':'Besuch','binary_sensor.a':'Bewegung','input_boolean.guest':'Gäste','light.kitchen':'Decke','light.table':'Tisch','group.room':'Küchenlichter'}).map(([id,friendly_name])=>[id,{attributes:{friendly_name}}])),
            connection:{subscribeMessage:async callback=>{window.receive=callback;return ()=>{}}},
            callWS:async(msg)=>{
              calls.push(structuredClone(msg));
              if(msg.type==='away_control/targets'){
               if(!msg.selection.all_lights&&!msg.selection.area_id?.includes('kitchen')&&!msg.selection.entity_id?.includes('group.room'))throw Error('empty');
               return ['light.kitchen','light.table']
              }
              if(msg.type==='away_control/save')data={...data,revision:data.revision+1,profiles:msg.profiles};
              return structuredClone(data);
            }};
        }""")

        def click(name):
            page.get_by_role("button", name=name, exact=True).click()

        def fit():
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not failures, failures

        page.get_by_role("heading", name="Was möchtest du einrichten?").wait_for()
        page.wait_for_function(
            "panel.shadowRoot.querySelector('img.header-logo')?.naturalWidth === 256"
        )
        assert page.get_by_text("v" + version).is_visible()
        page.evaluate("window.receive({version:'99.0.0'})")
        assert page.get_by_text("Seite neu laden", exact=True).is_visible()
        assert not page.locator("[data-save]").count()
        page.evaluate("v=>{panel.data.version=v; panel.render()}", version)
        assert not page.get_by_text("Blueprint", exact=False).count()
        if width == 390:
            page.evaluate(
                "window.menuOpened=false;document.addEventListener('hass-toggle-menu',()=>window.menuOpened=true)"
            )
            click("HA-Menü")
            assert page.evaluate("window.menuOpened")
        click("Überspringen")
        assert not page.evaluate("calls.some(x=>x.type==='away_control/save')")
        click("Assistent")
        page.get_by_label("Name", exact=True).fill("Wohnung")
        click("Weiter")
        page.get_by_label("Personen und Tracker").select_option("person.a")
        page.get_by_label("Anwesenheitssensoren").select_option("binary_sensor.a")
        fit()
        click("Weiter")
        page.get_by_label("Gäste- oder Schlafmodus").select_option(
            "input_boolean.guest"
        )
        page.get_by_label("Gäste-Tracker").select_option("device_tracker.guest")
        click("Zurück")
        assert page.get_by_label("Personen und Tracker").input_value() == "person.a"
        click("Weiter")
        click("Weiter")
        click("Alle Lichter aus")
        page.get_by_text("Decke, Tisch").wait_for()
        click("Abbrechen")
        click("Aktion hinzufügen")
        page.get_by_label("Bereiche auswählen").select_option("kitchen")
        page.get_by_label("Einzelne Entitäten oder Gruppen").select_option("group.room")
        click("Weiter")
        assert page.get_by_text("Übernimm zuerst", exact=False).is_visible()
        click("Ziele prüfen")
        fit()
        click("Auswahl übernehmen")
        click("Weiter")
        page.get_by_label("Bei Rückkehr wiederherstellen", exact=False).check()
        click("Weiter")
        assert page.get_by_text("Wohnung · Haushalt").is_visible()
        fit()
        if os.environ.get("AWAY_SCREEN"):
            page.screenshot(path=f"/tmp/review{width}.png", full_page=True)
        click("Deaktiviert speichern")
        page.get_by_role("heading", name="Wohnung").wait_for()
        profile = page.evaluate(
            "calls.find(x=>x.type==='away_control/save').profiles[0]"
        )
        assert profile["enabled"] is False
        assert profile["guests"] == ["device_tracker.guest"] and profile["guards"] == [
            "input_boolean.guest"
        ]
        assert profile["away_actions"] == [
            dict(
                entity_id=["light.kitchen", "light.table"],
                service="turn_off",
                conditions=[],
                restore=True,
                delay=0,
            )
        ]
        assert page.evaluate(
            "calls.find(x=>x.type==='away_control/targets'&&x.selection.area_id)?.selection.entity_id[0]==='group.room'"
        )
        if os.environ.get("AWAY_SCREEN"):
            page.screenshot(path=f"/tmp/editor{width}.png", full_page=True)
        for tab in [
            "Urlaub",
            "Simulation",
            "Aktivität",
            "Einstellungen",
            "Übersicht",
            "Profile",
        ]:
            page.locator("nav").get_by_role("button", name=tab, exact=True).click()
            fit()
        click("Manuell")
        page.get_by_label("Name", exact=True).fill("Test <img>")
        page.get_by_label("Profil auswählen").select_option(label="Wohnung")
        assert page.get_by_label("Name", exact=True).input_value() == "Wohnung"
        page.evaluate("""() => {
          customElements.define('ha-selector',class extends HTMLElement{set label(x){this.textContent=x}});
          panel.render();
        }""")
        assert page.get_by_text("Anwesenheitssensoren", exact=True).count() == 1
        page.get_by_text("Bei Abwesenheit · 1", exact=True).click()
        page.get_by_text("Weitere Aktionen im HA-Editor").first.click()
        page.evaluate("""() => {
         const picker=[...panel.shadowRoot.querySelectorAll('ha-selector')].find(x=>x.selector.action);
         picker.dispatchEvent(new CustomEvent('value-changed',{detail:{value:[{action:'light.turn_off',target:{area_id:['kitchen']}}]}}));
        }""")
        assert page.evaluate("""() => {
          const picker=[...panel.shadowRoot.querySelectorAll('ha-selector')].find(x=>x.selector.action);
          return picker.value[0].target.area_id[0]==='kitchen'&&picker.narrow===(innerWidth<=600);
        }""")
        click("Aktionen prüfen")
        click("Aktionen übernehmen")
        assert page.evaluate("panel.data.profiles[0].away_actions.length===2")
        assert page.evaluate("panel.data.profiles[0].away_actions[0].restore")
        fit()
        click("Aktion hinzufügen")
        assert page.evaluate("""() => {
         const pickers=[...panel.shadowRoot.querySelectorAll('.form ha-selector')];
         const area=pickers.find(x=>x.selector.area);
         const entities=pickers.find(x=>x.selector.entity);
         area.dispatchEvent(new CustomEvent('value-changed',{detail:{value:['kitchen']}}));
         entities.dispatchEvent(new CustomEvent('value-changed',{detail:{value:['group.room']}}));
         return area.value[0]==='kitchen'&&entities.value[0]==='group.room'
        }""")
        click("Ziele prüfen")
        click("Auswahl übernehmen")
        assert page.evaluate("panel.data.profiles[0].away_actions.length===3")
        page.close()
    browser.close()
print(
    "Wizard skip, setup, fixed targets, native selector events and profile editing passed."
)
