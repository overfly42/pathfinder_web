# Todos / Offene Punkte

Zentrale Liste offener Punkte für das Projekt — sowohl grundsätzliche
Architektur-/Anforderungsentscheidungen als auch konkrete Lücken in den
bestehenden UI-Mocks. Ersetzt `offene_punkte_ui_mocks.md` (Inhalt unten
übernommen).

## Alternativregeln — Entscheidungen

- [x] **Hintergrundfertigkeiten** (`prd.5footstep.de/Alternativregeln/Fertigkeiten/Hintergrundfertigkeiten`):
      2 zusätzliche Fertigkeitsränge pro Charakterstufe (kein Int-Mod), nur
      ausgebbar auf eine feste Liste ("Hintergrundfertigkeiten": Auftreten,
      Beruf, Handwerk, Mit Tieren umgehen, Schätzen, Wissen (Adel), Wissen
      (Baukunst), Wissen (Geographie), Wissen (Geschichte)) — normale
      Fertigkeitspunkte dürfen weiterhin zusätzlich in diese Fertigkeiten
      fließen, nur nicht umgekehrt. Klassenfertigkeiten-Status unverändert;
      Rang-Cap pro Fertigkeit bleibt ≤ Charakterstufe.
      2026-08-19 entschieden: Aktivierung als **Wahl bei Charaktererstellung**
      (Boolean-Flag am Charakter, analog zu Alternative Traits/Favored-Class-
      Bonus — gilt danach fix für alle künftigen Level-ups dieses Charakters),
      nicht "immer an" und nicht als globale App-Einstellung, da es dafür noch
      kein Campaign/Party-Entity gibt. Umsetzung: `BaseSkill.is_background`
      (neue Spalte + Fixture-Flag für die 9 Skills oben),
      `Character.use_background_skills` (neue Spalte), zweites Budget "2 ×
      Stufe" in `rules/skill_points.py`/`creationCalculations.ts`, Overflow-
      Validierung in `routers/characters.py` (Erstellung + Level-up) statt
      einem einzelnen Pool, zweite Budget-Anzeige in `SkillsStep.tsx` + Level-
      up-Skill-UI. Die zwei neuen Fertigkeiten der Regel (Kunstfertigkeit,
      Spezialwissen) sind bewusst **nicht** Teil dieser Entscheidung — eigener,
      größerer Scope (neue Skill-Katalogeinträge + automatische
      Klassenfertigkeit für alle mit Auftreten/Handwerk als Klassenfertigkeit).
      **2026-12-25 am Code geprüft:** umgesetzt in Erstellung und
      Stufenaufstieg (`BaseSkill.is_background`,
      `Character.use_background_skills`, eigenes Budget in Backend und
      Wizards). Auch Kunstfertigkeit und Spezialwissen sind im
      Fertigkeitskatalog.

## Als Nächstes eingeplant (2026-11-13)

Reihenfolge und Details in `roadmap.md` Slices 11–14 (11 → 12 → 13 dünn → 14 → 13 dick).

- [x] **Admin-Ansicht: Auswahllisten** (Slice 11, dünn gebaut 2026-11-19, `/admin`) — Spezialisierungen von Handwerk/Beruf/
      Auftreten anlegen, Freitext-Spezialisierungen in Katalogeinträge überführen;
      schreibt Seed-JSON und Datenbank. Keine Rollen/kein Login: App läuft nur lokal.
- [x] **Sprachen** (Slice 12, gebaut 2026-11-22) — Katalog, Charaktersprachen, Bogen-Zeile;
      siehe Punkt „Charaktersprachen" unten.
- [~] **Kreaturen-Katalog & Verwandlung** (Slice 13) — konkrete, importierbare Kreaturen
      statt freier Zusammenstellung; Gestalt-Effekt für Tiergestalt und Gestalt-Zauber.
      **2026-12-25 am Code geprüft:** dünner Durchgang für Tiergestalt seit
      2026-11-28 gebaut; Rest unter „Still open“ in `roadmap.md` Slice 13.
- [ ] **Spielleiter-Ansicht** (Slice 14; Requirements Abschnitt 3) — Mock-UI
      abgestimmt am 2026-12-27 (`mocks/gm-campaign-mock.html`: Übersicht,
      vorbereitete Kämpfe, Kampfmodus, Statblöcke). Schritt 2 (Namen in
      der Charakterauswahl ohne komplette Bögen laden) erledigt am
      2027-01-01. Schritt 3 (Kampagnen und Übersicht `/sl`)
      gebaut am 2027-01-01. Schritt 4 (eigene Trefferpunkte,
      Ausrüstung, Effekte usw. pro Vorkommen eines Gegners, noch ohne
      Oberfläche) gebaut am 2027-01-01. Schritt 5 (Monster als
      Charaktere): NSC, Goblin und Goblinhund gebaut am 2027-01-01; offen
      sind Kriegssängerin und Elitegoblin (Spielwerteblöcke Abenteuer
      S. 17/18 fehlen). Bogenberechnung beschleunigt und Schritt 6 (Gegner und
      vorbereitete Kämpfe) gebaut am 2027-01-01. Schritt 7 (Kampfmodus
      mit Initiative und Runden) gebaut am 2027-01-01; „Nächster Zug“
      rückgängig machen ist zurückgestellt. Danach Schritt 8 (weitere
      Monster).
      Entscheidungen, Schritte und offene Fragen in `roadmap.md` Slice 14.

## Architektur- & Anforderungs-Checkliste

Aus der Checkliste in `requirements_v2.md` (§8), Stand dort noch offen:

- [x] **Datenmodelle**: Teilweise definiert (siehe `readme.md`: Charakter, Charakterstufen, Klassen, Skills, Attribute, Rassen, Feats). Es fehlen noch Archetypen, Ausrüstung, Wesenszüge, aktive Effekte/Zustände, Session-Logik und Verlaufshistorie.
      **2026-12-25 am Code geprüft:** Archetypen, Ausrüstung, Wesenszüge,
      aktive Effekte/Zustände und Stufenhistorie sind modelliert
      (`backend/app/models/`). Gruppe/Kampagne: seit 2027-01-01 `campaigns`/`campaign_characters` (Slice 14).
- [x] **Anwendungslogik für Fähigkeiten, Effekte und Zustände**: Noch nicht festgelegt.
      **2026-12-25 am Code geprüft:** festgelegt: Handler pro UUID mit
      `CharacterContext` und `Modifier`/`stack()` (CLAUDE.md,
      `rules/handlers.py`). Fehlende einzelne Handler stehen im
      Effekt-Handler-Inventar unten.
- [ ] **Authentifizierung/Benutzerverwaltung**: Für das MVP bewusst ausgeklammert (siehe `requirements_v2.md` §7, local-only). Offen ist noch, *wie* das Design eine spätere Ergänzung ermöglichen soll.
- [ ] **Technische Architektur**: `readme.md` benennt bereits einen Zielstack (React, FastAPI, PostgreSQL mit Vector-Extension, Docker/Podman) — das widerspricht dem "Noch nicht"-Status in der `requirements_v2.md`-Checkliste. Sollte abgeglichen/bestätigt werden, damit beide Dokumente konsistent sind.
- [ ] **Lokalisierungs-/Übersetzungsansatz**: Noch nicht definiert (nur Anforderung: Deutsch Standard, Englisch zusätzlich).
- [ ] **Qualitätskriterien** (Sicherheit, Zuverlässigkeit, Performance): Noch nicht festgelegt.
- [ ] **Prestigeklassen fehlen als Konzept**: `BaseClass` kennt nur Basisklassen
      (`arch_class_of` = `None`) und Archetypen (`arch_class_of` = Eltern-
      klasse), aber keine Prestigeklassen (eigene Stufenvoraussetzungen,
      Einstieg per Multiclass statt normaler Stufenwahl). Aufgeworfen
      2026-08-26 beim Anlegen von Duellants "Gewitzte Verteidigung"
      (`base_class_abilities.json`, id `b35b567e-a795-50b2-9224-a65010967603`):
      die Fähigkeit existiert jetzt als eigenständige Katalog-Zeile (identischer
      Text/Verweis wie Kensais Version, id `ebb8db2d-2caa-54c4-8a78-9131f0b44e1d`),
      aber ohne `BaseClass`-Zeile für Duellant gibt es keinen `BaseClassAbilityGrant`
      dafür. Betrifft jede künftige Prestigeklasse, nicht nur Duellant.
