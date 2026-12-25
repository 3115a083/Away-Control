/* No third-party frontend assets, HTML injection, telemetry or network access. */
const dict = {
  en: {
    overview: "Overview",
    profiles: "Profiles",
    presence: "Presence",
    vacation: "Vacation",
    simulation: "Simulation",
    activity: "Activity",
    settings: "Settings",
    add: "Add profile",
    save: "Save changes",
    reload: "Refresh",
    name: "Name",
    scope: "Scope",
    people: "People and trackers",
    sensors: "Presence sensors",
    guards: "Guest / sleep protection",
    guests: "Guest trackers",
    away: "Absence delay (s)",
    inactive: "Inactivity delay (s)",
    arrival: "Return delay (s)",
    enabled: "Enabled",
    dry: "Dry run (no device commands)",
    remove: "Remove profile",
    actions: "Actions",
    addAction: "Add action",
    target: "Device entity",
    service: "Operation",
    delay: "Delay (s)",
    restore: "Restore on return",
    home: "Home",
    unknown: "Unknown",
    vacant: "Away",
    calendar: "Vacation calendar",
    newPeriod: "Add period",
    start: "Start (ISO 8601 with offset)",
    end: "End (ISO 8601 with offset)",
    departure: "Wait for actual departure",
    early: "End on early return",
    method: "Method",
    lights: "Allowed lights",
    startMin: "Start minute (local)",
    endMin: "End minute (local)",
    duration: "Duration (s)",
    count: "Max events per day",
    saved: "Saved",
    error: "Error",
    none: "No profiles configured",
    policy: "Evidence policy",
    anyPerson: "Any person away (area only)",
    confirm: "Enable physical device actions?",
    noSim: "No simulation",
    manual: "Manual trigger",
    auto: "Automatic",
    endVacation: "End vacation",
    pending: "Pending",
    advanced: "Advanced state conditions (JSON)",
  },
  de: {
    overview: "Übersicht",
    profiles: "Profile",
    presence: "Anwesenheit",
    vacation: "Urlaub",
    simulation: "Simulation",
    activity: "Aktivität",
    settings: "Einstellungen",
    add: "Profil hinzufügen",
    save: "Änderungen speichern",
    reload: "Aktualisieren",
    name: "Name",
    scope: "Bereich",
    people: "Personen und Tracker",
    sensors: "Anwesenheitssensoren",
    guards: "Gäste- und Schlafschutz",
    guests: "Gäste-Tracker",
    away: "Abwesenheitsverzögerung (s)",
    inactive: "Inaktivitätsverzögerung (s)",
    arrival: "Rückkehrverzögerung (s)",
    enabled: "Aktiv",
    dry: "Testmodus (keine Gerätebefehle)",
    remove: "Profil entfernen",
    actions: "Aktionen",
    addAction: "Aktion hinzufügen",
    target: "Geräteentität",
    service: "Aktion",
    delay: "Verzögerung (s)",
    restore: "Bei Rückkehr wiederherstellen",
    home: "Zuhause",
    unknown: "Unbekannt",
    vacant: "Abwesend",
    calendar: "Urlaubskalender",
    newPeriod: "Zeitraum hinzufügen",
    start: "Beginn (ISO 8601 mit Zeitzone)",
    end: "Ende (ISO 8601 mit Zeitzone)",
    departure: "Tatsächliche Abreise abwarten",
    early: "Bei früher Rückkehr beenden",
    method: "Verfahren",
    lights: "Erlaubte Leuchten",
    startMin: "Startminute (Ortszeit)",
    endMin: "Endminute (Ortszeit)",
    duration: "Dauer (s)",
    count: "Max. Ereignisse pro Tag",
    saved: "Gespeichert",
    error: "Fehler",
    none: "Keine Profile eingerichtet",
    policy: "Nachweisregel",
    anyPerson: "Eine Person abwesend (nur Bereich)",
    confirm: "Physische Geräteaktionen aktivieren?",
    noSim: "Keine Simulation",
    manual: "Manueller Auslöser",
    auto: "Automatisch",
    endVacation: "Urlaub beenden",
    pending: "Ausstehend",
    advanced: "Erweiterte Zustandsbedingungen (JSON)",
  },
};
// The module URL comes from the installed manifest. Keep old tabs from
// reusing a previous, immutable custom element registration after an update.
const version = new URL(import.meta.url).pathname.split("/").at(-2);
const panelName = "away-control-panel-" + version.replaceAll(".", "-");
const operations = {
  light: ["turn_on", "turn_off"],
  switch: ["turn_on", "turn_off"],
  fan: ["turn_on", "turn_off"],
  input_boolean: ["turn_on", "turn_off"],
  media_player: ["turn_off", "media_pause"],
};
class AwayControlPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.tab = "overview";
    this.dirty = false;
    this.status = "";
    this.wizard = null;
    this.step = 0;
    this.initial = true;
  }
  set hass(value) {
    this._hass = value;
    if (!this.data && !this.loading) this.refresh();
    if (!this.unsubscribe && !this.subscribing && value?.connection) {
      this.subscribing = true;
      value.connection
        .subscribeMessage(
          (data) => {
            // A reconnect can happen on any tab, including during setup.
            if (this.data && data.version && data.version !== version) {
              if (this.data.version !== data.version) {
                this.data.version = data.version;
                this.render();
              }
              return;
            }
            if (!this.data || this.dirty || this.wizard || this.loading) return;
            if (this.tab === "overview" || this.tab === "activity") {
              this.data = data;
              this.render();
            }
          },
          { type: "away_control/subscribe" },
        )
        .then((unsub) => {
          this.subscribing = false;
          if (this.isConnected) this.unsubscribe = unsub;
          else unsub();
        })
        .catch(() => {
          this.subscribing = false;
        });
    }
  }
  set narrow(value) {
    this._narrow = value;
    const menu = this.shadowRoot.querySelector(".menu-button");
    if (menu) menu.classList.toggle("show", Boolean(value));
  }
  disconnectedCallback() {
    this.unsubscribe?.();
    this.unsubscribe = null;
  }
  get lang() {
    return this._hass?.language === "de" ? "de" : "en";
  }
  t(key) {
    return dict[this.lang][key] || key;
  }
  el(tag, text, parent) {
    const n = document.createElement(tag);
    if (text !== undefined) n.textContent = text;
    if (parent) parent.append(n);
    return n;
  }
  button(parent, text, fn, icon) {
    const n = this.el("button", undefined, parent);
    n.type = "button";
    if (icon) this.icon(n, icon);
    this.el("span", text, n);
    n.onclick = fn;
    return n;
  }
  icon(parent, name) {
    const n = this.el("ha-icon", undefined, parent);
    n.setAttribute("icon", "mdi:" + name);
    n.setAttribute("aria-hidden", "true");
    return n;
  }
  words(de, en) {
    return this.lang === "de" ? de : en;
  }
  group(parent, title, open = false) {
    const n = this.el("details", undefined, parent);
    n.className = "editor-group";
    n.open = open;
    this.el("summary", title, n);
    return n;
  }
  modeLabel(mode) {
    return this.t(
      {
        away: "vacant",
        home: "home",
        vacation: "vacation",
        unknown: "unknown",
      }[mode] || "unknown",
    );
  }
  reasonLabel(reason) {
    const names = {
      initializing: ["Wird geladen", "Initializing"],
      disabled: ["Profil deaktiviert", "Profile disabled"],
      occupied: ["Anwesenheit erkannt", "Presence detected"],
      unknown: ["Anwesenheit unklar", "Presence unknown"],
      missing_evidence: ["Nachweise fehlen", "Missing evidence"],
      away_conditions: [
        "Abwesenheitsbedingungen nicht erfüllt",
        "Away conditions not satisfied",
      ],
      absence_delay: ["Abwesenheitsverzögerung läuft", "Absence delay active"],
      external_arrival: [
        "Externe Ankunft erkannt",
        "External arrival detected",
      ],
      vacant: ["Keine Anwesenheit erkannt", "No presence detected"],
    };
    return (
      names[reason]?.[this.lang === "de" ? 0 : 1] ||
      reason ||
      this.words("Keine Statusmeldung", "No status message")
    );
  }
  scopeLabel(scope) {
    return (
      {
        household: this.words("Haushalt", "Household"),
        person: this.words("Person", "Person"),
        group: this.words("Gruppe", "Group"),
        area: this.words("Bereich", "Area"),
      }[scope] || scope
    );
  }
  makeProfile() {
    return {
      id:
        "profile_" +
        Array.from(crypto.getRandomValues(new Uint8Array(8)), (n) =>
          n.toString(16).padStart(2, "0"),
        ).join(""),
      name: this.words("Mein Zuhause", "My home"),
      scope: "household",
      people: [],
      sensors: [],
      guests: [],
      guards: [],
      enabled: false,
      away_actions: [],
      home_actions: [],
    };
  }
  get skipKey() {
    return "away_control.welcome." + (this._hass.user?.id || "local");
  }
  skipped() {
    try {
      return localStorage.getItem(this.skipKey) === "1";
    } catch {
      return false;
    }
  }
  startWizard() {
    if (this.dirty || this.data.profiles.length >= 32) return;
    this.wizard = this.makeProfile();
    this.step = 0;
    this.status = "";
    this.render();
  }
  skipWizard() {
    this.wizard = null;
    this.tab = "overview";
    this.status = "";
    this.dirty = false;
    try {
      localStorage.setItem(this.skipKey, "1");
    } catch {}
    this.render();
  }
  newProfile() {
    if (this.data.profiles.length >= 32) return;
    const profile = this.makeProfile();
    profile.name = this.words("Neues Profil", "New profile");
    this.data.profiles.push(profile);
    this.selected = profile.id;
    this.tab = "profiles";
    this.dirty = true;
    this.render();
  }
  help(box, de, en) {
    this.el("p", this.words(de, en), box).className = "hint";
  }
  nameOf(id) {
    return this._hass.states?.[id]?.attributes?.friendly_name || id;
  }
  names(ids) {
    return (
      (ids || []).map((id) => this.nameOf(id)).join(", ") ||
      this.words("Keine", "None")
    );
  }
  ids(a) {
    return Array.isArray(a.entity_id) ? a.entity_id : [a.entity_id];
  }
  operation(op) {
    return (
      {
        turn_off: this.words("Ausschalten", "Turn off"),
        turn_on: this.words("Einschalten", "Turn on"),
        media_pause: this.words("Pausieren", "Pause"),
      }[op] || op
    );
  }
  choices(parent, title, options, value, onChange, multiple = false) {
    const label = this.el("label", title, parent);
    const select = this.el("select", undefined, label);
    select.multiple = multiple;
    for (const [id, name] of options) {
      const opt = this.el("option", name, select);
      opt.value = id;
      opt.selected = multiple ? value.includes(id) : value === id;
    }
    select.onchange = () =>
      onChange(
        multiple
          ? [...select.selectedOptions].map((x) => x.value)
          : select.value,
      );
    return select;
  }
  entities(
    parent,
    o,
    k,
    title,
    domains,
    multiple = true,
    update = (v) => this.change(o, k, v),
  ) {
    const value = o[k] ?? (multiple ? [] : null);
    if (customElements.get("ha-selector")) {
      const picker = this.el("ha-selector", undefined, parent);
      picker.hass = this._hass;
      picker.narrow = this._narrow ?? matchMedia("(max-width: 600px)").matches;
      picker.required = false;
      picker.selector = {
        entity: { multiple, filter: domains.map((domain) => ({ domain })) },
      };
      picker.value = value ?? undefined;
      picker.label = title;
      picker.addEventListener("value-changed", (e) => {
        const next = e.detail.value || (multiple ? [] : null);
        picker.value = next ?? undefined;
        update(next);
      });
      return;
    }
    const available = Object.keys(this._hass.states || {}).filter((id) =>
      domains.includes(id.split(".")[0]),
    );
    const options = [
      ...new Set([
        ...available,
        ...(multiple ? value : [value]).filter(Boolean),
      ]),
    ]
      .sort()
      .map((id) => [id, this.nameOf(id)]);
    if (!multiple) options.unshift(["", this.words("Keine Auswahl", "None")]);
    this.choices(
      parent,
      title,
      options,
      value || "",
      (v) => update(v || null),
      multiple,
    );
  }
  areas(parent, update) {
    const title = this.words("Bereiche auswählen", "Select areas");
    if (customElements.get("ha-selector")) {
      const picker = this.el("ha-selector", undefined, parent);
      picker.hass = this._hass;
      picker.narrow = this._narrow ?? matchMedia("(max-width: 600px)").matches;
      picker.required = false;
      picker.selector = { area: { multiple: true } };
      picker.value = [];
      picker.label = title;
      picker.addEventListener("value-changed", (e) => {
        picker.value = e.detail.value || [];
        update(picker.value);
      });
      return;
    }
    this.choices(
      parent,
      title,
      Object.entries(this._hass.areas || {}).map(([id, a]) => [id, a.name]),
      [],
      update,
      true,
    );
  }
  setupButtons(parent) {
    const guided = this.button(
      parent,
      this.words("Assistent", "Setup assistant"),
      () => this.startWizard(),
      "creation",
    );
    guided.className = "primary";
    guided.disabled = this.dirty || this.data.profiles.length >= 32;
    guided.dataset.guide = "true";
    this.button(
      parent,
      this.words("Manuell", "Add manually"),
      () => this.newProfile(),
      "plus",
    ).disabled = this.data.profiles.length >= 32;
  }
  profileBasics(box, p) {
    this.field(box, p, "name", this.t("name")).maxLength = 80;
    const scope = this.select(
      box,
      p,
      "scope",
      this.words("Für wen gilt das Profil?", "Who is this profile for?"),
      ["household", "person", "group", "area"],
      "household",
    );
    const area = this.el("div", undefined, box);
    const refresh = () => {
      area.replaceChildren();
      if (scope.value === "area") {
        this.field(
          area,
          p,
          "any_person_away",
          this.t("anyPerson"),
          "checkbox",
          false,
        );
        this.help(
          area,
          "Nur für persönliche Räume. Aktive Sensoren und Gästeschutz haben weiterhin Vorrang.",
          "For personal rooms only. Active sensors and guest protection still take priority.",
        );
      }
    };
    scope.addEventListener("change", () => {
      if (scope.value !== "area") p.any_person_away = false;
      refresh();
    });
    refresh();
  }
  presenceFields(box, p) {
    this.help(
      box,
      "Wähle Personen oder Geräte, die das Zuhause verlassen. Für einen Raum reichen auch Belegungs- oder Bewegungssensoren.",
      "Choose people or devices that leave home. Room occupancy or motion sensors also work on their own.",
    );
    this.entities(box, p, "people", this.t("people"), [
      "person",
      "device_tracker",
    ]);
    this.entities(box, p, "sensors", this.t("sensors"), [
      "binary_sensor",
      "input_boolean",
    ]);
    this.help(
      box,
      "Ohne Auswahl bleibt die automatische Erkennung aus. Du kannst den Modus manuell setzen.",
      "Leave both empty for manual control.",
    );
  }
  guestFields(box, p) {
    this.help(
      box,
      "Ein aktiver Helfer oder Sensor schützt vor dem Abschalten, etwa bei Besuch oder während des Schlafens.",
      "An active helper or sensor prevents away actions during visits or sleep.",
    );
    this.entities(
      box,
      p,
      "guards",
      this.words("Gäste- oder Schlafmodus", "Guest or sleep mode"),
      ["input_boolean", "binary_sensor"],
    );
    this.help(
      box,
      "Erkenne Gäste automatisch anhand ihrer Personen oder Geräte im WLAN, etwa über die FRITZ!Box. Bei unklarem Status bleiben Abwesenheitsaktionen gesperrt.",
      "Detect guests using people or Wi-Fi trackers, for example from FRITZ!Box. Unknown evidence blocks away actions.",
    );
    this.entities(box, p, "guests", this.t("guests"), [
      "person",
      "device_tracker",
    ]);
  }
  timings(box, p) {
    this.help(
      box,
      "Wartezeiten vermeiden Fehlauslösungen bei kurzen Verbindungsabbrüchen.",
      "Delays help prevent false triggers during brief network outages.",
    );
    for (const [k, l, d] of [
      ["absence_delay", "away", 180],
      ["inactivity_delay", "inactive", 1200],
      ["return_delay", "arrival", 0],
    ]) {
      const input = this.field(box, p, k, this.t(l), "number", d);
      input.min = 0;
      input.max = 86400;
    }
    this.select(
      box,
      p,
      "evidence_policy",
      this.words(
        "Welche Wartezeiten müssen ablaufen?",
        "Which delays must expire?",
      ),
      ["all", "any"],
      "all",
    );
  }
  async finishWizard() {
    if (this.busy) return;
    this.busy = true;
    this.status = "";
    this.render();
    try {
      const p = this.wizard;
      this.data = await this._hass.callWS({
        type: "away_control/save",
        profiles: [...this.data.profiles, p],
        dry_run: this.data.dry_run,
        revision: this.data.revision,
      });
      this.selected = p.id;
      this.tab = "profiles";
      this.wizard = null;
      this.dirty = false;
      this.status = this.words(
        "Profil deaktiviert gespeichert. Prüfe die Auswahl und aktiviere das Profil, wenn du bereit bist.",
        "Saved disabled. Review and enable the profile when ready.",
      );
    } catch (e) {
      this.status = String(e.message || e);
    } finally {
      this.busy = false;
      this.render();
    }
  }
  renderWizard(main) {
    const p = this.wizard,
      i = this.step;
    const steps = [
      ["Was möchtest du einrichten?", "What are you setting up?"],
      ["Woran erkennst du Anwesenheit?", "How do you detect presence?"],
      ["Wie schützt du Gäste?", "How do you protect guests?"],
      ["Was passiert bei Abwesenheit?", "What happens when you leave?"],
      ["Was passiert bei Rückkehr?", "What happens when you return?"],
      ["Stimmt die Auswahl?", "Review your choices"],
    ];
    const box = this.el("section", undefined, main);
    box.className = "wizard";
    const top = this.el("div", undefined, box);
    top.className = "section-head";
    this.el(
      "strong",
      this.words("Einrichtung", "Setup") +
        " · " +
        (i + 1) +
        " / " +
        steps.length,
      top,
    );
    this.button(top, this.words("Überspringen", "Skip"), () =>
      this.skipWizard(),
    ).disabled = this.busy;
    const progress = this.el("progress", undefined, box);
    progress.value = i + 1;
    progress.max = steps.length;
    progress.setAttribute("aria-label", this.words("Fortschritt", "Progress"));
    const heading = this.el("h2", this.words(...steps[i]), box);
    heading.tabIndex = -1;
    if (i === 0) {
      this.help(
        box,
        "Ein Profil verbindet die Anwesenheit mit den gewünschten Aktionen. Du kannst später weitere Profile hinzufügen.",
        "A profile connects presence with actions. You can add more profiles later.",
      );
      this.profileBasics(box, p);
    }
    if (i === 1) {
      this.presenceFields(box, p);
      this.timings(
        this.group(box, this.words("Wartezeiten anpassen", "Adjust delays")),
        p,
      );
    }
    if (i === 2) this.guestFields(box, p);
    if (i === 3) {
      this.help(
        box,
        "Wähle einzelne Geräte, Gruppen oder ganze Räume. Du kannst diesen Schritt auch leer lassen.",
        "Select devices, groups or rooms. You may leave this step empty.",
      );
      this.actionList(box, p, "away_actions", "");
    }
    if (i === 4) {
      this.help(
        box,
        "Wähle eigene Aktionen oder stelle den vorherigen Ein/Aus-Zustand der Geräte wieder her.",
        "Choose return actions or restore the previous on/off state.",
      );
      for (const a of p.away_actions)
        if (!this.ids(a)[0].startsWith("media_player."))
          this.field(
            box,
            a,
            "restore",
            this.t("restore") + " · " + this.names(this.ids(a)),
            "checkbox",
            false,
          );
      this.actionList(box, p, "home_actions", "");
      this.field(
        box,
        p,
        "notifications",
        this.words(
          "Bei Moduswechsel benachrichtigen",
          "Notify on mode changes",
        ),
        "checkbox",
        false,
      );
    }
    if (i === 5) {
      this.el("h3", p.name + " · " + this.scopeLabel(p.scope), box);
      const waits = [];
      if (p.people.length)
        waits.push(
          this.words("Abwesenheit", "Absence") +
            " " +
            (p.absence_delay ?? 180) +
            " s",
        );
      if (p.sensors.length)
        waits.push(
          this.words("Inaktivität", "Inactivity") +
            " " +
            (p.inactivity_delay ?? 1200) +
            " s",
        );
      if (waits.length) {
        waits.push(
          this.words("Rückkehr", "Return") + " " + (p.return_delay ?? 0) + " s",
        );
        this.el("p", waits.join(" · "), box).className = "hint";
      }
      if (p.notifications)
        this.el(
          "p",
          this.words("Benachrichtigungen aktiviert", "Notifications enabled"),
          box,
        ).className = "hint";
      for (const k of ["people", "sensors", "guards", "guests"]) {
        const line = this.el("div", undefined, box);
        line.className = "review";
        this.el("strong", this.t(k), line);
        this.el("span", this.names(p[k]), line);
      }
      if (!p.people.length && !p.sensors.length)
        this.help(
          box,
          "Nur manuelle Steuerung ausgewählt.",
          "Manual control only.",
        );
      for (const [key, title] of [
        ["away_actions", "vacant"],
        ["home_actions", "home"],
      ]) {
        this.el("h3", this.t(title), box);
        this.actionSummary(box, p[key]);
      }
      this.help(
        box,
        "Das Profil startet deaktiviert. Bestehende Profile und der globale Testmodus bleiben unverändert.",
        "This profile starts disabled. Existing profiles and global dry run settings are unchanged.",
      );
    }
    const error = this.el("p", this.status, box);
    error.setAttribute("role", "alert");
    const footer = this.el("div", undefined, box);
    footer.className = "wizard-footer";
    if (i)
      this.button(
        footer,
        this.words("Zurück", "Back"),
        () => {
          this.step--;
          this.status = "";
          this.render();
        },
        "chevron-left",
      ).disabled = this.busy;
    const next = this.button(
      footer,
      i === 5
        ? this.words("Deaktiviert speichern", "Save disabled")
        : this.words("Weiter", "Next"),
      () => {
        if (box.querySelector(".form")) {
          error.textContent = this.words(
            "Übernimm zuerst die Auswahl oder brich die Aktion ab.",
            "Apply or cancel the pending action first.",
          );
          return;
        }
        if (!p.name.trim()) {
          error.textContent = this.words(
            "Bitte gib einen Namen ein.",
            "Please enter a name.",
          );
          return;
        }
        if (
          [...box.querySelectorAll("input[type=number]")].some(
            (n) => !n.value || !n.checkValidity(),
          )
        ) {
          error.textContent = this.words(
            "Bitte prüfe die Wartezeiten.",
            "Please check the delays.",
          );
          return;
        }
        if (i === 5) {
          this.finishWizard();
          return;
        }
        this.step++;
        this.status = "";
        this.render();
        this.shadowRoot.querySelector(".wizard h2")?.focus();
      },
      i === 5 ? "content-save-outline" : "arrow-right",
    );
    next.className = "primary";
    next.disabled = this.busy;
  }
  actionSummary(parent, rows) {
    if (!rows.length)
      this.el(
        "p",
        this.words("Keine Aktionen", "No actions"),
        parent,
      ).className = "hint";
    for (const a of rows) {
      const line = this.el("div", undefined, parent);
      line.className = "review";
      this.el(
        "strong",
        this.operation(a.service) + (a.delay ? " · " + a.delay + " s" : ""),
        line,
      );
      this.el(
        "span",
        this.names(this.ids(a)) + (a.restore ? " · " + this.t("restore") : ""),
        line,
      );
    }
  }
  async resolve(domain, selection) {
    return this._hass.callWS({
      type: "away_control/targets",
      domain,
      selection,
    });
  }
  async nativeRows(items) {
    const invalid = () => {
      throw Error(
        this.words(
          "Nur unterstützte Geräteaktionen, Wartezeiten und einfache Zustandsbedingungen sind möglich.",
          "Only supported device actions, delays and simple state conditions are allowed.",
        ),
      );
    };
    if (!Array.isArray(items) || items.length > 64) invalid();
    let delay = 0,
      conditions = [];
    const rows = [];
    for (const item of items) {
      if (!item || typeof item !== "object") invalid();
      if ("delay" in item) {
        const d = item.delay;
        if (Object.keys(item).length !== 1) invalid();
        if (Number.isInteger(d) && d >= 0) delay += d;
        else if (
          d &&
          typeof d === "object" &&
          Object.entries(d).every(
            ([k, v]) =>
              ["hours", "minutes", "seconds", "milliseconds"].includes(k) &&
              Number.isInteger(v) &&
              v >= 0 &&
              (k !== "milliseconds" || !v),
          )
        )
          delay +=
            (d.hours || 0) * 3600 + (d.minutes || 0) * 60 + (d.seconds || 0);
        else invalid();
        continue;
      }
      if (item.condition === "state") {
        if (
          typeof item.entity_id !== "string" ||
          typeof item.state !== "string" ||
          Object.keys(item).some(
            (k) => !["condition", "entity_id", "state", "alias"].includes(k),
          )
        )
          invalid();
        conditions.push({ entity_id: item.entity_id, state: item.state });
        continue;
      }
      const name = item.action || item.service;
      if (
        typeof name !== "string" ||
        name.split(".").length !== 2 ||
        !item.target ||
        Object.keys(item).some(
          (k) =>
            ![
              "action",
              "service",
              "target",
              "data",
              "alias",
              "metadata",
            ].includes(k),
        ) ||
        Object.keys(item.data || {}).length ||
        Object.keys(item.target).some(
          (k) => !["area_id", "device_id", "entity_id"].includes(k),
        )
      )
        invalid();
      const [domain, service] = name.split(".");
      if (
        !Object.hasOwn(operations, domain) ||
        !operations[domain].includes(service)
      )
        invalid();
      const ids = await this.resolve(domain, item.target);
      rows.push({ entity_id: ids, service, delay, conditions, restore: false });
      delay = 0;
      conditions = [];
    }
    if (delay || conditions.length) invalid();
    return rows;
  }
  actionList(parent, p, key, label) {
    if (label) this.el("h3", label, parent);
    const rows = (p[key] ??= []);
    const box = this.el("div", undefined, parent);
    const repaint = () => {
      if ((key === "away_actions" || key === "home_actions") && !this.wizard) {
        const summary = parent.querySelector(":scope > summary");
        if (summary)
          summary.textContent =
            summary.textContent.split(" · ")[0] + " · " + rows.length;
      }
      box.replaceChildren();
      this.actionRows(box, p, key, rows, repaint);
    };
    repaint();
  }
  actionRows(box, p, key, rows, repaint) {
    const add = (next, index) => {
      if (index === undefined) rows.push(...next);
      else rows.splice(index, 1, ...next);
      this.change(p, key, rows);
      repaint();
    };
    const edit = (index, preset) => {
      const previous = rows[index];
      const form = this.el("div", undefined);
      form.className = "action form";
      draft.replaceChildren(form);
      const domain = previous
        ? this.ids(previous)[0].split(".")[0]
        : preset === "pause"
          ? "media_player"
          : "light";
      const work = {
        domain,
        service:
          previous?.service ||
          (preset === "pause"
            ? "media_pause"
            : preset === "welcome"
              ? "turn_on"
              : "turn_off"),
        selection: previous ? { entity_id: this.ids(previous) } : {},
        delay: previous?.delay || 0,
        restore: previous?.restore || false,
      };
      const fields = this.el("div", undefined, form),
        result = this.el("div", undefined, form);
      let request = 0;
      const invalidate = () => {
        request++;
        result.replaceChildren();
      };
      const preview = async () => {
        const token = ++request;
        result.replaceChildren();
        const loading = this.el(
          "p",
          this.words("Prüfe Auswahl …", "Checking selection …"),
          result,
        );
        try {
          const ids = await this.resolve(work.domain, work.selection);
          if (token !== request || !form.isConnected) return;
          loading.remove();
          const action = {
            entity_id: ids,
            service: work.service,
            delay: work.delay,
            restore: work.restore,
            conditions: previous?.conditions || [],
          };
          this.actionSummary(result, [action]);
          this.help(
            result,
            "Gespeichert werden die gezeigten Geräte. Wähle den Bereich oder die Gruppe bei Änderungen erneut aus.",
            "The devices shown here are saved. Select the area or group again if membership changes.",
          );
          this.button(
            result,
            this.words("Auswahl übernehmen", "Apply selection"),
            () => add([action], index),
            "check",
          ).className = "primary";
        } catch (e) {
          if (token === request) {
            loading.setAttribute("role", "alert");
            loading.textContent =
              this.words(
                "Prüfe die Auswahl. Jeder Bereich muss passende Geräte enthalten. Maximal 64 Geräte.",
                "Check your selection. Each area needs matching devices. Up to 64 devices.",
              ) +
              " " +
              String(e.message || e);
          }
        }
      };
      const show = () => {
        invalidate();
        fields.replaceChildren();
        const types = {
          light: this.words("Lichter", "Lights"),
          switch: this.words("Schalter", "Switches"),
          fan: this.words("Ventilatoren", "Fans"),
          input_boolean: this.words("Schalthilfen", "Toggle helpers"),
          media_player: this.words("Mediengeräte", "Media players"),
        };
        this.choices(
          fields,
          this.words("Geräteart", "Device type"),
          Object.entries(types),
          work.domain,
          (v) => {
            work.domain = v;
            work.selection = {};
            work.service = "turn_off";
            work.restore = false;
            show();
          },
        );
        this.choices(
          fields,
          this.t("service"),
          operations[work.domain].map((x) => [x, this.operation(x)]),
          work.service,
          (v) => {
            work.service = v;
            invalidate();
          },
        );
        if (work.domain === "light") {
          const all = this.el(
            "label",
            this.words("Alle Lichter im Zuhause", "All lights at home"),
            fields,
          );
          const check = this.el("input", undefined, all);
          check.type = "checkbox";
          check.checked = !!work.selection.all_lights;
          check.onchange = () => {
            work.selection = check.checked ? { all_lights: true } : {};
            show();
          };
        }
        if (!work.selection.all_lights) {
          this.areas(fields, (v) => {
            work.selection.area_id = v;
            invalidate();
          });
          this.entities(
            fields,
            work.selection,
            "entity_id",
            this.words(
              "Einzelne Entitäten oder Gruppen",
              "Individual entities or groups",
            ),
            [work.domain, "group"],
            true,
            (v) => {
              work.selection.entity_id = v;
              invalidate();
            },
          );
          this.help(
            fields,
            "Bei gemischten Gruppen zählen nur Geräte der gewählten Art. Bereiche und Einzelziele werden zusammengefasst.",
            "Only matching devices in mixed groups are included. Areas and individual selections are combined.",
          );
        }
        const buttons = this.el("div", undefined, fields);
        buttons.className = "buttons";
        this.button(
          buttons,
          this.words("Ziele prüfen", "Preview targets"),
          preview,
          "eye-outline",
        ).className = "primary";
        this.button(buttons, this.words("Abbrechen", "Cancel"), () =>
          draft.replaceChildren(),
        );
      };
      if (preset === "all") work.selection = { all_lights: true };
      show();
      if (preset === "all") preview();
      form.scrollIntoView({ block: "nearest" });
    };
    for (const [i, a] of rows.entries()) {
      const item = this.el("div", undefined, box);
      item.className = "action";
      this.actionSummary(item, [a]);
      const buttons = this.el("div", undefined, item);
      buttons.className = "buttons";
      this.button(
        buttons,
        this.words("Aktion ändern", "Edit action"),
        () => edit(i),
        "pencil-outline",
      );
      this.button(
        buttons,
        this.words("Entfernen", "Remove"),
        () => {
          rows.splice(i, 1);
          this.change(p, key, rows);
          repaint();
        },
        "close",
      );
      const options = this.group(
        item,
        this.words("Verzögerung und Bedingungen", "Delay and conditions"),
      );
      this.field(options, a, "delay", this.t("delay"), "number", 0);
      if (
        !this.wizard &&
        key !== "home_actions" &&
        !this.ids(a)[0].startsWith("media_player.")
      )
        this.field(options, a, "restore", this.t("restore"), "checkbox", false);
      this.conditionList(options, a, "conditions", repaint);
    }
    const buttons = this.el("div", undefined, box);
    buttons.className = "buttons";
    if (key === "away_actions" && !rows.length)
      this.button(
        buttons,
        this.words("Alle Lichter aus", "All lights off"),
        () => edit(undefined, "all"),
        "lightbulb-off-outline",
      );
    if (
      key === "away_actions" &&
      Object.keys(this._hass.states || {}).some((id) =>
        id.startsWith("media_player."),
      )
    )
      this.button(
        buttons,
        this.words("Medien pausieren", "Pause media"),
        () => edit(undefined, "pause"),
        "pause",
      );
    if (key === "home_actions" && !rows.length)
      this.button(
        buttons,
        this.words("Licht einschalten", "Turn on lights"),
        () => edit(undefined, "welcome"),
        "lightbulb-on-outline",
      );
    this.button(buttons, this.t("addAction"), () => edit(), "plus");
    const draft = this.el("div", undefined, box);
    if (!this.wizard && customElements.get("ha-selector")) {
      const native = this.group(
        box,
        this.words("Weitere Aktionen im HA-Editor", "Add actions in HA editor"),
      );
      this.help(
        native,
        "Füge Aktionen mit Entitäten, Gruppen, Geräten oder Bereichen an. Prüfe danach die Ziele.",
        "Append actions for entities, groups, devices or areas. Preview targets before applying.",
      );
      const picker = this.el("ha-selector", undefined, native);
      picker.hass = this._hass;
      picker.narrow = this._narrow ?? matchMedia("(max-width: 600px)").matches;
      picker.required = false;
      picker.selector = { action: {} };
      picker.value = [];
      const result = this.el("div", undefined, native);
      this.button(
        native,
        this.words("Entwurf verwerfen", "Discard draft"),
        () => repaint(),
        "close",
      );
      let sequence = [],
        serial = 0;
      picker.addEventListener("value-changed", (e) => {
        sequence = e.detail.value || [];
        picker.value = sequence;
        native.toggleAttribute("data-unapplied", Boolean(sequence.length));
        serial++;
        result.replaceChildren();
      });
      this.button(
        native,
        this.words("Aktionen prüfen", "Preview actions"),
        async () => {
          const token = ++serial;
          result.replaceChildren();
          try {
            const next = await this.nativeRows(sequence);
            if (token !== serial) return;
            if (!next.length)
              throw Error(
                this.words(
                  "Füge zuerst eine Aktion hinzu.",
                  "Add an action first.",
                ),
              );
            this.actionSummary(result, next);
            this.help(
              result,
              "Die gezeigten Ziele werden als feste Liste gespeichert.",
              "The shown targets are stored as a fixed list.",
            );
            this.button(
              result,
              this.words("Aktionen übernehmen", "Apply actions"),
              () => add(next),
              "check",
            ).className = "primary";
          } catch (e) {
            if (token === serial)
              this.el("p", String(e.message || e), result).setAttribute(
                "role",
                "alert",
              );
          }
        },
        "eye-outline",
      );
    }
  }
  async refresh() {
    if (
      this.dirty &&
      !confirm(
        this.lang === "de"
          ? "Ungespeicherte Änderungen verwerfen?"
          : "Discard unsaved changes?",
      )
    )
      return;
    this.loading = true;
    try {
      this.data = await this._hass.callWS({ type: "away_control/get" });
      this.dirty = false;
      this.status = "";
      if (this.initial && !this.data.profiles.length && !this.skipped()) {
        this.wizard = this.makeProfile();
        this.step = 0;
      }
      this.initial = false;
    } catch (e) {
      this.status = String(e.message || e);
    } finally {
      this.loading = false;
      this.render();
    }
  }
  async save() {
    if (this.shadowRoot.querySelector(".form, [data-unapplied]")) {
      this.status = this.words(
        "Übernimm zuerst die offenen Aktionen oder brich sie ab.",
        "Apply or cancel the pending actions first.",
      );
      const notice = this.shadowRoot.querySelector("[role=status]");
      notice.className = "notice";
      notice.textContent = this.status;
      notice.scrollIntoView({ block: "nearest" });
      return;
    }
    try {
      if (!this.data.dry_run && !confirm(this.t("confirm"))) return;
      this.data = await this._hass.callWS({
        type: "away_control/save",
        profiles: this.data.profiles,
        dry_run: this.data.dry_run,
        revision: this.data.revision,
      });
      this.dirty = false;
      this.status = this.t("saved");
    } catch (e) {
      this.status = String(e.message || e);
    }
    this.render();
  }
  async trigger(id, mode) {
    if (this.dirty) return;
    try {
      this.data = await this._hass.callWS({
        type: "away_control/trigger",
        profile: id,
        mode,
      });
    } catch (e) {
      this.status = String(e.message || e);
    }
    this.render();
  }
  change(o, k, v) {
    o[k] = v;
    if (this.wizard) return;
    this.dirty = true;
    for (const b of this.shadowRoot.querySelectorAll("button[data-save]"))
      b.disabled = false;
    for (const b of this.shadowRoot.querySelectorAll("button[data-guide]"))
      b.disabled = true;
  }
  field(parent, o, k, title, type = "text", fallback = "") {
    const label = this.el("label", title, parent);
    const input = this.el("input", undefined, label);
    input.type = type;
    if (type === "checkbox") {
      input.checked = o[k] ?? fallback;
      input.onchange = () => this.change(o, k, input.checked);
    } else {
      input.value = o[k] ?? fallback;
      input.oninput = () =>
        this.change(
          o,
          k,
          type === "number" ? input.valueAsNumber : input.value,
        );
    }
    return input;
  }
  select(parent, o, k, title, options, fallback) {
    const label = this.el("label", title, parent);
    const sel = this.el("select", undefined, label);
    for (const v of options) {
      const opt = this.el(
        "option",
        {
          household: this.words("Haushalt", "Household"),
          person: this.words("Person", "Person"),
          group: this.words("Gruppe", "Group"),
          area: this.words("Bereich", "Area"),
          all: this.words("Alle Wartezeiten", "All delays"),
          any: this.words(
            "Die erste abgelaufene Wartezeit",
            "First elapsed delay",
          ),
          scheduled: this.words("Zeitplan", "Scheduled"),
          random: this.words("Zufällig", "Random"),
          historical: this.words("Historisch", "Historical"),
          turn_on: this.words("Einschalten", "Turn on"),
          turn_off: this.words("Ausschalten", "Turn off"),
          media_pause: this.words("Pausieren", "Pause"),
        }[v] || v,
        sel,
      );
      opt.value = v;
    }
    sel.value = o[k] ?? fallback;
    sel.onchange = () => this.change(o, k, sel.value);
    return sel;
  }
  card(parent, name) {
    const card = this.el("section", undefined, parent);
    this.el("h2", name, card);
    return card;
  }
  conditionList(parent, o, key, redraw = () => this.render()) {
    const rows = (o[key] ??= []);
    for (const [i, c] of rows.entries()) {
      this.entities(
        parent,
        c,
        "entity_id",
        this.lang === "de" ? "Bedingung: Entität" : "Condition: entity",
        [
          "person",
          "device_tracker",
          "binary_sensor",
          "input_boolean",
          "sensor",
          "lock",
          "cover",
          "light",
          "switch",
          "fan",
          "media_player",
        ],
        false,
      );
      this.field(
        parent,
        c,
        "state",
        this.lang === "de" ? "Erforderlicher Zustand" : "Required state",
      );
      this.button(
        parent,
        this.words("Bedingung entfernen", "Remove condition"),
        () => {
          rows.splice(i, 1);
          this.change(o, key, rows);
          redraw();
        },
        "close",
      );
    }
    this.button(
      parent,
      this.lang === "de" ? "Bedingung hinzufügen" : "Add condition",
      () => {
        rows.push({ entity_id: "", state: "on" });
        this.change(o, key, rows);
        redraw();
      },
    );
  }
  render() {
    const root = this.shadowRoot;
    const focused = root.activeElement?.closest("nav button")?.textContent;
    root.replaceChildren();
    const style = this.el("style", undefined, root);
    style.textContent = `
 :host{display:block;color:var(--primary-text-color);background:var(--primary-background-color);min-height:100%;font-family:var(--paper-font-body1_-_font-family,Roboto,Arial,sans-serif);--ac-accent:var(--primary-color,#0087a5);--ac-border:var(--divider-color,#d5d5d5);--ac-muted:var(--secondary-text-color,#555);--ac-card:var(--card-background-color,#fff)}
 *{box-sizing:border-box}main{max-width:1220px;margin:auto;padding:20px 24px 96px}header{display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;padding:16px 0 8px}.brand{display:flex;align-items:center;gap:12px}.brand-icon{display:grid;place-items:center;background:color-mix(in srgb,var(--ac-accent) 15%,transparent);color:var(--ac-accent);border-radius:18px;width:54px;height:54px;flex-shrink:0}.brand-icon ha-icon{--mdc-icon-size:34px}h1{font-size:27px;font-weight:650;margin:0;letter-spacing:-.4px}h2{font-size:20px;margin:0 0 12px;line-height:1.3}h3{font-size:15px;margin-top:18px}p{line-height:1.55;margin:9px 0}nav{display:flex;overflow-x:auto;gap:5px;border-bottom:1px solid var(--ac-border);margin:12px 0 22px;scrollbar-width:thin}nav button{white-space:nowrap;flex-shrink:0;border:0;border-radius:12px 12px 0 0;border-bottom:3px solid transparent;background:transparent;color:var(--ac-muted);min-height:48px}nav button[aria-current=page]{border-bottom-color:var(--ac-accent);color:var(--ac-accent);background:color-mix(in srgb,var(--ac-accent) 10%,transparent)}
 button{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:1px solid var(--ac-border);border-radius:12px;min-height:44px;padding:8px 14px;cursor:pointer;background:var(--ac-card);color:var(--primary-text-color);font:inherit;font-weight:500;max-width:100%;overflow-wrap:anywhere}button ha-icon{--mdc-icon-size:19px;flex-shrink:0}button:hover:not(:disabled){background:color-mix(in srgb,var(--ac-accent) 9%,var(--ac-card))}button:disabled{opacity:.5;cursor:default}.primary,.primary:hover:not(:disabled){background:var(--ac-accent);color:var(--text-primary-color,#fff);border-color:transparent}.secondary{color:var(--ac-accent)}button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,summary:focus-visible{outline:2px solid var(--ac-accent);outline-offset:2px}
 section{border:1px solid var(--ac-border);border-radius:var(--ha-card-border-radius,16px);background:var(--ac-card);padding:20px;margin:0 0 14px;min-width:0;box-shadow:0 2px 6px #0000000a}.section-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin:0 0 14px}.section-head h2{margin:0}.toolbar,.buttons{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.muted{color:var(--ac-muted);overflow-wrap:anywhere}.sub{color:var(--ac-muted);font-size:13px;margin:3px 0 0}.notice{padding:12px 14px;border:1px solid color-mix(in srgb,var(--ac-accent) 25%,var(--ac-border));border-radius:12px;background:color-mix(in srgb,var(--ac-accent) 8%,var(--ac-card));margin:12px 0;overflow-wrap:anywhere}.notice.warning{border-color:var(--warning-color,#d99620);background:color-mix(in srgb,var(--warning-color,#d99620) 9%,var(--ac-card))}.notice.error{border-color:var(--error-color,#b00020)}
 .stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,125px),1fr));gap:10px;margin:12px 0 20px}.metric{display:flex;flex-direction:column;justify-content:center;gap:5px;min-height:90px;padding:14px;border:1px solid var(--ac-border);border-radius:14px;background:var(--ac-card);overflow-wrap:anywhere}.metric strong{font-size:27px;line-height:1.1;font-weight:650}.metric span{color:var(--ac-muted);font-size:12px}.metric ha-icon{color:var(--ac-accent);--mdc-icon-size:20px}.profile-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,310px),1fr));gap:14px}.profile-grid section{margin:0}.profile-header{display:flex;justify-content:space-between;gap:12px;align-items:start}.profile-header h2{margin:0;overflow-wrap:anywhere}.profile-header>div{min-width:0}.profile-card{border-top:4px solid var(--ac-border)}.profile-card.home{border-top-color:var(--success-color,#219653)}.profile-card.away{border-top-color:var(--ac-accent)}.profile-card.vacation{border-top-color:var(--warning-color,#d99620)}.pill{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:650;padding:7px 10px;border-radius:99px;background:color-mix(in srgb,var(--ac-muted) 13%,transparent);max-width:100%;overflow-wrap:anywhere}.pill.home{color:var(--success-color,#21834d);background:color-mix(in srgb,var(--success-color,#219653) 14%,transparent)}.pill.away{color:var(--ac-accent);background:color-mix(in srgb,var(--ac-accent) 14%,transparent)}.pill.vacation{background:color-mix(in srgb,var(--warning-color,#d99620) 16%,transparent)}.mode{font-size:26px;font-weight:650;letter-spacing:-.5px;margin:18px 0 4px;display:flex;align-items:center;gap:9px}.mode ha-icon{--mdc-icon-size:28px;color:var(--ac-accent)}.profile-card .buttons{margin-top:16px;border-top:1px solid var(--ac-border);padding-top:12px}.profile-card .buttons button{flex:1;min-width:90px}.empty{text-align:center;padding:35px 20px}.empty .brand-icon{margin:0 auto 15px}.empty .buttons{justify-content:center;margin-top:16px}
 label{display:flex;flex-direction:column;gap:6px;margin:12px 0;color:var(--ac-muted);font-size:14px;min-width:0}input:not([type=checkbox]),select,textarea{min-height:44px;background:var(--secondary-background-color,var(--primary-background-color));color:var(--primary-text-color);border:1px solid var(--ac-border);border-radius:9px;padding:10px;box-sizing:border-box;font:inherit;width:100%;max-width:100%;min-width:0}textarea{font-family:monospace;resize:vertical;min-height:140px}input[type=checkbox]{width:22px;height:22px;accent-color:var(--ac-accent)}ha-selector{display:block;min-width:0}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:12px}.action{border:1px solid var(--ac-border);border-left:3px solid var(--ac-accent);border-radius:12px;padding:12px;margin:12px 0}.editor-group{border-top:1px solid var(--ac-border);margin-top:14px;padding-top:12px}.editor-group summary{cursor:pointer;font-size:15px;font-weight:600;min-height:36px;padding:8px 0}.editor-group>button{margin:6px 6px 6px 0}.preview{margin-top:18px;box-shadow:none}.preview dl{display:grid;grid-template-columns:minmax(90px,1fr) minmax(0,2fr);gap:10px;font-size:14px}.preview dt{color:var(--ac-muted)}.preview dd{margin:0;overflow-wrap:anywhere}.activity-row{display:flex;align-items:center;gap:12px;border-bottom:1px solid var(--ac-border);padding:12px 0;overflow-wrap:anywhere}.activity-row:last-child{border-bottom:0}.activity-row>div{min-width:0}.activity-row ha-icon{color:var(--ac-accent);flex-shrink:0}pre{white-space:pre-wrap;overflow-wrap:anywhere}@media(max-width:600px){main{padding:12px 12px 72px}h1{font-size:23px}header{align-items:flex-start}section{padding:15px}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}nav{margin-left:-2px;margin-right:-2px}.metric{min-height:76px}.preview dl{grid-template-columns:1fr}.preview dd{margin-bottom:8px}.toolbar{width:100%}.toolbar button{flex:1}}

 :host{--ac-surface:var(--secondary-background-color,#f3f4f5);--ac-active:color-mix(in srgb,var(--ac-accent) 15%,var(--ac-card));--ac-state:var(--ac-muted)}
 header{position:sticky;top:0;z-index:5;min-height:64px;padding:8px 20px;gap:8px;background:var(--app-header-background-color,var(--ac-card));border-bottom:1px solid var(--ac-border);flex-wrap:nowrap;align-items:center;color:var(--app-header-text-color,var(--primary-text-color))}
 header .brand{min-width:0;gap:10px}header h1{font-size:21px;white-space:nowrap}header .sub{font-size:12px;margin:0}header .toolbar{width:auto;flex-wrap:nowrap;gap:2px;flex-shrink:0}.header-logo{width:38px;height:38px;object-fit:contain;flex-shrink:0}.header-logo.fallback{display:grid;place-items:center;color:var(--ac-accent)}.icon-button{width:44px;min-width:44px;height:44px;padding:0;border:0;background:transparent;color:inherit;border-radius:50%}.icon-button span{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}.icon-button ha-icon{--mdc-icon-size:24px}.menu-button{display:none}.menu-button.show{display:inline-flex}.save-button:disabled{opacity:.28}.save-button:not(:disabled){background:var(--ac-active);color:var(--ac-accent)}
 main{max-width:1120px;padding-top:14px}nav{background:var(--ac-surface);border:0;border-radius:15px;gap:3px;padding:4px;margin:0 0 16px;scrollbar-width:thin}nav button{flex:1 0 auto;min-width:82px;flex-direction:column;gap:3px;white-space:nowrap;border:1px solid transparent;border-radius:11px;padding:9px 10px;min-height:60px;font-size:12px}nav button ha-icon{--mdc-icon-size:22px}nav button[aria-current=page]{border:1px solid color-mix(in srgb,var(--ac-accent) 60%,transparent);background:var(--ac-active);color:var(--ac-accent);font-weight:700}
 .safety-strip{display:flex;align-items:center;gap:12px;background:color-mix(in srgb,var(--warning-color,#d99620) 9%,var(--ac-card));border:1px solid color-mix(in srgb,var(--warning-color,#d99620) 45%,var(--ac-border));border-radius:13px;padding:11px 14px;margin:0 0 18px}.safety-strip ha-icon{color:var(--warning-color,#bf7900);--mdc-icon-size:25px}.safety-strip .sub{display:block;margin:2px 0 0}
 .overview-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:8px;margin:0 0 18px}.overview-stats .metric{display:grid;grid-template-columns:auto 1fr;align-items:center;justify-content:start;min-height:76px;padding:12px;gap:3px 8px}.overview-stats .metric span{grid-column:1/-1}.overview-stats .metric strong{font-size:25px}.overview-stats .metric ha-icon{color:var(--ac-state)}
 .home{--ac-state:var(--success-color,#219653)}.away{--ac-state:var(--ac-accent)}.vacation{--ac-state:var(--warning-color,#d99620)}.unknown{--ac-state:var(--ac-muted)}
 .profile-card{border-top:1px solid var(--ac-border);padding:17px}.profile-card.home,.profile-card.away,.profile-card.vacation{border-top-color:var(--ac-border)}.profile-header{align-items:center;margin-bottom:14px}.profile-card .pill{display:none}.profile-status{display:flex;align-items:center;gap:16px;background:var(--ac-surface);border-radius:14px;padding:15px;min-height:94px}.profile-status strong{font-size:25px;line-height:1.2}.mode-bubble{display:grid;place-items:center;width:60px;height:60px;border-radius:50%;background:color-mix(in srgb,var(--ac-state) 12%,var(--ac-card));border:2px solid color-mix(in srgb,var(--ac-state) 70%,var(--ac-card));color:var(--ac-state);flex-shrink:0}.mode-bubble ha-icon{--mdc-icon-size:32px}.profile-status .sub{overflow-wrap:anywhere}
 .evidence{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin:15px 0;gap:1px;background:var(--ac-border);border:1px solid var(--ac-border);border-radius:12px;overflow:hidden}.evidence>div{background:var(--ac-card);display:flex;flex-direction:column;gap:5px;padding:10px;min-width:0}.evidence ha-icon{color:var(--ac-muted);--mdc-icon-size:20px}.evidence strong{font-size:22px}.evidence span{font-size:11px;line-height:1.3;overflow-wrap:anywhere;color:var(--ac-muted)}
 .mode-controls{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:3px;background:var(--ac-surface);border-radius:13px;padding:4px}.mode-controls button{flex-direction:column;font-size:12px;min-width:0;border:1px solid transparent;background:transparent;padding:7px 3px;gap:4px}.mode-controls button[aria-pressed=true]{color:var(--ac-accent);background:var(--ac-active);border-color:color-mix(in srgb,var(--ac-accent) 55%,transparent);font-weight:700}.profile-card .profile-actions{margin-top:11px;border:0;padding:0}.profile-actions button{font-size:13px}
 @media(max-width:600px){header{padding:7px 9px}.menu-button{display:inline-flex}.header-logo{width:32px;height:32px}header .brand{gap:5px}header h1{font-size:19px}main{padding:12px 12px 72px}nav{margin-left:0;margin-right:0}nav button{min-width:77px}.overview-stats{grid-template-columns:repeat(2,minmax(0,1fr))}.overview-stats .metric{min-height:63px}.profile-card{padding:15px}.section-head .buttons{width:100%}.section-head .buttons button{flex:1}.profile-header h2{font-size:19px}}
 @media(max-width:360px){header h1{font-size:17px}header .header-logo{width:26px;height:26px}.icon-button{width:40px;min-width:40px}.header-logo{margin:0}}

 .wizard{max-width:680px;margin:12px auto;padding:clamp(16px,4vw,32px)}.wizard h2{font-size:clamp(22px,4vw,28px);margin:18px 0 12px}.wizard h2:focus{outline:none}.wizard .section-head strong{color:var(--ac-muted);font-size:14px}.wizard progress{width:100%;height:6px;accent-color:var(--ac-accent);display:block}.wizard-footer{display:flex;align-items:center;justify-content:space-between;gap:10px;padding-top:16px;border-top:1px solid var(--ac-border);margin-top:22px}.wizard-footer .primary{margin-left:auto}.review{display:flex;flex-direction:column;gap:4px;padding:10px 0;overflow-wrap:anywhere}.review span,.hint{color:var(--ac-muted);font-size:14px;line-height:1.55}.hint{margin:8px 0 14px}.form{background:var(--ac-surface)}.form .buttons{margin-top:14px}label:has(>input[type=checkbox]){flex-direction:row-reverse;align-items:center;justify-content:flex-end;gap:10px;color:var(--primary-text-color);overflow-wrap:anywhere;min-height:44px}input[type=checkbox]{flex-shrink:0}ha-selector{margin:14px 0}select[multiple]{min-height:100px}.editor-group{padding:10px 0 2px}.editor-group summary{line-height:1.45;overflow-wrap:anywhere}.editor-group[open]>summary{color:var(--ac-accent)}.editor-group .editor-group{margin:8px 0;border:0}.editor-group .editor-group summary{font-size:14px;font-weight:500}.profile-switch{max-width:560px;margin:12px 0 16px}.editor{max-width:800px;margin-inline:auto}.editor .profile-header h2{font-size:23px}.editor .grid{gap:4px 16px}.editor .action,.wizard .action{padding:12px 14px}.editor .action button{font-size:14px}.editor .action button{white-space:normal}.wizard input,.wizard select,.wizard button{font-size:15px}.wizard [role=alert],.editor [role=alert]{color:var(--error-color,#b00020);overflow-wrap:anywhere}
 `;
    const header = this.el("header", undefined, root);
    const brand = this.el("div", undefined, header);
    brand.className = "brand";
    const menu = this.button(
      brand,
      this.words("HA-Menü", "HA menu"),
      () =>
        this.dispatchEvent(
          new CustomEvent("hass-toggle-menu", {
            bubbles: true,
            composed: true,
          }),
        ),
      "menu",
    );
    menu.className = "icon-button menu-button" + (this._narrow ? " show" : "");
    const logo = this.el("img", undefined, brand);
    logo.className = "header-logo";
    logo.src =
      "/away_control/" +
      version +
      "/" +
      ((this._hass?.themes?.darkMode ??
      matchMedia("(prefers-color-scheme: dark)").matches)
        ? "dark_icon.png"
        : "icon.png");
    logo.alt = "";
    logo.onerror = () => {
      logo.hidden = true;
      const fallback = this.el("div", undefined);
      fallback.className = "header-logo fallback";
      this.icon(fallback, "home-export-outline");
      logo.after(fallback);
    };
    const title = this.el("div", undefined, brand);
    this.el("h1", "Away Control", title);
    this.el("p", "v" + version, title).className = "sub";
    const toolbar = this.el("div", undefined, header);
    toolbar.className = "toolbar";
    if (!this.wizard)
      this.button(
        toolbar,
        this.t("reload"),
        () => this.refresh(),
        "refresh",
      ).className = "icon-button";
    if (this.data && !this.wizard) {
      const save = this.button(
        toolbar,
        this.t("save"),
        () => this.save(),
        "content-save-outline",
      );
      save.className = "icon-button save-button";
      save.dataset.save = "true";
      save.disabled = !this.dirty;
    }
    const main = this.el("main", undefined, root);
    if (!this.data) {
      this.el("p", this.status || "…", main);
      return;
    }
    if (this.data.version && this.data.version !== version) {
      this.el("p", this.lang === "de"
        ? "Away Control wurde aktualisiert. Lade die Seite neu. Ungespeicherte Änderungen gehen dabei verloren."
        : "Away Control was updated. Reload the page. Unsaved changes will be lost.", main);
      this.button(main, this.lang === "de" ? "Seite neu laden" : "Reload page",
        () => window.location.reload(), "refresh");
      toolbar.hidden = true;
      toolbar.replaceChildren();
      return;
    }
    if (this.wizard) {
      this.renderWizard(main);
      return;
    }
    const nav = this.el("nav", undefined, main);
    nav.setAttribute("aria-label", "Away Control");
    for (const [tab, icon] of Object.entries({
      overview: "view-dashboard-outline",
      profiles: "account-multiple-outline",
      vacation: "palm-tree",
      simulation: "lightbulb-on-outline",
      activity: "history",
      settings: "cog-outline",
    })) {
      const button = this.button(
        nav,
        this.t(tab),
        () => {
          if (
            this.shadowRoot.querySelector(".form, [data-unapplied]") &&
            !confirm(
              this.words(
                "Offene Aktionsauswahl verwerfen?",
                "Discard the pending action?",
              ),
            )
          )
            return;
          this.tab = tab;
          this.render();
        },
        icon,
      );
      if (tab === this.tab) {
        button.setAttribute("aria-current", "page");
        if (focused === button.textContent)
          button.focus({ preventScroll: true });
        requestAnimationFrame(() => {
          if (button.isConnected)
            nav.scrollLeft = Math.max(
              0,
              button.offsetLeft -
                nav.offsetLeft -
                (nav.clientWidth - button.offsetWidth) / 2,
            );
        });
      }
    }
    const notice = this.el("div", this.status, main);
    notice.setAttribute("role", "status");
    if (this.status) notice.className = "notice";
    if (this.data.dry_run) {
      const dry = this.el("div", undefined, main);
      dry.className = "safety-strip";
      this.icon(dry, "shield-check-outline");
      const message = this.el("div", undefined, dry);
      this.el(
        "strong",
        this.words("Testmodus aktiv", "Dry run active"),
        message,
      );
      this.el(
        "span",
        this.words("Keine Gerätebefehle", "No device commands"),
        message,
      ).className = "sub";
    }
    if (this.tab === "overview" && this.data.profiles.length) {
      const head = this.el("div", undefined, main);
      head.className = "section-head";
      this.el("h2", this.words("Meine Profile", "My profiles"), head);
      const tools = this.el("div", undefined, head);
      tools.className = "buttons";
      this.setupButtons(tools);
      const active = this.data.profiles.filter((p) => p.enabled !== false);
      const counts = { home: 0, away: 0, unknown: 0, vacation: 0 };
      for (const p of active) {
        const mode = this.data.status[p.id]?.mode;
        if (mode === "home" || mode === "away" || mode === "vacation")
          counts[mode]++;
        else counts.unknown++;
      }
      const stats = this.el("div", undefined, main);
      stats.className = "overview-stats";
      for (const [value, label, icon, mode] of [
        [counts.home, this.t("home"), "home-outline", "home"],
        [counts.away, this.t("vacant"), "home-export-outline", "away"],
        [counts.vacation, this.t("vacation"), "palm-tree", "vacation"],
        [counts.unknown, this.t("unknown"), "help-circle-outline", "unknown"],
      ]) {
        const n = this.el("div", undefined, stats);
        n.className = "metric " + mode;
        this.icon(n, icon);
        this.el("strong", value, n);
        this.el("span", label, n);
      }
    }

    if (this.tab === "profiles" && this.data.profiles.length) {
      const head = this.el("div", undefined, main);
      head.className = "section-head";
      this.el("h2", this.t("profiles"), head);
      const tools = this.el("div", undefined, head);
      tools.className = "buttons";
      this.setupButtons(tools);
    }
    if (this.tab === "settings") {
      const card = this.card(main, this.t("settings"));
      this.field(card, this.data, "dry_run", this.t("dry"), "checkbox", true);
      this.el(
        "p",
        this.words(
          "Geräteaktionen erst nach Prüfung der Profile freigeben.",
          "Enable device actions only after reviewing profiles.",
        ),
        card,
      ).className = "muted";
      this.setupButtons(card);
      return;
    }
    if (this.tab === "activity") {
      const card = this.card(main, this.t("activity"));
      if (!this.data.activity.length)
        this.el(
          "p",
          this.words("Noch keine Ereignisse", "No events yet"),
          card,
        ).className = "muted";
      for (const entry of [...this.data.activity].reverse()) {
        const row = this.el("div", undefined, card);
        row.className = "activity-row";
        this.icon(row, "history");
        const item = this.el("div", undefined, row);
        this.el("strong", entry.reason, item);
        this.el(
          "p",
          `${entry.time} · ${entry.profile || ""} ${entry.target || ""}`,
          item,
        ).className = "sub";
      }
      return;
    }
    if (!this.data.profiles.length) {
      const empty = this.card(main, this.t("none"));
      empty.className = "empty";
      this.help(
        empty,
        "Lass dich durch die Einrichtung führen oder erstelle ein Profil selbst.",
        "Use guided setup or create a profile manually.",
      );
      const buttons = this.el("div", undefined, empty);
      buttons.className = "buttons";
      this.setupButtons(buttons);
      return;
    }
    const editing = this.tab !== "overview";
    if (editing) {
      if (!this.data.profiles.some((p) => p.id === this.selected))
        this.selected = this.data.profiles[0].id;
      if (this.data.profiles.length > 1) {
        const bar = this.el("div", undefined, main);
        bar.className = "profile-switch";
        this.choices(
          bar,
          this.words("Profil auswählen", "Select profile"),
          this.data.profiles.map((p) => [p.id, p.name]),
          this.selected,
          (id) => {
            this.selected = id;
            this.render();
          },
        );
      }
    }
    const parent = this.el("div", undefined, main);
    parent.className = editing ? "editor" : "profile-grid";
    for (const p of this.data.profiles) {
      if (editing && p.id !== this.selected) continue;
      const card = this.el("section", undefined, parent);
      const status = this.data.status[p.id] || {};
      const mode = p.enabled === false ? "unknown" : status.mode || "unknown";
      if (this.tab === "overview") card.className = "profile-card " + mode;
      const head = this.el("div", undefined, card);
      head.className = "profile-header";
      const details = this.el("div", undefined, head);
      this.el("h2", p.name, details);
      this.el("p", this.scopeLabel(p.scope), details).className = "sub";
      const pill = this.el(
        "span",
        p.enabled === false
          ? this.words("Deaktiviert", "Disabled")
          : this.modeLabel(mode),
        head,
      );
      pill.className = "pill " + mode;
      if (this.tab === "overview") {
        const hero = this.el("div", undefined, card);
        hero.className = "profile-status " + mode;
        const bubble = this.el("div", undefined, hero);
        bubble.className = "mode-bubble";
        this.icon(
          bubble,
          {
            home: "home-outline",
            away: "home-export-outline",
            vacation: "palm-tree",
          }[mode] || "help-circle-outline",
        );
        const words = this.el("div", undefined, hero);
        this.el(
          "strong",
          p.enabled === false
            ? this.words("Inaktiv", "Inactive")
            : this.modeLabel(mode),
          words,
        );
        this.el("p", this.reasonLabel(status.reason), words).className = "sub";
        if (status.pending)
          this.el(
            "p",
            `${this.t("pending")}: ${new Date(status.pending[1] * 1000).toLocaleString()}`,
            card,
          ).className = "notice";
        const evidence = this.el("div", undefined, card);
        evidence.className = "evidence";
        for (const [keys, icon, label] of [
          [[...(p.people || [])], "account-multiple-outline", this.t("people")],
          [[...(p.sensors || [])], "motion-sensor", this.t("sensors")],
          [
            [...(p.guards || []), ...(p.guests || [])],
            "shield-account-outline",
            this.t("guards"),
          ],
        ]) {
          const tile = this.el("div", undefined, evidence);
          this.icon(tile, icon);
          this.el("strong", new Set(keys).size, tile);
          this.el("span", label, tile);
        }
        if (this.tab === "overview") {
          const list = this.el("div", undefined, card);
          list.className = "mode-controls";
          for (const [m, label, icon] of [
            ["auto", "auto", "autorenew"],
            ["home", "home", "home-outline"],
            ["away", "vacant", "home-export-outline"],
          ]) {
            const b = this.button(
              list,
              this.t(label),
              () => this.trigger(p.id, m),
              icon,
            );
            b.disabled = this.dirty || p.enabled === false;
            b.setAttribute(
              "aria-pressed",
              String((status.manual_mode || "auto") === m),
            );
          }
          const actions = this.el("div", undefined, card);
          actions.className = "buttons profile-actions";
          const vacation = this.button(
            actions,
            this.t(status.vacation ? "endVacation" : "vacation"),
            () =>
              this.trigger(p.id, status.vacation ? "end_vacation" : "vacation"),
            "palm-tree",
          );
          vacation.disabled = this.dirty || p.enabled === false;
          this.button(
            actions,
            this.words("Profil bearbeiten", "Edit profile"),
            () => {
              this.selected = p.id;
              this.tab = "profiles";
              this.render();
            },
            "cog-outline",
          );
        }
      }

      if (this.tab === "profiles") {
        const general = this.el("div", undefined, card);
        general.className = "grid";
        this.profileBasics(general, p);
        this.field(
          general,
          p,
          "enabled",
          this.words("Profil aktiv", "Profile enabled"),
          "checkbox",
          true,
        );
        this.field(
          general,
          p,
          "notifications",
          this.words(
            "Bei Moduswechsel benachrichtigen",
            "Notify on mode changes",
          ),
          "checkbox",
          false,
        );
        const people = this.group(
          card,
          this.t("presence") +
            " · " +
            ((p.people?.length || 0) + (p.sensors?.length || 0)),
          !p.people?.length && !p.sensors?.length,
        );
        this.presenceFields(people, p);
        this.guestFields(
          this.group(
            card,
            this.t("guards") +
              " · " +
              ((p.guests?.length || 0) + (p.guards?.length || 0)),
          ),
          p,
        );
        for (const [key, title, conditions] of [
          [
            "away_actions",
            this.words("Bei Abwesenheit", "On absence"),
            "away_conditions",
          ],
          [
            "home_actions",
            this.words("Bei Rückkehr", "On return"),
            "home_conditions",
          ],
        ]) {
          const section = this.group(
            card,
            title + " · " + (p[key]?.length || 0),
          );
          this.actionList(section, p, key, "");
          this.conditionList(
            this.group(
              section,
              this.words(
                "Nur unter bestimmten Bedingungen",
                "Only under specific conditions",
              ),
            ),
            p,
            conditions,
          );
        }
        const advanced = this.group(
          card,
          this.words(
            "Wartezeiten und Türerkennung",
            "Delays and door detection",
          ),
        );
        this.timings(advanced, p);
        this.entities(
          advanced,
          p,
          "doors",
          this.words(
            "Türfolge innen und außen (2 Kontakte)",
            "Door sequence inside and outside (2 contacts)",
          ),
          ["binary_sensor"],
        );
        this.field(
          advanced,
          p,
          "door_window",
          this.words(
            "Zeitfenster der Türfolge (s)",
            "Door sequence window (s)",
          ),
          "number",
          30,
        );
        this.entities(
          advanced,
          p,
          "arrival_lock",
          this.words("Ankunft bei Entriegelung", "Arrival on unlock"),
          ["lock"],
          false,
        );
        const timed = (p.timed_actions ??= []);
        const timedBox = this.group(
          card,
          this.words("Zeitaktionen", "Timed actions"),
          false,
        );
        for (const [i, t] of timed.entries()) {
          this.el(
            "h3",
            (this.lang === "de" ? "Zeitaktion " : "Timed action ") + (i + 1),
            timedBox,
          );
          this.field(
            timedBox,
            t,
            "duration",
            this.t("duration"),
            "number",
            900,
          );
          this.conditionList(timedBox, t, "start_conditions");
          this.actionList(
            timedBox,
            t,
            "start_actions",
            this.lang === "de" ? "Startaktionen" : "Start actions",
          );
          this.conditionList(timedBox, t, "end_conditions");
          this.actionList(
            timedBox,
            t,
            "end_actions",
            this.lang === "de" ? "Folgeaktionen" : "Follow-up actions",
          );
          this.button(
            timedBox,
            this.words("Zeitaktion entfernen", "Remove timed action"),
            () => {
              timed.splice(i, 1);
              this.dirty = true;
              this.render();
            },
            "close",
          );
        }
        if (timed.length < 3)
          this.button(
            timedBox,
            this.lang === "de" ? "Zeitaktion hinzufügen" : "Add timed action",
            () => {
              timed.push({
                duration: 900,
                start_conditions: [],
                end_conditions: [],
                start_actions: [],
                end_actions: [],
              });
              this.dirty = true;
              this.render();
            },
          );
        this.button(
          this.group(card, this.words("Profil verwalten", "Manage profile")),
          this.t("remove"),
          () => {
            if (confirm(this.t("remove") + "?")) {
              this.data.profiles = this.data.profiles.filter((x) => x !== p);
              this.dirty = true;
              this.render();
            }
          },
        );
      }
      if (this.tab === "vacation") {
        this.entities(
          card,
          p,
          "calendar",
          this.t("calendar"),
          ["calendar"],
          false,
        );
        const periods = (p.vacations ??= []);
        for (const [i, v] of periods.entries()) {
          this.field(card, v, "start", this.t("start"));
          this.field(card, v, "end", this.t("end"));
          this.field(
            card,
            v,
            "departure",
            this.t("departure"),
            "checkbox",
            true,
          );
          this.field(
            card,
            v,
            "early_return",
            this.t("early"),
            "checkbox",
            false,
          );
          this.button(
            card,
            this.words("Zeitraum entfernen", "Remove period"),
            () => {
              periods.splice(i, 1);
              this.dirty = true;
              this.render();
            },
            "close",
          );
        }
        this.button(card, this.t("newPeriod"), () => {
          periods.push({
            start: "",
            end: "",
            departure: true,
            early_return: false,
          });
          this.dirty = true;
          this.render();
        });
        this.actionList(card, p, "vacation_actions", this.t("vacation"));
        this.actionList(card, p, "vacation_end_actions", this.t("endVacation"));
      }
      if (this.tab === "simulation") {
        if (!p.simulation && p.scope !== "household") {
          this.help(
            card,
            "Simulation ist für Haushaltsprofile verfügbar.",
            "Simulation is available for household profiles.",
          );
          continue;
        }
        if (!p.simulation) {
          this.button(
            card,
            this.words("Simulation einrichten", "Set up simulation"),
            () => {
              p.simulation = {
                method: "scheduled",
                lights: [],
                start_minute: 1080,
                end_minute: 1320,
                duration: 900,
                count: 1,
              };
              this.dirty = true;
              this.render();
            },
          );
          continue;
        }
        const s = p.simulation;
        this.select(
          card,
          s,
          "method",
          this.t("method"),
          ["scheduled", "random", "historical"],
          "scheduled",
        );
        this.entities(card, s, "lights", this.t("lights"), ["light"]);
        for (const [key, label] of [
          ["start_minute", "startMin"],
          ["end_minute", "endMin"],
          ["duration", "duration"],
          ["count", "count"],
        ])
          this.field(card, s, key, this.t(label), "number");
        for (const row of this.data.simulation?.[p.id] || [])
          this.el(
            "p",
            `${new Date(row[0] * 1000).toLocaleTimeString()} – ${new Date(row[1] * 1000).toLocaleTimeString()} · ${row[2]}`,
            card,
          );
        this.button(card, this.t("noSim"), () => {
          p.simulation = null;
          this.dirty = true;
          this.render();
        });
      }
    }

    if (this.tab !== "overview" && this.dirty) {
      const bottom = this.button(
        main,
        this.t("save"),
        () => this.save(),
        "content-save-outline",
      );
      bottom.className = "primary";
    }
  }
}
if (!customElements.get(panelName)) customElements.define(panelName, AwayControlPanel);
