# Anforderungen für eine Pathfinder-Webanwendung

## 1. Ziel der Anwendung
- Digitale Verwaltung von Pathfinder-Charakteren für Spieler.
- Unterstützung bei der Charakterentwicklung über mehrere Stufen hinweg.

## 2. Kernfunktionen
- Charaktere anlegen, bearbeiten und verwalten.
- Stufenaufstieg mit Historie und nachvollziehbarer Entwicklung.
- Spielmodus zur Verwaltung von Zuständen, Effekten und Zaubern.
- Mehrere Spieler gleichzeitig und unabhängig voneinander auf die Anwendung zugreifen lassen, ohne direkte Interaktion über die Anwendung.
- Zustände, Zauber und ähnliche Effekte über eine Session hinweg speichern und zeit- oder ereignisbasiert wieder aufheben können, zum Beispiel nach Schlafdauer oder anderem Ablauf.
- Regelhilfe mit entsprechenden Regeltexten zu Fähigkeiten bereitstellen.

### 2.1 Charaktererstellung und Stufenaufstieg
- Ein Charakter kann eine oder mehrere Klassenstufen haben, wobei die Summe der Klassenstufen der Charakterstufe entspricht.
- Ein Charakter kann mehrere Archetypen einer Klasse haben, sofern diese sich nicht widersprechen.
- Archetypen werden in der Klassen-Tabelle verlinkt.
- Ein Charakter hat eine Rasse.
- Ein Charakter hat Talente.
- Ein Charakter hat Ausrüstung.
- Ausrüstung kann festen Ausrüstungsplätzen zugeordnet werden (z. B. Kopf, Stirnband, Gürtel, Ring links/rechts). Auswählbar sind dabei nur Gegenstände, die sich im Inventar des Charakters befinden.
- Ein Charakter hat Wesenszüge.
- Ein Charakter hat Sprachen: die Standardsprachen seines Volkes plus wählbare Bonussprachen. Die Zahl der Bonussprachen ergibt sich aus dem IN-Modifikator bei der Erschaffung; eine spätere dauerhafte IN-Erhöhung gewährt keine weiteren Bonussprachen. Weitere Sprachen kommen nur über Ränge in Sprachenkunde (eine je Rang) oder Talente (z. B. Kosmopolit) hinzu.

Bei Mehrklassencharakteren werden die Werte aus allen Klassen kumulativ berechnet:
- Trefferpunkte = Summe der Hit Dice aus allen Klassen (je Hit Die mindestens 1) + CON-Modifikator × Charakterstufe.
- Base Attack Bonus und Rettungswürfe (Fortitude, Reflex, Will) werden klassenweise progressiv ermittelt und über alle Klassen kumuliert.
- Fertigkeitspunkte pro Stufe ergeben sich aus der jeweils gewählten Klasse (+ INT-Modifikator); Klassenfertigkeiten gelten kumulativ aus allen Klassen des Charakters.
- Beispiel: Barbar 5 / Magier 3 ergibt Charakterstufe 8, mit Hit Dice sowie BAB-/Rettungswurf-Progression aus beiden Klassen.

### 2.2 Zauberwirken
- Ein Charakter hat je nach Klasse eine von drei Zauberwirker-Arten: keine Zauberfähigkeit, vorbereitendes Zauberwirken oder spontanes Zauberwirken (jeweils arkan oder göttlich).
- Für zauberkundige Charaktere werden pro Zaubergrad geführt: die Anzahl bekannter Zauber, die Anzahl täglich verfügbarer Zauberplätze und die aktuell vorbereiteten bzw. nutzbaren Zauber.
- Vorbereitendes Zauberwirken (z. B. Waldläufer, Kleriker, Druide, Magier): Täglich wird eine Auswahl an Zaubern vorbereitet, die anschließend beim Wirken verbraucht wird.
  - Göttliche vorbereitende Zauberwirker wählen ihre Vorbereitung frei aus der vollständigen Klassen-Zauberliste, ohne eine feste bekannte Liste.
  - Arkane vorbereitende Zauberwirker (z. B. Magier) führen ein Zauberbuch mit einer begrenzten, individuell erlernten Auswahl an Zaubern, aus der jeweils vorbereitet wird. Das Zauberbuch wird wie das Inventar verwaltet (Zauber hinzufügen/entfernen).
