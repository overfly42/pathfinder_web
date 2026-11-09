# Offene Punkte: Tick

Stand: 2026-11-09, geprüft am Charakterbogen der laufenden App (Dev-DB).

- **Tick**: Mensch, Jäger 9 (Wilder Jäger), NG, kein Tiergefährte (Tiergefährtenlos)

**Art** sagt, was eine Umsetzung bringen würde:

- **Spielwerte**: ändert Zahlen auf dem Bogen (Bewegungsrate, Initiative, Fertigkeiten, Zauberliste, …), wird derzeit nicht berechnet.
- **Hinweis**: kein fester Wert, aber eine Erinnerung am passenden Wert wäre hilfreich (situative Boni, Resistenzen, Sinne).
- **Nur Beschreibung**: reine Regel- oder Erzählwirkung, der Beschreibungstext auf dem Bogen genügt.
- **Talentwahl**: Ein Talentplatz ist nicht belegt; der Spieler muss das Talent auswählen.

## Tick

| Element | Quelle | Was fehlt | Art | Anmerkung |
| --- | --- | --- | --- | --- |
| Anzahl gleichzeitiger Wilder Aspekte | Wilder Aspekt, Zweiter Tieraspekt | Die zwölf Wilden Aspekte lassen sich beliebig viele gleichzeitig aktivieren. Erlaubt ist einer, ab der 8. Stufe zwei; ein neuer Aspekt ersetzt den bisherigen. | Spielwerte | Beim Tieraspekt des normalen Jägers ist die Grenze umgesetzt (ein Effekt mit Aspekten als Optionen). Der Wilde Aspekt sind dagegen zwölf einzelne Effekte ohne gemeinsame Grenze. |
| Wilder Aspekt: Fledermaus | Klassenmerkmal Wilder Jäger | Dunkelsicht 18 m, ab der 8. Stufe 27 m, solange aktiv. | Hinweis | Gehört in die „Sinne“-Zeile (Tick: Dunkelsicht 27 m). |
| Wilder Aspekt: Wolf | Klassenmerkmal Wilder Jäger | Geruchssinn 3 m, ab der 8. Stufe 6 m, solange aktiv. | Hinweis | Gehört in die „Sinne“-Zeile (Tick: Geruchssinn 6 m). |
| Wilder Aspekt: Maus | Klassenmerkmal Wilder Jäger | Entrinnen, solange aktiv (ab der 12. Stufe Verbessertes Entrinnen). | Hinweis | Am Reflexwurf, wie Entrinnen von Schurke und Tiergefährte (`rules/save_notes.py`), nur abhängig vom aktiven Effekt. |
| Wilder Aspekt: Schlange | Klassenmerkmal Wilder Jäger | +2 auf Angriffswürfe bei Gelegenheitsangriffen und +2 Ausweichbonus auf die RK gegen Gelegenheitsangriffe, ab der 8. Stufe +4. | Hinweis | Situativ (Tick: +4/+4). |
| Schneller Verfolger | Klassenmerkmal Jäger | Spuren verfolgen mit normaler Bewegungsrate ohne −5, mit doppelter Bewegungsrate −10 statt −20. | Hinweis | An Überlebenskunst, neben dem bestehenden Hinweis von Spuren lesen. |
| Sprechen in Tiergestalt | Talent | Mit Tieren sprechen (ZäF) in Tiergestalt: Minuten pro Tag in Höhe der Druidenstufe. | Spielwerte | Als Tageszähler in Minuten, mit der Jägerstufe als Druidenstufe (Tick: 9 Minuten/Tag). Das Sprechen und Zaubern mit verbalen Komponenten in Tiergestalt ist Beschreibung. |
| Rudel herbeizaubern | Klassenmerkmal Wilder Jäger | Ein zusätzliches Tier bei Verbündeten der Natur herbeizaubern, passend zum aktuellen Wilden Aspekt; Wirkungsdauer auf 1 Minute pro Stufe erhöhbar. | Nur Beschreibung | Könnte ein Hinweis bei den Herbeizauberungszaubern sein. |
| Genaues Ausmanövrieren (Wilder Jäger) | Klassenmerkmal Wilder Jäger | Herbeigezauberte Tiere erhalten alle Gemeinschaftstalente des Wilden Jägers. | Nur Beschreibung | Das Bonustalent selbst ist unter „Offene Talente“. |
| Gemeinschaftstalente | Klassenmerkmal Jäger | Das zuletzt erlernte Bonusgemeinschaftstalent als Standard-Aktion tauschen, WE-Modifikator-mal pro Tag. | Nur Beschreibung | Ab der 6. Stufe ersetzt Rudel herbeizaubern weitere Gemeinschaftstalente; das Talent der 3. Stufe ist noch nicht gewählt. |
| In Tiergestalt zaubern, Schnelle Tiergestalt | Talent | Zaubern mit Komponenten in Tiergestalt; Tiergestalt als Bewegungs- oder Schnelle Aktion mit niedrigerer effektiver Druidenstufe. | Nur Beschreibung | |
| Böse, chaotische, gute und rechtschaffene Zauber | Klassenmerkmal Jäger | Zauber gegen die Gesinnung der Gottheit sind verboten. | Nur Beschreibung | Bräuchte ein Gottheiten-Modell (gleicher offener Punkt wie bei Knaar). |
| Unterholz durchqueren | Klassenmerkmal Jäger | Ungehindert durch natürliches Unterholz. | Nur Beschreibung | |