- [x] **Charaktersprachen sind gar nicht modelliert.** Aufgeworfen 2026-09-08
      beim Import des Talents Kosmopolit (`prd.5footstep.de/Expertenregeln/
      Talente/Kosmopolit`, "erlerne 2 zusätzliche Sprachen [...] und wähle 2
      intelligenz-/weisheits-/charismabasierte Fertigkeiten, die stets
      Klassenfertigkeiten sind"): die Fertigkeitswahl-Hälfte ist umgesetzt
      (`BaseFeat.sub_choice_type == "skill_pair"`, `CharacterFeat.
      chosen_skill_id`/`chosen_skill_id_2`, `rules/feats.py`'s
      `DYNAMIC_CLASS_SKILL_GRANT_FEAT_IDS`), die Sprachen-Hälfte bewusst
      nicht — es gibt kein `Language`/`CharacterLanguage`-Modell, keine
      Rassen-Startsprachen, nichts. Betrifft nicht nur Kosmopolit: jede Rasse
      hat laut PF1e RAW eine feste Startsprachenliste plus wählbare Bonus-
      sprachen (Anzahl = IN-Mod), aktuell komplett unmodelliert. Eigener,
      größerer Scope (Sprachen-Katalog, Charakter-Sprachen-Tabelle,
      DE/EN-Lokalisierung der Sprachnamen, UI), nicht im Rahmen der
      Kosmopolit-Umsetzung mitgebaut.
      **2026-11-13 eingeplant:** `roadmap.md` Slice 12 (Sprachen).
      **2026-11-22:** Katalog und Charaktersprachen gebaut (Bogen-Zeile mit
      Auswahl für offene Plätze; Kosmopolit zählt jetzt 2 Plätze). Keine
      Sprachauswahl in Wizard/Level-up (entschieden 2026-11-22, Pflege
      über den Bogen). Mystiker „Zungen“ ab 2026-11-22 als Platz angebunden.
      Offen nur noch: DE/EN der Namen (allgemeiner Lokalisierungspunkt).
- [ ] **Kleriker-Gesinnung (Gottheiten fehlen).** Aufgeworfen 2026-10-17 beim
      Gesinnungsfeld (`Character.alignment`, `BaseClass.allowed_alignments`,
      `roadmap.md` Slice 10 Schritt 0b): Paladin (RG), Druide (neutraler
      Anteil), Mönch (rechtschaffen) und Barbar/Entfesselter Barbar
      (nicht rechtschaffen) sind als feste Listen hinterlegt. Der Kleriker muss
      laut PF1e RAW höchstens eine Stufe von der Gesinnung seiner Gottheit
      entfernt sein — das lässt sich nicht als feste Liste ausdrücken, und es
      gibt kein Gottheiten-Modell (kein `BaseDeity`, keine Gottheitswahl beim
      Charakter, keine Zuordnung Gottheit → Domänen). Braucht zuerst einen
      Gottheiten-Katalog; dann eine Prüfung „Abstand ≤ 1 auf beiden Achsen"
      als Handler statt Datenliste, plus ggf. Einschränkung der Domänenwahl
      auf die Domänen der Gottheit.
- [x] **Bevorzugte-Klasse-Bonus "Zusätzlicher Zauber" (Mystiker/Hexe)** —
      2026-09-06/07 aufgeworfen, 2026-09-07 Backend umgesetzt, Frontend
      offen. Vier Wahlmöglichkeiten — Mystiker (Halb-Ork/Katzenvolk, geteilte
      `BaseClassAbility`-Zeile `204f3b72-104d-509b-81ac-84efe72ec1af`,
      "Zusätzlicher Mystikerzauber") und Hexe (Ork/Elf, geteilte Zeile
      `b84133ed-6bd3-5026-8933-25a39c4c00e7`, "Zusätzlicher
      Hexenvertraut-Zauber", mechanisch das bestehende arkan-vorbereitende
      Zauberbuch, kein eigenes Vertrauten-Datenmodell) — waren nur
      Katalogtext ohne mechanische Wirkung; jetzt in
      `rules/spells.py`/`routers/characters.py` verdrahtet
      (`bonus_known_spell_slot`/`spontaneous_grade_overflow`/
      `arcane_prepared_overflows_budget`), getestet in
      `tests/test_bonus_known_spell.py`.

      **Regel** (bestätigt 2026-09-07): "höchster Grad" bezeichnet den Grad,
      den ein Charakter mit der aktuellen Stufenzahl in dieser Klasse
      *gerade* wirken kann, nicht eingefroren auf die Stufe der
      ursprünglichen Wahl.

      **Umgesetztes Design** — bewusste Vereinfachung ggü. dem ursprünglichen
      Konzept (dort war noch eine über die Laufbahn kumulierte, rückwirkend
      hergeleitete Bonus-Bilanz angedacht; das bricht aber, sobald das
      normale Budget einer späteren Stufe den zuvor per Bonus gedeckten
      Zauber rechnerisch "absorbiert" und den Verbrauch so unsichtbar
      macht): der Bonus muss **in derselben Anfrage** verbraucht werden, in
      der er gewählt wird (Erstellung, oder genau dieses eine Level-up) —
      keine über mehrere Level-ups vorgehaltene Bonus-Bilanz, siehe
      `bonus_known_spell_slot`s Docstring. Bei der Erstellung ist das
      unkritisch (eine einzige atomare Anfrage), erst beim Level-up greift
      die Vereinfachung.
      - Mystiker (`spontaneous`, streng pro Grad): `spontaneous_grade_overflow`
        behandelt den Bonus als geteilten, grad-freien Topf (Größe 0 oder 1),
        nutzbar auf jeden Grad ≤ aktueller Höchstgrad−1.
      - Hexe (`arcane-prepared`, ein Topf ohne Grad-Aufteilung):
        `arcane_prepared_overflows_budget` prüft zähler-basiert (nicht
        identitäts-basiert), ob genug der eingereichten Zauber unterhalb des
        Höchstgrads liegen, um den Overflow zu decken.

      **Noch offen**: `LevelSpellStep.tsx`/`SpellsStep.tsx` kennen den Bonus
      noch nicht (`spellGradeBudgetAtLevel`/`arcanePreparedBudget` in
      `creationCalculations.ts`) — das Backend lehnt inkorrekte Picks korrekt
      ab, aber die UI bietet den zusätzlichen Slot dem Spieler noch nicht
      aktiv an (kein Cap-Update, keine "+1 Bonus-Zauber"-Anzeige analog
      `grantedSpellsForClass`).

      Gleiche Grundlücke, aber **nicht** hierin enthalten (brauchen
      zusätzlich eine noch nicht existierende Unterwahl-Speicherung, z.B.
      welche Domäne/Schule/Blutlinienkraft bzw. welche Waffe gewählt wurde):
      Kleriker/Magier/Hexenmeister "gewählte Kraft +1/2 tägliche
      Anwendungen" und Waldläufer Elf/Katzenvolk "gewählte Waffe +1/2
      Krit.-Bestätigung".
      **2026-12-25 am Code geprüft:** auch das Frontend bietet den Zusatzplatz
      an (`bonusKnownSpellSlot`/`bonusKnownSpellSlotCount` in `SpellsStep.tsx`
      und `LevelSpellStep.tsx`). Die Unterwahl-Lücke im letzten Absatz steht
      jetzt als eigener Punkt darunter.
- [ ] **Bevorzugte-Klasse-Boni mit fehlender Unterwahl** (abgespalten 2026-12-25
      aus dem Punkt oben): Kleriker/Magier/Hexenmeister „gewählte Kraft +1/2
      tägliche Anwendungen" und Waldläufer Elf/Katzenvolk „gewählte Waffe +1/2
      Krit.-Bestätigung" brauchen eine Speicherung der gewählten Kraft/Waffe.

## Beispielcharakter — Vollständigkeitslücken

Beim Versuch, einen konkreten Level-12-Mensch/Barbar (Talente, Kampfrausch-
kräfte, benannte Magie-Ausrüstung, frei eingegebene Attributswerte, zwei
permanente aktive Effekte) über die App zu erstellen, wurden mehrere echte
Lücken gefunden, die keiner bestehenden Slice-Zeile zugeordnet waren.
Vollständige Analyse, jede Zeile mit Verweis auf die zuständige Slice bzw.
den zuständigen Code, in `roadmap.md`s Abschnitt „Beispielcharakter
(Referenz-Charakter für Vollständigkeitsprüfung)" — hier nur die
Kurzfassung als Einstiegspunkt:

- [x] Talent-Sub-Wahl-Schema (welche Waffe/Fertigkeit ein Talent betrifft,
      z. B. Waffenfokus → Langschwert) — done, see `roadmap.md`.
- [x] Waffenkatalog ohne Kampfwerte — Schema-Felder (Schaden/kritischer
      Bereich/Reichweite/Waffentyp) ergänzt und Katalog von 16 auf 205
      Waffen-Zeilen (plus 3→45 Werkzeuge) aus `prd.5footstep.de` erweitert,
      siehe `roadmap.md`. Die eigentliche Angriffsbonus-/Schadensberechnung,
      die diese Felder liest, bleibt offen (neuer Punkt unten).
- [ ] Item→Skill-Check-Bonus nicht verdrahtet (z. B. Diebeswerkzeug sollte
      einen Bonus auf Mechanismus ausschalten geben statt nur den
      Improvisations-Malus zu vermeiden) — `CharacterGear` ist bisher nur an
      die AC-Berechnung angebunden, keine Verbindung zu Fertigkeitswürfen
      existiert. `roadmap.md`.
- [x] Rüstungsmalus (Armor Check Penalty) fehlt komplett — `BaseItem` hat für
      Rüstung/Schild nur `ac_bonus`/`max_dex_bonus` (`models/item.py`s
      Docstring nennt explizit nur diese zwei als "echte" Felder), kein
      Rüstungsmalus-Feld; `sheet.py`s `_build_skills` zieht entsprechend
      nichts ab. Betroffen wären u. a. Akrobatik, Klettern, Schwimmen,
      Heimlichkeit — aktuell werden diese bei getragener Rüstung zu hoch
      berechnet. Aufgeworfen 2026-08-20 beim Review von Herkulinas
      Brustplatte des Freibeuters. Derselbe fehlende Hebel würde auch den
      Rüstungskompetenz-Malus (Nichtwaffenkundig bei Rüstung) speisen, siehe
      "Waffen-/Rüstungskompetenz" weiter unten (2026-08-25).
      **Erledigt 2026-10-17** (`rules/armor.py`, `scripts/import_ruestungen_prd.py`):
      neues `BaseItem.armor_check_penalty` mit den Werten der PRD-Tabelle
      (alle 12 Rüstungen und 6 Schilde jetzt im Katalog; die vier
      Mock-Zeilen "Halbplatte"/"Vollplatte"/"Lederrüstung, verstärkt"/
      "Rundschild" heißen jetzt Plattenpanzer/Ritterrüstung/Beschlagene
      Lederrüstung/Leichter Stahlschild mit PRD-Werten). Malus auf alle
      ST/GE-Fertigkeiten, Rüstung und Schild addiert, Meisterarbeit −1
      (Meisterarbeit für alle Rüstungen/Schilde wählbar, +150 GM); ungeübt
      zusätzlich auf alle Angriffe. Turmschild begrenzt den GE-Bonus auf +2.
- [x] Bewegungsrate in mittelschwerer/schwerer Rüstung wird bei
      Spielercharakteren nicht gesenkt (GRW: 9 m → 6 m, 6 m → 4,5 m; Zwerge
      mit "Langsam und beständig" ausgenommen) — `sheet.py` rechnet die
      Bewegungsrate ohne Blick auf `BaseItem.armor_weight_class`, ein Mensch
      im Plattenpanzer zeigt 9 m. Für Gefährten ist es seit 2026-10-17 als
      Pferdeharnisch-Regel umgesetzt (`rules/companions.py`'s
      `barded_speed`, nur bei Gefährten angewendet) und ließe sich für alle
      verallgemeinern; die Traglast (mittlere/schwere Last senkt ebenso)
      ist gar nicht modelliert. Bewusst nicht nebenbei eingebaut, weil es die
      Werte bestehender Tester-Charaktere ändert. Aufgefallen 2026-10-17 bei
      den Slice-10-Restpunkten. **Erledigt 2026-10-17** auf Wunsch
      (`rules/armor.py`'s `armored_speed`, für alle Träger; Gefährten
      zusätzlich ohne Flug). Zwerge sind noch nicht im Katalog — ihr
      "Langsam und beständig" gehört dann in
      `SPEED_UNAFFECTED_BY_ARMOR_ABILITY_IDS`.
- [ ] Traglast/Belastung nicht modelliert: keine Tragkraft nach ST und
      Größe, also auch keine Senkung der Bewegungsrate, kein Max-GE und kein
      Rüstungsmalus durch mittlere/schwere Last, kein ×3 beim Rennen in
      schwerer Rüstung. Abgespalten 2026-10-17 aus dem Rüstungspunkt oben.
- [ ] Sonderregeln der Ausrüstungskompendium-Rüstungen nur als
      Beschreibungstext, nicht berechnet. Seit 2026-11-01 liest
      `scripts/import_ruestungen_prd.py` die Tabelle des
      Ausrüstungskompendiums (27 weitere Rüstungen/Schilde, Beschreibungen
      für alle). Offen u. a.: Behände Brustplatte/Behänder Plattenpanzer
      (geringerer Malus auf Klettern/Springen, Rennen ×4), Holzrüstung
      (Malus 0 auf Schwimmen), Madu/Klar (als Stachelschild/Waffe,
      Defensive Kampfweise), Bereitschaftsschild, Turmschild als Deckung
      bzw. −2 auf Angriffe. Die "Extras" (Beriemter Panzerhandschuh,
      Rüstungs-/Schildstacheln als Rüstungszusatz) sind nicht im Katalog.
- [ ] Magische Verzauberung/Material als Berechnung statt Freitext —
      `roadmap.md`. Der Material-Teil ist erledigt (2026-11-09, roadmap.md
      Slice 4 „Besondere Materialien“); offen bleibt die Berechnung der
      Waffeneigenschaften über die Energieschaden-Fälle hinaus.
- [x] Wondrous-Item-Katalog mit echter Attributsboni-Wirkung — `roadmap.md`.
      **2026-12-25 am Code geprüft:** Katalog und Attributsboni sind umgesetzt
      (`rules/effective_scores.py`, `rules/items.py`); siehe `roadmap.md`.
      Gegenstände ohne eigenen Handler bleiben Beschreibungstext.
- [ ] Freie Attributseingabe / höheres Punktekauf-Budget (aktuell fest auf
      `{10, 15, 20, 25}` Punkte begrenzt) — `roadmap.md`.
- [ ] Startgold/Vermögen nach Stufe (Wealth by Level) — `roadmap.md`.
      Münzbörse und Startgold → Startbörse gibt es seit 2026-12-08; offen
      ist nur noch die Wealth-by-Level-Tabelle.
- [ ] Inventarwert vollständig machen (Entscheidung 2026-12-08, roadmap.md
      Slice 4 „Münzbörse & Inventarwert“). Solche Gegenstände zeigen den
      Wert weiterhin als Mindestwert („≥“). Seit 2026-12-20 eingepreist:
      Materialien mit festem Aufpreis je Gegenstandsart und
      Alchemistensilber nach Waffengröße (`MaterialRules.price_gp`,
      `rules/materials.material_price_cp`). Noch nicht eingepreist:
  - **Materialpreise als Formel** (Preis hängt vom Grundpreis oder Gewicht
      ab): Kaltes Eisen (Grundpreis × 2, beim ersten magischen Bonus
      einmalig +2.000 GM, Doppelwaffe mit einem Kopf ×1,5), Drachenhaut
      (doppelter Meisterarbeitspreis), Schwarzholz/Grünholz
      (Meisterarbeitspreis + 10/50 GM pro Pfund Originalgewicht), Mithral-
      *Waffen* (+500 GM/Pfd.; Rüstungen und Schilde sind eingepreist).
  - **Materialpreise ohne Datengrundlage**: Trauerwurz (+1.000/2.000/
      4.000 GM je nach Lebenskraftpunkte-Vorrat 1/2/3 — der Vorrat ist pro
      Gegenstand nicht gespeichert, bräuchte ein Feld an `CharacterGear`);
      Alchemistensilber auf Waffen ohne `hands` im Katalog (Armbrüste,
      Handaxt, Streitkolben, Wurfmesser, Wurfnetz, Kompositlangbogen) und
      auf nur *einem* Kopf einer Doppelwaffe (der Katalog kennt keine
      Doppelwaffen; eine Zweihandwaffe zählt als „beide Köpfe“, +180 GM).
  - Waffeneigenschaften mit Festpreis statt Bonusäquivalent
      (`bonus_equivalent` null, z. B. Undurchdringbar) und Freitext-
      Eigenschaften.
- [ ] Aktive Effekte für permanente Boni außerhalb von Ausrüstung — deckt
      sich mit roadmap Slice 5 (Effects/Conditions/Time), komplett offen.
- [ ] Volksspezifische Optionen zur Bevorzugten Klasse (Advanced Race Guide/
      APG) — `favored_class_bonus` ist aktuell ein hartcodiertes
      `Literal["hp", "skill"]` (`schemas/character.py`), als sofortiges +1 an
      zwei fixen Stellen in `routers/characters.py` angewendet. Geplanter
      Ansatz (siehe `roadmap.md` Slice 7 Punkt 5 für den Ist-Stand): HP und
      Fertigkeitsrang werden zu zwei *universellen* Katalogeinträgen (kein
      `race_id`/`base_class_id`) in einem gemeinsamen Options-Mechanismus,
      rassenspezifische ARG-Boni sind zusätzliche, auf (Volk, Klasse)
      gescopte Einträge daneben — gleiche „genau 1 von N gültigen
      Optionen"-Validierung wie bei Kampfrauschkraft & Co. (`_validate_options`),
      da beim Stufenaufstieg ohnehin nur eine bevorzugte-Klasse-Option pro
      Stufe wählbar ist. Die Wirkungsberechnung bleibt pro Eintrag ein
      eigener Handler (HP/Skill sofort wirksames flaches +1; viele ARG-Boni
      sind fraktioniert, z. B. +1/4 oder +1/6, und brauchen zusätzlich
      persistenten Akkumulations-Zustand pro Charakter über mehrere Stufen
      hinweg).
      **Stand 2026-08-21**: der rassenspezifische Teil (auf `race_id`
      gescopte `BaseClassOptionChoice`-Einträge je Klasse, ein gemeinsam
      genutztes `favored_class_bonus`-`BaseClassOptionGroup` pro Klasse) ist
      inzwischen kein Plan mehr, sondern für drei Völker importiert: Halb-Ork
      (`scripts/import_favored_class_bonus_halbork.py`, 13 Klassen), Ork
      (`scripts/import_ork.py`, 5 Klassen inkl. Hexe) und Elf
      (`scripts/import_favored_class_bonus_elf.py`, 15 Klassen inkl.
      Kampfmagus und Entfesselter Barbar). `hp`/`skill` bleiben weiterhin die
      zwei hartcodierten Literale (noch nicht zu universellen Katalogeinträgen
      migriert, siehe `rules/favored_class_bonuses.py`s Docstring). Offen:
      Zwerg/Halbling/Halbelf/Mensch haben noch keine ARG-Alternativen;
      `rules/favored_class_bonuses.py`s `HANDLERS`/`SHORT_LABELS` kennen
      bisher nur Halb-Orks Einträge (numerische Wirkung) — Orks und Elfs
      15+5 neue Choice-IDs fallen serverseitig auf reine Anzeige (Pick-Count
      + Beschreibungstext) zurück, kein Bug, sondern derselbe dokumentierte
      "kein Handler = nur Flavor"-Fallback wie bei Mönch/Mystiker.
- [x] Barbar — vollständig gegen `prd.5footstep.de` importiert (Kampfrausch,
      Kampfrauschkräfte, Klassenschale, Klassenfertigkeiten-Fix), siehe
      `todos_history.md`.
- [x] Kampfmagus (Magus) — 2026-08-21 als komplett neue Klasse gegen
      `http://prd.5footstep.de/AusbauregelnMagie/Kampfmagus` (Klassenschale,
      17 Klassenmerkmale, 40 Arkana als `arkanum`-Optionsgruppe (39 von den
      beiden Seiten unten, plus Großspurige Arkana 2026-08-28 von der
      neueren, konsolidierten `AusbauregelnVIKlassen/Archetypen/Kampfmagus/
      Kampfmagusarkana`-Seite nachgetragen — die dort gelistete
      Voraussetzung Draufgängertrick bleibt offen, da sie einen
      Draufgänger-Trick verleiht und diese Klasse noch nicht modelliert
      ist), Bonustalent)
      und `http://prd.5footstep.de/AusbauregelnIIKampf/Archetypen/Kampfmagus`
      (die vier Archetypen Kensai/Seelenschmied/Skirnir/Zauberstreiter)
      importiert — `scripts/import_kampfmagus.py` und
      `scripts/import_kampfmagus_archetypes.py`. `base_class_spells.json`
      dabei nicht neu von Hand transkribiert, sondern aus dem bereits
      gefetchten `zauber_prd_import.json` zurückbefüllt (280 von 311
      PRD-gelisteten Kampfmagus-Zaubern trafen auf existierende
      `base_spells.json`-Zeilen; die 31 fehlenden sind Zauber ohne eigene
      `base_spells.json`-Zeile — derselbe Lückentyp, der auch für Kleriker/
      Mystiker vermutet wurde, inzwischen aber widerlegt (siehe unten:
      Kleriker gegen den vollen PRD-Import geprüft und vollständig, Mystiker
      hatte nie eine eigene Liste und teilt sich jetzt Klerikers; Bardes
      Liste bleibt unverifiziert)). Bewusst
      offen gelassen (siehe beider Skripte eigene Docstrings): die 31
      fehlenden Zauber, „Vermindertes Zauberwirken" (kein Schema-Feld für
      Zauberplätze pro Tag bei arkanen Zauberkundigen mit Zauberbuch), und die
      archetypspezifischen Arkana-Einschränkungen (kein `archetype_id`-Feld
      auf `BaseClassOptionChoice`).