- Spontanes Zauberwirken (z. B. Hexenmeister, Barde, Orakel): Es existiert eine kurze, feste Liste bekannter Zauber, die ohne tägliche Vorbereitung direkt gegen die verfügbaren Zauberplätze gewirkt werden. Die bekannte Liste wird ebenfalls wie eine Inventarliste verwaltet und ändert sich in der Regel nur bei Stufenaufstieg.
- Für vorbereitete bzw. bekannte Zauber muss zwischen drei Zuständen unterschieden werden: nicht vorbereitet, vorbereitet (bzw. bekannt und verfügbar) sowie gewirkt/verbraucht für den aktuellen Tag.
- Verbrauchte bzw. vorbereitete Zauber werden zeit- oder ereignisbasiert zurückgesetzt (z. B. nach einer Rast), analog zu anderen Zuständen und Effekten (siehe Abschnitt 2).
- Ein Zauber kann mehrfach am selben Tag vorbereitet werden (mehrere Plätze desselben Zaubers); jede vorbereitete Kopie wird beim Wirken einzeln verbraucht.
- Grad-0-Zauber (Zaubertricks/Orisons) werden zwar wie jeder andere Grad mit einer festen Anzahl täglicher Plätze vorbereitet, sind aber beim Wirken selbst **nie** verbraucht — ein einmal vorbereiteter Zaubertrick kann am selben Tag beliebig oft gewirkt werden.
- Die Anzahl täglich verfügbarer Zauberplätze pro Grad ergibt sich aus der klassenspezifischen Basistabelle plus Bonuszaubern nach dem zauberrelevanten Attributsmodifikator, gemäß der Tabelle "Attributsmodifikatoren und zusätzliche Zauber pro Tag" (Bonuszauber ab Attributsmodifikator ≥ Zaubergrad, Anzahl steigt alle 4 weiteren Modifikatorpunkte um 1).
- **Abweichend von RAW** (bewusste Projektentscheidung): Ein Bonuszauber für einen Zaubergrad, den die Klasse auf der aktuellen Stufe noch nicht erreicht hat, verfällt nicht, sondern wird dem höchsten aktuell zugänglichen Zaubergrad gutgeschrieben. Gilt für jeden vorbereitenden Zauberwirker, nicht nur für Klassen/Archetypen mit vermindertem Zauberwirken.
- Archetypen mit vermindertem Zauberwirken (z. B. Kampfmagus: Kensai, Seelenschmied, Skirnir, Zauberstreiter) reduzieren die Basis-Zauberplätze pro Grad um einen festen Betrag (Minimum 0), bevor der Attributs-Bonuszauber addiert wird.

### 2.3 Ausrüstung
- Gegenstände im Inventar (Waffen, Rüstung, Schilde u. a.) besitzen typspezifische Stat-Felder (z. B. Waffentyp/Schaden, Rüstungstyp/AC-Bonus und -Malus).
- Die Rüstungsklasse (AC) wird automatisch aus der aktuell ausgerüsteten Ausrüstung sowie dem DEX-Modifikator berechnet.
- Tragfähigkeit/Gewichtsgrenzen sind kein MVP-Bestandteil, sollen aber als spätere Erweiterung möglich bleiben.

### 2.4 Charakterhintergrund
- Ein Charakter kann eine Hintergrundgeschichte (Backstory) speichern.
- Persönliche Ziele und Motivationen des Charakters können erfasst werden.
- Beziehungen zu NPCs und anderen Charakteren können dokumentiert werden.

