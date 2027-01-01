# Backend build-out roadmap

Sequencing plan for turning the mock endpoints in `backend/app/main.py` and the
frontend-only `AppStateContext` state into a real, database-backed system. See
`todos.md` for the current endpoint-by-endpoint status; this document is the
*order* in which that gap gets closed, not a replacement for that inventory.

## Guiding decisions

- **Vertical slices, not horizontal layers.** Never "stub every endpoint, then
  swap the whole UI, then add the database, then add logic." Each slice below
  goes UI → schema → backend → database → tests, for one feature, before
  moving to the next.
- **Ordered by the character lifecycle**: user → character creation → items →
  effects → possible actions → level-up. This lets each slice double as an
  automated end-to-end test scenario (create user → create character → equip
  item → apply effect → level up → assert state).
- **Thin pass first, thick pass later, per stage.** Every lifecycle stage
  below is split into a minimal "thin" version (prove the full stack works)
  and one or more "thick" follow-up iterations (add rule depth). No stage is
  a single atomic slice — "character creation" and "level-up" in particular
  are each their own multi-iteration mini-roadmap.
- **Reference data stays in JSON fixtures** (`backend/app/fixtures/*.json`)
  through all of the slices below, with three exceptions: **races** were
  pulled forward into slice 2 as a real, normalized set of tables (see
  `readme.md`'s ER diagram — `BaseRace`, `BaseRaceAbility`, `RaceAbilityGrant`,
  `RaceAbilityReplacement`), because `characters.race_id` needs a real FK
  target from the start rather than a loose fixture-string reference; **classes**
  got a real `BaseClass` table in slice 3 for the same FK reason
  (`CharacterLevel.base_class_id`), and — unlike races — this was
  deliberately *not* kept identity-only: `BaseClass` also carries `hit_dice`
  and the `arch_class_of` self-FK (root class vs. archetype variant), by
  explicit decision that class is central/complex enough to warrant earlier
  DB investment than race, with more class-mechanical fields expected to
  migrate in over time; and **skills** got real `BaseSkill`/`BaseClassSkill`
  tables, also in slice 3, so `classSkills` has a real FK target instead of
  fixture-key strings and skill names have a stable id a future translation
  layer can key off of (`name` stays a single unlocalized string for now —
  DE/EN is still an open item, see `todos.md`). Skill points, spell type, and
  archetype/option-group *definitions* still stay in `classes.json` for now.
  Migrating the rest of feats/spells/items/effects (and the remaining class
  content) into the database remains a later slice (#8), done once the
  schemas that consume this data have stabilized — not designed
  speculatively now.
- **Shared modifier/bonus-stacking design**: items and effects are both
  fundamentally "things that apply modifiers to character stats." Design
  that mechanism once, in slice 5 (Items), and reuse it in slice 6 (Effects)
  rather than building two separate systems.
- **Uniform `CharacterContext` handler signature (decided 2026-08-10, refined
  2026-08-10 — no privileged targets/phases after all).** Every
  `HANDLERS`/`EFFECT_HANDLERS` entry, across every rule-element family (race
  abilities, class abilities, effects, weapon abilities with real computed
  state), should end up called exactly once, all in one flat pass, with the
  same one typed `CharacterContext` dataclass — raw ability scores,
  `skill_ranks`, levels/classes, feat/trait/granted-ability/active-effect
  ids, gear — and always returning `list[Modifier]`, never a mutated
  character. Every returned `Modifier` (from every family) then gets grouped
  by target and `stack()`-ed once; `sheet.py`'s own final-assembly arithmetic
  (computing `ability_mods` before the line that builds `saves`, total speed
  before `jump_skill_bonus`, ...) consumes those stacked values in whatever
  order its formulas need — ordinary sequential code, not a rule the
  handler-calling contract itself has to encode. An earlier version of this
  decision proposed resolving `SCORE`/`SPEED` handlers in a privileged first
  phase before everything else, on the theory that other handlers might need
  their *stacked* result as input; checked against every handler that
  actually exists (`race_abilities.py`, `speed.py`, `effects.py`) and none of
  them do — Skill Focus's +3-vs-+6 threshold needs raw skill ranks, not a
  computed ability mod, and `jump_skill_bonus` was never a `HANDLERS` entry
  to begin with (its own docstring already says so). No two-phase split is
  needed today; full reasoning in `readme.md`'s "Request pipeline" section,
  including the explicit caveat for if a future handler ever *does* need a
  resolved value as input (not built for speculatively now). Motivated by a
  real gap `CLAUDE.md`'s own Skill Focus example already implied but no
  handler signature ever actually supported: a conditional handler (+3
  normally, +6 at 10+ ranks) needs to read the character's skill ranks, and
  today's `HANDLERS` (zero arguments) and `EFFECT_HANDLERS` (only that
  effect's own instances) can't give it that.
  **Migration completed 2026-08-10** for every handler family that existed
  at the time (superseding the earlier "document-only, no batch refactor"
  plan below, once the design itself stopped being the open question):
  `rules/race_abilities.py`'s `_attribute_bonus` factory (10 ids) moved
  first, then `rules/speed.py`'s `_base_speed`/`_fast_movement` and
  `rules/effects.py`'s `_kampfrausch_entfesselter_barbar` in the same pass —
  every call site now passes a `CharacterContext`, even where a given
  handler doesn't read it yet (race/base-speed bonuses are never
  conditional; `_fast_movement`'s repeat count still comes from
  `class_speed_bonus`'s own `Counter` argument, not `context`).
  `rules/effects.py`'s handler now filters `context.active_effects` by its
  own ability id itself, rather than being handed a pre-grouped instance
  list — see `todos.md`'s "Handler-Migration zu CharacterContext" for the
  per-family detail. The still-unbuilt `rules/class_abilities.py` (Slice 3's
  "Class-ability computation" item) starts directly on this signature, no
  migration needed for it.

  **Central-registry routing + generic resolution pass, 2026-08-11**
  (closing two gaps a design-review conversation surfaced: nothing actually
  called the merged `rules/handlers.py` dict, and no single pass resolved
  *every* relevant handler before a sheet was returned). `rules/effects.py`'s
  `EFFECT_HANDLERS` is now folded into `rules/handlers.py`'s `HANDLERS` for
  real (not just documented as unblocked) — every family shares the one
  merged dict, and the callers that used to import a per-family slice
  directly (`routers/races.py`, `models/character.py`) now import from
  `rules/handlers.py` instead. That reroute exposed a latent bug: several
  `routers/races.py` functions used to tell "this is the flex ability-score
  placeholder" apart from "no bonus" purely by `modifier.target_id is None`
  — which a race's own base-speed grant *also* produces (`SPEED` modifiers
  never set `target_id`) once `HANDLERS` includes `speed.py`'s entries too.
  Fixed by checking `modifier.target == ModifierTarget.SCORE` explicitly
  everywhere that pattern appeared (`race_has_flex`, `race_ability_score_mods`,
  `resolve_flex_ability_id`, `_race_option`, `Character.flex_ability`) —
  worth calling out since it's exactly the kind of gap "resolve everything
  through one registry" is supposed to prevent, not introduce.

  `rules/handlers.py` also gained the generic multi-target resolution pass
  `readme.md`'s "Request pipeline" describes: `resolve_ids()` (every id
  against the merged registry, same `CharacterContext`) and
  `character_modifiers()` (every feat/trait/active-effect id in one flat
  pass). `sheet.py` now builds one fully-populated `CharacterContext` per
  request (`ability_scores`, `skill_ranks`, `feat_ids`, `trait_ids`,
  `granted_ability_ids`, `active_effects`, `gear_item_ids` — every field,
  not just the two that had callers before) and uses `character_modifiers()`'s
  output for AC, saves, speed, and skills alike, replacing the old
  effects-only `active_effect_modifiers()` call. Land speed now also picks
  up any feat/trait/active-effect `SPEED` modifier (previously silently
  dropped — nothing produces one today, but nothing would have applied it
  either). `character_modifiers()` deliberately excludes
  `granted_ability_ids` (race + class abilities): those already have
  dedicated, repeat-count-aware resolution
  (`race_ability_score_mods`/`effective_ability_scores` for SCORE,
  `race_speed`/`class_speed_bonus` for SPEED, both kept as-is) — a class
  ability shared by two grants on a multiclassed character (Barbar/
  Entfesselter Barbar's shared Schnelle-Bewegung id) must stack once per
  grant, and the generic pass's plain `set` of ids can't preserve that
  count. Folding granted-ability ids into the generic pass is future work
  for whenever a granted ability needs a non-SCORE/non-SPEED effect, not
  done speculatively now.

  **Step 4 (group-by-target-and-stack), same day**: step 3's output
  (`character_modifiers()`) used to be re-filtered by target and `stack()`-ed
  separately at every consumer (`sheet.py` once per save, once per skill
  row, ...). `rules/modifiers.py` gained `stack_by_target()` — groups a
  `list[Modifier]` by `(target, target_id)` and stacks each group once — so
  `sheet.py` now computes one `stacked` dict per request and every
  consumer does a plain `dict.get((target, target_id), 0)`. AC's gear
  bonus (armor/shield `ac_bonus`, any slot's `enhancement`, previously
  computed and stacked separately inside `_build_equipment`, then added
  arithmetically to the composition-side AC stack) is now extracted into
  its own `_gear_ac_modifiers()` and combined into the *same* raw list as
  `character_modifiers()`'s output *before* the one `stack_by_target()`
  call — two same-type AC bonuses from different origins (a composition
  "armor" bonus and a gear "armor" bonus) must not both apply, and
  `stack()` can only enforce that within a single call over the combined
  list, not by adding two independently-stacked totals. `_build_equipment`
  is now paperdoll-display-only; `_gear_lookup()` fetches the shared
  item/gear-by-slot maps once for both it and `_gear_ac_modifiers()`.

  **Per-class handler files, same day** (a maintainability decision, not a
  business one — CLAUDE.md's "Working Conventions"): `rules/classes/` is a
  new package, one module per class, closely related variants sharing a
  file (`barbarian.py` covers both Barbar and Entfesselter Barbar). Class
  content that used to live scattered across the older mechanic-based split
  moved there: `BARBAR_SCHNELLE_BEWEGUNG_ABILITY_ID` out of `speed.py`,
  `KAMPFRAUSCH_ENTFESSELTER_BARBAR_ABILITY_ID` out of `effects.py`.
  `speed.py` keeps the *generic, reusable* `fast_movement` factory (a
  future Mönch "Schnelligkeit" file would import and partial-apply it too,
  same as `barbarian.py` does) — only the concrete id/registration is
  class-owned, not the computation shape itself. `rules/classes/__init__.py`
  merges every class file's `HANDLERS` into one dict, so `rules/handlers.py`
  imports one name (`rules.classes.HANDLERS`) regardless of how many class
  files exist. `class_speed_bonus` (`speed.py`) had to switch from looking
  ability ids up in its own local `HANDLERS` to the full merged
  `rules/handlers.py` registry, since a granted class ability's speed
  handler could now live in any class file, not just this module — deferred
  import inside the function (same circular-import fix `race_speed` already
  needed for `RaceAbilityGrant`), since `rules/handlers.py` itself imports
  `speed.py`. `rules/effects.py` is now empty (`EFFECT_HANDLERS = {}`),
  reserved for the non-class-tied content `todos.md`'s "Effekt-Handler-
  Inventar" already tracks (conditions, poisons, diseases) — its now-fully-
  redundant `resolve()`/`active_effect_modifiers()` helpers were deleted
  (superseded by `rules/handlers.py`'s generic `resolve_ids()`/
  `character_modifiers()`, and had zero callers left, even in tests, once
  `sheet.py` moved to those). Race abilities deliberately stay split by
  mechanic, not by race: few races, trivially one-line handlers, no seam
  the way classes have — see CLAUDE.md for the reasoning to apply (or not)
  to the next family that grows large.

## Beispielcharakter (Referenz-Charakter für Vollständigkeitsprüfung)

Tracking section, added 2026-08-03 after trying to model a concrete
level-12 Mensch/Barbar through the app (Talente: Heftiger Angriff,
Waffenfokus [Zweihänder], Abhärtung, Meisterhandwerker, Magische Waffen und
Rüstungen herstellen, Ausdauer; Kampfrauschkräfte: Erneuerte Lebenskraft,
Kraftvoller Schlag, Einschüchterndes Niederstarren; Ausrüstung: Celestische
Brustplatte, ein benannter magischer Zweihänder, Krummschwert, Streitaxt,
Kompositbogen, drei stat-boostende Wondrous Items; frei eingegebene
Attributswerte; zwei permanente aktive Effekte). No slice reordering turned
out to be structurally necessary — every dependency below already sits in
slice 2–5, in the right relative order — but the gaps found are consolidated
here as the concrete near-term priority within those slices, rather than
left scattered across conversation history. Doubles as the acceptance test
for "can a real, complex character actually be built end-to-end," per the
Guiding decisions' end-to-end-scenario idea above.

Concrete gaps found, each pointing at the slice/bullet that owns it:

- [x] **Barbar — vollständig gegen `prd.5footstep.de` importiert.**
      2026-08-03 in zwei Schritten: zuerst 28 Kampfrauschkräfte
      (`backend/scripts/import_barbar_rage_powers.py`, Text vom
      Projektinhaber bereitgestellt, danach wortgleich gegen
      <http://prd.5footstep.de/Grundregelwerk/Klassen/Barbar> gegengeprüft —
      keine Abweichung), dann die restliche Klassenschale + der
      Klassenfertigkeiten-Fix
      (`backend/scripts/import_barbar.py`, direkt von der Quellseite
      gefetcht). Eigene `BaseClassAbility`/`BaseClassOptionChoice`-Zeilen für
      jede Kraft/Fähigkeit (bewusst *nicht* mit Entfesselter Barbars
      gleichnamigen Zeilen geteilt — Textvergleich vor dem Import zeigte
      echte mechanische Unterschiede, z. B. Kampfrausch +4 ST/KO + 2
      Willensbonus hier vs. Entfesselter Barbars pauschale +2
      Angriff/Schaden + temporäre TP; Fallengespür hier vs. Entfesselter
      Barbars anders benanntes Gefahreninstinkt; Erhöhte Schadensreduzierung
      +1/- vs. +2/-; Mächtiger Schlag einmal pro Kampfrausch vs. einmal pro
      Tag; Wachsame Kampfhaltung/Verteidigungshaltung als zwei getrennte
      Kräfte vs. eine kombinierte). Die generische „Kampfrauschkraft"-Slot-
      Fähigkeit (Level 2, 4, ... 20) wird von Entfesselter Barbar per id
      wiederverwendet, da dieser Text klassenunabhängig ist.

      Klassenschale (`import_barbar.py`): Umgang mit Waffen und Rüstungen,
      Schnelle Bewegung, Kampfrausch (alle Stufe 1), Reflexbewegung (2),
      Fallengespür (3/6/9/12/15/18, eine Katalogzeile mit sechs Grants,
      gleiches Muster wie Schurkes Hinterhältiger Angriff), Verbesserte
      Reflexbewegung (5), Schadensreduzierung (7/10/13/16/19, fünf Grants),
      Stärkerer Kampfrausch (11), Unbeugsamer Wille (14), Unermüdlicher
      Kampfrausch (17), Mächtiger Kampfrausch (20) — 11 neue
      Katalogzeilen, 20 neue Grants. `base_class_skills.json` um die drei
      fehlenden echten Klassenfertigkeiten ergänzt (Akrobatik, Mit Tieren
      umgehen, Wissen (Natur) — bereits in der Entfesselter-Barbar-Runde als
      Lücke notiert, aber bewusst nicht mitkorrigiert, siehe `todos.md`).
      `hit_dice`/`bab_progression`/Rettungswürfe/`skill_points_base` waren
      bereits korrekt (gegen "Tabelle: Barbar" verifiziert, nicht erneut
      geschrieben).

      **Bewusst nicht importiert:** „Ehemaliger Barbar" (Konsequenz bei
      rechtschaffener Gesinnung — reiner Fließtext, keine stufengebundene
      Fähigkeit, kein Gesinnungsfeld im Datenmodell, das es prüfen könnte).
      Keine Berechnungslogik für die Zahlenwerte (Kampfrausch-Boni,
      Schadensreduzierung-Stufen, Fallengespür-Skalierung) — nur
      Katalogzeile + Beschreibungstext, gleiche Tiefe wie jede andere
      Klasse. Archetypen über die bereits vorhandenen Kämpfer-Archetypen
      hinaus nicht angefasst (Barbar hat ohnehin keine archetype-Zeilen).
- [x] **Talent-Sub-Wahl-Schema** — `BaseFeat.sub_choice_type` ("weapon"/
      "skill"/"spell_school", same plain-tag convention as `BaseFeat.type`)
      declares which kind of pick a feat needs; `CharacterFeat` gained
      `chosen_weapon_id`/`chosen_skill_id`/`chosen_spell_school` (exactly one
      set, validated server-side against the feat's own `sub_choice_type` in
      `routers/characters.py`, not by a DB constraint — a CHECK can't reach
      into `base_feats`). The unique constraint now covers the sub-choice
      columns too, so an open-choice feat (Waffenfokus) can legitimately be
      taken twice at the same level for two different weapons — the old
      `(level_id, feat_id)` shape couldn't represent that at all. Tagged the
      7 feats whose own description already names a choice: Waffenfokus,
      Mächtiger Waffenfokus, Waffenspezialisierung, Mächtige
      Waffenspezialisierung ("weapon"), Fertigkeitsfokus ("skill"),
      Zauberfokus, Mächtiger Zauberfokus ("spell_school") — feats like
      Verbesserter Kritischer Treffer/Umgang mit exotischen Waffen that
      really do need a weapon pick per the real rules but whose seeded
      description text doesn't say so were deliberately left untagged (see
      todos.md's placeholder-content caveat) rather than guessed at. Added
      `GET /api/spell-schools` (distinct `BaseSpell.school` values — school
      still isn't its own catalog table) since Zauberfokus needed something
      to pick from. `CharacterCreate`/`CharacterRead`'s `feat_ids: list[UUID]`
      became `feats: list[FeatSelection]`; the creation wizard's
      `FeatsStep.tsx` now shows a weapon/skill/school dropdown for a tagged
      feat, and the character sheet/summary append the choice to the feat's
      display name (e.g. "Waffenfokus (Langschwert)").
- [x] **Waffenkatalog ohne Kampfwerte — Schema und Katalogzeilen ergänzt.**
      `BaseItem` hat jetzt reale Felder für `damage_small`/`damage_medium`
      (Schaden Klein/Mittel), `critical`, `weapon_range`, `damage_type`
      und `weapon_type` (Waffenproficiency einfach/Kriegswaffe/exotisch/
      Feuerwaffe — eigene Taxonomie, nicht zu verwechseln mit `weapon_group`,
      das weiterhin die Kämpfer-Waffengruppen Äxte/Bögen/Hämmer/… meint und
      unbefüllt bleibt), plus generisches `weight_lb`/`description`
      (Migration `alembic/versions/fd9e4b803833_...`, angewendet). Katalog
      per PRD-Import (`backend/scripts/import_waffen_prd.py`/
      `import_ausruestung_prd.py`, README §5) von 16 auf 205 Waffen- und von
      3 auf 45 Werkzeug-Zeilen erweitert — Zweihänder, Krummschwert,
      Streitaxt sind jetzt vorhanden. Bekannte Einschränkungen:
      - **Noch keine Angriffsbonus-/Schadensberechnung, die diese Felder
        liest** — reine Daten, keine Logik. Der Kämpfer-Waffentraining/
        Waffenmeisterschaft-Blocker (§5 der "Pick from a restricted list"-
        Historie) bleibt deshalb unverändert bestehen.
      - Von den 16 alten Platzhalter-Zeilen matchen 9 (Dolch, Kriegshammer,
        Kurzbogen, Kurzschwert, Langbogen, Langschwert, Rapier, Schleuder,
        Speer) exakt einen PRD-Namen und wurden um die neuen Felder
        angereichert (ID/Preis unverändert); 7 (Streitkolben, Handaxt,
        Kompositlangbogen, „Armbrust, leicht"/„Armbrust, schwer",
        Wurfmesser, Wurfnetz) matchen keinen PRD-Namen exakt (z. B.
        „Streitkolben" vs. PRDs „Leichter Streitkolben") und stehen
        unangetastet neben der neuen, korrekt benannten PRD-Zeile — noch ein
        Beleg für die in `todos.md` vermerkte Platzhalter-Namensproblematik,
        bewusst nicht automatisch zusammengeführt/umbenannt.
      - Gleiches gilt für alle 3 alten `tool`-Zeilen (Dietrich,
        Zauberkomponentenbeutel, Schreibfeder und Tinte) — keine matcht
        einen PRD-Namen (Dietrich z. B. heißt dort „Diebeswerkzeug").
      - Ein Preis-Widerspruch: Speer kostet in der alten Platzhalter-Zeile
        5 GM, laut PRD 2 GM — Platzhalterwert bewusst nicht überschrieben.
      - 16 neue Zeilen (14 Waffen, 2 Werkzeuge — u. a. Waffenloser Schlag,
        improvisierte Waffen wie Keule/Holzpflock, Schild-Einträge, deren
        Preis eigentlich in der Rüstungstabelle steht) hatten in der
        PRD-Quelltabelle keinen Preis (Zelle „-"); da `price` nicht
        nullable ist, wurde 0 als markierter Fallback statt einer Schätzung
        eingetragen — vor produktivem Einsatz zu prüfen.
      - Feuerwaffen (21 Zeilen) verlieren `misfire`/`capacity` beim
        Seed-Merge — keine Schema-Spalte dafür, bewusst außerhalb des Scopes
        dieser Erweiterung.
      - Die 250 Abenteuerausrüstungs-Zeilen aus demselben Import sind
        bewusst *nicht* mit übernommen worden (nur Waffen + Werkzeuge waren
        angefragt) — liegen weiterhin nur als Staging-Datei
        (`fixtures/imported/ausruestung_prd_import.json`) vor.
- [x] **Magische Verzauberung/Material als Berechnung statt Freitext —
      strukturierter Katalog umgesetzt, Berechnung bewusst weiterhin nicht.**
      `CharacterGear.enhancement`/`properties` waren rein deskriptiv (roadmap
      slice 4) — ein „+1, aufflammend, einschlagend, Adamant"-Zweihänder
      ließ sich zwar eintippen, hatte aber keine Auswirkung auf
      Angriffs-/Schadensbonus. Baut auf der Waffenkatalog-Erweiterung oben
      auf (keine Berechnung ohne Basis-Kampfwerte).

      Gegen <http://prd.5footstep.de/Ausruestungskompendium/MagischeWaffenundRuestungen/BesondereEigenschaftenvonWaffen>
      geprüft (2026-08-03), um zu sehen, was fürs Verdrahten fehlt: die ~80
      benannten besonderen Waffeneigenschaften (Nahkampf/Fernkampf/Munition,
      Bonusäquivalent +1 bis +5, Gesamtbonus-Deckel +10 aus Verbesserung +
      Eigenschaften) sind mechanisch keine homogene Gruppe, sondern mehrere
      grundverschiedene Effekt-Formen: flacher Elementarschaden on-hit,
      togglebar per Befehlswort (Aufflammen/Blitz/Eis); nur-bei-Krit-Zusatz-
      effekte, die mit dem Kritmultiplikator skalieren (Blitz-/Eis-/
      Flammeninferno, Donner mit permanenter Taubheit bei Rettungswurf-
      Fehlschlag); gesinnungsbedingter Bonusschaden + Fluch für den „falsch"
      gesinnten Träger, inkl. SR-Durchbruch (Heilig/Unheilig/Grundsatz/
      Anarchie); Bevorzugter-Feind-Muster gegen einen gewürfelten Kreaturen-
      typ (Verderben); Krit-Modifikatoren (Schärfe verdoppelt den Bedrohungs-
      bereich, Hinrichtung enthauptet bei bestätigtem Nat-20-Krit); zusätz-
      liche volle Angriffe (Schnelligkeit); Kampfmanöver-Boni (Duell,
      Entgegenwirkend, Bedrohlich als Verbündeten-Aura); SR-/DR-Unterlaufen
      on-hit (Beseitigend, Ausschaltend); Reichweiten-/Utility-Effekte
      (Distanz, Rückkehr, Suchen, Gerufen); eigenständig handelnde Waffen
      (Tanzen); Zauber speichern/stehlen (Zauberspeicher, Zauberraubend,
      Bannend/Bannexplosion); sowie zahlreiche Waffentyp-Restriktionen (nur
      Nahkampf/nur Fernkampf/nur Bögen/nur Feuerwaffen).

      Zwei getrennte, konkrete Lücken (nicht eine) folgen daraus: (a)
      `properties` als Freitext-Liste kann die Eigenschaften nicht
      strukturiert abbilden (Bonusäquivalent/Preis, Waffentyp-Beschränkung,
      gegenseitige Ausschlüsse wie Verlässlich vs. Mächtige Verlässlichkeit);
      (b) es existiert serverseitig noch gar kein Angriffs-/Schadenswurf-
      Endpunkt, an den sich eine Berechnung anschließen ließe —
      `rules/modifiers.py`s `Modifier`/`stack()` ist rein statisch/additiv,
      einmal pro Sheet-Aufbau berechnet, aktuell nur für die Rüstungsklasse
      aufgerufen, und kennt kein „ausgelöst bei Treffer"/„nur bei Krit"/
      „bedingt auf Gesinnung/Kreaturentyp" (deckt sich mit dem Kämpfer-
      Waffentraining-Punkt oben).

      **Entscheidung (2026-08-03, präzisiert): keine Berechnung, aber
      trotzdem durch ein `HANDLERS`-Registry.** Waffeneigenschaften laufen
      der Konsistenz halber durch dasselbe `dict[UUID, Callable]`-Muster wie
      `rules/race_abilities.py` (neues `rules/weapon_abilities.py` o. ä.) —
      jede Fähigkeit/jedes Item am Charakter soll über denselben Mechanismus
      aufgelöst werden, nicht nur die, die tatsächlich etwas berechnen, damit
      `sheet.py` nicht zwischen "Items mit Handler" und "Items ohne Handler"
      unterscheiden muss. Für die ganz überwiegende Mehrheit ist der Handler
      aber trivial: eine generische Factory, die nur den Katalogtext (Name +
      Beschreibung) fürs Sheet zurückgibt, ohne selbst zu rechnen — kein
      Anschluss an `rules/modifiers.py`, kein Angriffs-/Schadenswurf-Pfad
      nötig, exakt wie bei den unten unverdrahteten Rasseneigenschaften.
      Begründung fürs Nicht-Berechnen: die App ist ein Tischhilfsmittel für
      einen Spieler, kein Kampfsimulator. Von den ~35 Angriffs-/Schaden-
      relevanten Eigenschaften hängen ~19 von Gegnerdaten ab, die hier nie
      modelliert werden sollen (Gesinnung/Kreaturentyp/Zustand/
      Verfolgungshistorie des Ziels — Verderben, Heilig/Unheilig/Grundsatz/
      Anarchie, Auftauend/Erdend/Löschend/Neutralisierend, Zerschlagend,
      Planar, Grausam, Jagd/Lauernd/Tapfer, Listig) und weitere ~10 nur an
      den eigenen Krit-Wurf gekoppelt (Blitz-/Eis-/Flammeninferno, Donner,
      Säureexplosion, Hinrichtung, Glorreich, Unheilvoll, Versetzend,
      Zauberraubend) — der Spieler liest die Eigenschaft von der Waffe ab und
      rechnet sie am Tisch selbst dazu. Einzige Ausnahme mit eigenem,
      dünnerem Handler statt der generischen Text-Factory: Zornig/Kräftigend
      (siehe unten), sobald deren Zustands-Hinweis an slice 5 andockt — auch
      der rechnet aber nur einen Aktiv-Status ab, keinen Bonuswert.

      Datenmodell dafür so schlank wie möglich: `BaseWeaponSpecialAbility`
      (Katalog, composition-only wie `BaseFeat`) mit `name`,
      `bonus_equivalent` (1–5 — einzig strukturiert nötig, für Preis- und
      +10-Gesamtbonus-Deckel-Berechnung), `applicable_categories`
      (Nahkampf/Fernkampf/Munition — welche der drei PRD-Tabellen), einem
      kurzen `restriction_note`-Tag für die engeren Fußnoten-Einschränkungen
      (z. B. „nur Hiebwaffen", „nur Kompositbögen", „nur Feuerwaffen" —
      informativ für den Auswahl-Dialog, keine harte DB-Constraint, gleiches
      Muster wie die serverseitige statt DB-Constraint-Prüfung beim
      Talent-Sub-Wahl-Schema oben), und `description` (voller Regeltext, nie
      ausgewertet). Dazu eine Zuordnungstabelle `CharacterGearSpecialAbility`
      (gear_id, ability_id, unique pair — mehrere Eigenschaften pro
      Gegenstand). Keine Gegner-/Encounter-Daten, keine Berechnungs-Engine.

      Die einzigen zwei Eigenschaften, die vom **eigenen** Zustand des
      Trägers abhängen statt von Gegnerdaten (Zornig: nur im Kampfrausch;
      Kräftigend: nur nach Niederstrecken eines Gegners, solange nicht
      erschöpft/entkräftet) sind auch die einzigen, für die ein Zustands-/
      Rundenzähler wie für Kampfrausch überhaupt etwas bringen würde — das
      ist kein neues Konzept, sondern deckt sich mit dem „Aktive Effekte"-
      Punkt unten (slice 5, `ActiveEffect`-Tabelle mit Dauer-Tracking): sobald
      die existiert, könnte die Anzeige z. B. „Zornig: Kampfrausch aktiv,
      noch 4 Runden" neben der Waffe highlighten, dass die Eigenschaft gerade
      greift — weiterhin nur als Hinweis, nicht als eingerechneter Bonus.
      Kein Vorgriff auf slice 5 nötig, um Katalog/Anzeige oben zu bauen.

      **Umgesetzt (2026-08-03):** `BaseWeaponSpecialAbility`
      (`models/item.py`) + Zuordnungstabelle `CharacterGearSpecialAbility`
      genau wie oben entschieden, Migration `8dd1fbfa0f90` angewendet.
      Katalogdaten per neuem `scripts/import_waffeneigenschaften_prd.py`
      gegen die oben verlinkte PRD-Seite gezogen (93 Eigenschaften — die
      ~80er-Schätzung oben war grob; 3 davon ohne eigenen Fließtext auf der
      Quellseite, `description: null`, 2 mit mehrdeutigem `bonus_equivalent`
      aus einer Zwei-Stufen-Tabellensektion, ebenfalls `null` statt geraten
      — Details im Skript-Docstring) und per `build_weapon_abilities_seed.py`
      in die DB-Form transformiert; `app.seed.weapon_ability_seed` lädt sie
      idempotent. `rules/weapon_abilities.py`s `resolve()` löst jede
      Eigenschaft über dieselbe `HANDLERS`-Registry auf wie entschieden
      (aktuell leer, jede Eigenschaft fällt auf die generische Text-Factory
      zurück — kein Bedarf an konkreten Handlern, da noch keine einzige
      Eigenschaft eigenes Rechenverhalten hat). `GET /api/weapon-abilities`
      (Katalog-Listing) und `PATCH .../gear/{item_id}`s neues
      `special_ability_ids` (ersetzt die gesamte Zuordnungsliste, gleiche
      Semantik wie `properties`) verdrahten das bis zum Sheet durch
      (`sheet.py`s `_build_gear`, neues `specialAbilities`-Feld pro
      `GearItem`, Frontend-Typ in `types/character.ts` ergänzt). `properties`
      bleibt parallel bestehen für alles, was (noch) nicht im Katalog steht.
      Zornig/Kräftigend bekommen weiterhin keinen eigenen Handler (siehe
      oben, wartet auf slice 5); Preisberechnung/Angriffs-Endpunkt bleiben
      wie entschieden draußen.
- [x] **Wondrous-Item-Katalog mit echter Attributsboni-Wirkung.** Die 12
      kosmetischen Ausrüstungsplätze (roadmap slice 4) haben keine
      Katalogzeilen und keine Verdrahtung in `sheet.py`s
      Attributsberechnung — ein „Gürtel der großen Konstitution +2" oder
      „Stirnreif der enormen Intelligenz +2" hätte aktuell keine Wirkung.
      Bewusst nicht einfach durch Erfinden generischer Werte lösbar (gleiches
      Rateinhalt-Problem wie in `todos.md` an anderer Stelle beschrieben) —
      braucht echte, gegen eine Quelle geprüfte Item-Daten.

      Gegen <http://prd.5footstep.de/Grundregelwerk/MagischeGegenstaende/WundersameGegenstaende>,
      <http://prd.5footstep.de/Grundregelwerk/MagischeGegenstaende/MagischeRinge>
      und <http://prd.5footstep.de/Grundregelwerk/MagischeGegenstaende/Zauberstaebe>
      geprüft (2026-08-04). Alle drei folgen demselben Stat-Block-Muster
      (`Aura`/`ZS`, `Ausrüstungsplatz`, `Preis`, `Gewicht`, Fließtext
      `BESCHREIBUNG`, `ERSCHAFFUNG` mit Voraussetzungen/Kosten fürs
      Herstellen — Letzteres bleibt außen vor, kein Herstellungs-Feature
      geplant). Ringe haben eine Sonderregel (nur 2 gleichzeitig wirksam
      tragbar), die aber schon strukturell durch die zwei separaten
      `ring-links`/`ring-rechts`-Paperdoll-Slots in `equipment_slots.py`
      abgedeckt ist. Zauberstäbe sind strukturell anders: keine benannten
      Einzel-Katalogzeilen, sondern ein Item, dessen gespeicherter Zauber
      und Preis (Zaubergrad × Erschafferstufe × 750 GM) erst pro
      Charakter-Instanz feststehen.

      **Entscheidung (2026-08-04):** Ausrüstungsplatz/Preis/Beschreibung
      genügen als Katalogfelder nicht — Aktivierungsart und Nutzungs-/
      Ladungslogik sollen als echter Zustand pro Charakter mitgezählt
      werden können (Spieler will N-mal-pro-Tag-Nutzungen und
      Zauberstab-Ladungen tracken, nicht nur nachlesen). Composition/
      Computation-Trennung wie überall: Katalog beschreibt nur das Maximum,
      der veränderliche Zählerstand ist Instanzstatus auf `CharacterGear`
      (gleiche Begründung wie `enhancement` dort: ändert sich im Spiel,
      gehört nicht ins Katalog).

      `BaseItem`, neue nullable Spalten (nur für category
      `wondrous`/`ring`/`wand` befüllt):
      - `slot` — Paperdoll-Slot-Schlüssel aus `equipment_slots.py`
        (`guertel`, `hals`, `ring`, ... — Ringe bekommen den generischen
        Wert `ring`, gültig für beide Ring-Slots, statt zweier fixer
        Katalogzeilen pro Ring).
      - `activation` — `permanent` / `activatable`.
      - `uses_per_day` — die N in „N-mal pro Tag"; 1 deckt „einmal pro Tag"
        mit ab (keine separate Logik dafür, wie entschieden), `null` heißt
        entweder permanent oder unbegrenzt aktivierbar.
      - `max_charges` — Ladungs-Obergrenze (Zauberstab: 50), generisch
        gehalten für die seltenen Nicht-Zauberstab-Ladungsgegenstände
        (z. B. Edelstein des Hellen Scheins), falls die je aufgenommen
        werden.
      - `granted_ability`/`ability_bonus` — nur für die Attributsboni-
        Familie (Gürtel/Stirnreif/Handschuhe/Amulett der/des
        Stärke/Geschicklichkeit/Konstitution/Intelligenz/Weisheit/
        Charisma); jede Bonusstufe (+2/+4/+6) wird eine eigene Katalogzeile
        mit eigenem Preis, statt einer Preis-Tier-Liste in einem Feld —
        gleiches Muster wie `BaseWeaponSpecialAbility.bonus_equivalent` pro
        Zeile statt Tabelle-im-Feld.

      `CharacterGear`, neue nullable Spalten (Instanzstatus):
      - `stored_spell_id` — FK `BaseSpell`, nur bei Zauberstäben; ein
        einziger generischer `BaseItem`-Katalogeintrag „Zauberstab"
        (category `wand`) reicht, der gespeicherte Zauber ist reine
        Instanzsache.
      - `charges_remaining` — Zauberstab-Ladungszähler, zählt runter, wird
        nie automatisch zurückgesetzt.
      - `uses_remaining_today` — N-mal-pro-Tag-Zähler, zählt runter, wird
        nur durch die Rest-Aktion unten zurückgesetzt.
      - `is_active` — Toggle-Zustand für unbegrenzt aktivierbare, aber
        wertverändernde Items (z. B. Energieschildring: +2 RK nur solange
        aktiv) — auch wenn kein Nutzungslimit existiert, muss der
        Aktiv-Zustand gespeichert werden, damit er in eine Berechnung
        einfließen kann. Wird wie Zornig/Kräftigend bei den
        Waffeneigenschaften über `HANDLERS` aufgelöst, sobald ein Item
        tatsächlich etwas berechnet — die große Mehrheit bleibt generische
        Text-Factory ohne Anschluss an `rules/modifiers.py`.

      Neue Endpoints, bewusst schlank: `PATCH .../gear/{item_id}/use`
      (Ladung/Tagesnutzung verbrauchen, oder `is_active` umschalten) und
      ein minimaler Tagesabschluss-Endpoint, der nur
      `uses_remaining_today` auf `uses_per_day` zurücksetzt — **bewusster
      Teil-Vorgriff auf slice 5** (das dort geplante „Rest"-Konzept),
      gleiches Muster wie Rassen/Klassen/Skills, die aus FK-/Nutzungsgründen
      schon früher als geplant reale Tabellen bekamen. Kein Vorgriff auf
      slice 5s volle Dauer-/Effekt-Verfolgung — nur der eine schmale
      Ausschnitt, den dieser Slice selbst braucht.

      Slot-Validierung in `routers/characters.py`s `update_slot` muss dafür
      generalisiert werden: `SLOT_CATEGORY` bildet aktuell slot_key 1:1 auf
      `BaseItem.category` ab (reicht für `ruestung`/`schild`), für die 12
      Wondrous-Slots reicht das nicht (mehrere Slots teilen sich category
      `wondrous`) — zusätzlicher Abgleich gegen `BaseItem.slot` nötig.

      **Umgesetzt (2026-08-04):** Migration + Modellfelder wie oben
      entschieden (`item.py`, `character.py`). `rules/equipment_slots.py`s
      `SLOT_CATEGORY` deckt jetzt alle 14 Slots ab, neues `SLOT_TO_ITEM_SLOT`
      löst das Mehrere-Slots-teilen-sich-eine-category-Problem, in
      `update_slot` und `sheet.py`s Options-Aufbau gleichermaßen verdrahtet.
      `scripts/import_wondrous_items_prd.py` (UTF-8, nicht ISO-8859-1 wie
      die Waffeneigenschaften-Seite — dieselbe Site ist pro Seite
      uneinheitlich kodiert) zieht 176 Wundersame Gegenstände + 32 Ringe;
      `scripts/build_wondrous_items_seed.py` löst Slot-Text und Preis auf
      und mergt in `base_items.json` (286 → 507 Zeilen). Die 6 eindeutigen
      Einzelattribut-Items (Gürtel/Stirnreif für ST/GE/KO/IN/WE/CH) wurden
      in je 3 Zeilen (+2/+4/+6) mit `granted_ability`/`ability_bonus`
      gesplittet; mehrdeutige/mehrfach-attributige Varianten (Körperkraft,
      geistige Stärke/Überlegenheit, perfekter Körper) bewusst nicht
      geraten. Ein einzelner generischer `Zauberstab`-Katalogeintrag
      (category `wand`) deckt alle Zauberstäbe ab. `sheet.py`s neues
      `_gear_ability_bonuses()` addiert die Boni ausgerüsteter Items auf die
      effektiven Attributswerte. Neue Endpoints: `PATCH .../gear/{id}/use`
      (Ladung/Tagesnutzung verbrauchen), `PATCH .../gear/{id}/toggle`
      (`is_active`), `POST .../rest` (setzt `uses_remaining_today` zurück),
      `stored_spell_id` auf `PATCH .../gear/{id}` (nur für category `wand`).
      10 neue Tests in `tests/test_wondrous_items.py`.

      **Bewusste Lücke:** `activation`/`uses_per_day` bleiben beim
      Bulk-Import leer — die Fließtext-Varianz ("einmal pro Tag", "3 Mal pro
      Tag", "immer aktiv", togglebar per Befehlswort, ...) ist zu groß für
      eine zuverlässige Regex-Ableitung ohne falsch-positive Treffer;
      braucht einen manuellen Tagging-Pass wie beim Talent-Sub-Wahl-Schema
      (dort wurden auch nur die 7 eindeutigen Feats getaggt, nicht geraten).
      Bis dahin zeigt das Sheet für diese Items weder Ladungszähler noch
      Aktiv-Toggle an — rein deskriptiv wie zuvor, keine Regression.
- [ ] **Startgold/Vermögen nach Stufe (Wealth by Level).** Seit
      2026-12-08 gibt es die Münzbörse (`characters.coins_*`, slice 4
      „Münzbörse & Inventarwert“) und das Startgold der Erstellung landet
      darin; weiterhin fehlt eine Wealth-by-Level-Tabelle — bei Stufe
      12 wäre nach PF1e deutlich mehr Ausrüstung/Gold vorgesehen als das
      Datenmodell heute überhaupt kennt. Gehört strukturell zu
      Charaktererstellung (slice 2/3), nicht zu Ausrüstung (slice 4) selbst.
- [ ] **Aktive Effekte für permanente Boni außerhalb von Ausrüstung**
      (z. B. permanente Dunkelsicht, ein inhärenter +2-Attributsbonus).
      Deckt sich mit slice 5 (Effects/Conditions/Time), das komplett
      unbebaut ist — keine `ActiveEffect`-Tabelle existiert. Ein
      Beispielcharakter mit nur zwei *permanenten* (nicht rundenbasierten)
      Effekten bräuchte nicht zwingend die volle Zeit-/Dauer-Verfolgung
      dieser Slice, nur ein minimales "dieser Charakter hat dauerhaft
      Fähigkeit X" — eine mögliche thin-first-Reduktion von slice 5,
      genauer zu entscheiden, wenn diese Slice angegangen wird.

## Foundation (one-time, not a lifecycle stage)

Done — DB/ORM/migrations/test harness. Full detail: `roadmap_history.md`.

**2026-09-07 data-loss incident.** An ad-hoc debug script (reproducing a
`flex_ability`/Hexe-budget test failure) called `Base.metadata.drop_all` +
`create_all` against `app.db.engine` — the real local dev database — instead
of an isolated test engine, wiping every row in every table (all `users` and
`characters`, including hand-built test characters like Merro Mercat and
Herkulina). Catalog/reference data (`base_*` tables) was recoverable by
rerunning the relevant `app.seed.*` modules against the fixtures; character
data was not — there were no backups. Mitigated 2026-09-08: `backup_db.sh`
now runs automatically from `dev.sh` on every container start, dumping the
dev DB and keeping the 7 most recent backups (see `CLAUDE.md`'s Working
Conventions for the rule this violated — never point a throwaway script at
`app.db.engine`/`SessionLocal` for destructive schema operations).

## Slices

### 1. User lifecycle (thin only)
Done — thin slice, proved the pattern. Full detail: `roadmap_history.md`.

### 2. Character creation — thin
Done — races tables, minimal `characters` table, creation/read/update/
delete endpoints, wizard persists instead of showing a mock banner. Full
detail: `roadmap_history.md`.

### 3. Character creation — thick (its own iterations, not one lump)
Done: ability scores/point-buy, class selection/storage, archetype + class
option-group persistence (`hit_dice`/favored class), skills, feats, traits,
starting spellbook/known spells, fully playable level-1 character (HP/BAB/
save progression), minimal starting gear. Full detail for all of these:
`roadmap_history.md`.

- [ ] Deliberately deferred further: archetype-conflict checking for
      classes (needs a data-model decision on which archetypes mutually
      exclude each other — not yet made; the equivalent question for races
      was resolved in slice 2).

- [ ] **Class-ability computation (`HANDLERS` registry, mirrors
      `rules/race_abilities.py`).** `BaseClassAbility`/`BaseClassAbilityGrant`
      (introduced for Kämpfer's bonus feat, then Waldläufer/Magier/
      Hexenmeister's data corrections — see `todos.md`) are composition-only
      today: which abilities a class/archetype/school/bloodline choice
      grants, and at what level, is real data, gated correctly by level and
      by `option_choice_id` (`sheet.py`'s `_build_class_features`) — but no
      ability's actual mechanical effect is computed anywhere. Concretely
      inert right now: Kämpfer's Rüstungstraining/Waffentraining/Tapferkeit
      numbers, Waldläufer's Erzfeind/Bevorzugtes-Gelände bonuses, all 26 of
      Magier's arcane-school powers (flat bonuses like Bezauberndes
      Lächeln's +2 Bluffen/Diplomatie/Einschüchtern, level-scaling ones like
      Starke Zauber's spell-damage bonus, and per-day-use pools like "3 + IN-
      Modifikator Mal pro Tag" abilities such as Säuregeschoss), and all 60
      of Hexenmeister's bloodline powers across its 10 bloodlines (same
      three shapes again: flat bonuses like Dämonische Blutlinie's Stärke
      des Abyss, level-scaling ones like Abnormale Blutlinie's Ungewöhnliche
      Anatomie, and per-day-use pools like Säurestrahl). Needs a
      `rules/class_abilities.py` `HANDLERS: dict[UUID, Callable]` keyed by
      `BaseClassAbility.id`, same hand-frozen-UUID convention as
      `race_abilities.py` — flat-bonus cases can likely share one generic
      handler factory (per CLAUDE.md's composition-vs-computation split),
      conditional ones (level-scaling, per-day pools) each need their own
      function. Where the effect is a passive numeric bonus (e.g. Bannzauber's
      Resistenz, Verzauberung's Bezauberndes Lächeln), this should feed the
      same `Modifier`/`stack()` design from slice 4/5 rather than a third
      bonus system. Scope this once slice 5 (Effects) has landed, since
      several of these abilities are duration/use-limited in the same way
      active effects are — not a slice-3 concern to retrofit now.
      **Temporary HP is a separate concern from the flat-bonus/Modifier
      shape above** (flagged 2026-08-09 while fixing the `damage_taken`
      clamp bug, see `adjust_hp`'s docstring): Kampfrausch's "2 temporäre
      Trefferpunkte pro Trefferwürfel" (scaling with Starker/Mächtiger
      Kampfrausch) needs its own tracked pool, not a `Modifier` on `hp_max`
      — it must be shown separately from real HP on the sheet, absorb
      damage before `damage_taken` does, and evaporate (not convert to real
      damage) when Kampfrausch ends. No schema for this exists yet
      (`Character` has no temp-HP column); likely a new nullable int
      column or a per-`CharacterEffect` amount, resolved the same
      `HANDLERS`-by-ability-id way as everything else here.
- [ ] **"Pick from a restricted list" unification** (feat pools, ability
      pools, spell pools, deterministic per-choice spell grants — generalizes
      past Kämpfer's hardcoded "combat" filter). Schema and seed data
      (phases 1–4) are fully in; validation/enforcement (phases 5–6) is
      still open. Full design rationale (the four table shapes), the
      per-class seeding history, and bugs found along the way are archived
      in `roadmap_history.md` (section "Pick from a restricted list
      unification — design + phases 1–4"). Still open:
      5. [ ] Backend: extend creation's feat validation to check aggregate
         eligibility counts, not just the total; expose resolved eligibility
         (per-character for Hexenmeister, since it depends on the chosen
         bloodline — same resolution shape as `_build_class_features`'s
         `option_choice_id` filtering). Extend the same validation to
         repeated ability-pool picks (Trick) using `grant_id`.
      6. [ ] Frontend: replace `LevelFeatStep.tsx`'s hardcoded `f.type ===
         'combat'` with a lookup against the resolved eligibility from step
         5; optionally surface a hint in `FeatsStep.tsx` at creation ("must
         include N combat feats").
      **Update (2026-08-04):** fixed a level-up bug found via manual play-
      testing (a Barbar's Kampfrauschkraft picks weren't offered at all) —
      `GET /api/class-level-options` (the level-up wizard's `ClassChoiceStep`
      data source) used to read a static `class_level_options.json` fixture
      that had gone stale against the real seeded tables (wrong group key —
      `"ragepower"` vs the real `"kampfrauschkraft"` — and 6 leftover
      placeholder choices instead of the real 28 imported rage powers). Now
      computed directly from `base_class_option_groups`/`_choices`/
      `_ability_grants` (matching a group's `label` to a `BaseClassAbility`
      name with 2+ distinct per-level grants to tell "recurring" apart from
      a one-time pick) — fixes this for Barbar/Entfesselter Barbar's
      Kampfrauschkraft and, as a side effect, Schurke's Trick and Mystiker's
      Offenbarung, which had the same staleness. The deleted fixture is
      gone; nothing else read it. Doesn't add `min_level` enforcement (a
      level-2 pick can still list a choice meant for level 8+) — still
      phase 5 above, not newly introduced by this fix.
      Also still open, out of scope for this effort: Kämpfer's
      Waffentraining/Waffenmeisterschaft (16 weapon rows exist by now, but
      with no combat-stat fields at all — see "Beispielcharakter" above for
      the fuller writeup), Magier's familiar-type choice under Arkane
      Verbindung, and the animal-companion branch of Waldläufer's Bund des
      Jägers — all three need a new catalog concept (weapon combat stats/
      familiars/animal companions), not just another `BaseClassOptionGroup`.
- [ ] **Class source-page fetch/preprocess tooling.** Every class data pass
      so far (Kämpfer, Waldläufer, Magier, Hexenmeister — see `todos.md`)
      manually curled the class's page from
      <http://prd.5footstep.de/Grundregelwerk/Klassen/…>, converted it with
      `html2text`, and read the result — repeated, ad-hoc, and wasteful: the
      Hexenmeister fetch alone was ~190 KB of HTML that html2text turned
      into 930 lines of plain text, of which the first ~200 were the
      site-wide nav sidebar (`Übersicht > Grundregelwerk > Klassen > …`,
      repeated on every single page) contributing nothing but token cost.
      The site's TLS cert also doesn't match its hostname (shared hosting —
      cert is for `*.your-server.de`), which is why plain `WebFetch` fails
      outright and a raw `curl -k`/`requests(verify=False)` fetch is needed
      instead; worth a one-line comment at the call site noting this is a
      deliberate, scoped skip (a docs mirror, not a service handling
      secrets) rather than a pattern to copy elsewhere.

      A small `scripts/fetch_prd_page.py` (or similar, root-level next to
      `dev.sh`) should: take a page path or full URL, fetch with cert
      verification disabled, decode as ISO-8859-1 (the site's actual
      encoding — `requests`/`curl` autodetection gets this wrong), strip the
      repeated nav sidebar/footer/license boilerplate before running
      `html2text` (or reimplement the bits of it actually needed — table
      layout survives html2text reasonably but is still fragile, see the
      Hexenmeister level-table parsing glitch below), and write the cleaned
      text to a local cache (e.g. `scratchpad/prd_cache/<slug>.txt` or
      similar, gitignored) keyed by page path so a re-run during the same
      data-entry pass doesn't refetch. Should also flag known parser
      footguns rather than silently mis-parsing: the Hexenmeister fetch's
      "Tabelle: Hexenmeister" (BAB/saves) table silently *dropped* the 1st-
      level row entirely (html2text's table-to-text conversion choked on
      that particular row), only caught because the level-1 text elsewhere
      on the page was cross-checked against it — a preprocessing pass
      should at minimum sanity-check that a level/stufe table's row count
      matches the class's expected level range (1–20) and warn if not.
      Same tool should work for the other outstanding source pages this
      project already links to (feats index, spell lists, races, prestige
      classes) so it isn't Klassen-specific.

### 4. Items / Inventory
Done — armor/shield gear table + equip slots, gear CRUD endpoints, shared
modifier/bonus-stacking design, real computed AC. Full detail:
`roadmap_history.md`.

- [ ] **Weapon-in-hand slots + computed attack-bonus/damage readout — not
      done, flagged 2026-08-11.** Confirmed gap in both the current React
      sheet and the old static mock: `rules/equipment_slots.py`'s
      `SLOT_DEFINITIONS` has armor + shield (real, this slice) but no
      main-hand/off-hand/two-handed weapon slot — a wielded weapon just sits
      in the flat gear list like any other item, with no "this is what
      you're attacking with" concept. There's also no attack-bonus/damage-
      dice readout anywhere on the sheet (only the flat GAB/BAB number) —
      `todos.md`'s Beispielcharakter gap log and the 2026-08-09 Kampfrausch-
      effect note above ("Deliberately not modeled: the melee/thrown
      attack-and-damage bonus...") both already flagged the missing
      calculation. Scope, decided 2026-08-11: a **static computed readout
      only** (attack bonus + damage dice shown on the sheet, same as GAB
      today) — no dice-rolling/roll-log feature, that stays out of scope per
      the 2026-08-09 decision, which this item clarifies rather than
      reverses. Unlike that decision's assumption, this readout **does**
      need real magic-bonus computation: enhancement bonus and at least
      flat/energy-damage special properties (e.g. flaming = +1d6 fire)
      should feed the computed number, not stay descriptive-only text —
      revisits (not reverses) this file's "Magische Verzauberung/Material
      als Berechnung statt Freitext" entry above, which deliberately left
      the calculation out. Needs:
  - Paperdoll: main-hand / off-hand / two-handed weapon slot(s), mutually
    exclusive (a two-handed weapon occupies both hands; off-hand can hold a
    light/one-handed weapon, or nothing if a shield is equipped there
    instead — shield slot already exists separately).
  - Attack bonus formula per equipped weapon: BAB + Str (or Dex for
    finesse/ranged) mod + size mod + enhancement bonus + any already-wired
    feat bonuses (e.g. Weapon Focus, once class-ability computation lands)
    − iterative-attack/two-weapon-fighting penalties as applicable.
  - Damage formula: `BaseItem.damage_small`/`damage_medium` dice + Str mod
    (×1.5 two-handed, ×0.5 off-hand, per PF1e rules) + enhancement bonus +
    flat/energy bonus dice from special properties.
  - Enhancement bonus + special-property computation on `CharacterGear` —
    currently free text (`enhancement`/`properties` columns), needs
    structured fields/lookup feeding the formula above; the ~80 named
    special weapon properties are not a uniform shape (flat on-hit energy
    damage vs. toggle-on-command vs. crit-multiplier-scaling) — taxonomy
    already researched in this file's "Magische Verzauberung" entry above.
  - [x] **Weapon-type proficiency malus (2026-08-25)** — the "any already-
    wired feat bonuses" line above now also covers the flat -4 non-
    proficient attack penalty (`rules/proficiency.py`, applies to every
    class with `BaseClassAbilityGrantedFeat` data, not hardcoded to one
    class). Full detail, including the new archetype-sourced bonus-feat-
    slot capability this needed for Kensai's free weapon choice, in
    `todos.md`'s "Waffen-/Rüstungskompetenz". Armor-proficiency malus stays
    out of scope here — it needs the still-missing Armor Check Penalty
    field (`todos.md`'s "Rüstungsmalus" entry).

- [x] **Besondere Materialien (planned and built 2026-11-09).** Source:
      Ausrüstungskompendium, "Besondere Materialien"
      (`scripts/import_materialien_prd.py` → `fixtures/seed/base_materials.json`,
      `app.seed.material_seed`). Before, a material could only be typed into
      a gear item's free-text properties and had no effect.
  - **Data**: `BaseMaterial` catalog (19 materials with full PRD text,
      price table rows verbatim, `applies_to` item kinds, a "gilt als
      Meisterarbeit" flag, the PRD's narrower restriction as an informative
      note) and `CharacterGear.material_id`. `GET /api/materials`;
      `PATCH .../gear/{item_id}` takes `material_id` (explicit `null`
      removes it) and rejects a material whose `applies_to` doesn't contain
      the item's kind (`rules/materials.item_kind`: armor by weight class,
      shield, weapon, ammunition — the two ammunition rows are "gear" in
      the item catalog and recognized by id).
  - **Computation** (`rules/materials.py`, `HANDLERS` keyed by material
      id): effective armor weight class (Mithral one lighter for movement
      and class limits, not for proficiency), max. GE bonus, Rüstungsmalus,
      masterwork from the material (also the weapon's +1 attack), Adamant
      armor SR 1/2/3, Elysische Bronze the same restricted to magical
      beasts/monstrous humanoids, Feuer-/Eisgeschmiedeter Stahl and Aalhaut
      energy resistance 2 (all on the "Verteidigung" line), Greifenmähne +2
      Fliegen, Alchemistensilber −1 damage on slashing/piercing weapons.
      Situational weapon effects (overcoming SR, extra damage against
      creature types, Viridium's disease, ...) are notes on the attack.
  - **Decisions (2026-11-09)**: one material per item; a material's
      Rüstungsmalus reduction includes masterwork's 1 (Mithral −3, not −4);
      Lamellar-Rüstung (Leder) counts as leather armor (Aalhaut,
      Engelhaut, Schwarzblattstoff allowed — the narrower restriction is
      never enforced, only shown); the primitive materials (Bronze, Gold,
      Knochen, Obsidian, Stein) are left out.
  - **Stays text**: arcane spell failure (no spell failure system yet,
      `todos.md`), weight (no encumbrance), hardness/hit points, the "minimum
      1 damage" of Alchemistensilber. Prices: see "Münzbörse &
      Inventarwert" below.

- [x] **Münzbörse & Inventarwert (built 2026-12-08).** Player request: see
      what the inventory is worth, plus copper/silver/gold/platinum coins
      (10 of one coin = 1 of the next).
  - **Data**: `characters.coins_pp`/`coins_gp`/`coins_sp`/`coins_cp`
      (migration `c0a1d5e7f2b3`), set by `PATCH .../coins` with absolute
      counts. Coins are stored coin by coin and never exchanged
      automatically (30 SM stay 30 SM).
  - **Computation** (`rules/item_value.py`, all sums in whole KM): per gear
      row catalog price + masterwork surcharge (own flag, material, or any
      enhancement — magic implies masterwork) + enhancement price (weapon
      bonus² × 2000 GM, armor/shield bonus² × 1000 GM, bonus = "+N" plus
      the special abilities' `bonus_equivalent`), × quantity. Wands:
      750 GM × grade × caster level (grade 0: half), prorated by charges
      left. Sheet: `gear[].unitValueCp`/`valueCp`/`valueIncomplete`,
      `wands[].valueCp`, `coins`, `wealth` (`coinsCp`/`itemsCp`/
      `itemsIncomplete`); UI: purse + totals at the top of the inventory
      tab, value per row.
  - **Decisions (2026-12-08)**: special-material prices, flat-price special
      abilities (`bonus_equivalent` null) and freetext properties are *not*
      priced — the value is shown as a lower bound ("≥"); open item in
      `todos.md`. Creation's start gold minus the starting gear's catalog
      price becomes the initial purse as GM/SM/KM (no PM); gear costing
      more than the start gold leaves an empty purse rather than being
      rejected. Existing characters start with an empty purse.
  - **Material prices (2026-12-20)**: the PRD price tables as numbers in
      `MaterialRules.price_gp` (by `item_kind`, ammunition per piece times
      the pack size in `AMMUNITION_PIECES`, Alchemistensilber by weapon
      size — Rapier/Peitsche priced one-handed despite `is_light`),
      `rules/materials.material_price_cp`. A priced material that counts as
      masterwork includes the masterwork surcharge (every such material's
      text says so), so it isn't added again; a non-masterwork material
      (Lebendstahl, Elysische Bronze, ...) keeps it when the copy is
      masterwork or magic. Formula-priced materials (Kaltes Eisen,
      Drachenhaut, Schwarzholz, Grünholz, Mithral weapons) and Trauerwurz
      stay a lower bound — `todos.md`. A test checks `price_gp` against
      the PRD table text in `price_modifiers`.

### 5. Effects / Conditions / Time
Data model decided 2026-08-05. This app is play support, not a simulation:
it never tries to detect a real-world trigger itself (an ally being in
range, a poison's onset ticking on its own) — every influence on a
character, including ones the rulebook calls "passive" (a Paladin's aura),
is either applied from outside (a `BaseCondition` the player picks and
applies — poison, disease, curse, a GM-inflicted condition) or activated by
the character (a persistent spell/class ability, which also shows up under
"verfügbare Aktionen"). A wand/potion/scroll doesn't need a third source:
using one is "cast this known spell from a charge," reusing the spell path
— charge bookkeeping already lives in slice 4's `CharacterGear`. Animal
companions and familiars are tracked as their own slice (see "10. Tiergefährten,
Reittiere & Vertraute" below), not as a category of effects; eidolons stay out of scope.

- [x] `BaseCondition` catalog (`id`, `name`, `description`, `type`) —
      identity only, for conditions/poisons/diseases/curses that aren't
      already a `BaseSpell`/`BaseClassAbility` row. `type`
      ("condition"/"poison"/"disease") is a plain categorization tag, same
      convention as `BaseFeat.type` — for a future picker UI to group/filter
      by and to pick sensible default activation fields, not a computed
      rule. Seeded 2026-08-05: the ~33
      standard PF1e conditions (Verängstigt, Gelähmt, ...), hand-transcribed
      since that page isn't behind any PRD datatable, plus 35 example
      poisons and 11 example diseases fetched from the PRD's `.../Gebrechen/
      Gifte` and `.../Gebrechen/Krankheiten` pages (`scripts/
      build_conditions_seed.py` → `app/fixtures/seed/base_conditions.json`,
      loaded via `app.seed.condition_seed`). A poison/disease's SG/
      Inkubationszeit/Frequenz/etc. is still one formatted `description`
      block, same as `BaseSpell.description` holds a spell's full text — but
      revised 2026-08-05 (later the same day): where that text states a
      single fixed number rather than a dice roll, `default_incubation_rounds`/
      `default_duration_rounds`/`default_frequency_rounds`/
      `default_successes_required` also parse it out (round-normalized),
      re-derived by `build_conditions_seed.py` on every rerun rather than
      hand-maintained, so the activation popup (below) can pre-fill instead
      of the player retyping numbers already sitting in the description.
      Dice-based/unstated/unsupported-unit (weeks) values still stay `None`
      and are still typed in by hand. Note the `Frequenz` text's trailing
      "für N Rd./Min." clause (e.g. "1/Rd. für 6 Rd.") is deliberately *not*
      parsed into any of these — it reads like a duration cap distinct from
      the `successes_required` cure path, but nothing downstream tracks an
      occurrence count yet (see the open item below), so parsing it now
      would produce a column nothing reads.
- [ ] `BaseSpell`/`BaseClassAbility` each get an `is_persistent_effect`
      boolean — which ones create a tracked `CharacterEffect` row when
      activated (most spells/abilities are instantaneous and don't).
- [ ] `CharacterEffect` — one row per *applied instance*, not one row per
      character+effect: the same effect can be active on a character from
      two independent sources with two independent countdowns, and the
      schema must not block that even though most effects in practice won't
      stack this way (the stacking decision itself belongs to the handler,
      see below, not the schema).
  - `source_type` (`spell`/`class_ability`/`condition`) + `source_id` — a
      discriminated reference instead of three nullable FK columns, the same
      "plain-tag" convention as `BaseFeat.type`/`spell_school`.
  - `level` — the effect's potency/Stufe (e.g. caster level for an
      X/level spell); asked of the player at activation time since nothing
      else in the data model can derive it. Fixed once set — a failed save
      does not escalate it (confirmed 2026-08-05).
  - `incubation_remaining` / `duration_remaining` — plain round-based
      countdowns, both nullable (a buff spell only uses `duration_remaining`;
      a poison/disease uses `incubation_remaining` then switches to the
      frequency fields below).
  - `frequency_rounds` / `next_check_in` / `successes_current` /
      `successes_required` — for effects resolved via repeated saves
      (poison/disease) rather than a flat duration: `next_check_in` counts
      down to the next due save and resets to `frequency_rounds` after
      every save regardless of outcome; `successes_current` resets to 0 on a
      failed save; the row is deleted once `successes_current` reaches
      `successes_required`.
- [ ] Endpoints: activate (`POST .../effects`, picks a known spell/ability
      or a `BaseCondition`, only asks the player for values nothing else can
      supply — level, initial duration/incubation/frequency), remove
      (`DELETE .../effects/{id}`, manual cure/early end), record a save
      result (`POST .../effects/{id}/save-result`, `{success}` — only
      advances the counters above; the resulting stat impact stays
      computed at sheet-read time via `EFFECT_HANDLERS` off the row's
      current state, same composition-vs-computation split as everywhere
      else, not a separate mutation triggered here), and advance time (`POST .../advance-time`, `{unit}`, reusing the mock's
      existing round conversion: round=1, minute=10, hour=600, day=full
      rest). A day clears plain-duration effects (matches the old mock's
      "+1 Tag includes a rest") but *not* frequency-tracked ones — an
      ongoing poison/disease surviving a rest is correct PF1e behavior, so
      blanket-clearing it the way the old mock does would be a regression
      now that real duration tracking exists.
- [ ] Mechanical effect resolved via a new own-module registry,
      `rules/effects.py`'s `EFFECT_HANDLERS: dict[UUID, Callable[[list[
      CharacterEffect]], list[Modifier]]]` — kept separate from
      `rules/handlers.py`'s unified `HANDLERS` rather than merged into it,
      same as `weapon_abilities.py`'s own `HANDLERS` stays separate: the
      call signature differs (needs every one of the character's active
      rows for that `source_id`, not zero args), so it can't share the dict.
      Called once per distinct `source_id` with all of that character's rows
      for it, so the handler itself decides stacking (ability damage from
      two sources sums; the same fear condition from two sources doesn't
      double up) — reuses slice 4's `Modifier`/`stack` (`rules/modifiers.py`)
      rather than a second bonus-stacking implementation. No real
      conditions/handlers seeded yet, infrastructure only.
- [x] Ability damage/drain/burn — schema + plumbing, done 2026-08-06 (no
      handler yet, see open item below). `CharacterAbilityDamage` (table
      created 2026-08-05, `backend/app/models/character.py`, migration
      `f4549f885840`) — one running total per (character, ability, `kind` ∈
      damage/drain/burn; damage heals 1/ability/day of full rest, drain
      needs restoration magic, burn never heals — differ only in recovery,
      so all three subtract from the score the same way). `sheet.py`'s
      `_ability_damage_totals` now sums it per ability and subtracts from
      `effective_scores` before `ability_mods` is computed, so the
      score/save/mod math is already correct the moment something starts
      writing rows; `abilities[].damage` also exposes the raw per-ability
      total (0 for everyone today) so the frontend doesn't have to
      re-derive it. `AbilityScores.tsx` renders it as a small "-N" badge
      under the score when nonzero (`.ability .penalty`,
      `CharacterSheetPage.css`) — the UI shape discussed below, done ahead
      of the handler since it's harmless to ship while every value is 0.
      Fixture characters ('1'/'2', `character_1.json`/`character_2.json`)
      got `"damage": 0` added to each ability entry to match the type.
- [ ] **Generische Gifte pro Attribut + Rettungswurf-Erinnerung fürs UI
      (Entscheidung 2026-08-09, Umsetzung offen).** Anstoß: die meisten
      Bestiary-Gifte auf Monstern folgen immer demselben Muster (Injury/
      Inhaled/Ingested; Rettungswurf-Typ + SG; Frequenz; „X Schaden
      [Attribut]"; Heilung nach N Erfolgen), nur SG/Frequenz/Schadenshöhe
      wechseln pro Kreatur. Dafür braucht es keine eigene benannte
      `BaseCondition`-Zeile pro Monster (wie bei den 35 bereits importierten
      Beispielgiften), sondern sechs wiederverwendbare generische
      Katalogzeilen, eine pro Attribut (ST/GE/KO/IN/WE/CH), deren SG/
      Frequenz/Schaden der Spieler bei jeder Aktivierung frei einträgt —
      gleiches Prinzip wie `level`, das aus genau diesem Grund schon heute
      pro Aktivierung abgefragt statt aus dem Katalog gelesen wird.

      Schema-Erweiterung, minimal:
      - Sechs neue `BaseCondition`-Zeilen (`type: "poison"`, hand-vergebene
        UUIDs) — welches Attribut betroffen ist, steckt in der jeweiligen
        `EFFECT_HANDLERS`-Registrierung (composition-vs-computation wie
        überall sonst in diesem Projekt), keine neue Katalogspalte dafür
        nötig.
      - Neue nullable Spalte `CharacterEffect.ability_damage_fixed_amount:
        int | None` — bei Aktivierung gesetzt, wenn der Schaden pro
        Fehlschlag immer gleich hoch ist (z. B. „1 Schaden"); der Handler
        wendet dann automatisch denselben Wert bei jedem fehlgeschlagenen
        Check an.
      - `EffectSaveResult` (`schemas/character.py`, Body von
        `POST .../effects/{id}/save-result`) bekommt ein neues optionales
        Feld `damage_amount: int | None` — Pflicht genau dann, wenn
        `success=False` **und** `ability_damage_fixed_amount` der Zeile
        `None` ist (gewürfelter statt fixer Schaden, z. B. „1W3").

      **Bewusst keine Würfelformel-Spalte, die der Server selbst auswertet**
      (kein `dice: str`-Feld mit serverseitigem Würfeln) — es gibt in dieser
      Codebase nirgends eine Zufalls-/Würfellogik (`is_valid_rolled_hit_points`
      validiert bei TP-Würfen z. B. nur einen Wertebereich, würfelt nicht
      selbst), passend zur wiederholt getroffenen Haltung „Tischhilfsmittel,
      kein Kampfsimulator" (siehe Waffeneigenschaften-Entscheidung oben). Der
      Spieler würfelt am Tisch und trägt das Ergebnis ein, genau wie bei TP.

      **Gilt nicht nur für die 6 neuen generischen Zeilen**: die meisten der
      schon importierten 35 Gifte/11 Krankheiten (`todos.md`s Gruppe B/C)
      verursachen ebenfalls gewürfelten statt pauschal 1 Punkt Schaden —
      `ability_damage_fixed_amount` bleibt für diese in aller Regel `None`,
      der neue `damage_amount`-Pfad ist der Normalfall, nicht die Ausnahme.

      **Zusätzlich, noch nicht in `todos.md`s Gruppe A–C erfasst — UI-
      Erinnerung für fällige Rettungswürfe.** Sobald `next_check_in` einer
      aktiven Gift-/Krankheits-Effekt-Zeile 0 erreicht (`advance-time`),
      soll das Sheet proaktiv ein Modal zeigen statt den Spieler den
      Effekte-Tab selbst nach fälligen Checks durchsuchen zu lassen — z. B.
      „Reflexwurf oder 1W3 Schaden Geschicklichkeit" bzw. „Zähigkeitswurf
      oder 1W2 Schaden Konstitution". Braucht:
      - Neue Spalte `BaseCondition.save_type` (`"fort"`/`"reflex"`/`"will"`,
        plain-tag-Konvention wie `type`) — welcher Rettungswurf gefordert
        ist, steckt aktuell nur im Freitext von `description`. Nachträglich
        für alle ~79 Zeilen zu befüllen, nicht nur die 6 neuen generischen
        (gleicher Tagging-Durchgang wie die `activation_scope`-
        Klassifizierung in Slice 3).
      - Ein kurzer Anzeige-Text fürs Modal („1W3 Schaden Geschicklichkeit").
        Ob das ein neues geparstes `default_ability_damage_display`-Feld
        wird oder das Modal schlicht die vorhandene `description` zitiert,
        hängt davon ab, wie knapp sich die Beschreibungstexte tatsächlich
        zeigen — bei der Umsetzung zu entscheiden, nicht vorab zu raten.
      - Backend kennt „fällig" bereits (`next_check_in == 0` nach
        `advance-time`) — keine neue Spalte dafür nötig, nur `sheet.py`s
        `activeEffects` muss `save_type` (und den Anzeige-Text) mit
        durchreichen, damit das Frontend ohne Zusatz-Request rendern kann.
      - Frontend: neue Modal-Komponente (vermutlich neben
        `ActivateEffectModal.tsx`), sammelt beim Laden des Sheets alle
        fälligen Effekte ein und fragt sie nacheinander ab (Erfolg/
        Fehlschlag, bei Fehlschlag den gewürfelten Schadenswert), ruft dann
        `POST .../effects/{id}/save-result` mit dem erweiterten Body auf.
      - **Voraussetzung, noch nicht erfüllt**: `record_effect_save_result`
        (`routers/characters.py:829`) bucht bislang nur die Erfolgs-/
        Frequenz-Zähler, ruft `EFFECT_HANDLERS` aber noch gar nicht auf und
        schreibt keine `CharacterAbilityDamage`-Zeilen — diese Verdrahtung
        (nächster Punkt unten) ist Voraussetzung, nicht optional, sonst
        bewirkt das Modal nichts.
- [x] **First `EFFECT_HANDLERS` content, 2026-08-09: Entfesselter Barbar's
      Kampfrausch.** `rules/effects.py` was empty infrastructure until now
      (`todos.md`'s "Effekt-Handler-Inventar" tracks the rest). New
      `active_effect_modifiers()` groups a character's `CharacterEffect`
      rows by `source_id` and resolves each through `EFFECT_HANDLERS` once,
      returning a mixed-target `Modifier` list; `sheet.py`'s
      `build_character_sheet` computes it once and threads it into both
      `_build_equipment` (filtered to `ModifierTarget.AC`, merged into the
      same `stack()` pool as gear) and the `saves` list (filtered per
      save key via a new `SAVE_TARGET` map, added the same way ability mods
      already are). Kampfrausch (Entfesselter Barbar) itself: -2 AC
      (untyped, so it correctly stacks with everything), +2 Will (morale).
      Deliberately *not* modeled: the melee/thrown attack-and-damage bonus
      (no attack/damage-roll endpoint anywhere in this app, project-wide
      scope decision — clarified 2026-08-11 in Slice 4's "Weapon-in-hand
      slots + computed attack-bonus/damage readout" item: a computed
      readout is in scope, an interactive roll/roll-log feature is not) and
      the 2-temp-HP-per-HD (needs its own tracked pool, see Slice 3's
      "Class-ability computation" item) — both documented in
      the handler's own docstring, not silently dropped. Regression test:
      `tests/test_effects.py::test_entfesselter_barbar_kampfrausch_applies_ac_penalty_and_will_bonus`.
      Full suite green (226 tests). Barbar's own (non-Entfesselter)
      Kampfrausch has a different id/effect shape (+4 ST/KO, +2 Will,
      temporary HP via the CON bump rather than a separate pool) and still
      needs its own handler — not done here, see `todos.md`.
- [x] **Entfesselter Barbar's Kampfrausch completed, 2026-08-12: attack/
      damage bonus, temp HP, rounds/day, Erschöpft on end.** The two gaps
      the previous entry flagged as deliberate (attack/damage, temp HP) both
      closed once their prerequisite infrastructure landed for unrelated
      reasons the same week (`Character.temporary_hit_points`, `sheet.py`'s
      computed weapon attack/damage readout, both from the weapon-slots
      item above). New `ModifierTarget.ATTACK`/`DAMAGE` (`rules/modifiers.py`),
      read by `_build_weapon_attacks` for melee weapons only (this app
      already conflates thrown-and-true-ranged under one `is_ranged` flag,
      so Kampfrausch's thrown-weapon-damage nuance stays a documented,
      unmodeled gap, same simplification `_build_weapon_attacks` already
      had) and folded into `combat`'s KMB line too.

      Rounds/day was scoped up from a Kampfrausch-only column into a
      genuinely generic mechanism (explicit ask: this pattern recurs across
      PF1e — Bardic Performance, Channel Energy, Smite Evil, Ki pool, ...):
      new `CharacterAbilityUsage` table (`character_ability_usages`,
      `source_type`/`source_id` discriminator like `CharacterEffect`,
      `used_today` counts up, resets by row deletion on rest) plus
      `rules/daily_limits.py` (`remaining_today`/`record_usage`/`reset_all`)
      reading a new merged `DAILY_LIMITS: dict[UUID, Callable[[CharacterContext],
      int]]` registry (`rules/handlers.py`, same three-tier merge as
      `HANDLERS` — class file -> `rules/classes/__init__.py` ->
      `rules/handlers.py`). Needed one new `CharacterContext` field,
      `level_counts_by_root_id` (a level-scaling handler's one missing raw
      input — `sheet.py` already computed this locally, just wasn't
      threading it through). Kampfrausch's own formula: `con_mod + 2 +
      2*barbar_level` (barbar_level scoped to Entfesselter Barbar's own
      root-class levels, not total character level). `activate_effect`
      rejects activation once the pool's spent; `advance_time` is what
      actually spends it, a round at a time, for whichever effects are
      both active and registered in `DAILY_LIMITS`, auto-ending the effect
      once exhausted — no separate per-activation duration needed, so
      Kampfrausch's own `CharacterEffect` row stays open-ended
      (`duration_remaining=None`) rather than a forced fixed length.

      Also added (explicit ask, not originally scoped): ending Kampfrausch
      (manual removal, natural expiry, or the daily pool running out) now
      grants a fixed 10-round Erschöpft condition and zeroes any remaining
      temp HP — both via one shared `routers/characters.py::_expire_effect`
      helper, driven by two more small merged registries,
      `TEMP_HP_GRANTS`/`ON_END` (same three-tier merge pattern), so the
      cleanup is automatically correct for any future ability with the same
      shape, not hardcoded to "if this is Kampfrausch". Not modeled: the
      Erschöpft condition's own -2 ST/GE penalty (blocked on the
      pre-existing, unrelated "no condition has an `EFFECT_HANDLERS` entry
      yet" gap, `todos.md`'s "Effekt-Handler-Inventar"); the "no temp HP if
      you re-rage within a minute of ending a rage" RAW nuance (always
      grants fresh temp HP on activation). Regression tests:
      `tests/test_effects.py::test_entfesselter_barbar_kampfrausch_applies_ac_will_attack_damage_and_temp_hp`
      (superseded the old `..._applies_ac_penalty_and_will_bonus` test),
      `..._test_kampfrausch_daily_pool_shared_across_activations_and_auto_ends`,
      `..._test_kampfrausch_manual_end_preserves_pool_and_grants_erschoepft`.
- [x] **Eigene Gifte/Krankheiten pro Charakter, 2026-12-28.** Statt der
      sechs generischen Katalogzeilen (Punkt oben) trägt der Spieler Name,
      Attribut, Schaden/Entzug, Höhe (fest oder Würfel), Rettungswurf + SG,
      Frequenz, Inkubation, Wurfanzahl und nötige Erfolge frei ein
      (`POST .../afflictions`, `CharacterEffect` mit `source_type="custom"`,
      keine Katalogzeile). Ein Fehlschlag schreibt `CharacterAbilityDamage`
      (`rules/ability_damage.py`); gewürfelte Werte kommen als
      `damage_amount` mit dem Wurfergebnis, der Server würfelt nicht.
      `saves_remaining` deckelt die Anzahl der Würfe. „+1 Tag“ heilt 1 Punkt
      Attributsschaden je Attribut (Entzug nicht) und zählt jetzt auch
      Inkubation/Frequenz aller Gifte/Krankheiten herunter; die Frequenz
      läuft erst nach der Inkubation. Schaden/Entzug sind per Klick auf den
      Abzug am Attribut korrigierbar (`PUT .../ability-damage`).
- [ ] **Open — not wired yet** (for the *catalog* poisons/diseases; custom
      ones above already do this, and natural healing exists)**:**
  - The actual `EFFECT_HANDLERS` entries that make a poison/disease
        *apply* ability damage (write/update `CharacterAbilityDamage` rows)
        when its frequency check fails, plus the natural-healing hook for
        temporary damage into `advance-time`'s day tick. The schema and
        display above are ready for this; nothing computes or writes the
        numbers yet — including the fixed-vs-rolled amount now decided in
        the generic-poison bullet just above, which this wiring must read
        (`CharacterEffect.ability_damage_fixed_amount` when set, else the
        `damage_amount` submitted with the save result). A successful save
        only stops *future* damage from that
        effect (see `successes_current`/`successes_required` above) —
        damage already dealt survives the cure and needs this separate
        healing path, not automatic removal when the `CharacterEffect` row
        is deleted (this is also why `AbilityScores.tsx` shows the penalty
        on the score itself rather than only in the Effekte panel — it can
        outlive its source).
  - Occurrence cap: several poisons (e.g. Drachenschleim, `Heilung: -`)
        have no save-based cure at all and only ever stop because the
        source text's `Frequenz` clause caps how many times they fire
        (e.g. "1/Rd. für 6 Rd." = 6 total). `CharacterEffect` has no counter
        for this, and `default_*` parsing above deliberately didn't extract
        it (see that bullet) since nothing would read it yet. Needs a
        `default_max_occurrences` column on `BaseCondition` (re-parsed the
        same way) and an `occurrences_remaining` column on `CharacterEffect`
        that decrements alongside `next_check_in` and clears the row at 0 —
        independent of, not a replacement for, the existing
        `successes_required` cure path, since some poisons have both and
        whichever condition is met first ends the effect.
  - Source breakdown on the ability-damage badge (e.g. "-2 von Arsen" on
        hover) isn't possible yet either — `CharacterAbilityDamage` only
        stores the summed total per ability+kind, not per source, on
        purpose (PF1e sums same-kind ability damage into one pool that
        heals as a pool, not per source — see that model's docstring), so
        a breakdown would have to be reconstructed from active
        `CharacterEffect` rows whose handler targets that ability, which
        only exists once the `EFFECT_HANDLERS` entries above are written.
- [x] Frontend, done 2026-08-05: a real character (`isRealCharacter`) now
      renders `RealEffectsPanel` (`frontend/src/components/sheet/
      RealEffectsPanel.tsx`) instead of the old mock `EffectsPanel` — the
      two stay side by side rather than one replacing the other, since
      fixture characters ('1'/'2') have no DB row for the new endpoints to
      act on. New types (`ActiveEffect`/`ConditionCatalogEntry`/
      `ActivatableRef`) added alongside the untouched mock-era `Effect`/
      `EffectDef` rather than reusing them (incompatible shapes — no
      source_type/level/frequency/successes on the old ones). `sheet.py`
      gained `activeEffects` (this character's `CharacterEffect` rows
      resolved to a display name via whichever catalog `source_type`
      points at), `activatableSpells`/`activatableClassAbilities` (known
      spells/granted abilities flagged `is_persistent_effect` — empty for
      every character today since none are seeded with the flag yet, same
      "wiring ready, no content" state as `EFFECT_HANDLERS`). The activate
      popover browses/searches/filters the 79-row `/api/conditions`
      catalog and asks only for the numeric fields nothing else can supply
      (level/duration/incubation/frequency/successes), matching the
      backend's own "player types in what the data can't derive" design.
      One UI bug found and fixed along the way: picking a row swapped the
      popover's content before the click event finished bubbling to
      `document`, so the page's existing global "click outside closes an
      open `<details>`" listener saw a detached `event.target` and closed
      the popover; fixed with a local `stopPropagation` rather than
      touching that shared listener.
- [x] Activation popover → popup, done 2026-08-05: the inline
      `effect-activate-inline` block became a real centered
      `ActivateEffectModal` (`frontend/src/components/sheet/
      ActivateEffectModal.tsx`), reusing the `.modal-overlay`/`.modal-dialog`
      primitive `ItemDetailModal` already established rather than a second
      popup pattern. Dauer/Inkubation/Frequenz each got a value + unit
      (Runde/Minute/Stunde/Tag) pair (`frontend/src/lib/time.ts`'s shared
      `ROUNDS_PER_UNIT`/`roundsToUnitValue`, factored out of
      `CharacterSheetPage.tsx`'s local copy) instead of a rounds-only input,
      converted to rounds client-side before `POST .../effects` — the
      backend still only ever stores rounds. Opening the popup pre-fills
      Stufe from the character's level (spells/class abilities only —
      conditions/poisons/diseases have no level concept) and Dauer/
      Inkubation/Frequenz/Erfolge from the new `default_*` catalog fields
      above (still just a starting point, not locked — the player can
      always override before confirming).
- [x] **Class abilities as persistent effects — `activation_scope` column,
      full catalog classified (2026-08-07).** `is_persistent_effect` marks
      *which* class abilities are trackable at all, but said nothing about
      *who* can be the target — a real gap once Barbar's Kampfrausch (only
      the owning character can ever benefit) sat next to Barde's Bardic
      Performance songs, some of which target allies who never took a
      single level of Barde. New `BaseClassAbility.activation_scope`
      (`str | None`, plain-tag convention, migration `aad95723a953`):
      `"self"` (only the owner can be the target — stays gated by that
      character's own granted abilities, `sheet.py`'s existing
      `activatableClassAbilities`), `"external"` (the ability's own text
      excludes the owner as a target, e.g. Barde's Lied des Erfolgs: "kann
      diese Fähigkeit nicht auf sich selbst wirken" — offered to *every*
      character regardless of what they have granted, same as
      `conditionsCatalog`), `"both"` (owner names themselves as an eligible
      target alongside allies, e.g. Lied des Mutes/Lied der Größe/Lied des
      Heldenmuts). `None` whenever `is_persistent_effect` is `False`.
      `sheet.py` gained `_build_external_class_abilities` (all
      `external`/`both` rows, unfiltered by ownership) alongside the
      existing `_build_activatable_class_abilities` (now filtered to
      `self`/`both`, so an `external`-only ability doesn't wrongly appear in
      its own owner's activation list); both feed the sheet as
      `activatableClassAbilities`/new `externalClassAbilities`.
      `RealEffectsPanel.tsx`'s picker merges the two (deduping an ability
      that's `both` and already granted, so it doesn't show twice), tagged
      "Klassenfähigkeit" vs. "Klassenfähigkeit (von außen)".

      Classification covers every class with seeded `BaseClassAbility` rows
      (Druide/Mönch/Paladin have none yet, per `todos.md`) — 529 rows
      surveyed, 78 flagged, via one hand-done pass (Barbar/Entfesselter
      Barbar/Barde, 126 rows, 6 flagged: 2× Kampfrausch → `self`; Lied des
      Mutes/Lied der Größe/Lied des Heldenmuts → `both`; Lied des Erfolgs →
      `external`) plus four parallel research-agent passes over the rest
      (403 rows, 72 flagged — Mystiker 123→25, Kleriker 109→30, Hexenmeister
      66→8, Magier 32→5, Waldläufer 19→2, Schildkämpfer 6→2, Schurke 33→0,
      Kämpfer 7→0, Zwei-Waffen-Kämpfer 8→0), each grounded in the actual
      seeded (already PRD-correct) description text rather than guessed,
      then spot-checked by hand against the source JSON before applying
      (one agent-proposed flag, Schurke's Widerstandsfähigkeit, was
      overridden back to unflagged — it only triggers reactively at negative
      HP, not something the player pre-emptively turns on, so it fit the
      rubric's own "not a triggered reaction" exclusion despite having a
      tracked duration).

      **Correction (2026-08-08):** the Hexenmeister/Magier agent pass
      initially excluded two touch-buff abilities — Hexenmeister's
      Berührung des Schicksals (Schicksalhafte Blutlinie) and Magier's
      Glück des Wahrsagers (Schule der Erkenntniszauber) — as "resolves
      within the same round, nothing meaningful to show as active
      afterward," even though both explicitly grant "für eine Runde"
      (1 round). That reasoning didn't survive contact with how the
      Kleriker pass treated the *same* shape (touch a creature, explicit
      1-round bonus, X/day — Hauch des Guten/Kraftschub/etc., kept as
      `both` since the app already tracks equally short conditions like a
      1W4-round Verängstigt; an explicit duration is what the rubric asks
      for, not a minimum length). Reclassified both to `both` for
      consistency (neither excludes the caster as a target, same as the
      Kleriker precedent) — found by spot-checking a description the user
      flagged by hand rather than by re-running the agent. 78 rows flagged
      total now (was 76).

      Rubric applied throughout (is_persistent_effect=true only when *all*
      hold): the character chooses to turn it on (not passive/reactive/
      instantaneous); it has an explicit tracked duration; it isn't a
      sub-modifier of an *already*-tracked parent effect (the ~40 individual
      Barbar rage powers and Bardenauftritt's individual songs' shared
      resource-pool wrapper stayed unflagged for this reason, same precedent
      as the weapon-abilities Zornig/Kräftigend decision); its target is a
      PC (owner and/or allies), never an enemy/opponent condition (this app
      has no GM/monster view). Short (even single-round) touch-buff domain
      powers were kept when the source text states an explicit round count
      (Kleriker's Wort der Begeisterung/Hauch des Guten/etc.) rather than
      excluded as "too short to matter" — the app already tracks equally
      short conditions (e.g. a 1W4-round Verängstigt), so an explicit
      duration is what the rubric asks for, not a minimum length.
      Full backend suite green (225 tests, one new:
      `test_sheet_class_ability_activation_scope_filtering`, a live
      self/external/both filtering check).

      **Repeatable approach, for the next class this needs running against**
      (Druide/Mönch/Paladin once they get seeded `BaseClassAbility` rows, or
      any future class/archetype import): this is a data-classification
      pass, not a code change — nothing below touches the schema again, it
      only ever adds rows to `base_class_abilities.json`'s existing
      `is_persistent_effect`/`activation_scope` fields.
      1. Find the class's `BaseClass.id` in `base_classes.json`, filter
         `base_class_ability_grants.json` by `base_class_id` (include its
         archetypes' own ids too, e.g. Kämpfer's Zwei-Waffen-
         Kämpfer/Schildkämpfer — they grant their own rows separately from
         the root class), collect the distinct `ability_id`s, and read each
         one's full `description` in `base_class_abilities.json`. Never
         invent or guess content — only classify what the (already
         PRD-verified) text actually says.
      2. Apply the four-part rubric from the paragraph above: activated (not
         passive/reactive/instantaneous) · has an explicit tracked duration
         (a stated round/minute/hour count is enough, however short — not a
         judgment call about whether it "matters") · isn't a sub-modifier of
         an already-tracked parent effect (an umbrella resource-pool
         ability like Kampfrauschkraft/Bardenauftritt, or a bonus that only
         applies "while raging"/"while in a stance," stays unflagged; the
         *parent* effect carries it, resolved later by a handler keyed to
         the parent's own `source_id`) · targets a PC, not an
         enemy/opponent (this app has no GM/monster view).
      3. For `activation_scope`, read specifically for whether the ability's
         own text excludes the owner ("kann ... nicht auf sich selbst
         wirken" → `external`), explicitly includes the owner alongside
         allies ("sich selbst oder einen Verbündeten", "einschließlich er
         selbst" → `both`), or never mentions anyone but the owner (→
         `self`).
      4. For a class with few rows (roughly Barbar/Barde's ~40-130-row
         scale), do the read-and-classify by hand. For a much larger one
         (Mystiker/Kleriker's 100+ rows), splitting the work across a few
         parallel research agents — each given this same rubric, the worked
         examples above, and one class to survey — kept the read-through
         thorough without spending the whole conversation's context on raw
         description text; each agent reports back *only* the rows it would
         flag (id/name/scope/one-line justification quoting the specific
         source text), never the much larger unflagged set. Always spot-
         check the borderline calls against the raw JSON yourself before
         applying — one flag from this pass (Schurke's Widerstandsfähigkeit)
         didn't survive that check.
      5. Apply via a small script keyed by id (never hand-edit the JSON
         inline — 500+ rows makes that error-prone), asserting every id
         exists and none were already flagged (catches an id typo or a
         double-classification pass colliding) before writing. Re-run
         `python -m app.seed.class_ability_seed` to push it into the dev DB
         (idempotent upsert, safe to re-run), then the full backend suite.

      **Still open** (this pass only changed *composition* — which
      abilities count and who they can target — not *computation*): none of
      the 78 flagged rows have an `EFFECT_HANDLERS` entry yet
      (`rules/effects.py`'s registry stayed an empty dict, per slice 5's
      "Open — not wired yet" above) — activating any of them creates a real
      `CharacterEffect` row and shows a real countdown, but produces no
      stat-modifier output. The rage-power/Bardic-Performance-song "resolved
      by a handler on the parent effect" design mentioned throughout this
      pass (reading which sub-abilities a character has, the same way
      Zornig/Kräftigend was decided for weapon properties) hasn't been
      built either — writing the first one or two of those handlers would
      be the natural next step once slice 3's "Class-ability computation"
      item (which already waits on this slice) gets picked up. Druide/
      Mönch/Paladin's own class abilities aren't imported into the DB at
      all yet (per `todos.md`) — nothing to classify there until that
      happens, at which point the recipe above applies unchanged.

### 6. Possible actions / legality checks
- [x] Scope narrowly first: e.g. "can this spell be prepared/cast right
      now," "does this feat's prerequisites check out" — as checks added to
      existing endpoints, not a new generic legality framework.
- [ ] Depends on slices 3 (feats/spells data) and 5 (effects) being at least
      thin-complete.
- [x] Feat prerequisites (2026-08-20): `rules/feat_prerequisites.py`
      evaluates all seven `BaseFeatRequired*` tables (ability score, BAB,
      class level, class ability, required feat, race, skill — including
      their `group_id` OR-group semantics) against a character's current
      raw state. Wired into `GET /api/feats` as an optional `character_id`
      query param (backward-compatible; omitted for character-creation's
      own picker, whose ability scores/class aren't settled yet to check
      against) — the level-up wizard's feat step (`useLevelUpOptions.ts` →
      `LevelFeatStep.tsx`) passes it so the picker only ever shows a legal
      choice. Known simplification: checked against the character's
      current, pre-level-up state, so a same-level ability-score increase
      can't yet unlock a same-level feat's own score prerequisite.
- [x] "Can this spell be prepared/cast right now" (2026-08-24, arcane- and
      divine-prepared classes): real `CharacterSpellPreparation` table
      (`character_id`/`base_class_id`/`spell_id` → `prepared_count`/
      `used_count`, multiple copies of the same spell allowed) plus
      `POST`/`DELETE .../spells/{id}/prepare` and `POST .../spells/{id}/cast`
      endpoints, enforcing a real daily slot cap
      (`base_class_spells_known.spells_per_day` — newly seeded, was never
      tracked before — plus the standard ability-modifier bonus-spells table,
      `rules/spells.py`'s `total_spell_slots`). `rest`/`advance-time(day)`
      clear all preparations (`rules/daily_limits.py`'s
      `reset_spell_preparations`), matching `requirements_v2.md` §2.2's
      "prepared and consumed both reset together." Found and fixed along the
      way: divine-prepared classes (Kleriker/Druide/Waldläufer) had *no*
      spell data on the sheet at all (`sheet.py` only ever handled
      spontaneous/arcane-prepared) and no `base_class_spells_known` grade-gate
      rows either — both fixed as part of the same pass
      (`_build_prepared_spell_grades`, `build_spells_per_day_seed.py`).
      Frontend (`SheetTabs.tsx`'s cast bar, `Spellbook.tsx`'s prepare stepper)
      now calls these endpoints for real characters instead of only mutating
      local state. Deliberately still open: spontaneous casters (Barde/
      Hexenmeister/Mystiker) need a structurally different per-grade slot
      pool with no preparation step, not an extension of this table; refund
      abilities (Perle der Macht, Kampfmagus-Zauberrückruf) aren't wired to
      it yet either. See `todos.md`'s Zauber-Endpunkte entry for the full
      breakdown.
      Two corrections after first review (2026-08-24): cantrips (grade 0)
      are never expended in PF1e RAW once prepared — `cast_spell` now only
      checks/increments `used_count` for grade ≥1. And Kampfmagus's four
      archetypes (Kensai, Seelenschmied, Skirnir, Zauberstreiter) each grant
      "Vermindertes Zauberwirken" (−1 spell slot per grade, floored at 0,
      before the ability-modifier bonus) — previously inert (seeded as a
      description-only ability, per `import_kampfmagus_archetypes.py`'s own
      docstring, since nothing existed yet to hook it into); now computed
      via a new `SPELL_SLOT_DELTA` handler family
      (`rules/classes/kampfmagus.py`, merged through `rules/classes/__init__.py`
      and `rules/handlers.py` the same three-tier way `DAILY_LIMITS` is),
      read by `total_spell_slots` off the character's already-resolved
      `granted_ability_ids`.
- [x] **Zauber in einem höheren Slot vorbereiten (2026-09-13)**: PF1e RAW
      lets an arcane- or divine-prepared caster prepare a spell into a slot
      of a *higher* grade than the spell's own (never the reverse) — this
      wasn't modeled at all before; every grade's slot pool was fully
      independent with no way to borrow from a higher one.
      `CharacterSpellPreparation` gained a `slot_grade` column (Alembic
      `3519b8f435c6`, backfilled from `base_class_spells` for the two rows
      that predated it) — usually equal to the spell's own grade, but a
      spell can now have more than one row (one per distinct `slot_grade`
      it's been prepared into), so the unique constraint widened to
      `(character_id, base_class_id, spell_id, slot_grade)`.
      `SpellPrepare.slot_grade: int | None` (defaults to the spell's own
      grade, so every pre-existing caller keeps working unchanged) lets
      `prepare_spell` target a higher slot — rejects `slot_grade <
      class_spell.grade` (422, "not vice versa") and caps against
      `total_spell_slots(slot_grade)`, not the spell's own grade's slots.
      `cast_spell`/`unprepare_spell`/`restore_spell` gained the same field
      to pick which of a spell's (possibly several) rows they target — new
      shared helper `_find_prep_row` (`routers/characters.py`) defaults to
      the lowest `slot_grade` among a spell's rows when omitted, which is
      always its own grade's row (a row can never have a lower `slot_grade`
      than the spell's own grade), i.e. the row every caller meant before
      this feature existed.
      `sheet.py`'s `_build_prepared_spell_grades` groups `by_grade` by
      `slot_grade` now, not the spell's own `BaseClassSpell.grade` — a
      borrowed-slot copy shows up a second time, in the *slot*'s grade row
      (that's whose `perDay` cap it counts against), while every spell
      entry keeps its own real `grade` (new field on the entry) for `dc`
      and any other spell-intrinsic computation, which must never use the
      slot grade instead — DC depends on the spell's actual level, not
      which slot pool holds it.
      Frontend: `Spellbook.tsx` gained a second, deliberately separate
      picker per unlocked grade-≥1 row — "+ Zauber aus niedrigerem Grad
      vorbereiten" — sourced entirely from the character's own already-known
      lower-grade spellbook rows (no new endpoint), calling the existing
      `onPrepareSpell` with the target row's grade as `slot_grade`; a chip
      whose own grade differs from the row it's shown in gets a "Grad N:"
      tag, and its "✕ Aus Zauberbuch entfernen" button is hidden there (only
      the natural-grade entry removes the spell from the spellbook — the
      borrowed entry is just another prepared copy of it). `SheetTabs.tsx`'s
      cast bar gets the same tag treatment. Deliberately out of scope: grade
      0 as a borrow target (meaningless — cantrips are already uncapped to
      cast, and nothing is lower than grade 0 to borrow from anyway) and
      spontaneous casters (unaffected — their own "higher slot covers a
      lower spell" rule already exists, but at cast-time against a shared
      per-grade pool, not a preparation step; see the entry above/below).
- [ ] **Planned: spontaneous casters (Barde/Hexenmeister/Mystiker) — per-grade
      slot pool, no preparation step** (design settled 2026-09-05, not yet
      built). Closes the "structurally different pool" gap flagged above and
      unblocks Hexenmeister's Blutlinienzauber (`BaseClassSpellGrant` rows
      already exist, currently inert with no `spellsKnown` output to insert
      into) and Mystiker's Kurieren/Verletzen auto-grant. `known_grades`/
      `spells_per_day`/`total_spell_slots`/`spontaneous_known_budget` need no
      changes — `base_class_spells_known` is already seeded for all three
      classes under their own `base_class_id` (Mystiker/Hexenmeister 120
      rows, Barde 95), never the `spell_list_source_id` they draw spells
      *from*.
      - New table `CharacterSpellSlotUsage` (`character_id`/`base_class_id`/
        `grade` → `used_today`) — same lazy-default/wipe-not-zero convention
        as `CharacterAbilityUsage` (`rules/daily_limits.py`). A dedicated
        table rather than reusing `CharacterAbilityUsage` itself: that
        table's `source_id` is a UUID keyed to a catalog ability row: a
        spell grade is a bare int, no natural UUID to key on.
      - `sheet.py`'s `_build_prepared_spell_grades` gains a `spellType ==
        "spontaneous"` branch: candidate list is `character.spell_ids[root.id]`
        (the known list) grouped by grade, same as arcane-prepared. Every
        known spell gets `preparedCount: 1` unconditionally — this *is*
        "declare every known spell prepared," matching
        `requirements_v2.md` §2.2 (known list managed like inventory, no
        in-play prepare/unprepare step for this caster type; the Zauberbuch
        stepper UI stays hidden for these classes, same as today).
        `usedCount` per spell is **derived, never stored**: free (`0`) if
        `total_spell_slots(grade) - used_today(grade) > 0`; otherwise walk
        grade+1..9 for the first grade with room (PF1e's "a higher slot can
        cast a lower-grade spell" rule); `1` (exhausted) only if no grade
        from the spell's own grade upward has any left. Because nothing
        per-spell is persisted, there is no explicit "reset" step anywhere —
        the chip is simply re-evaluated fresh on every read, always
        reflecting the shared pool's true state.
      - `cast_spell` gains the matching branch: instead of touching
        `CharacterSpellPreparation`, walk the spell's grade upward through
        `CharacterSpellSlotUsage` the same way, incrementing the first grade
        with room; 422 if none found. Cantrips stay the existing
        never-expended no-op.
      - `reset_spell_preparations` (`rules/daily_limits.py`) additionally
        wipes the character's `CharacterSpellSlotUsage` rows on rest/
        advance-time(day) — same delete-not-zero convention already used for
        `CharacterSpellPreparation`.
      - Frontend: no shape change needed — `SheetTabs.tsx`'s cast bar reads
        the same `spellsKnown`/`preparedCount`/`usedCount` fields it already
        does for prepared casters, so it starts working for spontaneous
        classes once the backend stops skipping them.
      - Deliberately not covered by this pass: Perle der Macht/`restore_spell`
        support for spontaneous classes (would need to decrement a grade's
        pool instead of a per-spell `used_count`; no spontaneous class owns
        pearls yet, so not urgent) and merging pools across two spontaneous
        classes on one multiclassed character (mirrors the same
        already-accepted non-goal for two simultaneously-prepared-caster
        classes above).
- [x] **Fixed bonus spells from a class option choice, first real use: Hexe's
      Schutzherr (2026-08-30)** — `BaseClassSpellGrant` (option choice →
      fixed spell at a fixed class level) existed as a model since the
      Hexenmeister Blutlinie data was seeded, but nothing ever turned a row
      into an actual spellbook entry. New `rules/spells.py`'s
      `granted_option_choice_spells`, called from both `create_character`
      and `level_up_character`, inserts a `CharacterSpell` row for every
      grant at/below the character's class level not already known — works
      because Hexe is arcane-prepared, where the spellbook (`CharacterSpell`)
      *is* the candidate list `_build_prepared_spell_grades` reads.
      `scripts/import_hexe_patrons.py` seeded the actual data: a new
      `patron` option group (18 choices — the 12 from
      `prd.5footstep.de`'s Grundregelwerk patron list, each with its full,
      sourced bonus-spell-per-level table as 108 new `BaseClassSpellGrant`
      rows, plus 6 Kräuterhexe-only nature themes with no sourced spell list
      yet). Also added, generically for every archetype (not just
      Kräuterhexe): `/api/classes`' new `archetypeDescriptions` field and
      `ClassStep.tsx` display — previously no archetype's own flavor/
      restriction text was shown anywhere in the creation wizard, only its
      bare name as a picker chip.
      **Deliberately not done here** (two separate follow-ups, not part of
      this pass):
  - [ ] **Domänenzauber (Kleriker)**: `granted_option_choice_spells` doesn't
        apply — Kleriker is divine-prepared, whose candidate list is
        already the *entire* class spell list (`_build_prepared_spell_grades`
        ignores `CharacterSpell` for divine-prepared classes entirely), so a
        domain spell is already a candidate at its normal grade. The real
        missing piece is a domain-restricted *bonus prepared slot* per
        grade (a different mechanism: slot-count math in `rules/spells.py`
        plus a same-spell-only restriction at prepare-time), not a
        spellbook insert. `base_class_spell_grants` has zero Kleriker rows;
        the raw per-domain spell text still sits unparsed in
        `backend/app/fixtures/imported/kleriker_domains_prd_import.json`
        (`import_kleriker.py`'s own docstring already flagged this).
  - [x] **Blutlinienzauber (Hexenmeister)**: works since spontaneous casters
        got their per-grade slot pool — the `BaseClassSpellGrant` rows are
        inserted as known spells and shown on the sheet (checked 2026-12-28
        with the Elementare Blutlinie at levels 1, 3 and 9).

### 7. Level-up — thin (done 2026-08-04, pulled forward ahead of slices 5/6)
Pulled forward ahead of Effects/Actions per the "Beispielcharakter" gaps
above — no hard dependency on either (only slice 6 declares one on slice 5;
slice 7 only ever depended on slice 3, already done), and it completes the
create → play → level-up loop end to end.

- [x] `POST /api/characters/{id}/level-up`: adds one new `CharacterLevel`,
      reusing creation's own validation/budget functions (`resolve_root_class`,
      `_validate_options`, `_validate_feat_sub_choice`, `_skill_points_total`,
      `_feat_max`, `spontaneous_known_budget`/`arcane_prepared_budget`/
      `known_grades`, `is_valid_rolled_hit_points`) called once for the
      character's classes before this level and once after, diffing the two
      for this level's own delta rather than re-deriving PF1e's level-up math
      separately. Covers single-class leveling, multiclassing into a
      brand-new class (archetype + level-1 option-group picks, same shape as
      one `CharacterCreate.classes` row), feat slots (a regular odd-level
      slot and/or a class bonus slot, both the same `feats` list — the
      backend never distinguishes the two, only the frontend UI explains
      them separately), one rank per skill, one ability-score increase every
      4th level, and (2026-08-28, fixing an initial-slice gap where
      `LevelUp.spell_id` only ever accepted one pick) `spell_ids`, every new
      known/prepared spell this level-up grants up to that level's own
      `spontaneous_known_budget`/`arcane_prepared_budget` delta.
- [x] New `CharacterLevel.ability_increase` column (nullable `String(2)`) —
      the one new schema piece, needed so a history log can say *which*
      level got its ability increase; the score itself still only lives on
      `Character.ability_score_*`.
- [x] `GET /api/characters/{id}/history` + `.../progression`'s `history`
      field, both backed by one shared `sheet.py` helper
      (`build_character_history`) reconstructed purely from `CharacterLevel`
      audit rows — no separate `history` table turned out to be needed after
      all, since every level-up fact already has a per-level home.
- [x] `LevelUpWizardPage` now posts to the real endpoint and re-fetches
      `.../progression` for its summary/history display, instead of writing
      to `AppStateContext` (`progressionOverrides`/`getProgressionOverride`/
      `setProgressionOverride` removed entirely, along with
      `lib/applyLevelUp.ts`). Added the missing HP-roll step
      (`HitPointsStep.tsx` — creation never needed one, it only ever creates
      level-1 characters, always auto-maxed) and the feat sub-choice dropdown
      in `LevelFeatStep.tsx` (ported from creation's `FeatsStep.tsx`,
      `LevelUpOptions` extended with `items`/`spellSchools`).
- [x] `backend/tests/test_level_up.py` (20 tests): odd/even-level feat
      gating, the fighter bonus feat slot, the 4th-level ability increase,
      skill-point delta, spontaneous/arcane-prepared spell budgets,
      multiclassing with archetype/option-group picks, and the progression/
      history endpoints reflecting a real level-up. Full backend suite green
      (211 tests). Manually driven end-to-end in the browser (Playwright)
      against the running dev servers.

  **Known gap, not fixed here:** `existing_level_options` (a class's
  recurring per-level picks, e.g. Waldläufer's 2nd favored enemy at level 5)
  validates against `base_class_option_groups`, same as creation's own
  option groups — for classes whose recurring picks were never seeded there
  at all (Waldläufer's `enemy`/`terrain`), a level-up submitting one will
  still 422. Pre-existing DB-completeness gap, not introduced by this slice;
  same category as the "Pick from a restricted list" open phases above.
  (The *other* half of this gap — classes that *do* have real seeded data
  but weren't being offered it, e.g. Barbar's Kampfrauschkraft — was a real
  bug, not just a gap, and is fixed; see that section's 2026-08-04 update.)

  **Bugs found via manual play-testing, fixed 2026-08-04:** two issues
  surfaced leveling up a Barbar in the running app (not caught by the tests
  above, which never happened to exercise either path):
  1. Kampfrauschkraft picks weren't offered at all — see the "Pick from a
     restricted list unification" section's update above (stale
     `class_level_options.json` fixture, wrong group key).
  2. `skill_ranks` only ever let a given skill gain +1 rank per level-up,
     even one with 0 prior ranks — checked against
     <http://prd.5footstep.de/Grundregelwerk/Fertigkeiten-erwerben>, whose
     only stated cap is "never more ranks in a skill than character level,"
     not "+1 per level-up." Changed `LevelUp.skill_ranks` from `list[UUID]`
     (implicitly "+1 each") to `dict[str, int]` (this level's own rank
     *delta* per skill, mirroring `CharacterCreate.skill_ranks`'s shape
     exactly) — a previously-untrained skill can now legally take several
     new ranks in one level-up, capped only by the level-up's skill-point
     budget and `existing_ranks + new_ranks <= new_total_level`.
     `LevelSkillsStep.tsx`'s one-shot toggle became a +/- stepper (mirrors
     creation's own `SkillsStep.tsx`); `LevelUpSummaryStep.tsx` shows the
     actual rank count instead of a hardcoded "+1 Rang". 2 new backend
     tests; live-verified in the browser (3 ranks into a fresh skill in one
     level-up).

  **More bugs found via manual play-testing, fixed 2026-08-04 (same
  session):** four more issues, all on the same Barbar:
  3. A regression from fix 1 above: `/api/class-level-options`'s `"max"`
     was set to the option group's own `max_choices` (10 for
     Kampfrauschkraft — a *lifetime* total across the whole career), not
     "picks allowed at this one occurrence" (always 1 for every recurring
     group found so far) — let the wizard offer selecting 10 rage powers in
     a single level-up. Fixed in the endpoint (`"max": 1`, hardcoded with an
     explanatory comment) *and* independently enforced server-side in the
     level-up endpoint itself (`len(choices) > 1` per group is rejected
     regardless of what the client sends).
  4. `BaseClassOptionChoice.min_level` was never checked (roadmap's own
     "Pick from a restricted list" phase 5) — a level-2 Barbar could pick
     "Innere Zähigkeit" (needs level 8). `_validate_options`
     (`routers/characters.py`) now takes the character's level *in that
     class* and rejects a choice whose `min_level` isn't met yet — wired
     through both level-up call sites and creation's (computing the
     per-class total level across every `ClassSelection` row for creation,
     the receiving class's own new level for level-up).
  5. The favored-class bonus (+1 HP or +1 skill rank on a level in the
     favored class — same source page as fix 2: "Charaktere, die eine Stufe
     in ihrer bevorzugten Klasse aufsteigen, erhalten die Möglichkeit, 1
     zusätzlichen Fertigkeitsrang oder 1 zusätzlichen Trefferpunkt zu
     bekommen") wasn't implemented at all. New `LevelUp.favored_class_bonus`
     (`"hp" | "skill" | None`), required exactly when the receiving class is
     the character's favored one (checked via `CharacterClass.is_favored`);
     "hp" adds 1 to the stored `CharacterLevel.hit_points`, "skill" adds 1
     to that level's skill-point budget. New `HitPointsStep.tsx` section
     (chip picker) asks for it when applicable; `CharacterProgression`
     gained `classes[].isFavored` to know when to ask. Race-specific favored
     class bonus options (Advanced Race Guide/APG) are a known follow-up —
     `hp`/`skill` should become two universal entries in the same
     "pick 1 of N legal options" mechanism already used for Kampfrauschkraft
     etc., not stay a hardcoded pair; see `todos.md`'s "Volksspezifische
     Optionen zur Bevorzugten Klasse" item for the planned shape.
  6. The level-up wizard's skill-point budget display
     (`skillPointsForThisLevel`, `levelUpCalculations.ts`) never included a
     race's flat skill-point-per-level bonus (Human's "Geschult") — a
     backend-only bug this was not: `_skill_points_total`
     (`routers/characters.py`) already included it correctly, so a Human
     Barbar's level-up would *accept* 5 skill picks server-side while the UI
     showed and enforced only 4, silently blocking the 5th pick through the
     UI. Added `raceGrantsSkillBonusPerLevel` (mirrors creation's
     `skillPointsTotal` exactly, including the alt-trait-trades-it-away
     check) — needed threading `CharacterProgression.altTraits` and
     `LevelUpOptions.races` through, both new.

  10 new backend tests across `test_level_up.py`; all four fixes
  live-verified in the browser (Playwright) against the running dev
  servers — the Kampfrauschkraft picker now shows "(0/1)" with the real 28
  choices, the favored-class chip picker renders and is required, and a
  Human Barbar's skill-point display now reads 6/6 (4 base + 1 Geschult + 1
  favored) instead of 4/4.
- [ ] Deliberately deferred further: a per-level-up "confirm and go back to
      the character sheet" navigation nicety, wealth/gold gained per level
      (depends on the still-open Wealth-by-Level item above), and any
      class-ability *computation* a new level might newly enable (deferred
      to slice 3's own "Class-ability computation" item, which already
      waits on slice 5).

### 8. Reference-data migration (later, not upfront)
- [ ] Move classes/feats/spells/items/effects from JSON fixtures into
      database tables + seed scripts, once the schemas from slices 1–7 have
      stabilized against real usage. Races, skills, feats, spells, items,
      conditions, and weapon abilities are already handled (slice 2/3) —
      each has its own real DB-backed router, no fixture reads left. What's
      still open, per file (audited 2026-08-16, prompted by the Seeräuber
      archetype shipping a `BaseClass` row with no matching `classes.json`
      entry — the creation wizard couldn't offer it):
  - [x] `classes.json`'s `archetypes` field — was the one field on this
        endpoint's response still hand-copied from the fixture even though
        `BaseClass.arch_class_of` already fully modeled it (every other
        field — `classSkills`/`optionGroups`/`bonusFeatLevels`/casting/
        BAB/saves/HP/skill points — had already been promoted to a real
        `get_classes()` query). Fixed: computed as `["Keiner", *sorted
        archetype names whose arch_class_of is this root]`, dropped from
        the fixture file entirely. Also surfaced ~24 stale placeholder
        archetype `BaseClass` rows in the local dev DB (e.g. Barbar's
        "Berserker"/"Invulnerable Rager") — zero-content stubs (no grants,
        no replacements) left over from before commit a37b082 ("removed
        unsourced classes", 2026-08-03) trimmed the same names out of
        `classes.json`, never cleaned from the DB since `class_seed.py`'s
        upsert never deletes. Deleted from the dev DB directly; nothing
        else referenced them (0 grants/replacements each).
  - [ ] `classes.json`'s `spellType` field (`"none"`/`"divine-prepared"`/
        `"arcane-prepared"`/`"spontaneous"`) — genuinely unmodeled, not a
        read-side oversight like `archetypes` was: `BaseClass` only has
        `casting_ability`/`spell_tradition`, which underdetermines it
        (Kleriker and Mystiker are both `divine` but prepared vs.
        spontaneous respectively). Needs a real column (or a derivation
        rule) added to `BaseClass`, not just a query.
  - [ ] `abilities.json`, `point_buy_costs.json` — fixed PF1e ruleset
        constants (the 6 ability scores, the point-buy cost table), not
        per-sourcebook content that grows the way classes/feats/spells/
        items do. Whether these ever need a DB table at all is an open
        call, not an oversight — flagging so it's a decision, not a default.
  - [ ] `effects.json` (`/api/effects`) — not a migration candidate, a
        cleanup one: the pre-slice-5 mock "seal" system (4 hardcoded icon
        effects: Gesegnet, Ermüdet, ...), superseded by the real
        `BaseCondition`/`CharacterEffect` system slice 5 already built
        (`activeEffects`/`activatableSpells`/`activatableClassAbilities`/
        `externalClassAbilities` on the sheet). Candidate for deletion
        (endpoint, fixture, and whatever of `EffectsPanel.tsx` still reads
        it) once the frontend fully switches to the real active-effects
        data, not for a database table.
  - `character_1.json`/`character_2.json` + `progression_1.json`/
    `progression_2.json` are explicitly not in scope here at all — see
    "Beispielcharakter" above, they're a permanent completeness-check
    fixture pair, not reference data awaiting migration.

### 9. Sekundärklasse (alternate rule)

http://prd.5footstep.de/Alternativregeln/Fertigkeiten/AlternativesSystemfuerCharakteremitKlassenkombinationen
— a character picks a root class at 1st level they never take real levels
in, but which grants a handful of its own features at total character level
3/7/11/15/19 instead of a talent on those levels. Architecture pass done
(2026-09-03); per-class content is a separate, later effort per class (same
incremental model every other class follows).

- [x] **Schema + mechanism**: `Character.secondary_base_class_id`,
      `BaseSecondaryClassAbilityGrant` (`character_level` ∈ {3,7,11,15,19} —
      the character's *total* level, not a level in that class, since one
      never accrues there — plus an `effective_level_offset`/`_divisor`/
      `_minimum` triple and an optional `option_group_key` for tiers that
      reuse an existing `BaseClassOptionGroup`). One shared function
      (`rules/secondary_class.py`'s `secondary_effective_level`) computes
      every tier's "effektive Klassenstufe" — the shape is identical across
      all 19 classes in the source text (offset, optionally halved,
      optionally floored), so no per-class handler is needed for the level
      number itself.
- [x] **Talent-slot suppression**: `rules/feat_slots.py`'s
      `secondary_class_suppressed_feat_count`, wired into `_feat_max`
      (creation) and the level-up feat-budget delta
      (`routers/characters.py`).
- [x] **Handler-pipeline integration**: `sheet.py` merges
      `secondary_granted_ability_ids_and_levels`'s output into the same
      `granted_ability_ids`/`level_counts_by_root_id` real class levels
      already populate — so a class that already has a real `HANDLERS`
      entry for its primary version (today: only Entfesselter Barbar/
      Kampfmagus) gets a correctly-computed Sekundärklasse version for
      free, no new handler code. `_build_class_features` tags a
      Sekundärklasse-granted feature with `isSecondary: true` on the wire.
      Verified end-to-end against Entfesselter Barbar's real Kampfrausch
      handler in `tests/test_secondary_class.py` (an ad hoc grant row, no
      seeded content yet — see below).
- [x] **Guardrails**: naming one's own primary/multiclassed class as
      `secondary_class_name` is rejected at creation; taking a real level in
      one's own Sekundärklasse is rejected at level-up.
- [ ] **Sub-choice reuse** (Arkanum, Kampfrauschkraft, Offenbarung, Domäne,
      Gnade, ...): `rules/class_options.py`'s `secondary_group_occurrence_levels`
      exists (mirrors `group_occurrence_levels`, reading
      `BaseSecondaryClassAbilityGrant` instead), and `_validate_options`
      already accepts `character_level` as a plain parameter so it can be
      called with a computed effective level — but no caller wires this up
      yet (no content references an `option_group_key` yet either). Needs
      the creation/level-up option-validation call sites extended once the
      first class with a sub-choice tier gets real content.
- [ ] **Per-class content** — `base_secondary_class_ability_grants.json` is
      empty. One class at a time, same as every other class content pass:
      Barbar/Kampfmagus first (real handlers already exist to reuse),
      Kämpfer/Waldläufer/Magier/Hexenmeister/Schurke/Mystiker/Kleriker/Barde/
      Hexe next (real `BaseClassAbility` rows to reuse, but flavor-only
      until each gets its own `rules/classes/*.py` handler), Druide/Mönch/
      Paladin last within the existing roster (no real primary content to
      reuse yet — needs fresh `BaseClassAbility` rows same as any other
      content pass). Alchemist/Inquisitor/Paktmagier/Ritter/Schütze are
      blocked on existing as a real `BaseClass` at all first — a separate,
      unrelated effort.
- [ ] **Frontend**: creation-time Sekundärklasse picker (dropdown over root
      classes, excluding the character's own), level-up assistant step for
      a due milestone (informational or, once sub-choice reuse above lands,
      a picker), sheet badge for `isSecondary` class features.
- [ ] Combining the rule with real multiclassing into the same class (RAW
      allows it, minus real levels there) and "Umschulen" (retraining) of
      the Sekundärklasse choice — both explicitly deferred, the latter
      blocked on this app having no retraining system at all yet.

### 10. Tiergefährten, Reittiere & Vertraute (concept decided 2026-10-11, rechecked same day, checked against the PRD Druide/Mit-Tieren-umgehen/Monster-Talente pages 2026-10-14; prerequisites 0a/0b built 2026-10-15/17, steps 1–3 built 2026-10-17)
Reverses the earlier "companions are out of scope" call (slice 5 intro);
eidolons stay out of scope. Also covers the two open abilities Magier
"Arkane Verbindung" (familiar type) and Waldläufer "Bund mit Gefährten"
(`todos.md`).

**Prerequisite: Druide as a complete class (decided 2026-10-14)**
The Druide is the reference class for companions but is practically
unseeded: only `hit_dice`/BAB/saves/skill points on the class row, the
`bond` and favored-class-bonus option groups, and no plain class ability
grants at all (`todos.md` still lists it as "0 corrected, removal
candidate" — that is superseded: the Druide is built out fully, not
removed). Source: `prd.5footstep.de/Grundregelwerk/Klassen/Druide`.
- Class abilities per level, as `BaseClassAbility` + grants: Bund mit der
  Natur (1), Naturgespür (1, +2 Wissen (Natur)/Überlebenskunst — handler),
  Tierempathie (1, d20 + class level + CH mod; **decided 2026-10-14: same
  ability as the Waldläufer's existing "Tierempathie" row `ebd5060b…`** —
  the Druide gets a grant of that row, no new row; it has no handler yet,
  the new one uses the summed levels of every class granting it, Druide +
  Waldläufer), Unterholz durchqueren (2; reuse the existing row if the
  text is identical), Spurloser Schritt (3), Lockruf der Natur widerstehen
  (4, +4 vs fey SLA/SU and plant-targeting spells — situational note),
  Tiergestalt (4; uses/day 1 at 4, +1 every 2 levels to 8 at 18, unlimited
  at 20; form tiers Bestiengestalt I–III / Elementargestalt I–IV /
  Pflanzengestalt I–III by level — daily-limited ability, forms as
  descriptive text for now, the existing "Tiergestalt: +1/3 natürlicher
  Rüstungsbonus" favored-class rows already hang off it), Immunität gegen
  Gifte (9), Tausend Gesichter (13), Zeitloser Körper (15).
- Proficiencies (Dolch, Kampfstab, Keule, Krummsäbel, Kurzspeer, Schleuder,
  Sichel, Sense, Speer, Wurfpfeil; light/medium armor; shields except tower
  shields) via the existing `rules/proficiency.py` path. The no-metal-armor/
  wood-only-shield restriction (24 h loss of spells and SU/SP abilities) is
  a rule warning, not a proficiency gap.
- Bonus languages Sylvanisch, Druidisch (secret language) — same shape as
  the Kleriker's "Bonussprachen" row.
- Spontaneous casting of *Verbündeten der Natur herbeizaubern* (same shape
  as Kleriker "Spontanes Zaubern"); alignment restriction (any neutral
  component) as creation validation.
- `bond` choices get their choice-scoped grants: "Tiergefährte" → a
  companion trigger ability; "Domäne (Natur)" → a sub-choice restricted to
  Erde, Feuer, Luft, Pflanzen, Tiere, Wasser, Wetter (the existing Kleriker
  domain choice rows), Druide level counting as Kleriker level for domain
  powers/spells, plus the domain bonus slot. The bonus slot is the same
  open mechanism as "Domänenzauber (Kleriker)" in slice 6 — build it once
  for both classes, not twice.
- Druide archetypes are not part of this prerequisite; add them later per
  archetype like the other classes.

**Prerequisite: Paladin as a complete class (decided 2026-10-14)**
Same situation as the Druide: class row only (W10, full BAB, 2 + IN), no
class abilities. Source: `prd.5footstep.de/Grundregelwerk/Klassen/Paladin`.
- Class abilities per level: Aura des Guten (1), Böses entdecken (1, at
  will), Böses niederstrecken (1; 1/day, +1 at 4 and every 3 levels, max 7
  at 19; CH to attack, Paladin level to damage, 2× vs evil outsider/dragon/
  undead, CH deflection vs the target — an active effect on the Paladin
  like Kampfrausch, daily-limited), Göttliche Würde (2, CH bonus on all
  saves — handler), Handauflegen (2; uses/day ½ level + CH mod, 1W6 per 2
  levels — daily-limited, also the pool for Positive Energie fokussieren),
  Aura der Tapferkeit (3, fear immunity + ally note), Göttliche Gesundheit
  (3, disease immunity), Gnaden (3, +1 every 3 levels; option group with
  tiered choice lists at 3/6/9/12 and prerequisites between choices —
  Entkräftet needs Erschöpft, Übelkeit needs Kränkelnd, Verängstigt needs
  Erschüttert), Positive Energie fokussieren (4, costs 2 Handauflegen, as
  Kleriker of Paladin level), Göttlicher Bund (5, option group `divine_bond`:
  weapon spirit or mount, see "Triggers" below), Aura der Entschlossenheit
  (8), Aura der Gerechtigkeit (11), Aura des Glaubens (14), Aura der
  Rechtschaffenheit (17, SR 5/Böses), Heiliger Streiter (20, SR 10/Böses).
- Spells from 4th level, CH-based, divine-prepared, caster level = Paladin
  level − 3. Checked 2026-10-14: the Paladin row has `casting_ability`/
  `spell_tradition` null and zero `base_class_spells_known` rows — set
  both (CH, divine) and seed the per-day table and Paladin spell list
  (same shape as the Waldläufer, the other ½-caster from 4th level).
- Proficiencies: all simple + martial weapons, all armor, shields except
  tower shields.
- Alignment rechtschaffen gut (creation validation); code of conduct is
  descriptive text only.
- Weapon-spirit variant of Göttlicher Bund (+1 enhancement at 5, +1 per 3
  levels, max +6; spendable on listed weapon special abilities; 1/day +1
  per 4 levels) — no existing mechanism to reuse (no weapon-enhancement
  pool anywhere yet), so first pass: daily-limited ability with a
  descriptive breakdown, the actual +X on the weapon later.
- Paladin archetypes later, per archetype.

**Guiding decisions**
- **A companion is a `Character` row**, not a parallel mini-sheet: new
  nullable `Character.master_character_id`. `build_character_sheet`, the
  print page, effects, damage/HP tracking, gear and feat-prerequisite checks
  then work unchanged — duplicating `sheet.py` for a second sheet type is
  explicitly rejected. This holds for familiars too (see "Familiar" below).
  Species = a `BaseRace` row marked as companion/familiar species (new
  column, e.g. `companion_kind`; `routers/races.py`'s `list_races` must
  filter these out of the character-creation race picker). HD/BAB/saves/
  skill points of an animal companion = a pseudo root class `Tiergefährte`;
  table-driven bonuses = `BaseCompanionProgression` rows read by handlers.
  `CharacterContext` gains `master_effective_level: int | None` plus the
  master→companion channel below. The migration is additive (nullable
  columns only, plus `Character.point_budget` becoming nullable — a companion
  has no point buy); run `backup_db.sh` first anyway (real tester data).
- **Reittier (mount) = Tiergefährte.** Mystiker "Gebundenes Reittier",
  Paladin's mount bond, monstrous mounts ("Bestienreiter") are the same
  mechanism on the same track; they differ only by the allowed species list
  (data on the entitlement, see below) and by extra abilities the source
  grants the animal (e.g. Paladin mount's celestial template/SR, via the
  master→companion channel). No separate `mount` track.
- **Effective master level is never stored**, always computed per request
  from `CharacterContext` (`character_level`, `level_counts_by_root_id`,
  `granted_ability_ids`, `feat_ids`).
- **One function owns the companion level**: `companion_effective_level(
  master_ctx, companion)`. Every caller (sync, sheet, level-up, validation)
  goes through it — this is the entire provision for later variants (below).
- **Composition vs computation** as in CLAUDE.md: which source grants what is
  data; the formula is shared (`secondary_effective_level` in
  `rules/secondary_class.py` becomes a neutral `effective_level(...)` used by
  both modules); exceptions get a handler, never extra condition columns.

**Triggers: every source must be a granted ability**
- Druide (`bond` → "Tiergefährte"), Magier (`arcane_bond` → "Vertrauter"),
  Waldläufer (`hunter_bond` → "Tiergefährte") are option *choices*, not plain
  abilities. Only Waldläufer (`a98d91f5…`) and Kampfmagus' Arkanum
  "Vertrauter" (`f1a09dc4…`) already have a `BaseClassAbilityGrant(
  option_choice_id=…)` row; Druide and Magier don't, so nothing reaches
  `granted_ability_ids` for them today. Slice 1 seeds those choice-scoped
  abilities/grants first (existing pattern), so triggers stay uniformly
  "ability id in `granted_ability_ids`" or "feat id in `feat_ids`".
- Checked 2026-10-14: the Paladin has no class abilities seeded at all
  (only its favored-class-bonus group), so the mount bond can't be a source
  until "Göttlicher Bund" exists (built 2026-10-17 in 0b: trigger ability
  "Göttlicher Bund: Reittier" `0028e0bb-…`). PRD
  (`prd.5footstep.de/Grundregelwerk/Klassen/Paladin`): Göttlicher Bund at
  5th level, choice between weapon spirit and mount (fixed once chosen →
  option group `divine_bond` with two choices, the mount choice granting
  the trigger ability). Mount: acts as a Druide's animal companion with
  **Paladin level as effective Druide level** (source: `class_level`,
  offset 0, but only from level 5 because the grant is at 5). Allowed
  species: Pferd (schweres Streitross, medium Paladin) / Pony
  (Kriegspony, small Paladin) as the default, Wildschwein, Hund, Kamel as
  exotic options → slot species list, size-dependent. Extra mount rules
  through the master→companion channel, keyed by the Paladin's mount
  ability: IN at least 6; from 11 celestial template + counts as magical
  beast for spells; from 15 SR = Paladin level + 11; call mount to side
  1/day at 5, +1 per 4 levels (max 4 at 17), daily-limited ability on the
  Paladin. Mount death: no new mount for 30 days or until next level, −1
  attack/damage meanwhile (a condition/effect, not companion logic). The Hexe has no "Vertrauter" ability yet (slice 4 only).
  Entfesselter Barbar "Wildes Reittier" / "Wildes Reittier, Mächtiges" are
  seeded and granted but are *not* sources (checked 2026-10-17: they only
  extend the Barbar's rage to the mount he rides, no companion/druid level).

**Effective master level (per track)**
- Track = stacking group: `animal_companion` (incl. mounts) and `familiar`.
  Sources in the same track add up (PF1e: companion levels from different
  sources stack; familiar-granting class levels stack).
- `BaseCompanionLevelSource` (pure data): `track`, trigger = exactly one of
  `class_ability_id` / `feat_id` (check constraint), `kind` (`class_level` |
  `character_level` | `flat_bonus`), `root_class_id` (only `class_level`),
  `offset`, `divisor`, `minimum`, `stack_group` (nullable; same group = max
  instead of sum, only fill when a concrete case needs it). A source counts
  only if its trigger is in `granted_ability_ids`/`feat_ids`.
- Seeds (all present in the data): Druide full level; Waldläufer level −3;
  Kleriker Tier-Domäne "Tiergefährte" Kleriker level −3; Hexenmeister
  bloodline "Tiergefährte" Hexenmeister level −3 (min 1); Mystiker
  "Gebundenes Reittier"; Paladin mount bond; "Stallmeister" flat +1
  (companion or mount). Familiar: Magier full level; Hexenmeister "Arkane
  Verbindung" (stacks with Magier per its text); Hexe; Kampfmagus
  "Vertrauter" (Kampfmagus level as Magier level). Paladin = full Paladin
  level (PRD, checked 2026-10-14). Exact offsets for Mystiker/Hexe/
  Entfesselter Barbar "Wildes Reittier" still to be read from the PRD
  before seeding.
- Edge case needing a `COMPANION_LEVEL_HANDLERS` entry: the Tier-Domäne taken
  by a Druide via "Bund der Natur" uses *Druide* level −3, not Kleriker level
  — same ability id, different root class, so a fixed `root_class_id` can't
  express it.
- **Sekundärklasse (= Variant Multiclassing) needs no source of its own.**
  `secondary_granted_ability_ids_and_levels` already puts the tier's ability
  into `granted_ability_ids` and a synthetic effective level into
  `level_counts_by_root_id` (e.g. Merro Mercat: Hexenmeister as
  Sekundärklasse), so the normal `class_level` source works unchanged and
  the tier's own `effective_level_offset/divisor/minimum` is not duplicated.
  Caveats: only Hexenmeister (and one Mönch tier) Sekundärklasse rows are
  seeded so far — Druide/Magier as Sekundärklasse feed a companion/familiar
  only once their tiers exist; the existing "most-recently-unlocked tier
  wins" simplification applies to the companion level too.
- `master_effective_level(track, ctx)` (`rules/companions.py`) = sum of
  non-negative level contributions + flat bonuses, **capped at
  `character_level`** (cap applied last, after the flat bonus).
  `COMPANION_LEVEL_HANDLERS: dict[UUID, Callable]` (keyed by source id)
  overrides the formula for a source that needs real logic.
- **Boon Companion is per companion, not per track** (RAW: +4, applies to
  *one* companion *or* familiar of the player's choice, capped at character
  level). Not in `base_feats.json` yet; when seeded it needs a target
  (`CharacterCompanion.boon_companion` flag or a feat sub-choice) and is
  applied in `companion_effective_level`, not in `master_effective_level`.
  Same shape for any later per-companion bonus feat.
- Sheet shows the breakdown ("Druide 4 + Waldläufer 6−3 + Stallmeister +1
  = 8") so wrong data is visible immediately.

**Companion entitlements (multiple companions / archetypes)**
- `BaseCompanionSlotGrant`: `ability_id` (trigger), `track`, `slot_key`
  (`primary`, `second`, ...), `level_offset`/`divisor`/`minimum` relative to
  the track's master level, plus the **allowed species list** (child table
  `BaseCompanionSlotSpecies`; this is where Tiergefährte vs. Reittier vs.
  Waldläufer's fixed list differ, incl. size-dependent mount options).
  Base Druide ability grants `primary`, offset 0.
- Archetypes replace the ability through the existing
  `BaseClassAbilityReplacement`; because entitlements hang off
  `granted_ability_ids`, the replaced entitlement disappears automatically.
  Which archetypes grant several companions and how they scale still has to
  be read from the PRD before seeding (not yet checked).
- Companion level = `min(master_effective_level(track) + slot.offset
  [+ per-companion bonus], character_level)`.
- `CharacterCompanion` (master, companion `Character`, `slot_key`), unique
  `(master_id, slot_key)`. If the master loses the entitlement the companion
  is kept and flagged "ohne Anspruch", not deleted.
- **Pool variant (shared level pool) — not built, retrofit is cheap:** nullable
  `CharacterCompanion.allocated_levels` (one additive migration), a
  `companion_level_allocations: dict[slot_key, int]` field on
  `CharacterContext`, one `COMPANION_LEVEL_HANDLERS` entry keyed by the
  archetype ability, a "sum ≤ pool" validation and a small allocation UI.
  Sources, entitlements, progression, sync and sheet stay untouched. Do not
  add the column on spec.

**Master ↔ companion channel**
- Master → companion: several master choices change the companion — favored
  class bonuses (Katzenvolk Druide +1 TP, Waldläufer "Tiergefährte: +1 TP",
  Ork Druide +½ natural-attack damage), Waldläufer's shared Erzfeind/
  bevorzugtes Gelände bonuses, Paladin mount's extra abilities. The
  companion's `CharacterContext` gets the master's raw composition it needs
  (`master_granted_ability_ids`, `master_favored_class_bonus_pick_counts`),
  and a `COMPANION_MODIFIER_HANDLERS` family keyed by the *master's* ability/
  choice id produces modifiers for the companion. Raw data only, same rule
  as every other context field.
- Companion → master: a familiar grants its master a bonus by species (cat:
  +3 Heimlichkeit, ...) and Alertness while within arm's reach — a master-side
  handler keyed by the familiar's species id, fed by a
  `familiar_species_ids` field on the master's context.
- Not a channel (decided 2026-10-14): the animal companion's "Verbindung"
  (+4 situational bonus on the master's Tierempathie / Mit Tieren umgehen
  checks concerning this companion) is a situational bonus, so it is just
  the companion-side handler of the "Verbindung" ability emitting a
  situational note on the companion sheet — no master-side handler, no
  extra context field.

**Species advancement (animal companions)**
- Every companion species changes at 4th or 7th level (size, ability score
  deltas, natural attacks; e.g. Wolf at 7th: groß, ST +8, GE −2, KO +4,
  Biss 1W8). A `BaseRace` row has a fixed size, so this is data:
  `BaseCompanionSpeciesAdvancement` (species, effective level, size, ability
  deltas, replacement natural attacks/abilities), applied by
  `companion_effective_level`, never written back into the stored scores.
  Not every advancement changes size (Kamel, Pferd, Pony, Vogel: scores and
  abilities only), and an advancement can add natural armor and whole new
  attacks (Dinosaurier: 2 Krallen + Biss + 2 Klauen at 7th).
- **Advancement alternative (PRD):** instead of the species' 4th/7th-level
  advancement the player may take +2 GE and +2 KO. That is a per-companion
  choice → stored on the companion (e.g. a `CharacterCompanion` column
  `advancement_choice`: `species` | `dex_con`), read by
  `companion_effective_level`.
- **Species data the model can't hold yet** (all 17 Druide species need it):
  - **Size** — `BaseRace` has no size field; size is flavor text only and
    there is no size modifier on AC/attack/KMB/KMV/Heimlichkeit
    (`rules/modifiers.py`: "no size scaling yet"). Companions change size on
    advancement, so size has to become real data plus a generic size-
    modifier step *before* the species/advancement tables are created
    (slice 2), otherwise the schema gets reworked twice. Benefits PCs too
    (small races).
  - **Movement modes** — climb, swim, fly (with maneuverability), burrow;
    `rules/speed.py` only knows base land speed.
  - **Natural attacks** — name, damage die, primary/secondary (Pferd's
    hooves are secondary), riders (Zu-Fall-bringen, Gift, Ergreifen), 1.5×
    ST on a sole attack.
  - **Special abilities** as catalog rows (descriptive + handler where
    computable): Dämmersicht/Geruchssinn exist as race abilities and are
    reused; new: Blindgespür, Anspringen, Ergreifen, Krallen, Würgen,
    Todesrolle, Sprint, Zu Fall bringen, Wildheit, Gift, Kampfrausch
    (6 rounds/day), Spucken, Luft anhalten, kampfsicher.
  - **Creature type** `Tier` (matters for which spells affect it).
- **Species are open-ended data (decided 2026-10-14):** the Druide page's 17
  species are only the first source; more must be addable later from other
  sources (Monsterhandbücher "Monster als Tiergefährten", Paladin/Mystiker
  mount lists, Bestienreiter, splatbooks) as a pure data/fixture change —
  no species list in code, a `source` reference per species row, and the
  importer written so a new source page is a new input, not a new script
  shape. Which species a slot allows stays on `BaseCompanionSlotSpecies`.

**Size (slice 2a; checked against the code 2026-10-14)**
Today: size is not modeled at all. Races carry "Klein"/"Mittelgroß" only
as handler-less flavor `BaseRaceAbility` rows (`fa596c0c…`/`c98915e3…`);
`sheet.py`'s module docstring documents AC/CMB/CMD as "assume Medium";
`NaturalAttack` dice are fixed per ability; `sheet.py` reads only
`BaseItem.damage_medium` although `damage_small` is seeded; there is no
carrying capacity/encumbrance and no reach/space anywhere. `todos.md`'s
"Rassengröße" item (2026-08-16) already decided the shape: size as race
abilities (one "Größe: X" grant per race, like `rules/speed.py`), not a
column. What is missing:
1. **One size value per character, resolved not stored:** `size` on the
   sheet/context = base size (race ability; for a companion the species
   row, overridden by the advancement row at 4th/7th) shifted by size-
   changing effects (Person vergrößern/verkleinern, Tiergestalt/
   Bestiengestalt). Effects shift in steps, the result is clamped to the
   nine categories Mini … Kolossal. Familiars need Sehr klein/Winzig, so
   the full scale, not just Klein/Mittelgroß/Groß.
2. **One size table + one handler** (`rules/size.py`): per category the
   AC/attack size modifier (+8/+4/+2/+1/0/−1/−2/−4/−8), CMB/CMD special
   size modifier (the inverse), Heimlichkeit (+16 … −16), Fliegen (+8 …
   −8), space/natural reach (tall vs long — quadruped companions are
   "long": a large horse has 3 m space but 1.5 m reach). Emits ordinary
   `Modifier`s, so AC, attack, CMB/CMD, skills pick it up through the
   existing stacking; the Klein/Mittelgroß race rows get this handler and
   lose their "flavor only" status (corrects every existing Small PC —
   tester-visible change, mention it in the release note).
3. **Weapon damage by wielder size:** use `damage_small` for Small
   wielders; other sizes via the standard damage-step progression (the
   same step table *Verbesserter Natürlicher Angriff* needs — build it
   once in `rules/size.py`).
4. **Natural attacks scale with size** when the attack's dice are given
   for a base size (PC races, Tiergestalt); companion species rows give
   explicit dice per advancement stage, so they bypass scaling.
5. **Movement modes:** climb/swim/fly (+ maneuverability)/burrow speeds as
   additional `ModifierTarget`s next to land speed (`rules/speed.py`
   already has a SWIM_SPEED target — extend the same pattern); the sheet
   shows all non-zero ones.
6. **Out of scope for 2a, note only:** carrying capacity/encumbrance (size
   and quadruped multipliers) — not modeled for anyone yet; separate item
   if wanted, needed for mounts carrying a rider.

**Choices (stored in existing tables, per companion `CharacterLevel` = HD)**
- HD count comes from the progression row (not equal to master level).
  With "row count = HD", the existing rules already give the right numbers
  (verified 2026-10-14 against all 20 rows of the PRD "Tabelle:
  Tiergefährte"): feat count `(HD+1)//2` (`rules/feat_slots.py`'s
  `base_feat_count`), ability increase every 4 HD, BAB = ¾ × HD, good
  **Ref/Fort** and poor Will (not the Druide's Fort/Will!), skill ranks =
  HD — so the pseudo class is: W8, `bab_progression` 0.75, `fort_save`/
  `ref_save` true, `wil_save` false, `skill_points_base` 2 (2 + IN mod,
  minimum 1 per HD; check that `rules/skill_points.py` applies the minimum).
  `BaseCompanionProgression` only carries HD per effective level, natural
  armor, ST/GE bonus, bonus trick count and special abilities (Verbindung,
  Zauber teilen, Entrinnen, Hingabe, Mehrfachangriff, Verbessertes
  Entrinnen).
- Special-ability handlers: Mehrfachangriff = the Mehrfachangriff feat as a
  bonus feat if the companion has ≥ 3 natural attacks, otherwise one extra
  attack with one natural weapon at −5 (conditional → handler); Hingabe =
  +4 morale on Will saves vs enchantment (situational note); Entrinnen/
  Verbessertes Entrinnen descriptive.
- Feat → `CharacterFeat` at the level (existing prerequisite logic). The
  PRD's "Tiertalente" list is only a recommendation ("sollten") — show it
  as a filter/hint, don't enforce it. The one hard rule: the companion's
  first feat may not require BAB +1 (validation). Three monster feats on
  that list are missing from `base_feats.json` and must be seeded
  (`prd.5footstep.de/Monsterhandbuch/MonsterTalente/...`):
  - *Verbesserte Natürliche Rüstung* — prereq natural armor, KO 13; +1
    natural armor; repeatable (stacks per pick).
  - *Verbesserter Natürlicher Angriff* — prereq natural weapon, BAB +4;
    one natural attack's damage die steps up one size step (1W2 → 1W3 →
    1W4 → 1W6 → 1W8 → 2W6 → 3W6 → 4W6 → 6W6 → 8W6 → 12W6; 1W10 → 2W8 →
    3W8 → 4W8 → 6W8 → 8W8 → 12W8); repeatable, each time a different
    attack → needs a per-pick target (which natural attack), same shape as
    other feat sub-choices.
  - *Mehrfachangriff* (Kampf) — prereq three or more natural attacks;
    secondary natural attacks at −2 instead of −5.
  The "natural armor"/"natural weapon"/"three natural attacks" prereqs need
  new prerequisite checks fed by the species data above.
- Ability increase → `CharacterLevel.ability_increase`; fixed table bonuses
  are not stored but computed by handlers. Skill ranks →
  `CharacterSkillRank`. Allowed skills: Akrobatik, Einschüchtern,
  Entfesselungskunst, Fliegen, Heimlichkeit, Klettern, Schwimmen,
  Überlebenskunst, Wahrnehmung; only Akrobatik, Fliegen, Heimlichkeit,
  Klettern, Schwimmen, Wahrnehmung are *class* skills. With IN ≥ 3 any skill
  may get ranks (so "allowed" is a rule, not just the pseudo class skill
  list). Fixed table abilities → derived into the companion's
  `granted_ability_ids`. Abilities with a pick → `CharacterClassOption`
  against a `BaseClassOptionGroup` of the pseudo class. HP →
  `CharacterLevel.hit_points`; the pseudo class needs a flag so
  `is_valid_rolled_hit_points` doesn't force the first HD to max (that rule
  is for PC class levels only).
- **Tricks are descriptive only (decided 2026-10-14):** no trick tables, no
  stored trick picks, no IN-limit validation. The companion sheet shows the
  bonus-trick count from the progression row plus a help text with the
  trick list and rules from
  `prd.5footstep.de/Grundregelwerk/Fertigkeiten/MitTierenumgehen` (tricks
  with DC, trainings ("Aufgaben"), IN 1 → max 3 / IN 2 → max 6 taught
  tricks, bonus tricks don't count against that limit). Static help
  content, not rule data. **Superseded 2026-10-21** by step 5 below
  (tricks as data, stored picks; built 2026-10-25) — only the rules text
  stays as help text.
- Sync step: when the effective level rises, new `CharacterLevel` rows with
  empty choices are created (shown as open slots, filled like a level-up).
  Runs in the same transaction as the master's level-up and any change to
  feats/abilities that affect the master level. **No downward sync**: the app
  has no level removal and no retraining, so the master level can't
  currently fall; and since level-up bumps `Character.ability_score_*` in
  place, deleting rows would also have to revert `ability_increase`. If the
  effective level ever drops below the HD count, flag "überzählige TW"
  instead of deleting.

**Familiar**
- Also a `Character` row (damage, effects, conditions, gear, print page and
  direct URL all reused), but **fully derived: no `CharacterLevel` rows, no
  choices, no sync, no level-up**. With 0 levels the existing feat/skill-
  point/HP logic adds nothing; a derivation hook in `build_character_sheet`
  (by `kind`) fills in:

  | Value | Source |
  |---|---|
  | Species, size, base scores, natural attacks | Familiar species row (`BaseRace`) |
  | Species feats (e.g. Waffenfinesse) and own skill ranks | Species data (not `CharacterFeat`/`CharacterSkillRank`, both need a `level_id`) |
  | HD (for effects) | Master's character level |
  | HP | Half the master's max HP, without temporary HP, rounded down |
  | BAB | Master's BAB |
  | Base saves | Better of the species' own and the master's, per save |
  | Skill ranks | Better of the species' own and the master's, per skill |
  | Natural armor adj., IN, special abilities (Empathische Verbindung, Berührungszauber übertragen, Mit Meister sprechen, ZR = level + 5, Ausspähen, ...) | Familiar table keyed by the `familiar` track's master effective level |

- "Verbesserter Vertrauter" swaps the species for one from a list gated by
  master level (data on the feat).
- The Hexe's familiar as spell storage stays modeled on the Hexe herself;
  the familiar sheet only shows it.

**API / UI**
- Canonical URL `/characters/:companionId`, the same route/endpoint/page as
  any character (companions must be reachable directly so players can work
  in several tabs/tablets). Payload carries `kind: "companion" | "familiar"`
  and `master: {id, name, effective_level, breakdown}`; the nested route
  `/characters/:id/companions/:cid`, if added, is only a redirect.
- The character list filters `master_character_id IS NULL`; companions are
  reached via a switcher on the master sheet (`Meister | Wolf | Rabe`) or
  directly. The companion gets the master's `user_id` (auth-later checks stay
  identical). Orphaned companions show a "ohne Anspruch" banner.
- Companion sheet: banner with breakdown; spells/class pick/favored class/
  traits/starting wealth hidden by `kind`; extra sections for tricks (bonus
  count + help text), statblock
  header and open slots linking to the companion level-up mode (the existing
  level-up wizard without class choice and spells). Print page works
  unchanged, one sheet per companion.
- Open tabs must refetch since the sync runs server-side on the master's
  changes. Checked: `CharacterSheetPage` only refetches after its own
  actions, there is no focus/visibility refetch yet — add one
  (`visibilitychange`/`focus` → `refetch()`).

**Slices**
Order decided 2026-10-14: 0a → 0b → 1 → 2a → 2b → 3 → 4. Slice 2a is
deliberately *not* pulled forward even though it also corrects existing
Small PCs; when it lands, testers must be told that AC/attack/CMB/CMD of
Small characters change (values become correct, not a regression).
- [x] 0a. Druide as a complete class (see "Prerequisite" above): class
      abilities 1–20 with handlers, proficiencies, bonus languages,
      spontaneous Verbündeten der Natur herbeizaubern, alignment check,
      `bond` choice grants incl. the 7-domain sub-choice, shared
      Tierempathie; domain bonus slot together with the open Kleriker
      "Domänenzauber" item (slice 6).
      **Done 2026-10-15** (`scripts/import_druide.py`,
      `rules/classes/druide.py`, `tests/test_druide.py`): class skills
      corrected to the page's 13 (Entfesselungskunst dropped — its
      `base_class_skills` row `50620e7d-…` must be deleted by hand in an
      already-seeded DB, the upsert seed never deletes); all class features
      as abilities + grants (descriptive where nothing computes:
      Unterholz durchqueren as its own row since the Waldläufer's text
      differs, Spontanes Zaubern/Bonussprachen like the Kleriker's);
      Naturgespür (+2 skill handler — `sheet.py` now also folds class-granted
      SKILL modifiers, previously only AC/CMD/SWIM_SPEED); Tiergestalt as a
      daily-limited action (1/Tag at 4 … 8 at 18; "beliebig" at 20 is a
      99-uses stand-in) with its unlocked form spells as a summary;
      Tierempathie shared with the Waldläufer (description made
      class-neutral, summed Druide + Waldläufer levels + CH); armor/shield
      proficiency as granted feats, the named weapon list via
      `WEAPON_PROFICIENCY_HANDLERS` (now also read for class abilities);
      `bond` choice grants ("Tiergefährte (Druide)" trigger ability,
      "Domäne (Natur)"); new one-time group `nature_domain` (7 choices with
      `requires_choice_id` → "Domäne (Natur)") whose grants reuse the
      Kleriker domain ability rows at the same levels, so Druide level
      counts as Kleriker level by construction. New generic pieces:
      `FEATURE_SUMMARY_HANDLERS` (computed one-line read-out shown under a
      class feature on sheet/print/PDF) and `requiresChoice` on
      `/api/classes` choices — the creation/multiclass wizards hide a choice
      until its prerequisite is picked and prune dependent picks when it's
      un-picked (also benefits Mystiker revelations/Hexenmeister bloodline
      powers).
      **Still open in 0a:** the domain bonus spell slot (shared with the
      Kleriker "Domänenzauber" item — needs the per-domain spell lists
      parsed into `BaseClassSpellGrant` rows first) and the alignment
      check (no alignment field on characters yet; the Paladin in 0b needs
      the same field, so build it once there). **Alignment check done
      2026-10-17 with 0b** (Druide: any neutral component).
- [x] 0b. Paladin as a complete class (see "Prerequisite" above), incl.
      Gnaden option group and `divine_bond` group with the mount trigger.
      **Done 2026-10-17** (`scripts/import_paladin.py`,
      `rules/classes/paladin.py`, `tests/test_paladin.py`): class skills
      corrected to the page's 10 (Beruf, Mit Tieren umgehen, Zauberkunde
      added); all class features 1–20 as abilities + grants; proficiencies
      as granted feats; Böses niederstrecken as a self effect (one daily
      use paid at activation, CH on every weapon attack incl. ranged via
      the new `ModifierTarget.ANY_ATTACK`/`ANY_DAMAGE`, Paladin level on
      damage, CH deflection — shown while active, RAW only vs the target);
      Göttliche Würde (class-granted SAVE modifiers are now folded by
      `sheet.py`); Handauflegen uses/day + summary; Positive Energie
      fokussieren and Aura der Gerechtigkeit spend two uses of the
      Handauflegen/Niederstrecken pool (`PATCH .../use` now honors
      `POOL_COST_AT_ACTIVATION`); `mercy` group (label "Gnade", recurring
      3/6/…/18, 15 choices with tier `min_level` and the three
      prerequisites); `divine_bond` group at 5 — "Waffe" (weapon spirit as a
      self effect on a chosen weapon, temporary enhancement +1…+6 capped at
      +5 like Arkaner Vorrat; special abilities stay text) or "Reittier"
      ("Göttlicher Bund: Reittier" trigger ability + "Reittier herbeirufen"
      daily action). Spells: CH/divine, per-day table shared with the
      Waldläufer (`build_spells_per_day_seed.py`), list from the PRD index
      incl. 47 Paladin-only spells newly added to `base_spells.json`.
      Alignment: new `characters.alignment` (LG … CE, nullable) and
      `base_classes.allowed_alignments` (migration `c3f1a7d29e04`); required
      at creation when a class restricts it, checked on level-up (legacy
      characters without alignment pass) and on `PATCH .../alignment`;
      creation wizard picker (Grunddaten), editable on the sheet, shown on
      print/PDF. Not modeled: auras' ally effects, immunities, DR /Böses,
      ex-Paladin, mount/weapon-loss penalties, Paladin archetypes.
- [x] 1. Thin: choice-scoped trigger abilities for Druide/Magier,
      `BaseCompanionLevelSource`, `rules/companions.py`
      (`master_effective_level`, shared `effective_level`), breakdown in the
      sheet endpoint, seeds for the sources above, combination/cap/
      Sekundärklasse tests (e.g. Merro Mercat-style Hexenmeister
      Sekundärklasse). No companions yet.
      **Done 2026-10-17** (`scripts/build_companion_level_sources.py`,
      `app/seed/companion_seed.py`, migration `d7a2c4e81b35`,
      `tests/test_companion_levels.py`): new trigger "Vertrauter (Magier)"
      on the `arcane_bond` choice (the Druide's came with 0a); 10 sources
      (Druide, Waldläufer −3, Kleriker Tiere −3, Hexenmeister Sylvanisch −3
      min 1, Mystiker Gebundenes Reittier, Paladin Göttlicher Bund:
      Reittier, Stallmeister +1; familiar: Magier, Hexenmeister Arkane
      Blutlinie, Kampfmagus Arkanum). A track exists only if a non-flat
      source counts; capped at character level after flat bonuses;
      `stack_group` = max. The Tier-Domäne handler reads the new
      `CharacterContext.granting_root_ids_by_ability` (which root class
      granted an ability — `sheet.py`'s `granted_class_ability_ids_with_roots`,
      Sekundärklasse grants mapped to the secondary class), so a Druide's
      nature domain counts Druide level −3. Sheet: `companionLevels` with
      per-source breakdown, shown under Klassenmerkmale and on the print
      page. Found while seeding: Entfesselter Barbar "Wildes Reittier" (and
      "Mächtiges") only shares rage with any ridden mount — not a level
      source, deliberately not seeded. Not yet: Hexe (no familiar ability),
      "Shared `effective_level`"/per-companion bonuses (Boon Companion) —
      those need `CharacterCompanion` (step 2b/4).
- [x] 2a. Size as real data + generic size-modifier step, movement modes
      beyond land speed, natural attacks (primary/secondary) — usable by
      PCs too; must land before 2b. Details: "Size (slice 2a)" below.
      **Done 2026-10-17** (`rules/size.py`, `tests/test_size.py`): nine
      categories Mini … Kolossal with AC/attack, CMB/CMD (new
      `ModifierTarget.CMB`), Heimlichkeit, Fliegen, space and tall/long
      reach; base size from the race's "Klein"/"Mittelgroß" ability (no
      longer flavor-only), shifted by `SIZE_STEP_HANDLERS` — Person
      vergrößern/verkleinern are now activatable spells (size step +
      ±2 ST/GE). One damage-dice step table (`step_damage`) for weapons
      (`damage_small` for Klein, stepped otherwise) and natural attacks
      (`NaturalAttack.base_size`). Natural attacks: `is_secondary` (always
      BAB −5, ½ ST), a sole primary attack adds 1½ ST. Movement: class-
      granted climb/fly and new `BURROW_SPEED` folded in, "Graben" shown.
      Sheet: "Größe (Angriffsfläche/Reichweite)" combat line. **Tester
      note:** Small characters' AC/attack (+1), CMB/CMD (−1), Heimlichkeit
      (+4) and weapon damage change — the values are now correct. Found
      along the way: `stack()` dropped a *typed* penalty (it kept a type's
      maximum starting from 0) — fixed 2026-10-17 in `rules/modifiers.py`:
      penalties always stack, the type cap only picks between bonuses.
      Not in 2a: carrying capacity, Tiergestalt forms, quadruped "long"
      reach on the sheet (companion species bring it in 2b).
- [x] 2b. Schema: `master_character_id`, entitlements with species lists,
      pseudo class, species (incl. race-picker filter, `source`,
      creature type), progression and advancement tables; importer for the
      PRD Druide page ("Tabelle: Tiergefährte" + 17 species) written so
      further source pages are just new input; first animal companion/mount
      (one entitlement), sheet reuse, list filter, direct URL, focus
      refetch.
      **Done 2026-10-17** (migration `db3ee20a6bdb`,
      `scripts/import_companion_species.py`, `app/companions.py`,
      `tests/test_companions.py`): species = `BaseRace` rows
      (`companion_kind`/`creature_type`/`source`, filtered from the race
      picker and rejected at PC creation) with `BaseCompanionSpeciesStage`
      rows (start + 4th/7th advancement: size, natural armor, score
      deltas, speeds, natural attacks as JSON, special abilities via
      `BaseCompanionSpeciesStageAbility` with PRD Monsterhandbuch texts);
      `BaseCompanionProgression` (+ `…Ability` keyed by effective level,
      not HD); pseudo class "Tiergefährte" (`BaseClass.is_companion_class`,
      W8, ¾ GAB, good Fort/Ref, class skills per PRD, rejected as a player
      class); entitlements `BaseCompanionSlotGrant`/`…SlotSpecies` seeded
      for every animal-companion trigger ("primary" slot; Paladin/Mystiker
      lists by master size, Mystiker Eber/Hund from 4th; Waldläufer's
      Schreckensratte left out, no statblock). `CharacterCompanion` links
      master and companion `Character` (`advancement_choice` species |
      dex_con). `companion_effective_level` = track level (+ slot offset),
      capped at the master's level; companion sheet derives size, natural
      armor (one combined "natural" bonus), ST/GE table bonus, advancement,
      speeds, species attacks (one-kind-of-attack = primary; "oder"
      alternatives and Krallen/Würgen/Spucken listed as alternative) and
      progression abilities. `POST /api/characters/{id}/companions` creates
      one (HP per HD, W8, first not maxed); deleting a master deletes its
      companions. Orphaned companions are kept, flagged, stats from the
      highest table row matching their HD. Frontend: picker without
      companions (they stay valid selections, direct URL works),
      "Meister | Gefährte" switcher, companion banner (level breakdown, HD
      vs table, bonus tricks + static trick help), "Gefährten anlegen" form
      under Klassenfähigkeiten, no level-up/alignment for companions,
      refetch on focus/visibility. Verified in the browser against an
      isolated database. Not yet (step 3): HD sync on the master's level-up,
      feats/skills/ability increases, companion level-up mode, master →
      companion channel.
- [x] 3. HD sync (upward only) and choices (feats incl. the three monster
      feats and the first-feat BAB rule, ability increase, skills, advance-
      ment vs +2 GE/KO), trick help text, companion mode in the level-up
      wizard, master→companion channel (favored class bonuses, shared
      Erzfeind), Verbindung/Hingabe/Mehrfachangriff handlers.
      **Done 2026-10-17** (migration `e5b8d3f1a6c2`,
      `scripts/import_monster_feats.py`, `rules/classes/tiergefaehrte.py`,
      `tests/test_companions.py`): `CharacterLevel.choices_pending` marks a
      companion HD whose choices are still open — set on every HD creation
      makes (companions created in 2b were migrated to open) and on every
      HD the sync adds. Sync (`sync_companion_hit_dice`) runs at the end of
      the master's level-up, upward only, new HD without HP. The level-up
      endpoint's companion mode (`_complete_companion_level`) fills the
      lowest open HD: HP only if still null, 2 + IN skill points (min. 1,
      IN retroactive), ranks ≤ HD, only the 9 "Tierfertigkeiten"
      (`BaseClass.allowed_skill_ids`, parsed from the PRD) while the
      sheet's IN < 3, feats `(HD+1)//2`, ability increase every 4th HD, no
      favored class/options/spells, first feat without a GAB +1
      requirement. The feat list for a companion uses the GAB of its open
      HD and marks the PRD's 29 "Tiertalente" (`recommended_feat_ids`,
      hint only). Monster feats seeded with the PRD import ids:
      Mehrfachangriff (secondary −2), Verbesserte Natürliche Rüstung (new
      `BaseFeat.is_repeatable`, untyped +1 per pick), Verbesserter
      Natürlicher Angriff (sub-choice `natural_attack`, the attack's name in
      `chosen_manifestation`, dice one size step up); their natural
      armor/weapon/three-attacks prerequisites are `PREREQUISITE_CHECKS` in
      `rules/feats.py`. Companion abilities: Verbindung/Hingabe as
      summaries (situational), Mehrfachangriff = the feat with ≥ 3 natural
      attacks, else a "+1 attack at −5" summary. Channel: Katzenvolk Druide
      +1 TP per pick (new `ModifierTarget.HIT_POINTS`), Ork Druide +½ natural
      attack damage per pick (`NATURAL_DAMAGE`), Paladin mount IN at least
      6 plus celestial/SR notes, Waldläufer's Erzfeinde/Gelände listed as
      shared (`masterNotes` — the Waldläufer's own bonuses aren't computed
      yet). Frontend: wizard companion mode (HP step only when open, no
      class/spell steps, "TW x → y", ★ recommended feats, skills filtered,
      "Nächsten TW ausfüllen"), "Offene TW (n)" header button and banner
      note. Verified in the browser against an isolated database (found and
      fixed there: options not refetched per HD, step list shifting after
      the last HD). Advancement vs +2 GE/KO and the trick help were already
      done in 2b. Not in 3: Waffenfokus etc. on natural attacks (needs a
      weapon id), the Waldläufer's own Erzfeind numbers, a feat
      prerequisite check on the server for PCs (still only the list filter).
- [x] 4. Multiple entitlements/archetypes, per-companion bonus feats (Boon
      Companion), then the familiar (derivation hook, Arkane Verbindung,
      Hexenmeister, Hexe, Kampfmagus, companion→master bonus, Verbesserter
      Vertrauter).
      **Familiar done 2026-10-17** (migration `24d01e168aa4`,
      `scripts/import_familiars.py`, `rules/classes/vertrauter.py`,
      `tests/test_familiars.py`): the 11 familiars of Monsterhandbuch
      "Vertraute" as `BaseRace` rows (`companion_kind` "familiar") with one
      species stage each (size, scores, speeds, natural armor, attacks, new
      `skill_modifiers` = Volksmodifikatoren, new `feats` = species feats
      like Waffenfinesse); familiar table (`BaseFamiliarProgression` 1–20:
      natural armor bonus, IN; `…Ability`: Wachsamkeit … Vertrauten
      ausspähen with PRD texts). Hexe now has "Hexenvertrauter" (level 1,
      level source Hexe level); one "primary" familiar slot per trigger
      (Magier, Hexenmeister Arkane Blutlinie, Kampfmagus, Hexe), all 11
      species. `CharacterCompanion` is now unique per (master, track,
      slot), so a Druide/Magier has both. A familiar is a `Character` with
      no levels; `_familiar_state` derives level (master's character
      level), GAB, base saves (better of REF +2/WIL +0/ZÄH +2 and the
      master's), HP (half the master's max), skill ranks (the master's;
      familiar class skills), IN from the table, combined natural armor.
      Companion → master: `FAMILIAR_MASTER_HANDLERS` by species (Katze +3
      Heimlichkeit, Kröte +3 TP, Ratte +2 Zähigkeit, …), Eule/Falke and
      Wachsamkeit as situational skill notes. Frontend: create form/banner
      per track. Not done, with reasons: **multiple entitlements/archetypes**
      — no archetype granting a second companion is seeded (no Druide
      archetypes at all), the slot model (`slot_key`, offsets) is ready;
      **Boon Companion** — not on the German PRD (checked the 1506-feat
      import), nothing to seed; **Verbesserter Vertrauter** — needs the
      improved familiars' statblocks (outsiders, dragons) and the master
      level/alignment gates, a slice of its own; the Hexe's own extra
      familiars and her familiar as spell storage stay descriptive; a
      familiar's single species skill rank isn't modeled (the master's
      ranks are used); "Kleine Tiere nutzen GE für Klettern/Schwimmen" not
      applied.
- [x] Open: gear for companions (just the companion's own
      `Character.gear`, since it is a Character — check barding/saddle
      slots), share spells / deliver touch spells, PRD offsets for Mystiker/
      Hexe/Entfesselter-Barbar ("Wildes Reittier") sources,
      Druide/Magier Sekundärklasse tiers, Druide archetypes. (Paladin
      "Göttlicher Bund" decided: full build-out, done in 0b.)
      **Done 2026-10-17** except where noted:
      - Gear: a companion uses the ordinary gear/slot endpoints. New
        `scripts/import_reittier_zubehoer.py`: Militär-/Pack-/Reitsattel
        (also "Exotischer …"), Satteltaschen, Zaumzeug as gear items (their
        effects are the rider's or storage — descriptive). Barding is any
        armor a companion wears (no item of its own): medium/heavy slows it
        (`rules/companions.py`'s `barded_speed`, PRD table 12→9, 15→10,5,
        18→12) and a flyer can't fly; a wearer of size Sehr klein or
        smaller gets half the armor bonus (`rules/size.py`'s
        `armor_bonus_for_size`). Not done: barding prices (×2/×4 …, only a
        display matter), and armor speed reduction/armor check penalty for
        PCs — not modeled for anyone yet, deliberately not added as a side
        effect here.
      - Zauber teilen / Berührungszauber übermitteln: stay descriptive —
        only 8 spells are activatable persistent effects at all, none with
        range "Persönlich", so there is nothing to share yet.
      - Offsets: Mystiker "Gebundenes Reittier" = Mystiker level (offset 0,
        as seeded) and, like the Paladin's, IN at least 6 (now applied);
        Hexe done in step 4; Entfesselter Barbar not a source (step 1).
      - Sekundärklasse (`scripts/build_secondary_class_druide_magier_seed.py`):
        Druide tiers 1/3/7/11/15/19 and Magier tiers 1/3/7/11/15/19. Every
        tier counts the full character level; the Druide's companion has
        own triggers instead ("Tiergefährte (Sekundärklasse Druide)" =
        character level −4 from 7th, "Verbesserter Tiergefährte …" = full
        level from 11th, one stack group) so Tierempathie isn't pulled down
        by the −4. The Magier's familiar reuses "Vertrauter (Magier)".
        Tiergestalt/school powers/Zaubertrick/Entdeckung descriptive. RAW
        "kann durch keine andere Fähigkeit … verbessert werden" (no
        Stallmeister on that companion) isn't enforced.
      - Druide archetypes: Bärenschamane and Löwenschamane (Expertenregeln
        Tierschamanen, `scripts/import_druide_tierschamanen.py`, 2026-10-17,
        on request). Own companion trigger replacing "Tiergefährte (Druide)"
        (slot with only Bär / Raubkatze, Groß; level source Druide level);
        Naturdomäne scoped per archetype via the new
        `BaseClassOptionChoice.only_for_archetype_ids`/
        `excluded_for_archetype_ids` (migration `a77f0cf925b5`; enforced in
        `_validate_options`, filtered and pruned in the wizards), with
        Schutz/Stärke/Adel/Herrlichkeit/Sonne added as archetype-only nature
        domains mirroring the Kleriker grants; Totemverwandlung as a minute
        pool plus one activatable ability per aspect (speed, Schwimmen,
        natural armor, bite/claws — `NATURAL_ATTACK_HANDLERS` may now return
        several attacks); Tiergestalt from 6th at Druide level −2;
        Bonustalent 9/13/17 from the closed lists (prerequisites required),
        replacing Immunität gegen Gifte; Totemtier herbeizaubern replacing
        Tausend Gesichter. `class_speed_bonus` now skips abilities that are
        active effects (counted once). Not modeled: one aspect at a time,
        the Sinne aspect (descriptive), Ausdauer from Abhärtung, +2 KMB in
        grappling, Fertigkeitsfokus limited to Akrobatik. Adler-, Schlangen-
        and Wolfsschamane not added (not requested).
- [x] 5. Tricks as data (planned 2026-10-21, reverses the 2026-10-14
      "descriptive only" decision on request: testers want to see which
      tricks their companion knows, bonus tricks included, on the sheet).
      Applies to the animal-companion track only (Tiergefährte, Reittier);
      familiars keep no tricks.
      **Decided 2026-10-25:** no trained-trick limit from IN 3 on (shown as
      "unbegrenzt"; the PRD only states IN 1 → 3 and IN 2 → 6), revisit if
      a source says otherwise. "Angreifen (alle Wesen)" ("wird als zwei
      Tricks gewertet") is its own catalog row with `cost` 2 and
      `variant_of_id` → Angreifen.
      **Done 2026-10-25** (migration `9c96aec824da`,
      `scripts/import_companion_tricks.py`, `tests/test_companion_tricks.py`),
      as planned below, with these refinements from the PRD page: a
      training needs all its tricks' prerequisites and, with more than three
      tricks, IN 2; one training per companion (a second one isn't
      modeled as "replaces the old one", the player just switches it);
      `base_companion_trick_purposes` also has `weeks`. The PRD site moved
      to a new layout meanwhile (https, UTF-8, content in `<article
      id="page-show">`, non-breaking spaces) — the importer has its own
      fetcher; the older importers' `fetch_text` would need the same
      update before they're rerun. The hand-typed `TRICK_HELP` matched the
      page except the training's name "Ein Kunststück vorführen".
      Validation errors come back as one 422 message; the edit dialog
      checks counts and training coverage itself before saving.
      - **Catalog (pure data, composition).** New `base_companion_tricks`
        (`name`, `dc`, `description`, nullable `required_ability_id` → a
        `BaseRaceAbility`, so "Spuren suchen braucht Geruchssinn" is a
        lookup against the species' stage abilities, not a special case)
        and `base_companion_trick_purposes` (Aufgaben: `name`, `dc`,
        `description`) with a link table `base_companion_trick_purpose_tricks`.
        Seed JSON under `fixtures/seed/`, built by a new
        `scripts/import_companion_tricks.py` from
        `prd.5footstep.de/Grundregelwerk/Fertigkeiten/MitTierenumgehen`.
        Check the 12 tricks and the trainings in `frontend/src/lib/companionLevels.ts`'s
        `TRICK_HELP` against the page while importing (the frontend list was
        typed by hand). Expertenregeln/other sources' extra tricks stay out
        until asked for.
      - **Picks.** New `character_companion_tricks` (`character_id` = the
        companion `Character`, `trick_id`, `source` "bonus" | "trained",
        nullable `purpose_id` when the trick came in via an Aufgabe),
        unique per (character, trick). Not on `CharacterLevel`: tricks are
        taught during downtime at any time, not per HD, and bonus tricks
        grow with the *effective level* (`BaseCompanionProgression.bonus_tricks`),
        not with HD. An Aufgabe is stored as its tricks (each with the
        `purpose_id`), so the limit counts distinct tricks and a trick
        already known isn't paid twice.
      - **Rules (`rules/companions.py`).** `trick_limits(context)` →
        bonus slots = the progression row's `bonus_tricks`, trained slots =
        IN limit from the sheet's effective IN (incl. ability increases
        and the Paladin/Mystiker IN minimum). Validation on write: known
        trick ids only, no duplicates, `required_ability_id` present among
        the species' abilities, bonus count ≤ bonus slots, trained count ≤
        trained slots. No downward deletion, same policy as HD: if the
        limit drops (IN damage, orphaned companion), keep the picks and
        flag "zu viele Tricks" on the sheet. The Mit-Tieren-umgehen check
        and the week of training stay the player's business (no downtime
        model), a "trained" pick is the player's own statement.
      - **API.** `GET /api/companion-tricks` (tricks + Aufgaben, with
        requirement flags for a given companion); `PUT
        /api/characters/{id}/tricks` replaces the full set (rejected for
        non-companions and familiars); the sheet's `companion` payload gets
        `tricks: [{id, name, dc, source, purposeName}]` and
        `trickLimits: {bonus: {used, max}, trained: {used, max | null}}`.
      - **Frontend.** `CompanionBanner`'s trick `<details>` becomes a trick
        section: known tricks with a "Bonus"/"Abgerichtet" badge, counters
        ("Bonustricks 1/2 · Abgerichtet 4/6"), an edit dialog (tricks and
        Aufgaben as checkboxes, Geruchssinn-gated ones disabled with a
        reason) and an "n Bonustricks offen" hint next to the open-HD note.
        The PRD rules text stays as help text. Print/PDF lists the tricks.
        `TRICK_HELP`'s lists are then read from the API instead.
      - **Tests.** Limits per IN 1/2/≥3, bonus slots growing with the
        master's level, Geruchssinn gate, Aufgabe expansion without double
        counting, over-limit flag instead of deletion, familiar rejected.
      - **Testers:** existing companions start with no tricks stored —
        the sheet shows their bonus tricks as open, nothing is lost.
- [x] 6. Tieraspekt as one effect with an option pick (decided 2026-10-29,
      compared against Kampfmagus's Arkaner Vorrat). Today every aspect is
      its own activatable `BaseClassAbility` (13 entries for the Jäger, 16
      for the Bruder des Ungeziefergefährten), each paying 1 minute on its
      own (`rules/classes/jaeger.py`). That floods the sheet and is wrong
      once two aspects are active: from 8th (Zweiter Tieraspekt) both
      aspects together cost one minute, not two, and the companion's
      aspects cost nothing at all. Arkaner Vorrat already has the right
      shape — one effect, the pick (`target_item_id`) stored on it, the
      pool charged once at activation — so Tieraspekt follows it.
      - **Two entries on the Jäger's sheet:**
        1. **"Tieraspekt"** — on the Jäger. Pays 1 minute from the
           Jäger-level minutes pool per activation (`POOL_COST_AT_ACTIVATION`,
           as today), lasts 1 minute; picks 1 aspect, 2 from 8th.
        2. **"Tieraspekt (Tiergefährte)"** — for the companion. Doesn't
           touch the pool and has no duration: active until the Jäger
           changes it. Picks 1 aspect, 2 from 8th, independent of the
           Jäger's own (same or different aspects). The effect lives on
           the companion `Character` (via `master_character_id`), so its
           sheet computes the bonus; the bonus size follows the master's
           current Jäger level, not a value frozen at activation. Offered
           only while the Jäger has a companion.
        Changing either one replaces the existing effect of that kind (one
        "Tieraspekt" effect per character at a time) instead of stacking.
      - **Data (composition).** The aspects stay their own catalog rows
        (UUID, text, `HANDLERS` entry) but become *options* of the parent
        ability rather than activatable entries themselves. New
        `character_effect_options` (`effect_id`, `option_id`) holds the
        picks on a `CharacterEffect`; which rows are options of which parent
        and how many may be picked at the master's level is data, not
        Jäger-specific code. Migration rewrites testers' currently active
        aspect effects to the parent + one option (or ends them) — migrate
        the real dev DB together with the commit.
      - **Rules (computation).** The parent's handler reads the effect's
        option ids and calls the existing per-aspect handlers; the count
        limit (1, 2 from 8th) is checked at activation.
      - **Frontend.** `ActivateEffectModal.tsx` gets an option picker
        (select, or two from 8th) with each option's short text; the active
        effect shows the picked aspects ("Tieraspekt: Bär, Falke").
      - **Same mechanism later:** Ungezieferaspekt, Wilder Aspekt (no pool,
        no duration), Totemverwandlung (`druide.py`), and Arkaner Vorrat's
        weapon special abilities from 5th (options with a point budget
        instead of a count).
      - **Still open:** companion dead (its aspect on the Jäger,
        no pool), Nimrod's all-day aspect, Rudelführer's Rudelaspekt (one
        free aspect for one companion of the pack).
      **Built 2026-10-29** (migration `6719b62b2c25`,
      `base_class_ability_effect_options.json`, `tests/test_jaeger.py`), as
      planned above with these changes:
      - The companion's effect lives on the **master**, not the companion
        `Character`: it stays in the Jäger's own Effekte/Aktionen lists
        (activate, change, remove there), and the companion's context
        reads it (`CharacterContext.master_active_effects`). Registry
        `COMPANION_EFFECT_IDS`: no effect on the master, offered only with
        a companion, kept through "+1 Tag". With several companions
        (Rudelführer) it would apply to all of them.
      - Catalog: `base_class_ability_effect_options` (parent → option, so
        both entries share the twelve aspects); the count is computed
        (`EFFECT_OPTION_LIMITS`: 2 with Zweiter Tieraspekt or Zweiter
        Rudelaspekt). The aspect rows aren't granted any more (the
        migration deletes their old grants and archetype replacements);
        the archetypes replacing Tieraspekt replace both entries.
      - Ungezieferaspekt converted too (no companion entry — no vermin
        companions in the catalog). Wilder Aspekt stays twelve activatable
        entries for now.
      - A new activation (also changing aspects mid-minute) pays its
        minute again.
      - The companion's sheet shows "Tieraspekt des Jägers: …" as a master
        note; the bonuses are computed on it.

### 11. Admin view: choice lists (planned 2026-11-13, thin pass built 2026-11-19)

**Built 2026-11-19:** `app/admin_lists.py` (registry `CHOICE_LISTS` +
add/rename/promote), `routers/admin.py` (`/api/admin/lists/...`),
`frontend/src/pages/AdminPage.tsx` at `/admin` (button "Verwaltung" on the
no-character start page), tests in `tests/test_admin_lists.py` (they
write a temporary copy of the seed file via the overridable
`get_seed_dir` dependency, never the real fixture). New ids are
`uuid5(list namespace, "<parent id>|<name>")`; a rename keeps the id, so
re-adding an old name gets a counter suffix. Promote can either create a
new entry or map the text onto an existing one (typo case); a level that
already holds a row for the target gets the ranks added instead of a
second row. Open: the real DB still has one free-text value
(Auftreten "Geige", Merro Mercat) to promote by hand.

**Decided 2026-11-13:** the app runs only locally and only while the
owner plays, so admin and GM pages are plain routes (`/admin`, `/sl`) —
no `users.role` column, no login. A role can be added once real auth
exists (`todos.md` "Auth-/Login-Flow").

Purpose: extend the catalogs behind choice-based abilities — first the
skill specializations of Handwerk/Beruf/Auftreten
(`base_skill_specializations`) — so every pick has a stable UUID a later
handler can key off, instead of free text that can never be wired.
- **Add/rename entries** of a choice list ("Handwerk (Bögen)").
- **Promote free text:** list every distinct
  `CharacterSkillRank.custom_specialization` across characters; one
  click creates the catalog row and rewrites the affected rank rows to
  `specialization_id` (clearing the free text) in one transaction.
- **Write-back:** the admin endpoint writes the seed JSON
  (`fixtures/seed/base_skill_specializations.json`, UUID5 like every
  other seed id) **and** upserts the DB row. Only acceptable because the
  app is local-only and the owner is the developer; it keeps admin
  additions in git, in the test DB and safe across re-seeds instead of
  drifting from the fixtures.
- **Generic page:** "Auswahllisten" driven by a small backend registry
  (list key → model, seed file, parent FK, display label). A further
  list is a registry entry, not a new page. Second entry: the language
  catalog from slice 12.
- No delete in the thin pass (rows may be referenced; renaming covers
  typos). Run `backup_db.sh` before the promote action.
- Tests: add entry (JSON + DB), promote free text (rank rows rewritten,
  totals unchanged on the sheet).

### 12. Sprachen (planned 2026-11-13, done 2026-11-22)

**Built 2026-11-22 (catalog step):** `models/language.py` —
`base_languages` (22 rows: the Sprachenkunde list plus Felin; Druidisch
`is_secret`), `base_race_languages` (`standard`/`bonus_option` for the 7
player races), `base_race_ability_languages` (Spross der Menschheit and
Bestialisch `removes`, Wasserverbundenheit offers Aqual),
`base_class_ability_languages` (Druide/Sekundärklasse Druide: Druidisch
`standard`; Druide Sylvanisch and Kleriker Abyssisch/Celestisch/
Infernalisch `bonus_option`), `base_races.any_bonus_language` (Mensch).
Data transcribed from the PRD in `scripts/build_languages_seed.py`
(names per the Sprachenkunde list: "Gnoll", not "Gnollisch"); seeded by
`app.seed.language_seed` (after the class-ability seeds). Languages are
the second admin choice list — the registry now supports flat lists
without parents.

**Built 2026-11-22 (character step):** `character_languages` (character,
language, `slot` key — no `level_id` after all: a slot belongs to the
character; when one shrinks the surplus shows as overfilled instead of
being deleted). `rules/languages.py` computes slot groups — `int_bonus`
(IN mod at creation), `linguistics` (Sprachenkunde ranks) — plus
`LANGUAGE_SLOT_HANDLERS` keyed by feat/trait/racial-trait id: Kosmopolit
(2 any), Linguistische Begabung (1 from its list), Mehrsprachigkeit (1
from the race pool), Findelkind (1 standard language of another player
race), Sprachenmeister (+1 per Sprachenkunde rank). `app/languages.py`
gathers inputs and validates picks; `GET/POST/DELETE
/api/characters/{id}/languages`, `GET /api/languages`. Sheet: "Sprachen"
line in the vitals grid (`LanguagesLine.tsx`) with "N Sprachen offen" and
a picker per slot — also how existing tester characters fill their slots.
**Decided 2026-11-22:** no language pickers in the creation wizard or the
level-up — languages are filled in comfortably on the sheet afterwards
(the "N Sprachen offen" badge). Mystiker curse "Zungen" is a
`class_ability:<id>` slot (1 language from its list, 2 from mystic
level 5; `LanguageInputs.class_ability_levels`); its 10th/15th-level
"understand/speak every language" clauses stay text.

Closes `todos.md`'s "Charaktersprachen sind gar nicht modelliert"
(raised with Kosmopolit). PF1e RAW: every race has fixed starting
languages plus a list of bonus languages; one bonus language per point
of IN modifier at creation; Sprachenkunde grants one language per rank;
some classes add a secret language (Druidisch) or extra bonus-language
options (Druide: Sylvanisch; Kleriker: Abyssisch/Celestisch/
Infernalisch); humans (and half-elves/half-orcs per their entries) may
pick any non-secret language; Kosmopolit grants two.
- **Catalog (composition):** `base_languages` (name, `is_secret`,
  `source`), seeded from the PRD language list; extendable via the
  slice-11 admin page. `base_race_languages` (race, language, kind
  `standard`/`bonus_option`) plus a race-level "any non-secret language"
  flag for humans & co. Class-granted languages/options as rows keyed by
  the existing class ability ids (Druide/Kleriker "Bonussprachen"
  `5f4bd5f8…`/`53c718d4…` stop being text only). Alternate racial traits
  that swap a language (Menschheit → Celestisch, `todos.md`) as
  replacement rows next to `RaceAbilityReplacement`.
- **Character data:** only *chosen* languages are stored —
  `character_languages` (character, language, `level_id`, source:
  `int_bonus`/`linguistics_rank`/`feat`). Standard and automatically
  granted languages are resolved, never stored.
- **Rules (computation):** `rules/languages.py` computes the slot count
  (IN mod at creation, Sprachenkunde ranks, Kosmopolit) and the allowed
  pool; validation in creation/level-up. **Decided 2026-11-22:** a later
  permanent IN increase grants *no* further bonus languages — the
  `int_bonus` slot count is fixed by the IN modifier at creation (later
  languages only via Sprachenkunde ranks or feats).
- **UI:** "Sprachen" line on the sheet with "N Sprachen offen" and a
  picker for unfilled slots — the only place languages are picked (no
  wizard/level-up step, decided 2026-11-22).
- DE/EN localization of language names stays with the general
  localization item.

### 13. Kreaturen-Katalog & Verwandlung (planned 2026-11-13, thin pass for Tiergestalt built 2026-11-28)

Turns the Druide's Tiergestalt (and Wilder Jäger/Schamane variants, and
the cast polymorph spells) from a summary text into a real form.
**Decided 2026-11-13:** concrete creatures only, no free-form
assembly — but creatures must be importable.
**Built 2026-11-28 (thin pass, Tiergestalt):**
- *Catalog:* `models/creature.py` — `base_creatures` + `base_creature_abilities`
  (links to the `BaseRaceAbility` rows the companions use; new rows
  Wasserstoß, Tintenwolke, Scharfe Sinne), imported by
  `scripts/import_creatures.py` from the Monsterhandbuch pages (`WANTED`:
  Adler, Hai, Oktopus, Riesenoktopus, Grizzlybär, Schreckensbär, Gepard,
  Leopard, Katze — the animals Tick takes). Riesenadler (magische Bestie)
  and Schreckenshai (Gigantisch) left out: Tiergestalt up to Bestiengestalt
  III can't take them.
- *Spell table:* `base_form_spell_sizes`/`…_transfers` for Bestiengestalt
  I–III (`scripts/build_form_spells_seed.py`, hand-transcribed).
- *Effect:* `character_effects.creature_id`/`form_spell_id`;
  `rules/forms.py` (`resolve_form`, `FORM_SOURCE_HANDLERS`, spells' slice),
  Tiergestalt slices in `druide.py`/`jaeger.py`, DB side `app/forms.py`.
  Tiergestalt (Druide, Wilder Jäger) is now `is_persistent_effect`; one
  activation = one daily use (`POOL_COST_AT_ACTIVATION`); a new form
  replaces the old one; a weaker tier is a plain pick (covers Schnelle
  Tiergestalt). Person vergrößern/verkleinern are suppressed during a form.
- *Sheet:* size, size bonuses/penalties, natural armor, +20 Verkleiden;
  senses and movement replaced by the form's; melding forms drop armor/
  shield bonuses (and max Dex, armor check penalty, slowing) and weapons,
  natural attacks are the creature's; "Gestalt" line in the vitals bar;
  activation modal picks form spell + creature, duration pre-filled.
- *Still open:* casting Bestiengestalt as a spell with a creature pick
  (the spells stay non-persistent until `cast_spell` can take the pick);
  spellcasting/speaking limits in a form and In Tiergestalt zaubern /
  Sprechen in Tiergestalt; Bären-/Löwenschamane (totem +2 needs a creature
  family tag), Sekundärklasse Druide, Tiergestaltfokus; the Druide's
  favored-class "+1/3 natürliche Rüstung"; Kraftvolle Tiergestalt; the
  print page/PDF don't show the form yet.

**Checked 2026-11-28** against the spell texts (`zauber_prd_details.json`:
Bestiengestalt I–IV, Gestalt verändern, Verwandlung), the Tiergestalt
class abilities (Druide, Wilder Jäger, Bären-/Löwenschamane,
Sekundärklasse Druide) and the Gestaltwechsel subschool rules
(`prd.5footstep.de/Grundregelwerk/Magie`); the points below fold in what
that check corrected.
- **Catalog:** new `base_creatures` (name, creature type Tier/magische
  Bestie/Elementar/Pflanze/…, size, base land speed, other movement modes,
  natural attacks with the creature's own dice and a primary/secondary
  flag, senses, special abilities like Ergreifen/Anspringen/Zu-Fall-
  bringen as ids, resistances/immunities, `source`). No dice per size:
  a form is always the creature at its own size, so its listed dice apply.
  No maneuverability either — for a form it comes from the spell (below).
  Importer for the PRD monster
  pages built like the companion importer (a new page is a new input, not
  a new script shape); read `backend/scripts/README.md` and check the
  bestiary page shapes first. Companion species stay as they are (a link
  to `base_creatures` is a later option, not part of this slice).
- **Spell table (data):** per form spell (Bestiengestalt I–IV,
  Elementargestalt I–IV, Pflanzengestalt I–III, later Gestalt verändern
  etc.) the allowed creature types and sizes, the ability bonuses
  (typed *size* bonuses; the penalties are untyped) and natural armor per
  size, and which creature abilities it transfers with their caps — the
  spell sets the cap and the fly maneuverability, not the creature
  (Bestiengestalt I: climb/fly (durchschnittlich)/swim 9 m, darkvision
  18 m, low-light vision, scent; II: 18 m, fly gut, adds Verbessertes
  Ergreifen, Anspringen, Zu-Fall-bringen; III: 27 m, burrow 9 m,
  Blindgespür 9 m, Würgen, Wildheit, Wasserstoß, Gift, Krallen, Trampeln,
  Spinnennetz, plus Small/Medium magical beasts; IV: Tiny/Large magical
  beasts, more abilities, resistance 20 per immunity/resistance).
  What a form does is computed from creature × spell, not stored per form.
- **Modelling (decided 2026-11-28): one effect, one form handler,
  small per-source handlers.** Tiergestalt is defined in its own text as
  "works like Bestiengestalt I except …", so the cast spells and Tiergestalt
  share the computation; only unlocking, cost and duration differ.
  - *Form handler (one, generic):* evaluates creature × spell-table row.
    Doesn't know or care whether the form came from Tiergestalt or a spell.
  - *Source handlers:* `FORM_SOURCE_HANDLERS: dict[UUID, Callable]` keyed
    by spell id or class-ability id, returning the allowed spell tiers,
    creature types, cost and duration. Spells share one factory ("exactly
    my tier", 1 min/level, spell slot). Tiergestalt uses the existing
    `_TIERGESTALT_FORMS` (`rules/classes/druide.py`) on the effective druid
    level: Druide; Wilder Jäger = Jäger level, animals only; Bären-/
    Löwenschamane level −2, +2 when the chosen creature is the totem animal
    (so the tier depends on the creature picked); Sekundärklasse Druide
    (15th: Bestiengestalt I, 19th: options of a 6th-level druid);
    Tiergestaltfokus; Schnelle Tiergestalt −2 (move action) / −4 (swift
    action), so activation offers a lower tier for a faster action.
    Tiergestalt allows only *Tier* (plus elementals/plants for the Druide),
    while the cast Bestiengestalt III+ also allows magical beasts. Cost:
    one daily use (Druidengewand +1/day); duration 1 h per druid level;
    standard action, no AoO.
  - *Source on the effect:* the active Gestalt effect stores its source
    id, because several things apply only to Tiergestalt, not to a cast
    Bestiengestalt: Kraftvolle Tiergestalt, In Tiergestalt zaubern,
    Sprechen in Tiergestalt, the favored-class "+1/3 Rüstung (Tiergestalt)".
    Their handlers just check the source; the form handler stays unchanged.
- **Effect:** one source-independent "Gestalt" effect (Tiergestalt uses
  and the cast spells alike; picks via `character_effect_options`).
  Activation offers only creatures the unlocked tier allows. Handler
  emits the size step (`SIZE_STEP_HANDLERS`; size modifiers to AC,
  attack, KMB/KMV, Heimlichkeit, Fliegen), the size bonuses, natural
  armor, movement modes, senses, natural attacks (GAB + ST or GE mod,
  damage with ST) and +20 Verkleiden. Per the Gestaltwechsel rules:
  - **Gear melds** (only for Tier, Drache, Elementar, magische Bestie,
    Pflanze, Ungeziefer; for humanoid forms gear resizes instead): only
    **armor and shield bonuses** stop working — items with constant
    bonuses (Resistenzumhang, Schutzring, Gürtel …) keep working; items
    that need activation can't be used. (Corrected 2026-11-28: the plan
    said all item bonuses were suppressed.)
  - **Own form is replaced, not supplemented:** own natural attacks and
    movement modes, and Ex/Su abilities tied to the original form (racial
    darkvision, scent, …) are lost; base speed becomes the form's. The
    sheet's senses/speed lines show the form's values only. If the form
    has an ability the character already has, the form's version applies
    — even when it is weaker.
  - **Spellcasting:** V/S components only if the form can perform them
    (animals can't speak); no material components unless In Tiergestalt
    zaubern or Materialkomponentenlos zaubern. Sprechen in Tiergestalt
    allows V, not S.
  - **No stacking:** one polymorph at a time (a new form replaces the old
    one), and size-changing effects (Person vergrößern …) don't work
    while in a form — the Gestalt effect suppresses them.
  - The size-conversion table for non-Medium casters only covers
    Sehr klein and smaller / Groß and larger — irrelevant for Small and
    Medium player races, not modelled.
- **Thin:** Bestiengestalt I–III with the handful of animals actually
  used at the table — today only Tick (Wilder Jäger 9 → up to
  Bestiengestalt III, animals only, with In Tiergestalt zaubern, Schnelle
  Tiergestalt and Sprechen in Tiergestalt). **Thick:** Bestiengestalt IV
  and magical beasts, Elementar-/Pflanzengestalt, Verwandlung/Mächtige
  Verwandlung (cast on others); feats (Kraftvolle Tiergestalt — its full
  PRD text still needs finding; Sprechen in Tiergestalt as a minutes/day
  counter — see `character_todo/Tick.md`).

### 14. Spielleiteransicht (planned 2026-11-13, extended with combat 2026-12-25)

**Decided 2026-11-13:** plain route `/sl`, no login or roles (slice 11).
The overview is view-only except for hit points (2026-12-27, below); other
changes to characters from the GM view are a later pass.

**Decided 2026-12-25:**
- A character can take part in several campaigns, but only one after
  another: at most one active membership at a time.
- A player character stays the single source of truth for all its stats and
  states (hit points, damage, effects, ...). Campaigns and encounters never
  copy them, so they carry over into the next campaign. NPCs and monsters
  differ, see 2026-12-27.
- An initiative table for combat is part of this slice (was "later"), with
  an easy way to add enemies: monsters or other characters (monsters/
  enemies were out of scope before).
- One or more mock UIs come first, before any implementation.

**Decided 2026-12-27 (NPCs and monsters):**
- Target device is a tablet; the pages must also work on a desktop.
- NPCs are full characters. Monsters are imported and also become
  `Character` rows, the way animal companions already are: species plus a
  pseudo-class per creature type whose levels are the hit dice. Both need a
  marker (player/NPC/monster) and stay out of the players' character picker.
- The character row exists once. The same NPC or monster can be in a
  campaign, or in a single fight, several times: each occurrence is its own
  campaign link with a name ("Dschinn 2"), a state (prepared / active /
  done), damage taken and temporary hit points.
- Everything else that changes per occurrence stays in the existing tables,
  which get a nullable link ID: `character_gear`, `character_wands`,
  `character_effects`, `character_ability_usages`,
  `character_ability_damage`, `character_spell_preparations`,
  `character_spell_slot_usages`. Empty = the character's own row; a player
  character's rows always leave it empty, also in a campaign. Existing data
  needs no conversion.
- Adding an occurrence copies gear (incl. special abilities), wands and
  prepared spells; effects, usages and ability damage start empty. Levels,
  feats and known spells are read from the character. So a later level-up
  reaches every occurrence, a later gear change doesn't.
- Removing an occurrence deletes its rows; "done" keeps them (loot).
- The GM can change a player character's hit points like the player can,
  through the existing `PATCH /api/characters/{id}/hp`.
- "Next round" also advances the effects of everyone in the fight, players
  included (`advance-time`). For this, player sheets must refresh
  themselves in the background (built 2026-12-31, see below), and
  players must not press "+1 Runde" during a fight, or it counts twice.
- NPCs and monsters show their full stat block on `/sl` (defense, attack,
  statistics, special abilities, ecology). The import therefore also has to
  keep the parts the character sheet has no field for (HG, EP, environment,
  organization, treasure, special ability texts).
- Fights are prepared in advance: a free-text name, a state (prepared /
  active / done) and their opponents. Setting a fight's state gives all its
  opponents the same state; afterwards each one can still be changed on its
  own. The party is added when the fight begins. At most one fight per
  campaign is active; an opponent belongs to at most one fight; deleting a
  fight keeps its opponents.
- Campaigns are created and selected on `/sl` like users and characters are
  today (header picker, "+" button, search); characters and opponents are
  then chosen there.
- First opponents (hit points in brackets): Goblin, Krieger 1 (6;
  Monsterhandbuch p. 128, attack values from the adventure);
  Goblin-Kriegssängerin, Bardin 1 (9; adventure p. 17); Elitegoblin,
  Waldläufer 1 (12; adventure p. 18); Goblinhund (9; Monsterhandbuch
  p. 153).
- Rejected: a full character copy per occurrence (pollutes the character
  tables); a separate monster model (the companion pattern already fits).

**Decided 2026-12-31:**
- `/sl` is visible to everyone; without a login, players can open it too.
- `/sl` and the player sheets refresh in the background every 10 seconds
  while the page is visible, and on window focus, but not while a change is
  being saved. A thin bar at the top runs during a refresh and turns red
  with "Keine Verbindung, Stand von …" when it fails; the last state stays.
  Built for the player sheet (`useCharacter`'s `autoRefresh`,
  `RefreshStatus.tsx`); `/sl` takes it over in step 3.

**Decided 2027-01-01 (who is a player character):**
- A field on the character says player, NPC or monster; all existing
  characters are players. The monster import sets it itself.
- "+ NSC" on `/sl` opens the normal creation wizard and creates an NPC.
- `/sl` can turn a player character into an NPC and back, only while it
  takes part in no campaign.
- "+ Charaktere" offers only player characters, "+ Gegner" only NPCs and
  monsters.
- NPCs and monsters belong to no user (`characters.user_id` empty).

**Steps:**
1. [x] **Mock UI** (tablet), agreed 2026-12-27:
   `mocks/gm-campaign-mock.html`. Design aid only; the three frozen root
   mocks stay untouched.
   - Overview, the view outside a fight: create and select a campaign,
     search, choose characters and opponents, change hit points.
   - Prepared fights: create one by name, tick opponents in "Vorbereitet"
     and assign them, set the fight active.
   - Fight mode, reached by a switch in the header: choose who takes part
     and their initiative, then turn order, rounds and the details of the
     selected fighter. The fight keeps running while the overview is open.
   - Full stat block of NPCs and monsters in book order, in the fight
     details and by tapping the name in the overview.
   - Still missing in the mock's data: the stat blocks of Kriegssängerin and
     Elitegoblin and the Goblin's attack values (adventure p. 17/18).
2. [x] **Faster loading of character names** (done 2027-01-01), before
   `/sl` shows many characters at once.
   - The header's character picker used to load the complete sheet of every
     character of the user just to show its name: about 30 sheet requests
     when opening one sheet in dev mode.
   - The names now come from the user's character list
     (`AppStateContext`'s `characterNames`). Checked in the browser: opening
     a sheet requests only that one sheet (twice in dev mode, StrictMode).
3. [x] **Campaigns and overview** (player characters, built 2027-01-01).
   - *Schema:* `campaigns` (name) and `campaign_characters` (campaign,
     character, start/end of the membership; at most one open membership
     per player character). Ended memberships stay as history. Later home
     for per-group house-rule switches (e.g. the background-skills choice
     that is a character flag today only because no group entity existed).
   - *Page `/sl`:* pick a campaign; one card per character with AC
     (touch/flat-footed), HP incl. temporary, saves, initiative,
     Wahrnehmung, senses, active effects/conditions with remaining
     duration, companions. Values come from the existing sheet calculation —
     no second computation path. (Touch AC is on the sheet since
     2026-12-31: `armorClassTouch`.)
   - *Built:* `app/campaigns.py`, `routers/campaigns.py`
     (`/api/campaigns/...`), `frontend/src/pages/GmPage.tsx` with
     `components/gm/`, tests in `tests/test_campaigns.py`. Also create,
     rename and delete campaigns, search, end a membership, change hit
     points. The background refresh moved from `useCharacter` into
     `useRefreshedResource`, which both pages use. `/sl` is linked from
     the no-character start page ("Spielleitung").
   - Companions come with their master and can't join on their own.
   - The opponents panel of the mock follows in step 6, the fight mode in
     step 7.
4. [x] **Link ID on the state tables**, no visible change (built 2027-01-01).
   - `Character.gear`, `.effects` etc. and the direct queries
     (`rules/daily_limits.py`, `rules/spells.py`) must skip link rows, or a
     character's own sheet counts its occurrences' items.
   - Unique constraints include the link ID, with `NULLS NOT DISTINCT`
     (Postgres 15+) so a character's own rows stay unique.
   - Sheet calculation and the HP, effect, time, spell and gear endpoints
     accept an occurrence.
   - Tests: player sheets unchanged; occurrences don't affect each other.
   - *Built:* `campaign_characters` got `name`, `damage_taken` and
     `temporary_hit_points`; a row with a name is an occurrence, one without
     a player character's membership. `app/occurrences.py`'s `Occurrence`
     stands in for a `Character` in the sheet calculation and the play
     endpoints. These now exist twice, under `/api/characters/{id}/...` and
     `/api/occurrences/{id}/...` (`play_router` in `routers/characters.py`);
     level-up, coins and the like only for characters. Tests in
     `tests/test_occurrences.py`; the 12 sheets in the real database came
     out identical before and after.
   - Left for step 6: the state (prepared / active / done) and creating
     occurrences including the copies of gear, wands and prepared spells.
5. [ ] **Monsters as characters**, starting with the four first opponents;
   the Dschinn (HG 5) comes later as the test for complex monsters.
   Goblin and Goblinhund built 2027-01-01.
   - *Still open:* Kriegssängerin and Elitegoblin, and the Goblin's attack
     values in the adventure — waiting for the printed stat blocks (p.
     17/18). Spell-like abilities as data and "oder" attacks: no monster so
     far has any, so they come with the first one that does.
   - *Built, who plays it:* `characters.role` (player / npc / monster);
     `user_id` is empty for the last two (check constraint).
     `PATCH /api/characters/{id}/role` switches player <-> NPC, companions
     included, and refuses during a campaign or with levels in an NPC class.
     `/create?npc=1` is the creation wizard for an NPC. `/sl` has
     a list "NSC und Monster" (opens sheets, hands an NPC to a user, "+
     NSC") and
     "Zum NSC machen" in the character picker.
   - *Built, catalog:* race Goblin (playable by everyone, like Ork), NPC
     class Krieger (`base_classes.is_npc_class`, offered only to NPCs and
     monsters), pseudo class Tier (`base_classes.creature_type`), creature
     Goblinhund. Being in `base_creatures`, the Goblinhund is also a
     Tiergestalt form.
   - *Built, racial hit dice:* `app/creatures.py` takes size, movement,
     natural attacks, natural armor and abilities from `BaseCreature`
     (linked by `race_id`), `good_saves` overrides the type's good saves.
   - *Built, import:* `scripts/import_monsters.py` reads the whole stat
     block into `monsters.json`; `app/seed/monster_seed.py` creates the
     characters, and never overwrites an existing one.
     `character_stat_blocks` keeps the printed values, text and corrections.
     The sheet's "Spielwerteblock" section lists the differences; "Buchwert
     übernehmen" corrects one (`app/stat_blocks.py`).
   - *Result:* Goblinhund matches in all values. Goblin: Heimlichkeit,
     Reiten and Schwimmen are 1 lower than printed, since the book leaves
     out the light shield's armor check penalty.
   - The comparison showed that the feat Abhärtung had no effect on any
     sheet; fixed (3 hit points, +1 per hit die beyond the third).
   - Goblin, Kriegssängerin and Elitegoblin are race + class, not racial
     hit dice. Missing in the catalog: the race Goblin and the NPC class
     Krieger (Barde and Waldläufer exist). The two adventure stat blocks
     have to be entered by hand.
   - Goblinhund is the first one with racial hit dice (creature type Tier).
   - Creature types as pseudo-classes; good saves set per monster, since
     they can differ within a type.
   - Spell-like abilities as data (spell, uses per day, caster level)
     instead of code.
   - Special abilities as text first; automation (Wirbelwind) later.
   - The import checks the calculated values against the printed ones and
     reports differences; allow a manual correction. Keep the original
     stat block text.
   - `scripts/import_creatures.py` so far reads only animals and magical
     beasts, no "oder" attacks, HP, total AC, saves or initiative. Don't
     link abilities by name alone: "Wirbelwind" is also a spell.
6. [x] **NPC and monster occurrences and prepared fights** in the overview's
   opponents panel (built 2027-01-01): search, add with a count, filter by
   state, assign to a named fight.
   - *First, faster sheets:* a sheet ran 50-270 small queries. Within
     `app/read_once.py`'s `read_once` each distinct query runs once, and the
     characters' own rows are loaded together. All 14 sheets in one go: 4.4 s
     before, 1.5 s after, with identical values; a single sheet only
     264 -> 226 ms. 3 characters with 30 opponents: about 1.5 s.
   - *Schema:* `encounters` (campaign, name, state; partial unique index for
     the one active fight), `campaign_characters.state` and `.encounter_id`.
   - *Built:* endpoints in `routers/campaigns.py`, copying in
     `app/occurrences.py` (`new_occurrence`), `components/gm/OpponentsPanel`
     and `AddOpponentsDialog`, tests in `tests/test_opponents.py`. Opponents
     put into a fight take over its state.
   - The name opens the occurrence's own sheet (`/occurrence/{id}`, the
     normal sheet page) for gear, effects, spells and the stat block. A
     correction of a printed value there applies to the monster itself.
   - Not built: companions of an NPC don't come along with its occurrence.
7. [x] **Initiative table**, the fight mode of `/sl` (built 2027-01-01):
   choose a prepared fight, enter or roll initiatives (1W20 + INI), then
   turns and rounds with player characters and opponents in one list.
   - *Schema:* `encounters.round` (0 = not begun) and
     `encounter_combatants` (initiative, bonus, position, whose turn). A row
     points to the membership or occurrence, so HP and effects are the real
     ones.
   - *Turn handling:* on a tie the higher initiative bonus goes first; the
     order can be changed by hand at any time, which also covers delaying
     and readying (no rules of their own). Joining and leaving mid-fight
     work. Opponents that are done are skipped.
   - *New round:* the effects of everyone in the fight count down, and those
     of the player characters' companions. Players must not tap "+1 Runde"
     on their sheets meanwhile, or the round counts twice.
   - "Nächster Zug" sends the turn it ends, so a second tap or another
     device can't count a round twice (409).
   - Ending a fight forgets round and order; damage and effects stay.
   - *Built:* `app/combat.py`, `routers/combat.py`, `components/gm/FightView`
     with `FightSetup` and `FighterDetail`, tests in `tests/test_combat.py`.
   - Not built: undo (see below), an own row for companions.
8. [ ] **More monsters** as needed, from a chosen list.

**Open — suggestions, not decided yet:**
- *Undo for "next turn":* postponed (2027-01-01). `advance-time` can only
  count down, so a mistaken tap can't be taken back today.
- *Companions:* compact, expandable line under their master; own
  initiative row optional.

**Later (not this slice):** apply healing/conditions to one or several
characters from the overview (incl. `todos.md`'s "Zustand/Effekt frei
hinzufügen"), party-wide rest and time outside combat.

Order (decided 2026-11-13): 11 → 12 → 13 thin → 14 → 13 thick.

## Found during game
[x] Ringkampf fehlt
[x] Kosten Amulet der natürlichen Rüstung
[x] Armschienen der mächtigen Fäuste
[x] Zauber Feste Hoffnung fehlt
[x] Freie gifte

## Explicitly out of scope here

Already tracked/deferred elsewhere in `todos.md`: localization content
(DE/EN), auth/login flow, full-text compendium search. The GM view is
slice 14 (overview, then initiative table).