- [x] **Erledigt 2026-10-17** (`roadmap.md` Slice 10 Schritt 2a,
      `rules/size.py`): Größe wird aus der Rassenfähigkeit „Klein"/
      „Mittelgroß" plus Größeneffekten aufgelöst und wirkt auf RK, alle
      Angriffe, KMB/KMV, Heimlichkeit, Fliegen, Waffen- und
      Naturangriffsschaden. Tragkraft weiterhin nicht modelliert.
      Ursprünglicher Eintrag:
      Rassengröße (Klein/Mittelgroß/...) nicht modelliert — `BaseRace` hat
      kein Size-Feld; `sheet.py`s AC/KMB/KMD nehmen fest Mittelgroß an
      (siehe `sheet.py`s Moduldocstring). Sollte, analog zum
      `rules/speed.py`-Präzedenzfall (Bewegungsrate wurde bewusst von einer
      `BaseRace.speed`-Spalte zu `BaseRaceAbility` + `RaceAbilityGrant` +
      Handler umgebaut, siehe dessen Docstring), als Rassenfähigkeit
      modelliert werden (z. B. „Größe: Klein"/„Größe: Mittelgroß" als
      `BaseRaceAbility`-Zeilen, jede Rasse grant per `RaceAbilityGrant`
      genau eine), nicht als neue Spalte. Betrifft AC/Angriffsbonus (+1/-1
      klein/groß), KMB/KMD, vermutlich Fertigkeiten (Verstecken/Tragkraft),
      und Naturangriffs-Schadenswürfel (z. B. Klauen 1W6→1W4 bei
      Kleinwüchsigen). Aufgeworfen 2026-08-16 im Zuge der
      Naturangriffe-Planung (Halb-Ork-Biss/Bestientotem-Klauen für
      Herkulina) — bewusst zurückgestellt, da klassenübergreifend (AC/KMB/
      KMD/Naturangriffe gemeinsam), nicht Teil des Naturangriffe-Plans.
- [x] Konzentrationswurf im Kampfwerte-Abschnitt ergänzt (Zaubererstufe +
      Fähigkeitsmod der Zauberklasse + gestapelter `ModifierTarget.CONCENTRATION`-
      Bonus, z. B. Fokussierter Verstand) — ein Eintrag pro Zauberklasse mit
      gesetztem `casting_ability`, `(Klassenname)`-Suffix nur bei mehreren
      Zauberklassen. Gilt für jede Zauberklasse (auch spontane), nicht nur
      vorbereitende. `sheet.py`s `_build_concentration`, 2026-08-25.
- [ ] Situative Konzentrationsboni (Zäher Zauberer nur beim defensiven
      Zaubern, Arkane Konzentration nur unter Wasser, ...) bleiben Text-only
      — kein Trigger-Mechanismus dafür vorhanden, analog zum bestehenden
      `SITUATIONAL_SKILL_HANDLERS`-Muster, nur für Konzentration statt
      Fertigkeiten. Aufgeworfen 2026-08-25 zusammen mit dem Konzentrationswurf
      selbst.
- [ ] Waffenvertrautheit anderer Völker (Halbling/Halb-Ork/Ork, je eigene
      `BaseRaceAbility`-Zeile in `base_race_abilities.json`) hat noch keinen
      Handler — bisher ist nur Elfs "Elfische Waffenvertrautheit" verdrahtet
      (`rules/race_abilities.py`s `WEAPON_PROFICIENCY_HANDLERS`, 2026-08-25).
- [x] "Nur Text"-Badge zeigte fälschlich bei Fähigkeiten mit Wirkung
      außerhalb des generischen `HANDLERS`-Dict (Waffenfinesse, Waffenfokus,
      Kensai-Waffenwahl/-fokus, Elfische Waffenvertrautheit) — unabhängig
      voneinander an drei Stellen aufgetreten, behoben durch zentrales
      `has_mechanical_effect()` in `rules/handlers.py`, das alle
      Effekt-Registries prüft (siehe `readme.md`s "Request pipeline").
      2026-08-25.
- [ ] **„Teilweise“-Badge für alle Bereiche nachtragen.** Seit 2026-10-17
      unterscheidet der Bogen drei Zustände: vollständig berechnet (kein
      Badge), „Teilweise“ (`partialNote`, Tooltip nennt den nicht
      berechneten Teil) und „Nur Text“. Gepflegt wird das über je eine
      `PARTIAL_EFFECT_NOTES`-Liste pro Bereich, die `rules/handlers.py`
      zusammenführt (`partial_effect_note()`). Befüllt ist bisher nur der
      Bereich Völker (`rules/race_abilities.py`: Lichtbringer, Aasimar-
      Sprachenmeister/Himmelsgeboren/Unsterblicher Lebensfunke/
      Heiligenschein). Klassenmerkmale, Effekte und Talente mit nur
      teilweise umgesetzter Regel zeigen weiterhin kein Badge und wirken
      dadurch vollständig berechnet. Kandidaten laut Code-Kommentaren
      („not modeled“, „only … is modeled“): `rules/classes/barbarian.py`
      (u. a. Krit-Bonus der 12. Stufe), `kampfmagus.py`, `mystiker.py`,
      `hexenmeister.py`, `moench.py`, `rules/effects.py`, `rules/feats.py`.
      Nur Anzeige, keine Fehlberechnung. Wird eine Teilregel später
      vollständig umgesetzt, muss ihr Eintrag wieder raus, sonst bleibt das
      Badge fälschlich stehen.
- [ ] **Aasimar (2026-10-17, `scripts/import_aasimar.py`) — nicht berechnete
      Volksmerkmale.** Nur als Text: Celestische Resistenz, Erhabene
      Resistenz, Unsterblicher Geist (Energie-/Zauberresistenzen, kein
      Resistenz-Konzept vorhanden), Celestischer Kreuzfahrer (Boni gegen
      böse Externare), Einheimischer Externar/Spross der Menschheit (Spross'
      „zählt als Mensch für Talentvoraussetzungen“ wird bei
      `base_feat_required_races` nicht berücksichtigt). Die 1/Tag-
      Zauberähnlichen Fähigkeiten (Tageslicht, Charakterstark,
      Unsterblicher Lebensfunke) brauchen ein Tageslimit,
      `SPELL_LIKE_ABILITY_HANDLERS` kennt nur beliebig oft. Spross der
      Menschheit ersetzt eigentlich die Sprache Celestisch (seit 2026-11-22
      als `removes`-Zeile in `base_race_ability_languages` berechnet) und ist ersatzweise als Ersatz für „Einheimischer
      Externar“ eingetragen. Nicht importiert: Bevorzugte-Klasse-Optionen
      für Inquisitor/Paktmagier/Ritter (Klassen nicht vorhanden), die
      Volksarchetypen Besonnener Wächter (Paladin)/Läuterer (Mystiker) sowie
      Talente, Ausrüstung, magische Gegenstände und Zauber der Seite.
- [ ] **Gnom (2026-12-28, `scripts/import_gnom.py`) — nicht berechnete
      Volksmerkmale.** Eine gespeicherte Unterwahl fehlt für Eifrig
      (Handwerk/Beruf), Akademiker und Forscher (Wissensfertigkeit) sowie
      Landverbunden (Gelände); `CharacterRacialChoice` speichert nur das
      Merkmal selbst. Die 1/Tag-zauberähnlichen Fähigkeiten (Gnomenmagie,
      Grauensmagie, Magischer Linguist, Pyromane) brauchen dasselbe Tageslimit
      wie beim Aasimar. Ebenfalls nur Text: SG +1 für einzelne Zauberschulen,
      Illusionsresistenz, Hass, Verteidigungsschulung, Naturhüter, Giftgeschick,
      Unerschütterlicher Glaube und Waffenvertrautheit (gnomische Waffen als
      Kriegswaffen, gleiche Lücke wie bei Elf und Halbling). Bei Pyromane ist
      nur die Elementare Blutlinie des Feuers berechnet. Die Boni der
      bevorzugten Klasse sind bis auf den Hexenmeister (Elementarstrahl)
      reine Anzeige. Nicht importiert: Optionen für Alchemist/Inquisitor/
      Paktmagier/Ritter/Schütze (Klassen nicht vorhanden), Volksarchetypen,
      Talente, Ausrüstung, magische Gegenstände und Zauber der Seite.
- [ ] **Elementare Blutlinie: Element nicht nachträglich wählbar.** Das Element
      (Optionsgruppen `bloodline_element`/`bloodline_element_primal`) wird mit
      der Blutlinie gewählt, ist wie diese aber keine Pflichtangabe. Wer es
      auslässt, sieht „Noch kein Element gewählt“ und kann es in der App nicht
      nachholen.
- [ ] **Magisches Erbe (2026-10-17, `scripts/import_feat_magisches_erbe.py`)
      ohne Wirkung.** Blutlinienwahl und Blutlinienkraft der 1. Stufe
      (effektive Hexenmeisterstufe = Charakterstufe − 2) nicht umgesetzt.
      Voraussetzungen nur teilweise geprüft: CH 13 und Fertigkeitsfokus
      (beliebige Fertigkeit). Nicht abbildbar sind die Mindest-Charakterstufe
      (keine Tabelle dafür) und Fertigkeitsfokus genau für die
      Klassenfertigkeit der gewählten Blutlinie. Folgetalente Verbessertes/
      Mächtiges/Legendäres Magisches Erbe liegen nur im Import-Staging.
      *Schwächere Blutwut* setzt „Magisches Erbe oder Hexenmeisterblutlinie“
      voraus, das ist bisher nur Text und nicht als Oder-Gruppe verknüpft.
- [ ] **Magie zweier Welten (2026-10-17,
      `scripts/import_trait_magie_zweier_welten.py`) ohne Wirkung.** Ein
      Zauber des Grads 0 einer fremden Klassenliste soll in die eigene
      Klassenliste wandern (bzw. Grad 1 ohne Grad-0-Zauber). Dafür fehlen
      eine Zauber-Unterwahl beim Wesenszug und eine Erweiterung der
      Klassenzauberliste pro Charakter.

## Handler-Migration zu `CharacterContext` — noch offen

`roadmap.md`s „Uniform CharacterContext handler signature" (entschieden
2026-08-10) legt fest, dass jeder `HANDLERS`/`EFFECT_HANDLERS`-Eintrag,
über alle Familien hinweg, mit demselben rohen `CharacterContext`
(`rules/context.py`, neu) aufgerufen wird statt mit keinem Argument
(`HANDLERS`) bzw. nur der eigenen Instanzliste (`EFFECT_HANDLERS`). Bis
2026-08-10 war das bewusst „nur dokumentiert, kein Batch-Refactor" — die
Design-Entscheidung selbst war noch nicht final (eine frühere Version sah
privilegierte Phasen vor, wieder verworfen, siehe `roadmap.md`). Das Design
steht jetzt fest, daher wird ab hier tatsächlich migriert, Familie für
Familie, jeweils wenn sie angefasst wird — kein Big-Bang-Refactor auf
einmal. Ein Häkchen hier bedeutet: die Handler-Funktion(en) nehmen
`context: CharacterContext` entgegen (auch wenn ungenutzt) und jeder
Call-Site übergibt ihn.

- [x] **`rules/race_abilities.py`: `_attribute_bonus`-Factory** (10 ids,
      `ABILITY_GE_PLUS2` … `ABILITY_ANY_PLUS2`) — 2026-08-10, erste
      migrierte Familie. `context` bleibt ungenutzt (Rassen-Attributsboni
      sind nie bedingt), diente nur dazu, alle Call-Sites
      (`routers/races.py` ×4, `models/character.py`s `flex_ability`,
      `tests/test_characters.py`) auf die neue Signatur umzustellen. Orte
      ohne echten `Character` (Rassen-Endpunkte vor Charaktererstellung)
      übergeben einen leeren `CharacterContext()` — korrekt, kein Workaround,
      da der Handler ihn ohnehin ignoriert.
- [x] **`rules/speed.py`: `_base_speed`-Factory** (2 ids:
      `RACE_NORMAL_SPEED_ABILITY_ID`, `RACE_SLOW_SPEED_ABILITY_ID`) —
      2026-08-10. `race_speed` bleibt bei einem leeren Kontext (Modul-Konstante
      `_NO_CHARACTER_CONTEXT`, gleiches Muster wie `routers/races.py`) — der
      einzige Aufrufer (`sheet.py`) hat zwar längst einen echten Charakter im
      Scope, aber `race_speed` selbst nimmt weiterhin nur `db`/`race_id`
      entgegen und der Handler ignoriert `context` ohnehin.
- [x] **`rules/speed.py`: `_fast_movement`** (`BARBAR_SCHNELLE_BEWEGUNG_ABILITY_ID`) —
      2026-08-10. `class_speed_bonus` nimmt jetzt zusätzlich `context:
      CharacterContext` entgegen und reicht ihn an jeden Handler-Aufruf
      durch; `sheet.py` befüllt `context.granted_ability_ids` (erstmals echt,
      aus `_granted_class_ability_ids`) bevor es `class_speed_bonus` ruft.
      Der Handler selbst liest `context` noch nicht (Wiederholungscount kommt
      weiterhin vom `Counter`-Parameter).
- [x] **`rules/effects.py`: `_kampfrausch_entfesselter_barbar`** — 2026-08-10.
      Nimmt jetzt `context: CharacterContext` entgegen und filtert
      `context.active_effects` selbst auf die eigene Ability-Id
      (`KAMPFRAUSCH_ENTFESSELTER_BARBAR_ABILITY_ID`), statt eine schon
      gruppierte Instanzliste zu bekommen — `EFFECT_HANDLERS`,  `resolve()`
      und `active_effect_modifiers()` wurden entsprechend umgestellt.
      `sheet.py` befüllt `context.active_effects` aus `character.effects`.

Alle drei Familien sind jetzt auf der einheitlichen Signatur.

**2026-08-11 abgeschlossen** (Design-Review-Gespräch deckte zwei Lücken auf:
niemand rief tatsächlich das gemergte `rules/handlers.py`-`HANDLERS` auf,
und kein einzelner Pass löste vor dem Sheet-Response wirklich *jeden*
relevanten Handler auf):

- [x] **`EFFECT_HANDLERS` wirklich in `rules/handlers.py`s `HANDLERS`
      gemergt** (nicht mehr nur als möglich dokumentiert). `rules/effects.py`s
      `resolve()`/`active_effect_modifiers()` existieren weiter als
      eigenständig testbare Funktionen, aber `sheet.py` ruft sie nicht mehr
      auf — siehe nächster Punkt.
- [x] **Alle bisherigen Direktimporte auf den gemergten `HANDLERS` umgeleitet**:
      `routers/races.py` und `models/character.py` importieren jetzt `from
      ..rules.handlers import HANDLERS` statt `..rules.race_abilities`.
      Deckte einen echten Bug auf: mehrere `routers/races.py`-Funktionen
      unterschieden den Flex-Platzhalter nur über `modifier.target_id is
      None` — was nach dem Merge auch auf eine Rassen-Basisgeschwindigkeit
      zutrifft (`SPEED`-Modifier setzen `target_id` nie). Gefixt durch
      explizites `modifier.target == ModifierTarget.SCORE` in
      `race_has_flex`, `race_ability_score_mods`, `resolve_flex_ability_id`,
      `_race_option`, `Character.flex_ability`. `rules/speed.py`s
      `race_speed` musste seinen `RaceAbilityGrant`-Import in die Funktion
      verschieben (statt Modulebene), da `models/character.py` mitten in
      `models/__init__.py` lädt und ein Modulebene-Import sonst einen
      Zirkelimport über `rules.handlers` → `rules.speed` → `..models`
      auslöst.