## 3. Nutzergruppen
- Spielerinnen und Spieler.
- Spielleiterinnen und Spielleiter als spätere Erweiterung.

## 4. Bedienungsanforderungen
- Klare und einfache Bedienung.
- Schneller Zugriff auf wichtige Charakterinformationen.
- Gute Lesbarkeit von Regeln und Fähigkeiten.

## 5. Technische Rahmenbedingungen
- Webbasierte Anwendung.
- Mehrbenutzerfähigkeit mit gemeinsamer Datenbasis.
- Persistente Speicherung von Charakterdaten.
- Sicherer Zugriff auf die eigenen Daten.
- Die Anwendung soll multilingual angelegt werden.
- Standardsprache soll Deutsch sein.
- Alle Inhalte sollen zusätzlich auch auf Englisch verfügbar sein.
- Die Daten sollen in einer PostgreSQL-Datenbank gespeichert werden.
- Die Programmiersprache soll Python sein.
- Programmcode und Kommentare im Programm sollen auf Englisch geschrieben sein.

## 6. Funktionale Anforderungen
- Die Anwendung muss Charaktere erstellen, bearbeiten und löschen können.
- Die Anwendung muss die Charakterstufe aus den vorhandenen Klassenstufen ableiten können.
- Die Anwendung muss die Zuordnung von Klassen, Archetypen, Rassen, Talenten, Ausrüstung und Wesenszügen pro Charakter unterstützen.
- Die Anwendung muss eine Historie für Stufenaufstiege und Änderungen an Charakterdaten führen.
- Die Anwendung muss Zustände, Effekte und Zauber an einem Charakter speichern und deren Ablauf verwalten können.
- Die Anwendung muss Zustände, Effekte und Zauber zeitbasiert oder ereignisbasiert automatisch aufheben können.
- Die Anwendung muss je nach Zauberwirker-Art (keine, vorbereitend, spontan; arkan oder göttlich) bekannte Zauber, tägliche Zauberplätze und vorbereitete Zauber pro Zaubergrad verwalten können.
- Die Anwendung muss für Zauber die drei Zustände nicht vorbereitet, vorbereitet/bekannt und gewirkt/verbraucht unterscheiden und beim Wirken sowie bei Rücksetzung (z. B. nach Rast) aktualisieren können.
- Die Anwendung muss für arkane vorbereitende Zauberwirker ein Zauberbuch mit einer editierbaren, individuell erlernten Zauberliste unterstützen; göttliche vorbereitende Zauberwirker müssen stattdessen aus der vollständigen Klassen-Zauberliste vorbereiten können.
- Die Anwendung muss mehreren Nutzern gleichzeitig und unabhängig voneinander Zugriff auf ihre eigenen Charaktere ermöglichen.
- Die Anwendung muss Regeltexte und Fähigkeitsbeschreibungen für die Regelhilfe bereitstellen.
- Die Anwendung muss Nutzerinformationen und Charakterdaten sicher speichern und abrufen können.
- Daten und Datenbeziehungen, zum Beispiel die Zuordnung von Fähigkeiten zu Klassen, müssen in der Datenbank gespeichert werden.
- Die genaue Funktionalität von Fähigkeiten und deren Wirkungslogik muss im Programm umgesetzt werden.
- Das Regelwerk (Klassen, Rassen, Feats, Zauber, deren Boni/Mali) muss als erweiterbares, datengetriebenes System umgesetzt werden: neue oder geänderte Regelelemente sollen ohne Code-Änderung eingepflegt werden können, und abhängige Charakterwerte müssen bei Regeländerungen automatisch neu berechnet werden.

