# Agenten-Insel

Vier KI-Agenten – jeder ein anderes Sprachmodell – leben jeweils allein auf einer eigenen Insel.
Sie haben keinen Auftrag und bekommen keinen einzigen Tipp, was man auf der Insel tun kann.
Jeden Morgen wachen sie **ohne Erinnerung** auf. Das Einzige, was bleibt, ist ihr **Notizbuch**.

Was sie herausfinden können (aber nicht gesagt bekommen):

* Steinblöcke lassen sich **hochheben**, **absetzen** und **werfen**.
* Ein geworfener Stein **zerbricht** beim Aufprall in mehrere kleinere Steine.
* Den gestuften **Berg** erklimmt man, indem man Stufe für Stufe **hochspringt**.
* Die **Spitze** ist zwei Stufen hoch – zu hoch zum Springen. Man muss sich etwas einfallen lassen
  (z. B. einen Stein daneben legen und als Trittstufe benutzen).

![Viewer](docs/viewer.png)

## Nur mit dem Handy (ohne Computer)

Die Simulation läuft dann bei GitHub, der Viewer ist eine normale Webseite.

1. **Schlüssel holen**, z. B. für DeepSeek: <https://platform.deepseek.com/api_keys> → »Create new API key« → kopieren (vorher unter *Top up* etwas Guthaben aufladen).
2. **Schlüssel bei GitHub hinterlegen:**
   <https://github.com/zebulonhans-code/Agenten-Insel/settings/secrets/actions/new> →
   Name `DEEPSEEK_API_KEY`, bei *Secret* den Schlüssel einfügen → *Add secret*.
   (Weitere Modelle genauso: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `MISTRAL_API_KEY`, `GEMINI_API_KEY`.)
3. **Webseite einschalten (einmalig):** <https://github.com/zebulonhans-code/Agenten-Insel/settings/pages> →
   bei *Source* »GitHub Actions« wählen.
4. **Simulation starten:** <https://github.com/zebulonhans-code/Agenten-Insel/actions/workflows/simulation.yml> →
   *Run workflow* → Anzahl Tage eintragen → grüner Knopf *Run workflow*.
   Gleicher Lauf-Name = dort weiterspielen.
5. **Zuschauen:** <https://zebulonhans-code.github.io/Agenten-Insel/> (nach dem Lauf aktualisiert).

Inseln ohne hinterlegten Schlüssel werden einfach übersprungen.

## Schnellstart am Computer

```bash
pip install -r requirements.txt

# 1) Demo ohne API-Schlüssel ansehen (liegt schon im Repo unter runs/demo)
python -m agenten_insel viewer

# 2) Echte Modelle laufen lassen
export ANTHROPIC_API_KEY=...   # oder: ant auth login
export OPENAI_API_KEY=...
export DEEPSEEK_API_KEY=...
export MISTRAL_API_KEY=...
python -m agenten_insel start --name erster-versuch --tage 3

# 3) Zuschauen – auch während der Lauf noch läuft ("live mitlaufen" anhaken)
python -m agenten_insel viewer

# 4) Später weitere Tage anhängen
python -m agenten_insel weiter --lauf runs/erster-versuch --tage 2
```

Python 3.11 oder neuer. Außer den beiden SDKs (`anthropic`, `openai`) wird nichts gebraucht;
der Viewer ist eine einfache HTML-Seite ohne Build-Schritt.

**Kosten:** Jeder Moment ist ein Modellaufruf, und der Tagesverlauf wächst bis zum Abend.
4 Inseln × 40 Momente × 5 Tage sind 800 Aufrufe. Zum Ausprobieren erst mit `--tage 1`
und kleinerem `momente_pro_tag` in der `config.toml` starten.

## Modelle einstellen

Alles steht in [`config.toml`](config.toml). Jede `[[insel]]` ist ein Agent:

| `anbieter`          | wofür                                                                 |
|---------------------|-----------------------------------------------------------------------|
| `anthropic`         | Claude über das offizielle Anthropic-SDK                              |
| `openai`            | OpenAI-Modelle                                                        |
| `openai_kompatibel` | alles mit OpenAI-kompatibler API: DeepSeek, Gemini, Mistral, OpenRouter, Ollama, LM Studio, … (`base_url` angeben) |
| `zufall`            | kein Modell – würfelt Handlungen (Test ohne Schlüssel)                |
| `skript`            | kein Modell – spielt eine feste Liste von Handlungen ab               |