- [x] **Generischer Mehrziel-Resolve-Pass** (`readme.md`s "Request pipeline"
      Schritt 3) — neu in `rules/handlers.py`: `resolve_ids()` (jede Id
      gegen die gemergte Registry, gleicher `CharacterContext`) und
      `character_modifiers()` (Feat-/Trait-/Active-Effect-Ids in einem
      flachen Pass, Ergebnis nach `ModifierTarget` gefiltert vom Aufrufer).
      `sheet.py` baut jetzt einen vollständig befüllten `CharacterContext`
      (`ability_scores`, `skill_ranks`, `feat_ids`, `trait_ids`,
      `granted_ability_ids`, `active_effects`, `gear_item_ids` — vorher
      hatten nur zwei Felder überhaupt einen Aufrufer) und nutzt
      `character_modifiers()` einheitlich für RK, Rettungswürfe,
      Bewegungsrate und Fertigkeiten statt der alten, nur-Effekte-
      Funktion `active_effect_modifiers()`. Bewegungsrate berücksichtigt
      dadurch jetzt auch Feat-/Trait-/Effekt-`SPEED`-Modifier (vorher still
      verworfen — heute noch folgenlos, da keiner existiert, aber vorher
      hätte auch keiner gewirkt). `character_modifiers()` lässt
      `granted_ability_ids` bewusst aus: Rassen-/Klassenfähigkeiten haben
      bereits eigene, wiederholungssensitive Pfade
      (`race_ability_score_mods`/`effective_ability_scores` für SCORE,
      `race_speed`/`class_speed_bonus` für SPEED) — eine von zwei Grants
      geteilte Klassenfähigkeit (Barbar/Entfesselter-Barbar-Multiclass'
      gemeinsame Schnelle-Bewegung-Id) muss einmal pro Grant stacken, was
      der generische Pass mit einem einfachen `set` nicht abbilden kann.
      Diese Ids in den generischen Pass aufzunehmen bleibt offen, bis eine
      Klassenfähigkeit einen Nicht-SCORE/Nicht-SPEED-Effekt braucht.
- [x] **Schritt 4 (Gruppieren nach Ziel + Stacken), gleicher Tag** — vorher
      filterte jeder Verbraucher (`sheet.py`) `character_modifiers()`s
      Ergebnis selbst nach `target` und rief `stack()` separat auf (einmal
      pro Rettungswurf, einmal pro Fertigkeit, ...). Neu:
      `rules/modifiers.py`s `stack_by_target()` gruppiert einmal nach
      `(target, target_id)` und stackt jede Gruppe; `sheet.py` berechnet
      jetzt ein `stacked`-Dict pro Request, jeder Verbraucher macht nur noch
      ein `dict.get((target, target_id), 0)`. RK-Ausrüstungsboni (Rüstung/
      Schild-`ac_bonus`, jeder Slot-`enhancement`) wurden aus
      `_build_equipment` in eine eigene `_gear_ac_modifiers()` extrahiert
      und VOR dem einen `stack_by_target()`-Aufruf in dieselbe Rohliste wie
      `character_modifiers()`s Ergebnis gemischt — zwei gleichtypige
      RK-Boni aus unterschiedlichen Quellen (z. B. ein Komposition-„armor"-
      Bonus und ein Ausrüstungs-„armor"-Bonus) dürfen nicht beide gelten,
      und `stack()` kann das nur innerhalb eines einzigen Aufrufs über die
      kombinierte Liste durchsetzen, nicht durch nachträgliches Addieren
      zweier separat gestackter Summen. `_build_equipment` ist jetzt reine
      Paperdoll-Anzeige; `_gear_lookup()` holt die Item-/Gear-by-Slot-Maps
      einmal für beide Funktionen gemeinsam.
- [x] **Handler-Dateien nach Klasse statt Mechanik aufgeteilt, gleicher
      Tag** (Wartbarkeitsentscheidung, keine fachliche — CLAUDE.md's
      "Working Conventions") — neues Package `rules/classes/`, ein Modul pro
      Klasse, eng verwandte Varianten teilen sich eine Datei
      (`barbarian.py` für Barbar + Entfesselter Barbar).
      `BARBAR_SCHNELLE_BEWEGUNG_ABILITY_ID` (vorher `speed.py`) und
      `KAMPFRAUSCH_ENTFESSELTER_BARBAR_ABILITY_ID` (vorher `effects.py`)
      sind jetzt dort. `speed.py` behält die generische `fast_movement`-
      Factory (wiederverwendbar für zukünftige Klassen, z. B. Mönchs
      Schnelligkeit). `rules/effects.py` ist wieder leer
      (`EFFECT_HANDLERS = {}`), reserviert für nicht klassengebundene
      Effekte (Bedingungen/Gifte/Krankheiten, siehe unten); die dadurch
      redundant gewordenen `resolve()`/`active_effect_modifiers()`-Helfer
      (0 Aufrufer mehr, auch in Tests) wurden gelöscht.

## Effekt-Handler-Inventar (`EFFECT_HANDLERS` / weapon `HANDLERS`) — noch offen

**Stand 2026-12-29:** `rules/effects.py`s `EFFECT_HANDLERS` enthält 11
Einträge (3 Zustände, 8 Zauber); Klassenfähigkeiten haben ihre Handler in
`rules/classes/`. Von 35 Zuständen sind 3 verdrahtet, von 35 Giften und 11
Krankheiten keine, von 124 aktivierbaren Klassenfähigkeiten 27. Weiterhin ist `rules/weapon_abilities.py`s
eigenes `HANDLERS` für Zornig/Kräftigend nicht befüllt (nur Energieschaden). Composition
(welche Bedingungen/Gifte/Klassenfähigkeiten es gibt, welche davon als
aktiver Effekt trackbar sind) ist für alle unten gelisteten Fälle bereits
erledigt — dieser Abschnitt ist die flache, konkrete Arbeitsliste für die
fehlende Computation-Hälfte, damit sie nicht bei jeder Session neu aus den
Fixtures rekonstruiert werden muss (`roadmap.md`s Slice-5-Abschnitt nennt das
Schreiben der ersten Handler explizit als nächsten Schritt). Ein Häkchen hier
bedeutet: entweder ein echter `EFFECT_HANDLERS[id]`-Eintrag existiert, oder
eine bewusste, dokumentierte Entscheidung „kein numerischer Effekt, bleibt
generische Text-Anzeige" wurde getroffen (gleiches Muster wie die
Waffeneigenschaften-Mehrheit in `roadmap.md`) — nicht stillschweigendes
Weglassen. Erledigte Gruppen wandern wie üblich nach `todos_history.md`.

### A. Bedingungen (`BaseCondition`, `type: "condition"`, 35 Zeilen)

Pro Zeile zuerst gegen `prd.5footstep.de`s Zustände-Seite klassifizieren:
numerischer Modifier-Effekt (→ `Modifier`/`stack()`, wie überall sonst) oder
rein narrativ/Aktionsökonomie (→ bewusst kein Handler-Eintrag, kein
Rateinhalt). Bislang nur drei Zeilen klassifiziert/verdrahtet (siehe deren
eigene `[x]`-Einträge unten), der Rest noch offen:

- [ ] Benommen
- [ ] Beschädigt
- [ ] Betäubt
- [ ] Bewusstlos
- [ ] Blind
- [ ] Blutung
- [x] Defensiv kämpfen (2026-09-23, kein RAW-„Zustand", sondern bewusst als
      `BaseCondition`-Zeile modelliert, um die Kampf-Aktion „Defensiv
      kämpfen" (GRW Kampfkapitel) über die schon vorhandene
      `CharacterEffect`/`advance-time`-Maschinerie abzubilden statt über
      einen neuen Mechanismus — siehe `rules/effects.py`'s
      `EFFECT_HANDLERS[DEFENSIV_KAEMPFEN_CONDITION_ID]` (-4 ATTACK, +2 AC
      dodge, beide `ALWAYS_STACKS`). Kranichstil (`rules/feats.py`'s
      `_kranichstil`) reduziert den Malus auf -2 und addiert +1 AC, sobald
      diese Condition aktiv ist — dabei bewusst als **passives** Talent
      modelliert (wie Ausweichen), nicht als eigener aktivierbarer
      Kampfstil-Toggle wie Heftiger Angriff/Kampfrausch, da der zitierte
      Talenttext (ABR II S. 103) keine Aktivierungskosten/Schnelle Aktion
      nennt. Vereinfachende Annahme, leicht zu revidieren, falls ein
      späteres Talent derselben Familie (Kranichschwinge, Kranichriposte)
      eine eigene, von der bloßen Talent-Kenntnis unabhängige
      Kranichstil-Zustandsverfolgung braucht. Bekannte, bewusst
      übernommene Lücke: der Angriffsmalus wirkt nur auf Nahkampfangriffe
      (`sheet.py`s `melee_attack_bonus`), nicht auf Fernkampf — dieselbe
      Einschränkung, die Kampfrausch für `ModifierTarget.ATTACK` schon hat.)
- [ ] Entkräftet
- [x] Erschöpft (2026-08-17, `rules/effects.py`'s `EFFECT_HANDLERS[ERSCHOPFT_CONDITION_ID]`
      — -2 ST/GE as `Modifier`s targeting `ModifierTarget.SCORE`; the
      Rennen-/Sturmangriff-Verbot stays narrative-only, no action-economy
      engine exists to gate against. Fixing this also uncovered that
      `sheet.py` computed `ability_mods`/HP/str_mod/dex_mod *before*
      `context`/`stacked` existed, so no SCORE-target effect Modifier could
      ever have reached them — reordered so score-derived values are
      computed after `stacked` folds active-effect SCORE penalties into
      `effective_scores`)
- [ ] Erschüttert
- [ ] Fasziniert
- [ ] Geblendet
- [ ] Gelähmt
- [ ] Hilflos
- [x] Im Haltegriff (2026-12-30, `rules/effects.py`'s `_im_haltegriff`: -4 RK;
      über `FLAT_FOOTED_EFFECT_IDS` lässt `sheet.py` zusätzlich GE- und
      Ausweichboni aus der normalen RK weg. Nicht kumulativ mit Ringend.
      Offen: Auswirkung auf die KMV, Bewegungs- und Zauberverbote nur als
      Text.)
- [ ] In Panik
- [ ] Kampfunfähig
- [ ] Kauernd
- [ ] Kränkelnd
- [ ] Körperlos
- [ ] Lebenskraftverlust
- [ ] Liegend
- [x] Ringend (2026-12-30, `rules/effects.py`'s `_ringend`: -4 GE, -2 auf
      alle Angriffe und KMB. Nur als Text: Bewegungsverbot, beidhändige
      Aktionen, Gelegenheitsangriffe, Konzentrationswurf und die Ausnahme
      vom -2-Malus für Ringkampf-/Befreiungswürfe.)
- [ ] Stabilisiert
- [ ] Sterbend
- [ ] Taub
- [ ] Tot
- [ ] Unsichtbar
- [ ] Versteinert
- [ ] Verstrickt
- [ ] Verwirrt
- [ ] Verängstigt
- [x] Volle Verteidigung (2026-09-23, gleiche Modellierung wie „Defensiv
      kämpfen" direkt oben — `rules/effects.py`'s
      `EFFECT_HANDLERS[VOLLE_VERTEIDIGUNG_CONDITION_ID]`, +4 AC dodge, kein
      Angriffsmalus, da eine volle Verteidigung keine Angriffe zulässt.
      Kranichstils +1 AC dodge gilt auch hier.)
- [ ] Wankend
- [ ] Übelkeit

### B. Gifte (`BaseCondition`, `type: "poison"`, 35 Zeilen + 6 neue generische)

Ziel laut `roadmap.md`s „Open — not wired yet": bei fehlgeschlagenem
Frequenz-Check echten `CharacterAbilityDamage`-Eintrag schreiben. Pro Zeile
aus der bestehenden `description` extrahieren, welches Attribut, welche Art
(Schaden/Verlust/Verbrennen) und welcher Würfelwert betroffen ist (die
`default_*`-Rundenfelder sind schon geparst, die Schadenswerte selbst noch
nicht) — die meisten Zeilen sollten dieselbe generische, parametrisierte
Handler-Factory teilen können (CLAUDE.md: flacher Fall, eine Factory statt
93 Einzelfunktionen), einzelne Sonderfälle (kein Attributsschaden, sondern
z. B. reiner SR-Verlust oder Unbeweglichkeit) brauchen eine eigene Funktion.
Schema für fixen vs. gewürfelten Schaden pro Fehlschlag jetzt entschieden
(`roadmap.md`, 2026-08-09er Eintrag direkt nach der Ability-damage-Zeile):
`CharacterEffect.ability_damage_fixed_amount` (fix) bzw. `EffectSaveResult.
damage_amount` (gewürfelt, vom Spieler eingetragen) — für die meisten der 35
Zeilen unten wird Letzteres der Normalfall sein, nicht die Ausnahme.

Sechs neue generische Bestiary-Gifte (ein Katalogeintrag pro Attribut, SG/
Frequenz/Schaden werden bei jeder Aktivierung frei eingetragen statt einer
fixen Katalogzeile pro Monster) — noch nicht als `BaseCondition`-Zeilen
angelegt:

- [ ] Generisches Gift (Stärke)
- [ ] Generisches Gift (Geschicklichkeit)
- [ ] Generisches Gift (Konstitution)
- [ ] Generisches Gift (Intelligenz)
- [ ] Generisches Gift (Weisheit)
- [ ] Generisches Gift (Charisma)

Bereits importierte Beispielgifte (35):

- [ ] Albtraumdämpfe
- [ ] Arsen
- [ ] Belladonna
- [ ] Blauer Ginster
- [ ] Blutwurz
- [ ] Bruntdämpfe
- [ ] Drachenschleim
- [ ] Drowgift
- [ ] Eisenhut
- [ ] Gedankenmoos
- [ ] Gestreifter Fliegenpilz
- [ ] Gift einer Riesenwespe
- [ ] Gift einer mittelgroßen Spinne
- [ ] Gift eines Großen Skorpions
- [ ] Gift eines Kleinen Tausendfüßlers
- [ ] Grünblutöl
- [ ] Grünes Regenbogengift
- [ ] Königsschlaf
- [ ] Leichnamsstaub
- [ ] Malysswurzpaste
- [ ] Nitharit
- [ ] Purpurwurmgift
- [ ] Sassonblattextrakt
- [ ] Schattenessenz
- [ ] Schierling
- [ ] Schwarzer Lotusextrakt
- [ ] Schwarzschlächterpulver
- [ ] Schwarzviperngift
- [ ] Taggitöl
- [ ] Terinavwurzel
- [ ] Todesklinge
- [ ] Todestränen
- [ ] Ungolstaub
- [ ] Wahnsinnsnebel
- [ ] Wyverngift

### C. Krankheiten (`BaseCondition`, `type: "disease"`, 11 Zeilen)

Gleiches Muster wie Gifte (Abschnitt B), inkl. geteilter Handler-Factory wo
sinnvoll — Krankheiten unterscheiden sich von Giften nur in Inkubation
statt Sofortwirkung (bereits in `incubation_remaining` modelliert), nicht im
Schadensmechanismus.

- [ ] Beulenpest
- [ ] Dämonenfieber
- [ ] Fieberwahn
- [ ] Hirnbrand
- [ ] Lepra
- [ ] Rote Qual
- [ ] Schleimiges Verderben
- [ ] Schmutzfieber
- [ ] Schüttelkrämpfe
- [ ] Teufelszuckungen
- [ ] Trübe Sieche

### D. Klassenfähigkeiten als aktive Effekte (`BaseClassAbility`, `is_persistent_effect: true`, 78 Zeilen)

Composition (welche Fähigkeit, wer sie aktivieren darf) ist seit 2026-08-07
vollständig klassifiziert (`roadmap.md` Slice 3). Stand 2026-12-25 sind es 124
Zeilen, davon 27 mit Handler; die Liste unten umfasst nur die ursprünglichen 78.
Ohne Handler erzeugt Aktivieren eine echte
`CharacterEffect`-Zeile mit Countdown, aber keinen Stat-Modifier. Text ist
bereits PRD-geprüft (`base_class_abilities.json`), nicht neu zu recherchieren
— nur in eine `Modifier`/`stack()`-Berechnung zu übersetzen. Gruppiert nach
Klasse (Klasse = welche `BaseClass`/Archetyp die Fähigkeit vergibt, nicht
Teil des Handler-Codes selbst):

