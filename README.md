<div align="center">
  <img src="https://raw.githubusercontent.com/3115a083/Away-Control/v0.1.3/custom_components/away_control/brand/icon.png" width="96" alt="">
  <h1>Away Control</h1>
  <p>Anwesenheit, Abwesenheit und Urlaub in Home Assistant steuern</p>

  [![Release](https://img.shields.io/github/v/release/3115a083/Away-Control)](https://github.com/3115a083/Away-Control/releases/latest)
  [![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.12.2%2B-03a9f4)](https://www.home-assistant.io/)
  [![Tests](https://img.shields.io/github/actions/workflow/status/3115a083/Away-Control/ci.yml?branch=develop%2Faway-control&label=Tests)](https://github.com/3115a083/Away-Control/actions)
</div>

Away Control verbindet Personen, Geräte-Tracker und Raumsensoren mit Aktionen für Abwesenheit und Rückkehr. So kann das Licht im Arbeitszimmer ausgehen, wenn du gehst, während im restlichen Haus alles wie gewohnt weiterläuft.

Die Integration arbeitet lokal mit vorhandenen Home-Assistant-Entitäten. Sie benötigt keinen eigenen Cloud-Dienst und scannt dein Netzwerk nicht. Die Oberfläche ist auf Deutsch und Englisch verfügbar.

## Installation

Du brauchst Home Assistant Core ab **2026.12.2** und ein Administratorkonto.

1. Füge im Marktplatz ein benutzerdefiniertes Repository vom Typ **Integration** hinzu. Verwende dafür `https://github.com/3115a083/Away-Control`.
2. Installiere **Away Control** und starte Home Assistant neu.
3. Öffne **Einstellungen → Geräte & Dienste → Integration hinzufügen** und wähle **Away Control**.
4. Öffne **Away Control** in der Seitenleiste. Das Panel ist für Administratoren sichtbar.

<details>
<summary>Manuelle Installation</summary>

Lade den Quellcode des [aktuellen Releases](https://github.com/3115a083/Away-Control/releases/latest) als ZIP herunter. Kopiere den Ordner `custom_components/away_control` vollständig in das Verzeichnis `custom_components` deiner Home-Assistant-Konfiguration. Die Datei `manifest.json` muss direkt unter `custom_components/away_control/` liegen. Starte Home Assistant neu und fahre mit Schritt 3 fort.

</details>

## Dein erstes Profil

Ohne vorhandene Profile öffnet sich der Assistent automatisch. Du kannst ihn überspringen und später unter **Profile → Assistent** erneut starten.

| Schritt | Beispiel für ein Arbeitszimmer |
| --- | --- |
| Profil anlegen | Wähle einen Bereich und nenne das Profil „Arbeitszimmer“. |
| Anwesenheit erkennen | Wähle deine Person und den Präsenzsensor im Arbeitszimmer. Lege fest, wie lange der Raum frei sein muss. |
| Gäste berücksichtigen | Wähle einen Gästeschalter oder einen vorhandenen WLAN-Tracker, etwa aus der FRITZ!Box-Integration. |
| Abwesenheit einrichten | Wähle **Lichter → Ausschalten** und den Bereich **Arbeitszimmer**. Prüfe mit **Ziele prüfen** die einzelnen Lampen und bestätige mit **Auswahl übernehmen**. |
| Rückkehr einrichten | Lege eine eigene Aktion fest oder lasse den vorherigen Ein-/Aus-Zustand unterstützter Geräte wiederherstellen. |
| Prüfen und speichern | Kontrolliere die Zusammenfassung. Das neue Profil bleibt zunächst deaktiviert. |

**Erst testen:** Prüfe unter **Einstellungen**, ob der globale Testmodus aktiv ist. Aktiviere dann das Profil und beobachte unter **Aktivität**, was beim Gehen und Zurückkommen passieren würde. Der Testmodus unterdrückt Gerätebefehle von Away Control. Andere Automationen können weiterhin auf Statusänderungen reagieren. Prüfe vor dem Ausschalten des Testmodus alle aktiven Profile.

## Wie entscheidet Away Control?

Jedes Profil steuert einen Haushalt, einzelne Personen, eine Gruppe oder einen Bereich. Die Integration reagiert auf Änderungen der ausgewählten Quellen und berücksichtigt Wartezeiten. Ein aktiver Gästeschutz oder ein belegter Raum verhindert das automatische Umschalten auf abwesend. Fehlen notwendige Zustände, wartet die Integration auf eindeutige Daten.

- **Aktionen** lassen sich für Abwesenheit und Rückkehr getrennt festlegen. Bedingungen und Verzögerungen sind optional. Manuelle Geräteänderungen haben bis zum nächsten relevanten Profilwechsel Vorrang.
- **Urlaub** kann manuell, über Zeiträume oder einen Kalender beginnen. Optional wartet das Profil auf die tatsächliche Abreise oder beendet den Urlaub bei vorzeitiger Rückkehr.
- **Anwesenheitssimulation** nutzt ausgewählte Lichter nach Zeitplan, zufällig oder anhand des Vortags aus dem Recorder. Sie berücksichtigt Ruhezeiten und pausiert bei Anwesenheit.
- **Benachrichtigungen** über Moduswechsel sind optional und erscheinen in Home Assistant.

### Bereiche und Gruppen

Beim Bestätigen speichert Away Control bis zu **64 einzelne Entitäten pro Aktion**. Neue Gruppenmitglieder oder Lampen musst du durch erneute Auswahl übernehmen. Bei der Bereichsauswahl bleiben Gruppen außen vor, damit keine Lampen in anderen Räumen schalten. Eine ausdrücklich ausgewählte Gruppe kann mehrere Räume umfassen.

Der native Aktionseditor unterstützt ausgewählte Befehle für Lichter, Schalter, Ventilatoren, boolesche Helfer und Mediaplayer. Beliebige Skripte, Vorlagen und Schlossbefehle sind ausgeschlossen. Die Wiederherstellung umfasst den Ein-/Aus-Zustand, nicht Helligkeit oder Farbe.

## Eigene Automationen

Pro Profil stehen ein Modussensor mit dem Attribut `reason` und zwei Binärsensoren für Belegung und Urlaub zur Verfügung. Nutze sie zum Beispiel als Bedingungen einer Heizungsautomation.

Über die Administratoraktion `away_control.set_mode` kannst du ein Profil wieder auf Automatik stellen. Ersetze den Beispielwert durch die interne Profil-ID.

```yaml
action: away_control.set_mode
data:
  profile: "deine_profil_id"
  mode: auto
```

Weitere Modi sind `home`, `away`, `vacation` und `end_vacation`. Die Schutzbedingungen für Abwesenheit gelten weiterhin.

## Aktualisieren und Fehler beheben

Erstelle vor dem Update eine Sicherung. Aktualisiere die Integration im Marktplatz und starte Home Assistant neu. Deine Profile bleiben erhalten. Für einen Wechsel zurück zu einer älteren Version ohne Mehrfachauswahl brauchst du die zugehörige Sicherung.

| Problem | Was du prüfen kannst |
| --- | --- |
| Das Panel zeigt noch die alte Version | Prüfe zuerst die installierte Version im Marktplatz. Lade die Seite einmal vollständig neu oder schließe die Companion-App komplett und öffne sie erneut. |
| Geräte reagieren nicht | Prüfe Profilaktivierung, Testmodus, Schutzbedingungen und den letzten Eintrag unter **Aktivität**. |
| Eine neue Lampe fehlt | Wähle den Bereich erneut aus, prüfe die Ziele und speichere das Profil. |

[Änderungen](CHANGELOG.md) · [Testumfang und Grenzen](docs/VERIFICATION.md) · [Fehler melden](https://github.com/3115a083/Away-Control/issues)