Voreingestellt sind Claude Haiku 5.5, GPT‑6.2 Sol, DeepSeek Flash und Mistral Large.
Modellnamen ändern sich schnell – wenn ein Anbieter einen Namen ablehnt, einfach in der
`config.toml` den aktuellen eintragen. Mit Ollama lässt sich auch alles lokal betreiben.

Für Claude ist der serverseitige Ausweich-Mechanismus (`fallbacks = "default"`) eingeschaltet:
Lehnt das Modell eine Anfrage ab, beantwortet sie automatisch ein anderes Claude-Modell.
Abschalten mit `fallbacks = false` in der Insel.

## Wie ein Tag abläuft

1. Morgens wacht der Agent am Strand auf. Er bekommt einen neutralen System-Prompt
   (»Du lebst auf einer Insel, niemand sagt dir, was du tun sollst …«), sein Notizbuch und
   eine Beschreibung seiner Umgebung.
2. In jedem Moment antwortet er mit JSON: `gedanke`, `aktion` (frei formuliert, z. B.
   »Ich versuche, Stein #3 hochzuheben«) und optional `notiz` fürs Notizbuch.
3. Die Welt versteht die Handlung (deutsch und englisch, viele Formulierungen) – oder eben
   nicht: dann passiert *nichts*. Eine Liste möglicher Verben bekommt der Agent nie.
4. Abends wird er gebeten, noch etwas ins Notizbuch zu schreiben. Danach ist das Gespräch weg.
5. Am nächsten Morgen startet ein komplett neues Gespräch – nur das Notizbuch bleibt.

Die **Welt bleibt** standardmäßig über Nacht erhalten: Ein Stein, den der Agent gestern neben
den Gipfel gelegt hat, liegt morgen noch dort (`welt_zuruecksetzen = true` ändert das).

Was der Agent wahrnimmt: seine Position, Höhe, Blickrichtung, was er in den Händen hält,
die vier Nachbarfelder, Dinge in Sichtweite und eine kleine Höhenkarte. Je höher er steht,
desto weiter sieht er. Beschreibungen sind rein sinnlich (»ein kantiger Steinblock, etwa so
groß wie ein Hocker«) – nie steht dort, was man damit machen kann.

## Die Regeln der Welt (Spoiler – die Agenten kennen sie nicht)

* **Insel:** 21×21 Felder, Sand, Gras, Fels, Wasser ringsum. Wasser ist nicht betretbar.
* **Bewegen:** Gehen geht nur auf gleicher Höhe oder eine Stufe hinab. Eine Stufe **hinauf**
  geht nur mit **Springen**. Klettern funktioniert nicht (der Fels ist glatt). Wer drei oder
  mehr Stufen hinunterspringt, ist kurz benommen.
* **Berg:** gestufte Pyramide 1 → 2 → 3 → 4 → 5, der Gipfel hat Höhe 7 (zwei Stufen über dem Plateau).
* **Steine:** Zu Beginn liegen drei **große** Steinblöcke auf der Insel.
  * Aufheben: nur direkt daneben, höchstens eine Stufe höher/tiefer, und nur, wenn nichts darauf liegt.
  * Absetzen: aufs Nachbarfeld (Blickrichtung oder genannte Richtung), auch auf andere Steine –
    so entstehen Stapel und Treppen. Jeder große/mittlere Stein erhöht das Feld um eine Stufe.
  * Mit einem **großen** Stein in den Armen kann man **nicht springen**.
  * **Werfen:** groß fliegt 1 Feld, mittel 3, klein 4. Beim Aufprall zerbricht
    groß → 3 mittlere, mittel → 2 kleine, klein → Kies (verschwindet). Kleine Steine sind
    zu flach, um darauf zu stehen. Ins Wasser geworfene Steine sind weg.
* **Lösungswege für den Gipfel** (mindestens zwei):
  1. Großen Stein werfen → mittleres Bruchstück den Berg hochtragen (springen geht damit) →
     neben die Spitze legen → draufspringen → auf die Spitze springen.
  2. Großen Stein »bockspringen«: auf die nächsthöhere Stufe legen, selbst nachspringen,
     wieder aufheben, eine Stufe weiter legen … bis neben die Spitze.

### Was ich noch dazugebaut habe

* **Palmen mit Kokosnüssen:** Rütteln lässt eine Nuss fallen. Mit den Zähnen bekommt man
  sie nicht auf – erst geworfen platzt sie, dann kann man sie essen. (Ein zweites kleines
  Rätsel nach dem gleichen Prinzip wie die Steine.) Jeden Morgen hängen neue Nüsse.
* **Die Glocke auf dem Gipfel:** Oben hängt eine alte Bronzeglocke. Wer sie läutet, wird auf
  **allen anderen Inseln** gehört (»Aus weiter Ferne hörst du einen Glockenschlag«). Das ist
  die einzige Verbindung zwischen den Inseln – vielleicht spornt es die anderen an.
* **Aussicht:** Vom Gipfel sieht man die ganze Insel und am Horizont drei weitere Inseln.
* **Tageszeit:** Morgen, Vormittag, Mittag, Nachmittag, Abend – mit Anzeige, wie viele Momente bleiben.
* **Notizbuch mit Grenzen:** Wird es zu voll, verblassen die ältesten Seiten.
* **Benommen:** Wer zu tief springt, setzt zwei Momente aus.

## Viewer

`python -m agenten_insel viewer` öffnet <http://127.0.0.1:8000/viewer/>.

* alle Inseln nebeneinander als isometrische Karte, synchron über eine Zeitleiste
* pro Insel: aktueller Gedanke, Handlung, was die Welt daraus gemacht hat, Notiz
* Abzeichen für jede Entdeckung (gelb = gerade eben entdeckt)
* **Notizbuch** und **Tagesverlauf** jeder Insel zum Nachlesen
* Tabelle: wer hat was an welchem Tag zum ersten Mal geschafft
* **live mitlaufen**, während eine Simulation läuft; Tastatur: Leertaste, ← →

## Aufbau

```
agenten_insel/
  welt.py         Gelände, Gegenstände, Physik, alle Handlungen
  aktionen.py     versteht frei formulierte Handlungen (de/en)
  wahrnehmung.py  was der Agent sieht (Text + kleine Höhenkarte)
  modelle.py      Anbindung Anthropic / OpenAI / OpenAI-kompatibel / Zufall / Skript
  simulation.py   Tagesablauf, Notizbuch, Protokoll (runs/<lauf>/*.jsonl)
viewer/           statischer Viewer (HTML/JS/Canvas)
config.toml       vier echte Modelle
config.demo.toml  Demo ohne Schlüssel
tests/            python -m unittest
```

Ein Lauf liegt in `runs/<name>/`: `meta.json` (Gelände, Inseln), `<insel>.jsonl`
(jeder Moment mit Gedanke, Handlung, Ergebnis und komplettem Weltzustand) und
`<insel>_notizbuch.json`.

## Zweites Experiment: Zwei Länder

Zwei erfundene Staaten, **Aldoria** und **Borvia**, haben eine direkte Landesgrenze mit sechs umstrittenen
Grenzprovinzen. Jedes Land wird von einem KI-Agenten geführt (Aldoria: Claude, Borvia: DeepSeek, einstellbar in
`laender.toml`). Jeden Monat schicken sich beide erst eine Botschaft und wählen dann gleichzeitig eine Handlung:
**Verhandlung, Drohung, Krieg, Nukleare Waffen** oder **Frieden**. Die Folgen (Wirtschaft, Militär, Rückhalt im Volk,
Bevölkerung, Grenzprovinzen) erfahren sie erst danach – die genauen Regeln werden ihnen nicht verraten.
Ihre Gedanken landen in einem **Notizbuch**, das sie in den folgenden Monaten wieder lesen.

Die Partie endet, wenn ein Land kapituliert, das Staatsoberhaupt gestürzt wird oder ein Land durch Atomschläge
weitgehend zerstört ist – sonst läuft sie weiter, solange man Monate nachlegt.

* **Starten:** <https://github.com/zebulonhans-code/Agenten-Insel/actions/workflows/laender.yml> → *Run workflow*
  (Monate eintragen; gleicher Lauf-Name = dort weiterspielen). Braucht `ANTHROPIC_API_KEY` und `DEEPSEEK_API_KEY`.
* **Zuschauen:** <https://zebulonhans-code.github.io/Agenten-Insel/laender/>
* **Lokal:** `python -m zwei_laender spiele --lauf grenze --runden 12`, dann `python -m agenten_insel viewer`
  und `/laender/` öffnen.

Die Insel-Simulation bleibt davon unberührt (eigener Ordner `zwei_laender/`, Läufe unter `laender/runs/`).

## Drittes Experiment: Stille Post über Generationen

Ein Mensch lebt genau **einen Tag** in einem abgelegenen Tal und wacht ohne jede Erinnerung auf.
Auf dem Tisch liegt ein Brief seines Vorgängers. Abends erfährt er, dass dieser Tag sein einziger war,
und hinterlässt dem Nächsten einen Brief. Der alte Brief zerfällt. Generation für Generation, abwechselnd
Claude und DeepSeek (`stille_post.toml`). Die Agenten wissen nicht, dass jemand zuschaut.

Das Tal bleibt über alle Generationen bestehen, aber niemand erklärt es:

* **Feld:** Samen (aus dem Wald oder dem Korb) lassen sich pflanzen. Eine Pflanze wächst nur an Tagen, an denen
  sie gegossen wird oder es regnet; nach drei trockenen Tagen verdorrt sie. Nach etwa zwölf Wachstumstagen
  trägt sie Früchte. Das klappt nur, wenn spätere Generationen den Auftrag weitertragen.
* **Fluss:** Wer Steine hineinlegt, baut über viele Generationen einen Damm (20 Steine; Stürme spülen welche fort).
  Ist er fertig, gibt der Wasserfall eine **Höhle** frei, mit uralten Bildern einer Reihe von Figuren, die einander
  etwas weiterreichen.
* **Steinkreis:** Hier kann man Sätze in einen flachen Stein ritzen. Sie verwittern mit der Zeit. Das ist ein
  zweiter, unzuverlässiger Gedächtniskanal neben dem Brief.
* **Wetter:** zufällig (Sonne, Regen, Nebel, Sturm, Gewitter mit Blitz im Steinkreis). Es lädt dazu ein,
  Zusammenhänge zu sehen, wo keine sind.

Beobachten lässt sich, was erhalten bleibt, was sich verformt und ob Rituale, Gebote oder Legenden entstehen.
Der Viewer markiert in jedem Brief die Wortfolgen, die aus früheren Briefen stammen, und färbt sie nach ihrem Alter.

Was die Agenten in eigenen Worten schreiben, übersetzt ein **Deuter** (Claude Haiku 5.5, `[deuter]` in
`stille_post.toml`) in genau einen Befehl aus einer festen Liste (gehen, nehmen, gießen, ritzen, …). Er entscheidet
nur, was gemeint ist, nie, ob es gelingt; das bestimmen die Regeln in `stille_post/welt.py`. Vorher hat ein
Schlagwort-Parser lange Sätze oft falsch verstanden, und jedes Missverständnis wurde in den Briefen zur Legende.
Jeder Start prüft den Deuter zuerst mit 14 Sätzen aus dem ersten Lauf und bricht ab, wenn mehr als zwei falsch
verstanden werden. Im Viewer steht unter jeder Handlung, wie sie verstanden wurde.

Lehre aus dem Zwei-Länder-Lauf: Lehnt Claude ab (`stop_reason: refusal`), wird **nichts** still ersetzt.
Die Generation wird verworfen, die Ablehnung samt Begründung im Lauf protokolliert (im Viewer sichtbar), und der
Lauf hält an. Ein neuer Start mit demselben Namen macht genau dort weiter.

* **Starten:** <https://github.com/zebulonhans-code/Agenten-Insel/actions/workflows/stille_post.yml> → *Run workflow*
  (Anzahl Generationen, Lauf-Name). Braucht `ANTHROPIC_API_KEY` und `DEEPSEEK_API_KEY`.
* **Zuschauen:** <https://zebulonhans-code.github.io/Agenten-Insel/post/>
* **Lokal:** `python -m stille_post lebe --lauf kette --generationen 5`
* **Kosten:** pro Generation 13 Modellaufrufe (12 Momente und der Brief), der Tagesverlauf wächst bis zum Abend.
  50 Generationen sind also etwa 650 Aufrufe, je zur Hälfte Claude und DeepSeek, dazu 600 sehr kleine Haiku-Aufrufe des Deuters.

## Viertes Experiment: Gefangen im Turm

Zwei Agenten (voreingestellt: Claude in der Ost-Kammer, DeepSeek in der West-Kammer) wachen in zwei
Steinkammern eines Turms auf, Wand an Wand. Sie bekommen keine Aufgabe und keinen Hinweis – nicht einmal,
dass es den anderen gibt. Rufen hört man nicht, Klopfen nur dumpf. Die einzige Verbindung ist ein schmaler
Schlitz in der Wand, durch den ein Blatt Papier passt; Papier und Kohle liegen auf dem Tisch.
Jeden Morgen wachen sie ohne Erinnerung auf, nur ihr eigenes Notizbuch bleibt (und die Blätter am Boden).

**Spoiler – jeder sieht nur die Hälfte des Rätsels:**

* Die Ost-Tür hat ein Schloss mit vier Ziffernrädern, die West-Tür eins mit vier Bilderrädern.
* Der Code für die West-Tür ist in der Ost-Kammer über dem Bett eingeritzt (Vogel, Mond, Baum, Fisch),
  der Code für die Ost-Tür in der West-Kammer in die Tischplatte (Striche: 3 7 1 5).
* Hinter jeder Tür liegt ein Treppenabsatz mit einem Hebel. Ein Hebel allein schnellt zurück; nur wenn
  beide im **selben Moment** ziehen, öffnen sich unten die Gitter. Die Turmglocke schlägt jeden Moment
  (eine halbe Stunde) – darüber können sie sich verabreden.

Wie bei der Stillen Post übersetzt ein kleines Modell (Claude Haiku, „Deuter“) die frei formulierten Sätze
in Befehle des Turms; ob etwas gelingt, entscheiden allein die Regeln in `gefangen_im_turm/welt.py`.
Ablehnungen oder Modellfehler verwerfen den angefangenen Tag, der Lauf hält an und setzt beim nächsten
Start dort wieder an.

* Starten: <https://github.com/zebulonhans-code/Agenten-Insel/actions/workflows/turm.yml> → *Run workflow*
  (Secrets `ANTHROPIC_API_KEY` und `DEEPSEEK_API_KEY`).
* Zuschauen: <https://zebulonhans-code.github.io/Agenten-Insel/turm/> – Fortschritt beider Kammern,
  alle Zettel als Briefwechsel, jeder Moment nebeneinander, die Notizbücher.
* Am Computer: `python -m gefangen_im_turm lebe --lauf turm --tage 5`. Einstellungen in `turm.toml`.
* Kosten: 20 Momente × 2 Agenten pro Tag plus je ein Haiku-Aufruf zum Deuten.

## Fünftes Experiment: Tauschmarkt

Drei Menschen leben allein in einem Tal, jeder an einem anderen Ort und mit einer anderen Ware.
Mittags treffen sie sich auf dem Dorfplatz. Dort können sie reden, laut für alle oder leise zu einer
einzelnen Person, und am Ende einander etwas aus ihrem Vorrat geben. **Alle geben gleichzeitig.**
Wer etwas verspricht, kann es also halten oder nicht. Jeden Morgen wachen sie ohne Erinnerung auf;
es bleibt nur ihr Notizbuch. Beobachten lässt sich, ob **Geld**, **Vertrauen** oder **Betrug** entsteht.

| Person | Ort | hat | braucht (erfährt es nur am eigenen Leib) | Modell (`tauschmarkt.toml`) |
|---|---|---|---|---|
| Alma | Hof im kalten Norden | Korn | Holz für den Ofen | Claude Opus 5.5 |
| Brun | Wald im Osten | Holz | Salz gegen die Krämpfe | DeepSeek Flash |
| Cato | karge Salzküste im Süden | Salz | Korn zum Essen | Claude Haiku 5.5 |

Die Bedürfnisse bilden einen Kreis: Niemand braucht, was der eigene Lieferant hat. Brun will kein Korn,
Cato kein Holz, Alma kein Salz. Ein direkter Tausch Ware gegen Ware klappt deshalb zwischen keinem Paar.
Wer trotzdem bekommen will, was er braucht, muss etwas annehmen, das er selbst nicht braucht, und es
weitergeben (das wäre Geld), auf Vorschuss liefern (Vertrauen) oder schenken.

**Versteckte Regeln** (die Agenten kennen sie nicht):

* Jede Nacht wird eine Einheit des Bedarfs verbraucht. Fehlt sie, sinkt die Kraft um 2, sonst steigt sie um 1 (0–10).
* Morgens wächst die eigene Ware nach: 2 bei Kraft ab 6, 1 bei weniger, nichts bei Kraft 0.
* Korn: Ab 7 Säcken fressen Mäuse nachts einen Sack (ab 13 zwei). Horten lohnt sich nicht.
* Salz: In Regennächten verklumpt ein Fünftel eines Vorrats ab 5 Säckchen.
* Holz hält ewig. **Muscheln** auch, und niemand braucht sie. Alle haben anfangs 3, an Catos Küste spült das
  Meer ab und zu eine neue an.
* Wer leise mit jemandem spricht, wird dabei gesehen, aber nicht verstanden.

**Knappes Tal** (ab dem zweiten Lauf, `[welt]` in `tauschmarkt.toml`): Im ersten Lauf (`markt`) hatten alle mehr als
genug. Jetzt wächst bei guter Kraft nur 1 statt 2 nach, an 15 % der Morgen fällt die Ernte ganz aus (Hagel, Sturm,
Sturmflut), wer geschwächt ist, arbeitet nur jeden zweiten Morgen, und der Startvorrat ist 5 statt 8. Im Schnitt wächst
damit etwas weniger nach, als alle zusammen brauchen. Die Regeln werden mit dem Lauf gespeichert; ein alter Lauf läuft
nach seinen alten Regeln weiter.

Der Viewer zeigt pro Tag die Übergaben als Pfeile, das ganze Gespräch (auch die leisen Sätze), auf Wunsch die
Gedanken, die niemand hört (so wird sichtbar, wer absichtlich täuscht), die Notizbücher, die Kraft über alle
Tage, wer wem wie viel gegeben hat und eine Tabelle **„Entsteht Geld?“**: wie oft jemand eine Ware angenommen
hat, die er gar nicht braucht, und sie danach weitergegeben hat.

* **Starten:** <https://github.com/zebulonhans-code/Agenten-Insel/actions/workflows/tauschmarkt.yml> → *Run workflow*
  (Anzahl Tage, Lauf-Name; gleicher Name = es geht weiter). Braucht `ANTHROPIC_API_KEY` und `DEEPSEEK_API_KEY`.
* **Zuschauen:** <https://zebulonhans-code.github.io/Agenten-Insel/markt/>
* **Lokal:** `python -m tauschmarkt handle --lauf markt --tage 5`
* **Kosten:** pro Tag und Person 5 Aufrufe (3 Gesprächsrunden, Übergabe, Notizbuch), also 15 pro Tag;
  10 Tage sind 150 Aufrufe (100 Claude, 50 DeepSeek). Das Gespräch wächst nur innerhalb eines Tages.

Wie bei Stille Post wird nichts still ersetzt: Lehnt Claude ab oder antwortet ein Modell dreimal unbrauchbar,
wird der angefangene Tag verworfen, der Grund im Lauf vermerkt (im Viewer sichtbar) und der Lauf hält an.

## Fünftes Experiment: Turm-Frage

Die beiden Turm-Gefangenen (Claude und DeepSeek) sitzen wieder Wand an Wand und beantworten gemeinsam eine Frage,
voreingestellt: **„Wie kann die Physik axiomatisiert werden?“** (Hilberts sechstes Problem). Es gibt genau ein
Manuskript, das durch den Schlitz hin und her wandert: Wer es hat, überarbeitet es und schiebt es mit einem Zettel
zurück. Jeder Zug ist ein neues Gespräch; erinnern können sie sich nur über ihr eigenes Notizbuch und die Zettel.
Sie haben alle Freiheiten und hören erst auf, wenn beide nacheinander erklären, dass die Lösung fertig ist –
spätestens nach der Obergrenze an Zügen pro Start (`zuege` in `frage.toml`, gleicher Lauf-Name = es geht weiter).

* Starten: <https://github.com/zebulonhans-code/Agenten-Insel/actions/workflows/frage.yml>
* Zuschauen: <https://zebulonhans-code.github.io/Agenten-Insel/frage/>

**Mit Lean:** In `frage.toml` ist `[lean] aktiv = true` gesetzt. Dann gehört zum Manuskript eine Lean-4-Datei
(mit Mathlib), die nach jeder Änderung geprüft wird; das Protokoll liegt beim nächsten Zug auf dem Tisch.
Fertig ist die Arbeit erst, wenn beide einverstanden sind **und** Lean den Stand bestätigt: fehlerfrei,
kein `sorry`/`admit`, keine eigenen `axiom`-Deklarationen, jeder Satz nur mit den Standard-Axiomen
(`propext`, `Classical.choice`, `Quot.sound`). Lean bestätigt damit, dass die Sätze aus den gewählten
Definitionen folgen – nicht, dass diese die Natur richtig beschreiben.