**Barbar (1):** Kampfrausch

**Entfesselter Barbar (1):** Kampfrausch (eigene id, siehe roadmap.md — nicht
mit Barbars Kampfrausch geteilt)

**Barde (4):** Lied der Größe · Lied des Erfolgs · Lied des Heldenmuts ·
Lied des Mutes

**Hexenmeister (8):** Auf dunklen Schwingen · Berührung des Schicksals ·
Klauen (×2, zwei verschiedene Blutlinien-Zeilen mit gleichem Namen — per id
unterscheiden, nicht per Name) · Körperlose Gestalt · Schwingen · Schwingen
des Himmels · Verschwinden

**Kleriker (30):** Augen der Dunkelheit · Aura der Zerstörung · Aura des
Schutzes · Chaosklinge · Dornenrüstung · Fernwahrnehmung · Flinkfuß ·
Freiheit · Gegenwart des Göttlichen · Glückspilz · Hauch der Herrlichkeit ·
Hauch der Ordnung · Hauch der Resistenz · Hauch des Guten · Heilige Lanze ·
Holzfaust · Kraftschub · Macht der Götter · Meisterhafte Illusion ·
Mit-Tieren-sprechen · Nachahmungstäter · Ruf der Freiheit · Schlachtenwut ·
Schutz vor dem Tod · Sense des Bösen · Stab der Ordnung · Tanzende Waffen ·
Waffenmeister · Wahnbild · Wort der Begeisterung

**Magier (5):** Form verändern · Glück des Wahrsagers · Lebenssicht ·
Schutz · Unsichtbarkeitsfeld

**Mystiker (25):** Auf Flüssigkeit wandeln · Durch Erde gleiten · Eisenhaut ·
Eisrüstung · Energiegestalt · Feuerschwingen · Flammengestalt ·
Flammensicht · Gasförmige Gestalt · Geistwandeln · Knochenrüstung ·
Kristallblick · Letzte Offenbarung (Natur) · Lockruf des Firmaments ·
Luftbarriere · Luftschwingen · Schlachtruf · Stahlharte Haut ·
Sternenmantel · Tiefe Meditation · Unsichtbarkeit · Wasserblick ·
Wassergestalt · Windblick · Übernatürliches Band

**Schildkämpfer (2):** Aktive Verteidigung · Schildwacht

**Waldläufer (2):** Beute · Bund mit Gefährten

Pro Fähigkeit einzeln abhaken:

- [ ] Barbar: Kampfrausch — eigene Mechanik (+4 ST/KO Moralbonus statt
      fixem +2/TP-Pool, siehe `rules/classes/barbarian.py`s Docstring),
      braucht ability-score-Modifier live in HP/Angriffsbonus statt nur
      AC/Saves — separater, größerer Task, siehe `roadmap.md`.
- [x] Entfesselter Barbar: Kampfrausch — 2026-08-09 `-2 RK`/`+2 Willen`,
      2026-08-12 vervollständigt: `+2` Nahkampfangriff/-schaden (neue
      `ModifierTarget.ATTACK`/`DAMAGE`, in `sheet.py`s
      `_build_weapon_attacks`/KMB gelesen; Wurfwaffen-Schadensnuance
      bewusst nicht modelliert, da `_build_weapon_attacks` Wurf-/
      Fernkampfwaffen schon zuvor unter einem `is_ranged`-Flag
      zusammenfasst), 2 temporäre TP/TW (`Character.temporary_hit_points`,
      gesetzt bei Aktivierung), Runden/Tag als generischer Mechanismus
      (neue Tabelle `character_ability_usages` + `rules/daily_limits.py` +
      `rules/handlers.py`s `DAILY_LIMITS`-Registry — wiederverwendbar für
      jede künftige Klassen-/Rassenfähigkeit mit berechnetem Tageskontingent,
      nicht Kampfrausch-exklusiv), sowie Erschöpft-Zustand + Verfall der
      temporären TP beim Rundenende (`routers/characters.py`s
      `_expire_effect`, über die neue `ON_END`-Registry). Regressionstests
      in `tests/test_effects.py`
      (`test_entfesselter_barbar_kampfrausch_applies_ac_will_attack_damage_and_temp_hp`,
      `test_kampfrausch_daily_pool_shared_across_activations_and_auto_ends`,
      `test_kampfrausch_manual_end_preserves_pool_and_grants_erschoepft`).
- [ ] Barde: Lied der Größe
- [ ] Barde: Lied des Erfolgs
- [ ] Barde: Lied des Heldenmuts
- [ ] Barde: Lied des Mutes
- [ ] Hexenmeister: Auf dunklen Schwingen
- [ ] Hexenmeister: Berührung des Schicksals
- [ ] Hexenmeister: Klauen (Blutlinie 1)
- [ ] Hexenmeister: Klauen (Blutlinie 2)
- [ ] Hexenmeister: Körperlose Gestalt
- [ ] Hexenmeister: Schwingen
- [ ] Hexenmeister: Schwingen des Himmels
- [ ] Hexenmeister: Verschwinden
- [ ] Kleriker: Augen der Dunkelheit
- [ ] Kleriker: Aura der Zerstörung
- [ ] Kleriker: Aura des Schutzes
- [ ] Kleriker: Chaosklinge
- [ ] Kleriker: Dornenrüstung
- [ ] Kleriker: Fernwahrnehmung
- [ ] Kleriker: Flinkfuß
- [ ] Kleriker: Freiheit
- [ ] Kleriker: Gegenwart des Göttlichen
- [ ] Kleriker: Glückspilz
- [ ] Kleriker: Hauch der Herrlichkeit
- [ ] Kleriker: Hauch der Ordnung
- [ ] Kleriker: Hauch der Resistenz
- [ ] Kleriker: Hauch des Guten
- [ ] Kleriker: Heilige Lanze
- [ ] Kleriker: Holzfaust
- [ ] Kleriker: Kraftschub
- [ ] Kleriker: Macht der Götter
- [ ] Kleriker: Meisterhafte Illusion
- [ ] Kleriker: Mit-Tieren-sprechen
- [ ] Kleriker: Nachahmungstäter
- [ ] Kleriker: Ruf der Freiheit
- [ ] Kleriker: Schlachtenwut
- [ ] Kleriker: Schutz vor dem Tod
- [ ] Kleriker: Sense des Bösen
- [ ] Kleriker: Stab der Ordnung
- [ ] Kleriker: Tanzende Waffen
- [ ] Kleriker: Waffenmeister
- [ ] Kleriker: Wahnbild
- [ ] Kleriker: Wort der Begeisterung
- [ ] Magier: Form verändern
- [ ] Magier: Glück des Wahrsagers
- [ ] Magier: Lebenssicht
- [ ] Magier: Schutz
- [ ] Magier: Unsichtbarkeitsfeld
- [ ] Mystiker: Auf Flüssigkeit wandeln
- [ ] Mystiker: Durch Erde gleiten
- [ ] Mystiker: Eisenhaut
- [ ] Mystiker: Eisrüstung
- [ ] Mystiker: Energiegestalt
- [ ] Mystiker: Feuerschwingen
- [ ] Mystiker: Flammengestalt
- [ ] Mystiker: Flammensicht
- [ ] Mystiker: Gasförmige Gestalt
- [ ] Mystiker: Geistwandeln
- [ ] Mystiker: Knochenrüstung
- [ ] Mystiker: Kristallblick
- [ ] Mystiker: Letzte Offenbarung (Natur)
- [ ] Mystiker: Lockruf des Firmaments
- [x] Mystiker: Luftbarriere — 2026-09-05 neue Datei `rules/classes/mystiker.py`
      (erste Mystiker-Klassenfähigkeit, `rules/classes/__init__.py` entsprechend
      erweitert): `+4`-Rüstungsbonus zur RK (`type="armor"`, stackt korrekt
      nicht mit Rüstung/Magierrüstung), ab Stufe 7 und danach alle 4 Stufen
      +2 (`4 + 2 * max(0, (stufe-3)//4)`). Tagespool als `DAILY_LIMITS`-Eintrag
      in Stufe Stunden (nicht Runden), abgerechnet wie Kampfmagus' Arkaner
      Vorrat über `POOL_COST_AT_ACTIVATION` (1 Stunde pauschal bei Aktivierung
      fällig, nicht `advance_time`s rundenweises Abbuchen) — modelliert damit
      die PRD-Regel "muss nicht aufeinander folgen, wird aber in Einheiten
      von jeweils 1 Stunde abgerechnet" direkt: eine Aktivierung kostet immer
      genau 1 Stunde, egal wie lange sie tatsächlich aktiv bleibt oder ob sie
      vorzeitig beendet wird. `default_duration_rounds: 600`
      (`base_class_abilities.json`) belegt das Dauer-Feld im
      Aktivierungs-Popup mit exakt 1 Stunde vor (bereits bestehende, bisher
      nur für Klassenfähigkeiten-Doku fälschlich als "spells/class abilities
      haben keine Vorbelegung" beschriebene Popup-Mechanik — Kommentar in
      `ActivateEffectModal.tsx` korrigiert). Bekannte, bewusste Lücke: ein
      Spieler, der das Dauer-Feld manuell über 600 Runden hinaus verlängert
      und die Wirkung länger als 1 Stunde laufen lässt, zahlt trotzdem nur
      die eine pauschale Stunde — für längere durchgehende Nutzung ist erneutes
      Aktivieren (und erneutes Bezahlen) der korrekte Weg. Regressionstests:
      `test_luftbarriere_bills_one_whole_hour_per_activation_regardless_of_actual_duration`,
      `test_luftbarriere_armor_bonus_scales_at_level_7_and_beyond`
      (`tests/test_effects.py`). Weiterhin nicht modelliert: die
      50%-Fehlschlagchance gegen Fernkampfangriffe ab Stufe 13 (kein
      Fehlschlagchance-Mechanismus existiert irgendwo im Code).
- [x] Mystiker: Luftschwingen — Flugbewegungsrate 18 m/„Durchschnittlich“
      (ab Stufe 10: 27 m/„Perfekt“) solange aktiv, Tagesbudget 1 Minute je
      Mystiker-Stufe, pro Aktivierung eine ganze Minute abgerechnet (wie
      Luftbarriere, `POOL_COST_AT_ACTIVATION`; Standarddauer 10 Runden).
      Neuer `ModifierTarget.FLY_SPEED` (`rules/modifiers.py`), `flySpeed`/
      `flyManeuverability` auf dem Bogen, Anzeige in der Bewegung-Kachel.
      Tests: `tests/test_mystiker.py` (`test_luftschwingen_*`).
- [ ] Mystiker: Schlachtruf
- [ ] Mystiker: Stahlharte Haut
- [ ] Mystiker: Sternenmantel
- [ ] Mystiker: Tiefe Meditation
- [ ] Mystiker: Unsichtbarkeit
- [ ] Mystiker: Wasserblick
- [ ] Mystiker: Wassergestalt
- [ ] Mystiker: Windblick
- [ ] Mystiker: Übernatürliches Band
- [ ] Schildkämpfer: Aktive Verteidigung
- [ ] Schildkämpfer: Schildwacht
- [ ] Waldläufer: Beute
- [ ] Waldläufer: Bund mit Gefährten

Umbrella-Fähigkeiten bewusst **nicht** in dieser Liste, da sie kein eigenes
`is_persistent_effect` tragen (siehe `roadmap.md`): Barbars/Entfesselter
Barbars ~40 einzelne Kampfrauschkräfte und Bardes einzelne
Bardenauftritt-Lieder hängen als Sub-Effekt am jeweiligen Parent
(Kampfrausch/das aktive Lied) und werden von dessen eigenem Handler gelesen,
nicht separat aktiviert.

### E. Waffeneigenschaften (`rules/weapon_abilities.py`, eigenes `HANDLERS`, 2 Zeilen)

Einzige zwei mit eigenem Zustand statt reiner Text-Anzeige (roadmap.md,
2026-08-03 entschieden) — beide hängen vom Trägerzustand ab (Kampfrausch
aktiv / kürzlich Gegner niedergestreckt), nicht von Gegnerdaten:

- [ ] Zornig (nur während Kampfrausch aktiv)
- [ ] Kräftigend (nur nach Niederstrecken eines Gegners, solange nicht
      erschöpft/entkräftet)

### F. Rettungswurf-Erinnerung fürs UI (Entscheidung 2026-08-09, `roadmap.md`)