## Offene Talente

Bei der Charaktererstellung wurden die Talente nicht vollständig angegeben, weil einige noch nicht im Katalog waren. Auf Stufe 9 stehen Tick 8 Talentplätze zu, 4 davon sind belegt. Die App kann Talente auf bereits abgeschlossenen Stufen nicht nachtragen; sie werden direkt in der Datenbank eingetragen (Stufe 9, wie die übrigen).

| Element | Quelle | Was fehlt | Art | Anmerkung |
| --- | --- | --- | --- | --- |
| Allgemeines Talent | Talentfortschritt (Stufe 1, 3, 5, 7, 9) | 1 von 5 Plätzen frei. | Talentwahl | Frei wählbar, Voraussetzungen müssen erfüllt sein. |
| Bonustalent | Volksmerkmal Mensch | Platz frei. | Talentwahl | Frei wählbar, Voraussetzungen müssen erfüllt sein. |
| Bonustalent aus Genaues Ausmanövrieren | Klassenmerkmal Jäger (Stufe 2) | Platz frei. | Talentwahl | Nur Präzisionsschuss oder Ausmanövrieren, Voraussetzungen müssen nicht erfüllt sein. Der Wilde Jäger modifiziert die Fähigkeit (gibt seine Gemeinschaftstalente an herbeigezauberte Tiere weiter), ersetzt sie aber nicht. |
| Gemeinschaftstalent | Klassenmerkmal Jäger (Stufe 3) | Platz frei. | Talentwahl | Nur ein Gemeinschaftstalent, Voraussetzungen müssen erfüllt sein. Ab Stufe 6 ersetzt Rudel herbeizaubern die weiteren Gemeinschaftstalente, das von Stufe 3 bleibt. |

## Aktuell nicht relevant

Offen, aber bei Tick derzeit ohne Auswirkung. Erst umsetzen, wenn sich das ändert.

| Element | Quelle | Was fehlt | Art | Anmerkung |
| --- | --- | --- | --- | --- |
| Naturausbildung | Klassenmerkmal Jäger | Jägerstufe zählt als Druiden-/Waldläuferstufe für Talente und Optionen, die den Tiergefährten betreffen. | Nur Beschreibung | Tick hat als Wilder Jäger keinen Tiergefährten. |

## Bereits umgesetzt (zur Einordnung)

Diese Elemente sind auf dem Bogen als „Nur Text“ markiert oder werden an anderer Stelle berechnet:

- **Belegte Talente**: In Tiergestalt zaubern, Ausweichen, Schnelle Tiergestalt, Sprechen in Tiergestalt.
- **Schnelle Tiergestalt, Sprechen in Tiergestalt (Ausbauregeln: Magie)**: am 2026-11-09 in den Katalog aufgenommen und bei Tick nachgetragen. Der Wilde Jäger zählt für diese Talente als Druide: Sprechen in Tiergestalt verlangt Druide 6+ oder Jäger 6+, zusammen mit dem Klassenmerkmal Tiergestalt. „ZS 8+“ von Schnelle Tiergestalt wird nicht geprüft (Tick: ZS 9).
- **Tiergestalt (Wilder Jäger)**: Aktion mit Tageszähler und Dauer nach der Druidentabelle mit der Jägerstufe, nur Tiergestalten (Tick: 3/Tag, 9 Stunden, wie Bestiengestalt III).
- **Wilder Aspekt (Affe, Bär, Eule, Falke, Frosch, Hirsch, Stier, Tiger)**: als aktivierbare Effekte ohne Wirkungsdauer; solange aktiv, werden die Boni berechnet (Fertigkeiten, Attribute, Bewegungsrate; Tick: Hirsch +3 m).
- **Tierempathie**: 1W20 + 9 als Zusammenfassung.
- **Spuren lesen**: +4 (halbe Jägerstufe) als Hinweis an Überlebenskunst.
- **Zauber, Stoßgebete**: Zauberliste und Zauberplätze (Grade 0–3).
- **Umgang mit Waffen und Rüstungen**: Waffen- und Rüstungskompetenz bei Angriffen und Rüstungsmalus.
- **Tiergefährtenlos**: kein Gefährtenplatz, kein Gefährten-Abschnitt.
- **Bonustalent, Geschult (Mensch)**: zusätzlicher Talentplatz bzw. zusätzliche Fertigkeitsränge je Stufe.
- **Ausweichen**: +1 Ausweichbonus auf die RK.