## 7. MVP-Abgrenzung
- Die erste Version soll als MVP klar abgegrenzt werden.
- Im MVP sollen Charakterdaten eingegeben und dargestellt werden können.
- Im MVP gibt es noch keine vollständige Datenbasis; unvollständig modellierte Fähigkeiten müssen später erweitert und nachgeladen werden können.
- Im MVP richtet sich die Anwendung nur an Spieler.
- Da die Anwendung nur für lokale Nutzung gedacht ist und keine personenbezogenen Daten speichert, kann auf eine Authentifizierung verzichtet werden.
- Das Design sollte jedoch so angelegt werden, dass eine spätere Authentifizierung problemlos ergänzt werden kann.

## 8. Checkliste vor Projektstart

| Frage | Antwort | Status |
| --- | --- | --- |
| Wer sind die Nutzer im MVP? | Nur Spieler. Im MVP können Charaktere erstellt und Stufen hinzugefügt werden. Weitere Rollen sind nicht vorgesehen. | Erledigt |
| Sind wichtige Datenmodelle und deren Beziehungen definiert? | Teilweise. Das README enthält erste Entitäten wie Charakter, Charakterstufen, Klassen, Skills, Attribute, Rassen und Feats. Für den MVP fehlen aber noch Archetypen, Ausrüstung, Wesenszüge, aktive Effekte und Zustände, Session-Logik und Verlaufshistorie. | Offen |
| Ist die Anwendungslogik für Fähigkeiten, Effekte und Zustände festgelegt? | Noch nicht. | Offen |
| Ist die Entscheidung zu Authentifizierung, Benutzerverwaltung und Zugriffskontrolle getroffen? | Noch nicht. | Offen |
| Ist die technische Architektur für Backend, Frontend und Datenbank festgelegt? | Noch nicht. | Offen |
| Ist der Lokalisierungs- und Übersetzungsansatz definiert? | Noch nicht. | Offen |
| Sind Qualitätskriterien wie Sicherheit, Zuverlässigkeit und Performance festgelegt? | Noch nicht. | Offen |

## 9. Ausblick
- Die Anforderungen werden im nächsten Schritt in detailierte Qualitätsanforderungen unterteilt.

## 10. Hausregeln
Regelinhalte kommen grundsätzlich aus dem deutschen PRD (prd.5footstep.de). Abweichungen und Ergänzungen, die die Gruppe bewusst zulässt, stehen hier und sind in den Daten als „Hausregel“ gekennzeichnet.

| Hausregel | Inhalt | Umsetzung | Seit |
| --- | --- | --- | --- |
| Säbelzahnkatze als Tiergefährte | Die Säbelzahnkatze (Ausbauregeln X: Wildnis, nicht im PRD) ist als Tiergefährte wählbar — überall, wo die volle Druiden-Tierliste gilt (Druide, Kleriker mit Tier-Domäne, Hexenmeister mit sylvanischer Blutlinie, Druide als Sekundärklasse), und für den Löwenschamanen zusätzlich zum Löwen. Werte nach dem englischen Eintrag („Saber-Toothed Cat“, d20pfsrd). | `backend/scripts/import_hausregel_saebelzahnkatze.py`; Tierart „Säbelzahnkatze (Hausregel)“ | 2026-10-17 |
| Elementargefährte (Archetyp für Tiergefährten) | Der Archetyp „Elemental Companion“ (Player Companion: Plane-Hopper's Handbook, nicht im PRD; Text übersetzt nach d20pfsrd, deutsche Namen von uns) ist für jeden Tiergefährten wählbar, beim Anlegen oder später auf dem Gefährtenbogen. Das Element (Luft/Erde/Feuer/Wasser) wird mit dem Archetyp gewählt. Elementare Unterart (1.), Geringere elementare Manifestation (2., ersetzt Entrinnen und Verbessertes Entrinnen), Größere elementare Manifestation (9., ersetzt Mehrfachangriff). Die „Druidenstufen“ der SR des Erd-Gefährten zählen als effektive Gefährtenstufe, damit es für jeden Meister gilt. | `backend/scripts/import_hausregel_elementargefaehrte.py`; Archetypen „Elementargefährte: <Element> (Hausregel)“ | 2026-11-01 |