Wenn ein aktiver Gift-/Krankheits-Effekt fällig wird (`next_check_in == 0`),
soll das Sheet proaktiv ein Modal zeigen statt den Spieler den Effekte-Tab
selbst durchsuchen zu lassen (z. B. „Reflexwurf oder 1W3 Schaden
Geschicklichkeit"), und Erfolg/Fehlschlag + bei Fehlschlag den gewürfelten
Schadenswert direkt entgegennehmen. Voraussetzung für A–C oben, da diese
Verdrahtung erst bewirkt, dass ein Handler-Treffer überhaupt sichtbar wird:

- [ ] `BaseCondition.save_type` (`"fort"`/`"reflex"`/`"will"`) — neue Spalte,
      für alle ~79 Zeilen zu befüllen (Fort/Reflex/Will steht aktuell nur im
      `description`-Freitext), gleicher Tagging-Durchgang wie
      `activation_scope` in Slice 3.
  - [ ] Kurzer Anzeige-Text fürs Modal (z. B. „1W3 Schaden
      Geschicklichkeit") — neues geparstes Feld oder Zitat aus
      `description`, bei Umsetzung zu entscheiden.
  - [ ] `sheet.py`s `activeEffects` reicht `save_type` (+ Anzeige-Text) mit
      durch.
  - [ ] Neue Frontend-Modal-Komponente (neben `ActivateEffectModal.tsx`),
      sammelt fällige Effekte beim Laden ein, fragt sie nacheinander ab,
      ruft `POST .../effects/{id}/save-result` mit dem erweiterten Body auf.
- [ ] **Voraussetzung, noch offen**: `record_effect_save_result`
      (`routers/characters.py:829`) ruft `EFFECT_HANDLERS` noch nicht auf
      und schreibt keine `CharacterAbilityDamage` — siehe Gruppe A–C oben.

## Referenzdaten-Inhalte sind Platzhalter, keine geprüften Regeln

Die konkreten Inhalte der Referenzdaten — Fertigkeitsnamen (`base_skills.json`),
Rasseneigenschaften/-namen (`base_races.json`, `base_race_abilities.json`),
Klasseneigenschaften (`classes.json`, `base_classes.json`) usw. — sind aktuell
von einem LLM plausibel geraten, nicht aus dem tatsächlichen Pathfinder-1e-
Regelwerk extrahiert. Namen, Attributszuordnungen, Klassenfertigkeiten und
Rassenboni können daher im Detail falsch sein. Für die aktuelle Phase reicht
das aus, um das Datenmodell und alle Use Cases (Erstellung, Validierung,
Persistenz) durchzuspielen — das ist bewusst kein Blocker für die laufende
Slice-Arbeit.

- [ ] **Vor dem produktiven Einsatz**: sämtliche Seed-/Fixture-Inhalte gegen
      das echte Regelwerk prüfen und einzeln (nicht als Bulk-Ersetzung)
      korrigieren, sobald der jeweilige Datenbereich (Rassen, Klassen,
      Fertigkeiten, später Talente/Zauber/Gegenstände) strukturell
      abgeschlossen ist — betrifft `backend/app/fixtures/seed/*.json` und die
      verbleibenden `backend/app/fixtures/*.json`. Begonnen, eine Rasse/
      Klasse nach der anderen (nicht als Bulk-Ersetzung), gegen
      `prd.5footstep.de` (deutsches PF1e-SRD) als Quelle:
  Alle bisher gegen die Quelle geprüften und korrigierten Rassen/Klassen
  (Mensch, Halbling, Halb-Ork, Elf, Ork; Kämpfer inkl. Zwei-Waffen-Kämpfer/
  Schildkämpfer/Raufbold, Waldläufer, Magier, Hexenmeister, Schurke,
  Mystiker, Kleriker, Barde, Entfesselter Barbar, Barbar, Hexes
  Ork-Archetyp Narbiger Hexendoktor; diverse Nachträge zu
  Options-Gruppen/Talentpools) sind archiviert in `todos_history.md`. Noch
  offen:
  - [x] **Hexe-Archetyp Kräuterhexe (Herb Witch) ergänzt (2026-08-30)**:
        Quelle ist, anders als beim übrigen Verifizierungs-Durchlauf oben,
        d20pfsrd (offizielle Paizo-Quelle) statt `prd.5footstep.de`, da der
        Archetyp dort nicht geführt wird. `Kräuterkunde` (ersetzt die
        Hexerei der 1. Stufe: Beruf (Kräuterkundige) statt Handwerk
        (Alchemie), tägliche Heilmittel gegen Krankheit/Gift/Zustände) nach
        dem `import_ork_archetypes.py`-Muster als eigenes Skript
        (`import_herb_witch_archetype.py`). Dabei aufgefallen: die von
        Herb Witch vorausgesetzte Basis-Hexerei „Kessel" (Cauldron, Trank
        brauen als Bonustalent + Alchemie-Bonus) fehlte im Hexerei-Katalog
        komplett und wurde als für jede Hexe wählbare Hexerei nachgetragen,
        nicht nur für diesen Archetyp.
  - [x] **Klerikers Zauberliste gegen den vollen PRD-Import verifiziert;
        Mystiker teilt sich jetzt dieselbe Liste (2026-09-04)**: Abgleich
        der 558 `base_class_spells`-Zeilen für Kleriker gegen
        `app/fixtures/imported/zauber_prd_import.json` (1909 über alle
        Quellbücher gefetchte Zauber) ergab eine exakte Übereinstimmung —
        0 fehlend, 0 überzählig. Klerikers Liste ist damit entgegen der
        obigen Vermutung tatsächlich vollständig (der `build_spells_seed.py`-
        Durchgang, der sie von 0 auf 558 Zeilen brachte, war zum Zeitpunkt
        dieser Vermutung schon gelaufen, nur nicht mehr gegenübergestellt
        worden). Mystikers eigene, nur 7 Zeilen umfassende Liste stellte
        sich dagegen als etwas anderes heraus als „unvollständig": derselbe
        PRD-Import taggt exakt null Zauber mit „Mystiker" — der Mystiker
        besitzt laut Quelle gar keine eigene Zauberliste (RAW, auch in der
        eigenen „Zauber"-Klassenfähigkeit so hinterlegt: „wirkt göttliche
        Zauber von der Liste der Klerikerzauber"), die 7 Zeilen waren
        Legacy-Daten von vor dem PRD-Import. Neues `BaseClass.
        spell_list_source_id` (selbstreferenzierende FK) +
        `effective_spell_list_class_id`-Property (Muster wie
        `effective_casting_ability`) lösen das jetzt strukturell: Mystiker
        zeigt auf Kleriker, jede Stelle, die vorher `BaseClassSpell.
        base_class_id == root.id` filterte (`/api/spells-by-class`,
        Zauberauswahl-Validierung bei Erschaffung und Stufenaufstieg), löst
        jetzt über diese Property auf. Die 7 alten Mystiker-Zeilen aus Seed
        und Dev-DB entfernt. `base_class_spells_known` (die abweichenden,
        echten Orakel-Zahlen, wie viele Zauber pro Stufe bekannt sind)
        bleibt bewusst unangetast — nur der Auswahl-Pool ist geteilt, nicht
        die Anzahl. 2 neue Tests in `test_mystiker.py`, volle Suite (337)
        grün. Bardes Liste ist von dieser Prüfung nicht betroffen und bleibt
        unverifiziert.
  - [x] **Restliche Klassen offen.** Testnutzung als Priorisierungssignal
        (wie oft eine Klasse namentlich in `backend/tests/*.py` vorkommt,
        Stand 2026-07-31):

        | Klasse | Testerwähnungen |
        |---|---|
        | Kämpfer | 28 (bereits korrigiert, siehe oben) |
        | Waldläufer | 18 (bereits korrigiert, siehe oben) |
        | Magier | 18 (bereits korrigiert, siehe oben) |
        | Hexenmeister | 8 (bereits korrigiert, siehe oben) |
        | Schurke | 5 (bereits korrigiert, siehe oben) |
        | Mystiker (vormals Orakel) | 3 (bereits korrigiert, siehe oben) |
        | Kleriker | 3 (bereits korrigiert, siehe oben) |
        | Barde | 1 (bereits korrigiert, siehe oben) |
        | Barbar | 0, aber seit 2026-08-03 vollständig korrigiert (siehe oben) |
        | Druide, Mönch, Paladin | 0 |

        Zusätzlich schon teilweise real hinterlegt (unabhängig von der
        Testnutzung): Zauber-Tabellen (`base_class_spells*.json`) für Magier/
        Barde/Mystiker; Options-Gruppen (Domänen/Bindungen) für
        Druide/Waldläufer.

        **Vorschlag für die Reihenfolge:** Kämpfer, Waldläufer, Magier,
        Hexenmeister, Schurke, Mystiker und Kleriker sind erledigt (siehe
        oben) und decken zusammen bereits ~98 % der Testerwähnungen sowie
        die wichtigsten mechanischen Achsen ab (volles GAB mit Bonustalenten,
        volles GAB als Teilzeit-Zauberwirker divine-spontan, halbes GAB
        arkan-vorbereitet, halbes GAB arkan-spontan, 3/4 GAB
        fertigkeitsbasiert ohne Zauber, 3/4 GAB divine-vorbereitet mit
        Domänen). Barde/Druide/Mönch/Paladin haben aktuell keine oder kaum
        Testabdeckung und sind — analog zu Zwerg/Gnom/Halbelf bei den
        Rassen — gute Kandidaten, um sie beim nächsten Aufräumdurchgang als
        ungeprüftes Platzhaltermaterial zu entfernen, statt sie einzeln zu
        verifizieren. Barbar ist davon ausgenommen und inzwischen vollständig
        korrigiert (siehe `todos_history.md`) — ein Löschen hätte jetzt echte,
        sourced Daten verworfen statt geratenes Platzhaltermaterial.
        **Überholt für Druide/Mönch/Paladin:** Mönch ist inzwischen
        vollständig importiert; Druide (2026-10-15, `import_druide.py`) und
        Paladin werden als Voraussetzung für Tiergefährten voll ausgebaut
        statt entfernt (`roadmap.md` Slice 10, Schritte 0a/0b). Paladin
        erledigt 2026-10-17 (`import_paladin.py`, `rules/classes/paladin.py`).
        **2026-12-25 am Code geprüft:** alle Klassen der Tabelle sind
        inzwischen importiert, auch Druide, Mönch und Paladin.

  - [ ] **Bardes Zauberliste ungeprüft** (abgespalten 2026-12-25): noch nicht
        gegen den vollen PRD-Import abgeglichen, anders als die des Klerikers.
  - [ ] **Bekannte Berechnungslücken, entdeckt bei der Halbling-Korrektur**
        (nicht Halbling-spezifisch, betrifft potenziell jede Rasse):
    - Volksboni auf Rettungswürfe (z. B. Halblingsglück +1 auf alle RW,
          Furchtlos +2 gegen Furcht) und auf Fertigkeitswürfe (z. B. Wendig,
          Geschärfte Sinne) fließen nirgends in `Character.saves` bzw. die
          Fertigkeitsberechnung in `sheet.py`s `_build_skills` ein — anders
          als Menschs „Geschult" (Slice: Mensch-Korrektur) wurde das hier
          nicht mitgebaut, weil `Character.saves` aktuell eine reine
          Modell-Property ohne DB-Zugriff ist; das bräuchte einen eigenen
          Architekturschritt (ähnlich der Modifier-Stacking-Lösung aus
          Slice 4), keinen Nebeneffekt einer Rassen-Korrektur.
    - Gewählte Alternativmerkmale, die eine andere Rassen-Berechnung
          überschreiben sollten (z. B. „Schnell zu Fuß" müsste die
          Bewegungsrate auf 9 m ändern), wirken sich aktuell nicht aus:
          `rules/speed.py`s `race_speed()` liest nur die
          nicht-alternativen Grants, nicht `CharacterRacialChoice` (die
          gewählten `alt_traits`). Composition (welches Merkmal gewählt
          wurde) ist korrekt gespeichert, die Auswirkung auf die
          Berechnung fehlt noch.

## UI-Mocks — Offene Punkte

Abgleich der bestehenden Mocks (`pathfinder-mock.html` — Charakterbogen,
`pathfinder-character-creation-mock.html` — Charaktererstellung,
`pathfinder-levelup-mock.html` — Stufenaufstieg) gegen `requirements_v2.md`.

### MVP-relevant

- [x] **Rast-/Zeitmechanik (Grundmechanik)**: `pathfinder-mock.html` hat jetzt eine Zeit-Button-Gruppe im Effekte-Panel (+1 Runde / +1 Minute / +1 Stunde / +1 Tag), die Rundenzahlen auf den Effekte-Seals herunterzählt und abgelaufene Effekte in die „Verfügbar"-Liste zurückschiebt; „+1 Tag" schließt eine Rast ein und löscht alle aktiven Effekte/Zaubervorbereitungen. Offene Teil-Punkte dazu:
  - [ ] **Kurze Rast vs. Tageswechsel nicht unterschieden**: „+1 Tag" behandelt Rast und Tageswechsel aktuell als ein und dasselbe. Falls später eine kurze Rast (ohne vollen Tagesfortschritt, z. B. Zauber-Vorbereitung erneuern ohne Kalender weiterzuschalten) benötigt wird, braucht es einen eigenen Button/eigene Logik.
  - [ ] **Tagesbasierte Effekte (Gift-/Krankheitsfolgeschaden) nicht modelliert**: Die aktuelle Logik kennt nur Rundenzähler und einen kompletten Reset bei „+1 Tag". Effekte, die täglich neu ausgewertet werden müssen (z. B. Gift mit Folgeschaden nach 24h, Krankheitsverlauf), werden nicht simuliert.
  - [x] Nur im Charakterbogen-Mock umgesetzt, keine Session-/Datenpersistenz (rein clientseitiger DOM-Zustand, kein Speichern).
        **2026-12-25 am Code geprüft:** in der echten App gespeichert (`POST
        .../advance-time`, `.../effects`).
- [ ] **Zustand/Effekt frei hinzufügen**: Die „Verfügbaren Zustände" im Charakterbogen sind eine feste, vordefinierte Liste zum Aktivieren. Es fehlt eine Möglichkeit, einen neuen Zustand/Effekt mit frei wählbarer Dauer manuell einzutragen (z. B. ein vom Spielleiter verhängtes Gift mit 5 Runden Dauer).
- [x] **Zauberbuch als laufende Inventarliste**: Laut Requirement 2.2 soll das Zauberbuch „wie das Inventar verwaltet" werden (Zauber hinzufügen/entfernen über die Zeit, z. B. nach Fund einer Schriftrolle). Aktuell existiert das nur als einmaliger Picker bei Erstellung/Stufenaufstieg — keine „Zauber zum Zauberbuch hinzufügen"-Aktion im laufenden Charakterbogen.
      **2026-12-25 am Code geprüft:** im Bogen umgesetzt (`Spellbook.tsx`,
      `POST`/`DELETE .../spellbook`).
- [~] **Charakterliste/-verwaltung**: Der Header-Picker für „Charakter" in `pathfinder-mock.html` ist nur ein Dropdown-Stub. Es fehlt eine echte Übersicht (Liste/Karten) aller eigenen Charaktere zum Auswählen, Umbenennen oder Löschen.
      **2026-12-25 am Code geprüft:** Auswahl im Header umgesetzt. Offen:
      Umbenennen und Löschen ändern nur den Sitzungszustand
      (`AppStateContext.tsx`) und sind nach dem Neuladen weg, obwohl
      `PATCH`/`DELETE /api/characters/{id}` existieren.
- [x] **Nutzerverwaltung**: Der „+ Neuer Nutzer"-Button im Header ist ebenfalls nur ein Platzhalter ohne zugehörigen Mock.
      **2026-12-25 am Code geprüft:** Anlegen und Auswählen funktionieren
      (`POST`/`GET /api/users`).
- [ ] **Regelhilfe/Kompendium**: Requirement 2 verlangt „Regelhilfe mit Regeltexten zu Fähigkeiten". Die bestehende Suche im Charakterbogen durchsucht nur die Daten des aktuellen Charakters, nicht eine durchsuchbare Regel-Datenbank (Talente, Zauber, Klassenfähigkeiten mit vollem Text).
- [~] **Mehrere Archetypen pro Klasse**: Requirement 2.1 erlaubt mehrere, sich nicht widersprechende Archetypen gleichzeitig auf einer Klasse. Die Wizards (Erstellung & Stufenaufstieg) haben aktuell nur ein Einzel-Dropdown pro Klasse, keinen Mehrfach-Picker mit Konfliktprüfung.
      **2026-12-25 am Code geprüft:** Mehrfachauswahl ist in beiden Wizards
      umgesetzt; offen bleibt nur die Konfliktprüfung.

### Bekannte Detail-Lücken in den bestehenden Mocks

- [x] **Keine Anzeige für temporäre Trefferpunkte** (im alten `pathfinder-mock.html` weiterhin so — dieser Punkt betraf nur den echten Stack): 2026-08-11 nachgezogen — `Character.temporary_hit_points` (Spalte + `PATCH .../hp`, absorbiert vor echtem Schaden, verfällt statt sich in Schaden umzuwandeln, siehe `HpAdjust`s Docstring) plus `VitalsBar.tsx`s Popover-Feld. 2026-08-12: erster echter Setzer — Entfesselter Barbars Kampfrausch (siehe oben), verfällt automatisch beim Rundenende der Fähigkeit (`_expire_effect`). `pathfinder-mock.html` selbst bleibt unverändert (Referenz-Mockup, kein aktives Ziel mehr für UI-Änderungen).
- [x] **Kämpfer-Bonustalent**: Der Kämpfer bekommt zusätzlich zum normalen Talent auf ungeraden Stufen ein Bonus-Kampftalent auf jeder geraden Stufe. Das würde die Zähllogik im Talente-Schritt selbst ändern (nicht nur eine neue Auswahlgruppe) und ist im Stufenaufstiegs-Mock bewusst noch nicht umgesetzt.
      **2026-12-25 am Code geprüft:** im echten Stufenaufstieg umgesetzt
      (`LevelFeatStep.tsx`).
- [ ] **Terminologie „Zauberbuch"**: Im Charakterbogen-Mock ist der Ausrüstungs-Tab für die Waldläufer-Zaubervorbereitung mit „Zauberbuch" beschriftet, obwohl der Waldläufer ein göttlicher, vorbereitender Zauberwirker ohne echtes Zauberbuch ist (nur arkane Vorbereiter wie der Magier führen laut Requirement 2.2 ein Zauberbuch).

### Später / Ausblick (laut Requirements bewusst nicht MVP)

- [ ] Klassen-/Archetypen-Referenztabelle („Archetypen werden in der Klassen-Tabelle verlinkt", Requirement 2.1)
- [ ] Echte Mehrsprachigkeit DE/EN — aktuell nur ein Sprach-Dropdown ohne übersetzte Inhalte
- [ ] Auth-/Login-Flow (laut MVP-Abgrenzung, Requirements Abschnitt 7, bewusst ausgeklammert)

## Backend-Endpunkte — Status

Vollständige Beschreibung/Zweck je Endpunkt in `readme.md` (Abschnitt „API Endpoints"). Alle Pfad-IDs (`character_id`, `user_id`, `item_id`, `effect_id`, `spell_id`, `slot_id`, …) sind als UUID zu behandeln, analog zu den `uuid id`-Feldern im ER-Diagramm in `readme.md`. Der Sammelstatus hier dient als Fortschritts-Checkliste; `readme.md` bleibt die inhaltliche Doku.

Legende: ✅ implementiert (Mock/Fixture, GET-only) · ❌ nicht implementiert

**Referenzdaten** — alle ✅ implementiert (`GET /api/races` seit Slice 2, `GET /api/skills`/`GET /api/feats`/`GET /api/traits`/`GET /api/spells`/`GET /api/spells-by-class`/`GET /api/items` seit Slice 3 echte Datenbank, Rest Mock/Fixture in `backend/app/main.py`):
- [x] `GET /api/races`, `GET /api/skills`, `GET /api/feats`, `GET /api/traits`, `GET /api/spells`, `GET /api/spells-by-class`, `GET /api/items` (Datenbank), `GET /api/classes` (Fixture, überlagert mit Datenbank-Feldern — siehe `readme.md`), `GET /api/abilities`, `GET /api/point-buy-costs`, `GET /api/effects`, `GET /api/class-level-options` (Fixture)
- [x] `GET /api/characters/{character_id}`, `GET /api/characters/{character_id}/progression`

**Nutzerverwaltung** — alle ✅ implementiert (echte `users`-Tabelle, `backend/app/routers/users.py`):
- [x] `POST /api/users`
- [x] `GET /api/users`
- [x] `PATCH /api/users/{user_id}` (Backend + Tests vorhanden, noch kein Frontend-UI dafür)

**Charakterverwaltung** — ✅ bis auf den optionalen Draft:
- [x] `GET /api/users/{user_id}/characters`
- [x] `POST /api/characters`
- [x] `GET /api/characters/{character_id}` (zusammengeführt mit dem bestehenden Mock-Fixture-Endpunkt)
- [x] `PATCH /api/characters/{character_id}`
- [x] `DELETE /api/characters/{character_id}` — Fix 2026-08-04: `Character.racial_choices` hatte keine `cascade="all, delete-orphan"` (im Gegensatz zu `levels`/`class_options`/`class_memberships`/`gear`), dadurch 500 beim Löschen jedes Charakters mit einer Rasse-Wahl (freier Attributsbonus wie beim Menschen, oder ein Alt-Trait) — SQLAlchemy versuchte `character_racial_choices.character_id` auf NULL zu setzen statt die Zeile zu löschen, aber die Spalte ist nicht nullable. Beim Aufräumen von Testdaten entdeckt, nicht vom Nutzer gemeldet. Regressionstest ergänzt.
- [ ] `PUT /api/characters/{character_id}/draft` (optional, Auto-Save)

**Stufenaufstieg** — alle ✅ implementiert:
- [x] `POST /api/characters/{character_id}/level-up`
- [x] `GET /api/characters/{character_id}/history`

**Vitalwerte/Kampf**:
- [x] `PATCH /api/characters/{character_id}/hp` (2026-08-04) — signed `delta`
      auf aktuelle TP (positiv heilt, negativ Schaden), persistiert invers
      als `Character.damage_taken` (weiterhin nie die verbleibenden TP
      selbst). Schaden wird bei `hp_max` gekappt (keine negativen aktuellen
      TP), Heilung über `hp_max` hinaus bewusst nicht gekappt (zeigt sich als
      negatives `damage_taken`, gleiche Konvention wie das Sheet-`VitalsBar`
      bisher schon lokal simuliert hat). `CharacterSheetPage.tsx`s
      `handleApplyHp` ruft das jetzt für echte (Datenbank-)Charaktere auf
      statt nur lokalen State zu mutieren; die beiden Mock-Fixture-Charaktere
      bleiben rein lokal (kein Backing-Row).

**Zustände/Effekte/Zeit** — ✅ bis auf freie Effekte:
- [x] `POST /api/characters/{character_id}/effects` (statt des geplanten `.../effects/{effect_id}/activate`)
- [x] `DELETE /api/characters/{character_id}/effects/{active_effect_id}`
- [ ] `POST /api/characters/{character_id}/effects/custom`
- [x] `POST /api/characters/{character_id}/advance-time`
- [x] `POST /api/characters/{character_id}/rest` (kein Button in der App; „+1 Tag" schließt die Rast ein)

**Zauber** — bekannte Zauber/Zauberbuch (Slice 3) ✅, Vorbereiten/Wirken pro Tag für arkan-/göttlich-vorbereitende Klassen (Slice 6) ✅ (2026-08-24), spontane Zauberwirker ✅:
- [x] `POST /api/characters/{character_id}/spells/{spell_id}/cast` — verbraucht eine vorbereitete Kopie, 422 sobald alle vorbereiteten Kopien dieses Zaubers heute schon gewirkt sind.
- [x] `POST /api/characters/{character_id}/spells/{spell_id}/prepare` — mehrfaches Vorbereiten desselben Zaubers erlaubt (`CharacterSpellPreparation.prepared_count`), begrenzt durch echte Zauberplätze/Tag (`base_class_spells_known.spells_per_day` + Boni-Zauber nach Attributsmodifikator, `rules/spells.py`).
- [x] `DELETE /api/characters/{character_id}/spells/{spell_id}/prepare`
- [x] `POST`/`DELETE .../rest` und `.../advance-time` (unit=day) setzen alle Vorbereitungen vollständig zurück (`rules/daily_limits.py`'s `reset_spell_preparations`) — Requirement §2.2: vorbereitete *und* verbrauchte Zauber werden gemeinsam zurückgesetzt, kein reines Verbrauchs-Reset.
- [x] `POST /api/characters/{character_id}/spellbook` (nur arkan-vorbereitende Klassen, siehe `roadmap.md`)
- [x] `DELETE /api/characters/{character_id}/spellbook/{spell_id}`
- [x] `POST /api/characters` (`spell_ids`) — bekannte Zauber/Zauberbuch bei Erstellung, real gegen `BaseClassSpellsKnown` validiert
- [x] Im Charakterbogen verdrahtet: `SheetTabs.tsx` (Zauber-Leiste, nur vorbereitete Zauber, Klick = Wirken) und `Spellbook.tsx` (Zauberbuch, +/- Stepper zum Vorbereiten/Entfernen) rufen jetzt für echte Charaktere die echten Endpoints auf (`CharacterSheetPage.tsx`'s `handleCastSpell`/`handlePrepareSpell`/`handleUnprepareSpell`) statt nur lokalen Session-State zu ändern.
- [x] **Bugfix im selben Zug**: göttlich-vorbereitende Klassen (Kleriker/Druide/Waldläufer) hatten in `sheet.py` überhaupt keine Zauberdaten (`spellsKnown`/`spellbook` blieben leer) — `_build_prepared_spell_grades` deckt jetzt beide Vorbereitungsarten ab (arkan: Zauberbuch als Kandidatenliste; göttlich: volle Klassenliste ohne Zauberbuch, `requirements_v2.md` §2.2). `base_class_spells_known` hatte für diese drei Klassen zudem gar keine Zeilen (Grad-Freischaltung fehlte komplett) — per `build_spells_per_day_seed.py` nachgezogen, Werte direkt von den PRD-Klassenseiten verifiziert.
- [x] **Zwei Korrekturen nach erstem Review (2026-08-24)**:
  - Zaubertricks (Grad 0) sind laut RAW nie verbraucht — einmal vorbereitet, beliebig oft am Tag wirkbar. `POST .../cast` prüft/erhöht `usedCount` jetzt nur noch für Grad ≥1; ein vorbereiteter Zaubertrick bleibt immer "frei".
  - Kampfmagus-Archetypen (Kensai, Seelenschmied, Skirnir, Zauberstreiter) haben "Vermindertes Zauberwirken" (−1 Zauberplatz pro Grad, Minimum 0, *vor* dem Attributs-Bonuszauber) — bislang nie mechanisch wirksam, da es vor `spells_per_day` gar keinen Hebel dafür gab (`import_kampfmagus_archetypes.py`'s eigene Doku hatte das schon so vermerkt). Jetzt in `rules/classes/kampfmagus.py`'s `SPELL_SLOT_DELTA` (neue, gleich benannte Registry-Familie in `rules/handlers.py`, nach demselben dreistufigen Merge-Muster wie `DAILY_LIMITS`), gelesen von `total_spell_slots` über die bereits vorhandenen `granted_ability_ids`.
- [x] **Cast-Bestätigungs-Popup (2026-08-24)**: Klick auf einen Zauber in der Zauber-Leiste öffnet jetzt `CastSpellModal.tsx` (Komponenten + vollständige Beschreibung + Restkontingent, Buttons "Wirken"/"Abbrechen") statt sofort zu wirken — gebaut nach dem Muster von `UseAbilityModal.tsx`. `sheet.py`'s `_build_prepared_spell_grades` liefert dafür pro Zauber neu `description` (`BaseSpell.description`) und ein vorformatiertes `components`-Feld (`_format_spell_components`, tradition-aufgelöst über `BaseSpellComponent`) — "—" wenn für den Zauber/die Tradition noch keine Komponentendaten importiert sind (betrifft aktuell die meisten Zauber, nur 23 von ~1600 `BaseSpellComponent`-Zeilen existieren; vorbestehende Datenlücke, kein neuer Bug).
- [x] **Bonuszauber-Tabelle war falsch, jetzt korrigiert (2026-08-24)**: die ursprünglich implementierte Formel (`mod >= 2×Grad−1`, max. 1 Bonuszauber pro Grad) war schlicht falsch — die reale Tabelle "Attributsmodifikatoren und zusätzliche Zauber pro Tag" gibt Bonuszauber bereits ab `Mod ≥ Grad` und die Anzahl steigt alle 4 weiteren Mod-Punkte um 1 (nicht dauerhaft bei 1 gedeckelt). Neue Formel in `rules/spells.py`'s `bonus_spells_from_mod`: `(mod − grad) // 4 + 1` (gegen die reale Tabelle bis Mod +17 zellenweise verifiziert). Zusätzlich, bewusst **abweichend von RAW** (Projektentscheidung, nicht offizielle Regel): ein Bonuszauber für einen noch gesperrten (zu hohen) Grad verfällt bei uns nicht, sondern wird auf den höchsten aktuell zugänglichen Grad umgelegt (`folded_bonus_spells`) — gilt generell für jeden vorbereitenden Zauberwirker, nicht nur für Kensai. Beispiel Iben ben Mercator (Kensai, Stufe 1, IN-Mod +3): Grad 1 = 0 (reduzierte Basis) + 1 (eigener Bonus) + 1 (umgelegt von Grad 2) + 1 (umgelegt von Grad 3) = 3 Plätze.
- [x] **Geplant (Konzept steht, 2026-09-05)**: spontane Zauberwirker (Barde/Hexenmeister/Mystiker) — reiner Zauberplätze-pro-Grad-Pool ohne Vorbereitungsschritt, keine Erweiterung der `CharacterSpellPreparation`-Tabelle. Volles Konzept in `roadmap.md`s Slice-6-Eintrag: neue Tabelle `CharacterSpellSlotUsage` (Grad-Pool, lazy-default wie `CharacterAbilityUsage`); jeder bekannte Zauber gilt in `sheet.py` unconditional als `preparedCount: 1` ("als vorbereitet deklariert"); `usedCount` wird nie gespeichert, sondern bei jedem Lesen live aus dem Grad-Pool abgeleitet (frei, solange der eigene oder ein höherer Grad noch Plätze hat — kein expliziter Reset-Schritt nötig, da nichts pro Zauber persistiert wird); `cast_spell` verbraucht analog aufsteigend den ersten Grad mit freiem Platz; Rest/Tageswechsel löscht die Pool-Zeilen. `sheet.py` liefert bis dahin weiterhin bewusst leere `spellsKnown`/`spellbook`-Listen für diese Klassen statt eines veralteten Platzhalters.
      **2026-12-25 am Code geprüft:** umgesetzt (`CharacterSpellSlotUsage`,
      spontaner Zweig in `sheet.py` und `cast_spell`).
- [ ] **Offen (bewusst nicht in diesem Durchgang)**: Zauberplatz-Rückerstattung (Perle der Macht, Kampfmagus-Zauberrückruf) — beide existieren nur als Katalogeinträge (Item/Talent), ohne Verknüpfung zum neuen Vorbereitungssystem. Würde auf `CharacterSpellPreparation` aufsetzen, sobald benötigt.
- [x] **Zauberbuch hinzufügen/entfernen im Sheet jetzt echt verdrahtet (2026-09-13)**: `AddSpellRow` in `Spellbook.tsx` ist kein Freitextfeld mehr, sondern ein `<select>` aus echten Katalogzaubern (`GET /api/spells-by-class`, dieselbe Quelle wie der Erstellungs-/Stufenaufstiegs-Picker), gefiltert auf den Grad der Zeile und auf noch nicht bekannte Zauber, gated auf `spellType === "arcane-prepared"` (die einzige Zauberwirker-Art, die `POST .../spellbook` akzeptiert). `sheet.py` liefert dafür neu `baseClassId`/`spellType` pro Grad-Eintrag. `CharacterSheetPage.tsx`s `handleAddSpellToBook`/`handleRemoveSpellFromBook` rufen für echte Charaktere jetzt `POST`/`DELETE .../spellbook` auf statt nur lokalen Session-State zu ändern; die beiden Mock-Fixtures fallen weiterhin auf reinen Session-State zurück (kein Backend-Charakter dahinter).

**Ausrüstung/Inventar** — Startausrüstung bei Erstellung (Slice 3) ✅, laufende Inventarverwaltung (Slice 4) ✅ für alle Ausrüstungsplätze:
- [x] `POST /api/characters` (`gear`) — Startausrüstung aus dem echten `base_items`-Katalog (Name/Kategorie/Preis), rein deskriptiv gespeichert (`CharacterGear`, direkt am Charakter statt pro Stufe wie Talente/Wesenszüge, da Ausrüstung jederzeit im Spiel dazukommt/verschwindet).
- [x] `PATCH /api/characters/{id}/coins` — Münzbörse (PM/GM/SM/KM, absolute Anzahlen, kein automatisches Wechseln); `POST /api/characters` nimmt `gold` (Startgold in GM), der Rest nach Startausrüstung wird zur Startbörse (2026-12-08).
- [x] `POST /api/characters/{character_id}/gear`, `PATCH /api/characters/{character_id}/gear/{item_id}`, `DELETE /api/characters/{character_id}/gear/{item_id}`, `PUT /api/characters/{character_id}/slots/{slot_key}` — echt implementiert (`backend/app/routers/characters.py`), siehe `roadmap.md` Slice 4. `slot_key` ist aktuell auf `"ruestung"`/`"schild"` beschränkt — nur diese zwei haben echte mechanische Katalogdaten (`BaseItem.ac_bonus`/`max_dex_bonus`, echte PF1e-SRD-Werte für die 6 Rüstungs-/2 Schild-Einträge in `base_items.json`). Die Rüstungsklasse (`armorClass`) wird in `sheet.py` daraus real berechnet (inkl. Dex-Bonus-Deckelung durch schwere Rüstung), nicht mehr nur ein Platzhalter.
- [x] Die übrigen 12 „Wondrous Item"-Plätze (Ring, Gürtel, Amulett, …) bleiben bewusst rein kosmetisch/nur im Frontend — dafür existieren noch keine echten Katalogeinträge (die Fixture-Charaktere zeigen dort nur handgetippte Flavor-Strings), und deren mechanische Werte jetzt zu erfinden wäre genau das in diesem Dokument oben beschriebene Rateinhalt-Problem, kein Schema-Lücke.
      **2026-12-25 am Code geprüft:** umgesetzt: echte Katalogeinträge für
      alle Plätze, gespeichert über `PUT .../slots/{slot_key}`
      (`rules/equipment_slots.py`).

**Waffen-/Rüstungskompetenz** — Waffenkompetenz-Malus ✅ (2026-08-25), Rüstungskompetenz/arkaner Patzer weiterhin ❌:
- [x] **Waffenkompetenz-Malus (2026-08-25)**: Bis dahin existierte im ganzen Projekt kein Proficiency-System — alle 13 "Umgang mit Waffen und Rüstungen"-Klassenfertigkeiten (jede Klasse) waren reiner Text ohne Handler, aufgeworfen bei der Umsetzung von Kampfmagus/Kensai. Neu: `rules/proficiency.py` löst aus `BaseClassAbilityGrantedFeat` (automatischer Klassen-Grant) plus tatsächlich gewählten Talenten auf, welche `BaseItem.weapon_type`-Kategorien (einfach/Kriegswaffe/exotisch) ein Charakter beherrscht; `sheet.py`s `_build_weapon_attacks` zieht bei einer nicht beherrschten Waffe PF1e's -4-Angriffsmalus ab und zeigt "Nicht geübt (-4)" als Waffen-Notiz. Wirkt automatisch für jede Klasse mit vorhandenen `BaseClassAbilityGrantedFeat`-Daten, nicht nur Kampfmagus/Kensai — reine Berechnung über bereits vorhandene Kompositionsdaten, kein neuer Klassen-Handler nötig (CLAUDE.mds Komposition-vs-Berechnung-Prinzip). Kensai-Fixture-Lücke dabei geschlossen: `base_class_ability_granted_feats.json` hatte für die Kensai-Variante von "Umgang mit Waffen und Rüstungen" bisher gar keine Zeile (nicht einmal die einfachen Waffen).
- [x] **Kensais freie Einzelwaffen-Wahl + Archetyp-Bonustalent-Slots als neues Konzept (2026-08-25)**: "Umgang mit Kriegswaffen"/"Umgang mit exotischen Waffen" sind jetzt dual-natured — automatisch von einer Klasse verliehen (z. B. Kämpfer) bleiben sie blanket-Kategorie; von einem Spieler selbst gewählt (`sub_choice_type="weapon"`, wie Waffenfokus) benennen sie stattdessen eine einzelne Waffe (`rules/proficiency.py`s Moduldocstring). Kensais Fertigkeit ist dafür jetzt ein echter, automatisch gezählter Bonustalent-Slot (`BONUS_FEAT_SLOT_ABILITY_IDS`) — dafür musste `rules/feat_slots.py`s `class_bonus_feat_slot_count` erstmals auch Archetyp-Grants zählen (bisher nur Wurzelklassen/Rasse), inklusive Pendant im `/api/classes`-Endpunkt (neues Feld `archetypeBonusFeatLevels`) und im Frontend (`featMax` in `creationCalculations.ts`) — eine wiederverwendbare Fähigkeit für jeden künftigen Archetyp mit eigenem Bonustalent, nicht nur Kensai. `base_class_ability_feat_options.json` bekam die passende Eligibility-Liste (beide Feats als Kandidaten) — wird aber, wie bei jedem anderen Bonustalent-Slot in diesem Projekt (Kämpfer, Magier, …), serverseitig noch nicht erzwungen, nur als Datenmodell hinterlegt (`BaseClassAbilityFeatOption`s Docstring).
- [x] **Offen (bewusst nicht in diesem Durchgang)**: Rüstungskompetenz-Malus (Nichtwaffenkundig bei Rüstung) — **erledigt 2026-10-17** mit dem Rüstungsmalus (`rules/armor.py`) — hängt am fehlenden Armor-Check-Penalty-Feld, siehe "Rüstungsmalus (Armor Check Penalty) fehlt komplett" oben; die "Umgang mit Waffen und Rüstungen"-Fertigkeiten zeigen den Rüstungsteil weiterhin nur als Text.
- [ ] **Offen (bewusst nicht in diesem Durchgang)**: arkaner Patzer (Zauberpatzerchance bei mittelschwerer/schwerer Rüstung bzw. Schild) — kein Zauberpatzer-System existiert irgendwo im Projekt (0 Treffer bei der Recherche), beträfe nicht nur Kampfmagus/Kensai, sondern jeden arkanen Zauberwirker. Kampfmagus'/Kensais Ausnahme-Regel für leichte Rüstung bleibt entsprechend Text.
- [ ] Feuerwaffen (`BaseItem.weapon_type == "firearm"`) sind an keine Kompetenz-Kategorie angebunden — PF1e-RAW bräuchte dafür eine eigene "Umgang mit Feuerwaffen"-Ausprägung der Exotische-Waffen-Kompetenz, die es in den Fixtures nicht gibt. Jede equippte Feuerwaffe zeigt deshalb aktuell immer den Nichtwaffenkundig-Malus — eine harmlose Vereinfachung, da derzeit keine Klasse Feuerwaffenkompetenz vergibt (`rules/proficiency.py`s Docstring).

**Charakterhintergrund** — alle ❌ nicht implementiert:
- [ ] `GET /api/characters/{character_id}/background`
- [ ] `PUT /api/characters/{character_id}/background`

**Regelwerk/Referenz** — ❌ nicht implementiert:
- [ ] `GET /api/compendium/search?q=`

## React-Frontend — Fehlende UI-Elemente / Bugs (Stand aktueller Scaffold)

**Hinweis 2026-12-25:** Der folgende Absatz und mehrere erledigte Punkte beschreiben den frühen Scaffold. Wizards und Charakterbogen speichern inzwischen über das Backend (`apiPost`/`apiPatch`/`apiPut`/`apiDelete`).

Ergänzung zu „UI-Mocks — Offene Punkte" oben: dort ging es um die drei statischen HTML-Mocks, die folgenden Punkte sind im aktuellen React-Scaffold (`frontend/src/`) bestätigt. `frontend/src/api/client.ts` hat weiterhin nur `apiGet` — es existiert keinerlei Schreib-Infrastruktur zum Backend. Ein erster Batch (unten mit [x]) wurde als reine Frontend-/Local-State-Lösung umgesetzt: ein neuer `AppStateContext` (`frontend/src/state/AppStateContext.tsx`) hält Nutzer-/Charakterliste, aktuelle Auswahl und Level-up-Overrides session-lokal (kein Backend-Write, geht beim Neuladen weiterhin verloren). Dafür gibt es jetzt einen zweiten Charakter-Fixture (`character_2.json`/`progression_2.json`, ein Kämpfer), damit der Charakter-Picker echt zwischen zwei vom Backend geladenen Charakteren wechselt.

- [x] **Nutzer-Picker im Header ist reiner Platzhalter**: `AppHeader.tsx` zeigt jetzt eine echte Dropdown-Liste (`useAppState().users`) mit Auswahl-Handler.
- [x] **„+ Neuer Nutzer"-Button ohne Funktion**: öffnet ein Inline-Formular, ruft `addUser()` im Context auf.
- [x] **Charakter-Picker im Header ist reiner Platzhalter**: echte Dropdown-Liste über `characterIds`, inkl. Umbenennen/Löschen pro Zeile.
- [x] **Keine Charakterliste/-verwaltung**: als Popover am Charakter-Picker gelöst (Auswählen/Umbenennen/Löschen), keine eigene Seite. Charaktere sind jetzt einem Nutzer zugeordnet (`characterOwners` im `AppStateContext`) — der Picker zeigt nur die Charaktere des aktuell gewählten Nutzers; ein neu angelegter Nutzer startet ohne Charaktere (Empty State „Kein Charakter" im Sheet statt eines geleakten fremden Charakters). Da der Erstellungs-Assistent weiterhin keinen Charakter in den Store schreibt (siehe unten), hat ein neuer Nutzer aktuell keinen Weg, in derselben Sitzung einen eigenen Charakter zu bekommen.
- [x] **Zustände/Zauber im Effekte-Panel nicht aktivierbar**: `AvailableSeal` hat jetzt `onClick` → `handleActivateEffect`.
- [x] **Kein vorzeitiges Entfernen eines aktiven Effekts**: „✕"-Button an jedem aktiven Siegel.
- [x] **Kein Freitext-Zustand/Effekt mit frei wählbarer Dauer**: „+ Eigener Zustand"-Formular im Effekte-Panel (Name + optionale Rundenzahl, leer = „bis Rast"). **Gilt nur für die Fixture-Charaktere**; echte Charaktere haben seit 2026-12-28 „+ Eigenes Gift / Krankheit" (`roadmap.md` Slice 5), aber keinen freien Zustand.
- [x] **Kurze Rast vs. Tageswechsel weiterhin nicht unterschieden**: eigener „Kurze Rast"-Button (löst nur „bis Rast"-Effekte auf + erneuert Zauberplätze, ohne Rundenzähler zu verändern); „+1 Tag" behandelt einen Tag jetzt als endliche Rundenzahl (24 h) statt alle Effekte pauschal zu löschen, und schließt zusätzlich eine Rast ein.
- [ ] **Tagesbasierte Folgeeffekte (Gift/Krankheit) weiterhin nicht modelliert** — bewusst zurückgestellt, eigene Simulationslogik nötig. Teilweise erledigt 2026-12-28: „+1 Tag" zählt Inkubation/Frequenz herunter, eigene Gifte/Krankheiten verursachen Attributsschaden; die Katalog-Einträge noch nicht.
- [x] **Zauberbuch/bekannte Zauber nicht als laufende Inventarliste im Sheet editierbar**: „+ Zauber hinzufügen" / „✕" pro Zauber in `Spellbook.tsx`, analog zur Ausrüstungsliste. Bleibt reiner Session-State — die neuen echten Backend-Endpunkte (`POST`/`DELETE .../spellbook`, roadmap Slice 3) sind noch nicht angebunden, da `Spellbook.tsx`/`CharacterSheetPage.tsx` weiterhin komplett auf den beiden Mock-Charakter-Fixtures laufen, nicht auf einem echten Backend-Charakter.
- [x] **Item-Detail-Modal nicht an Item-ID gebunden (Bug)**: `ItemDetailModal` bekommt jetzt das echte `GearItem` (nicht nur den Namen), seedet seinen State pro Item-ID neu und schreibt Verstärkung/Eigenschaften über `onSave` zurück in `character.gear` (`GearItem` hat dafür neue optionale Felder `enhancement`/`properties`).
- [x] **Ausrüstungs-Slots nicht ans Inventar gekoppelt / AC nicht neu berechnet**: für Rüstung/Schild jetzt echt umgesetzt (roadmap Slice 4) — Anlegen/Ablegen ruft `PUT /api/characters/{id}/slots/{slot_key}` auf, `armorClass` wird serverseitig aus den ausgerüsteten Gegenständen berechnet (`backend/app/sheet.py`, `backend/app/rules/modifiers.py`), nicht im Frontend. Die übrigen 12 Ausrüstungsplätze (Ring, Gürtel, Amulett, …) bleiben weiterhin rein kosmetisch — keine echten Katalogeinträge dafür, siehe „Ausrüstung/Inventar" oben.
- [ ] **Kein UI für Charakterhintergrund**: weiterhin offen (neues Feature, kein Bugfix).
- [ ] **Regelhilfe/Kompendium weiterhin nicht vorhanden**: weiterhin offen (braucht echten Regeltext-Datenbestand, nicht nur UI-Verdrahtung).
- [x] **Mehrere Archetypen pro Klasse weiterhin nur Einzel-Dropdown**: `ClassRow`/`ClassProgressionEntry`/`LevelUpTarget` speichern jetzt `archetypes: string[]`; `ClassStep.tsx` und `ClassLevelStep.tsx` nutzen dafür einen Mehrfachauswahl-Chip-Picker (`OptionGroupPicker`) statt eines Einzel-Dropdowns. **Weiterhin offen**: keine Konfliktprüfung zwischen Archetypen — dafür fehlen noch Metadaten (welche Archetypen sich gegenseitig ausschließen); das ist eine eigene Datenmodell-Entscheidung.
- [x] **Kämpfer-Bonustalent auf geraden Stufen weiterhin nicht abgebildet**: `fighterBonusFeatGrantedThisLevel()` in `levelUpCalculations.ts` + zweiter Auswahl-Slot in `LevelFeatStep.tsx`/`LevelUpSummaryStep.tsx`. Filtert jetzt tatsächlich auf `type === 'combat'` statt die volle Talenteliste anzubieten, seit `BaseFeat` (Roadmap Slice 3) eine echte `type`-Spalte hat.
- [x] **Assistenten enden nur mit Mock-Bestätigungstext statt echtem Speichervorgang**: Der **Stufenaufstiegs**-Assistent schreibt sein Ergebnis jetzt wirklich in den (session-lokalen) `AppStateContext` zurück (inkl. Historieneintrag) statt nur einen Banner zu zeigen. Der **Charaktererstellungs**-Assistent ruft jetzt `POST /api/characters` echt auf (Slice 2, minimale Felder: Name/Nutzer/Rasse/Klasse) statt nur einen Mock-Banner zu zeigen — bewusst weiterhin **nicht** vollständig: einen Draft in einen vollständigen `Character` (mit berechneten Rettungswürfen/Kampfwerten/AC) zu verwandeln hieße, genau die Berechnungen im Frontend nachzubauen, die eigentlich das Backend übernehmen soll (kommt mit Slice 3). Der neu erstellte Charakter erscheint noch nicht im Charakter-Picker im Header (dafür fehlt `GET /api/users/{user_id}/characters`).
      **2026-12-25 am Code geprüft:** beide Assistenten speichern im Backend.
- [ ] **Neuer Charakter fehlt im Picker bis zum Neuladen** (gefunden 2026-12-25
      am Code): `CreationWizardPage.tsx` ruft nach dem Speichern
      `reloadCharacters()` nicht auf; die Liste lädt erst bei Seiten-Neuladen
      oder Nutzerwechsel neu.
- [ ] **Kein Auto-Save/Draft-Save während der Assistenten**: weiterhin offen.
- [x] **Stufenaufstiegs-Historie fehlt im Datenmodell**: `CharacterProgression.history: HistoryEntry[]` ergänzt; der Level-up-Assistent hängt bei jedem Abschluss einen Eintrag an und zeigt die bisherige Historie in der Zusammenfassung an. Bleibt reines Session-State (kein Backend-Write) und wirkt sich nicht auf die separate `Character`-Sheet-Ansicht aus (siehe unten).
- [x] **Backend-Schreibzugriff weiterhin komplett offen**: alles oben bleibt lokaler React-State; `apiGet`-only-Client und die „Backend-Endpunkte — Status"-Liste oben sind unverändert. Zusätzliche bekannte Einschränkung: Charakterbogen (`/api/characters/{id}`) und Progression (`/api/characters/{id}/progression`) sind laut Backend-Kommentar weiterhin „zwei Mock-Ansichten desselben Charakters" — ein im Level-up-Assistenten übernommener Stufenaufstieg aktualisiert die Progression, nicht die im Charakterbogen angezeigten Werte.
      **2026-12-25 am Code geprüft:** erledigt, der Bogen schreibt über das
      Backend. Ausnahme: Umbenennen/Löschen im Charakter-Picker (siehe
      „Charakterliste/-verwaltung" oben).

## User Feedback
- Info bei Fertigkeiten funktioniert nicht auf tablet