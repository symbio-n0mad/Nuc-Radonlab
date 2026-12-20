# radonlab: Projektplan

Arbeitstitel `radonlab`. Der Name `radoneye` ist schon durch das Bluetooth-Modul belegt.

Stand: 2026-11-28. E0 bis E9 sind fertig. Offen sind der Test am echten Gerät (E7, Prüfliste in Abschnitt 8) und ein Test unter Windows.

## 1. Was die Sichtung ergeben hat

### Deine Daten

- `messwerte_buero.txt`: 5944 Stundenwerte in Bq/m³, Gerät RD200, S/N 0489.
  Mit dem Meas-End aus dem Header läuft die Messung vom 22.11.2024 bis 28.7.2025.
- Sie läuft über die Zeitumstellung vom 30.3.2025 hinweg. Darum rechnet das Programm
  intern in UTC. Tagesprofile werden in Ortszeit gebildet, sonst wären die Monate vor
  und nach der Umstellung um eine Stunde versetzt.
- Der Wochenverlauf ist bereits klar sichtbar: Mo 150, Di 137, Mi 136, Do 143, Fr 146,
  Sa 162, So 169 Bq/m³ (nach Intervallmitte; die erste Fassung 152 … 169 zählte nach Stempel).
  Das Büro reichert also am Wochenende an.
- Der mittlere Tagesverlauf ist fast flach (143–157 Bq/m³). Das täuscht (Prüfung 19.12.): Die
  Tageslinie liegt bei 23,91 h statt 24 h und wandert in 28 Tagen um 2,5 h; über die ganze
  Messung gemittelt verwischt sie. Je Monat ist sie 3–28 Bq/m³ stark. Die Monate schwanken
  stark: April 184, Juni 76 Bq/m³.
- Das Rauschen der Stundenwerte liegt bei etwa 14 Bq/m³ um 100 und 19 Bq/m³ um 200.
  Reine Zählstatistik erklärt etwa 11 bzw. 16 Bq/m³, bei rund 0,5 Impulsen/min pro pCi/L.
  Diese Empfindlichkeit stammt aus meiner Erinnerung an das Datenblatt, passt aber zu
  deinen Status-Dumps (9/7 Impulse bei 71–84 Bq/m³). Sie muss noch belegt werden.
- Mehr als 3 gleiche Werte in Folge kommen nicht vor. Eine Sättigung lässt sich also
  gut erkennen: ein langes, rauschfreies Plateau am oberen Ende. Eine Sättigung enthält
  diese Datei selbst nicht.
- Der Sprung von 123 auf 434 Bq/m³ in einer Stunde (30.4.2025) zeigt: Die „steilste
  Steigung“ braucht ein einstellbares Glättungsfenster, sonst gewinnt immer ein Ausreißer.
- `messwerte_urlaub.txt` enthält keine Messwerte (der Export ging schief). Der Parser
  gibt dafür eine klare Meldung aus, statt eine leere Kurve zu laden.

### Das Modul `radoneye` (Version 3.0.0)

- Es kann: `discover`, `status`, `history`, `beep`, `set_alarm`, `set_unit`.
  **Mehr Einstellungen gibt es nicht.** Daten löschen, Messung starten/stoppen und die
  Geräteuhr stellen sind nicht möglich.
- Die Historie enthält **keine Zeitstempel**. Die Zeitachse entsteht also immer erst im
  Programm.
- `history_read_timeout` steht auf 60 s. Das setzen wir für lange Messungen höher.
- `status()` liefert alle 10 Minuten neue Werte und die Rohimpulse. Damit ist eine
  Live-Aufzeichnung feiner als die Stundenwerte der Historie.
- Für RD200 skaliert das Modul die Historie mit einem „experimentell gefundenen“ Faktor
  2,7. Das muss am echten Gerät gegen einen offiziellen Export geprüft werden.
- In deinen Dumps passen Status (Laufzeit 12 h 50 min, Peak 118) und Historie (481 Werte,
  Maximum 241) nicht zusammen. Vermutlich stammen sie aus verschiedenen Sitzungen. Solange
  das ungeklärt ist, gilt „Start = jetzt − Laufzeit“ nur als Vorschlag, nicht als Automatik.

### Das Paper

Es ist eine Übersichtsarbeit über Raummodelle. Verwendbar sind die Massenbilanz, die
Begriffe Quelle/Entry Rate und ein paar Warnungen. **Eine Formel für die Gefäßdichtigkeit
steht nicht darin.** Die leite ich aus der Massenbilanz und dem Fickschen Gesetz her und
dokumentiere das als eigene Herleitung.

- Die stationäre Formel im Paper (Bildunterschrift Fig. 13) lautet
  C = (E + λ*·V·C_o)/(λ_Rn + λ*). Das stimmt von den Einheiten nicht, wenn E in Bq/h
  angegeben ist: Im Nenner fehlt V. Die Fassung mit S/V in deiner Perplexity-Zusammenfassung
  ist richtig, und die verwenden wir.
- Halbwertszeit laut Paper: 3,8235 d, also λ_Rn = 0,00755 h⁻¹.
- Warnung des Papers: E ist im Raum nicht konstant, ein Stillstand wird selten erreicht.
  Schwankungen allein der Lüftung zuzuschreiben, ist eine häufige Vereinfachung. Das
  Programm zeigt Raum-Ergebnisse deshalb als Schätzwerte mit genannten Annahmen.
- Das Potenzgesetz E = αΔP^β lohnt sich erst mit gemessenem Differenzdruck, also später.

### Dein Skript `plotRDE.py`

Es wird nicht weiterentwickelt, bleibt aber als Referenz liegen. Ein Fehler betrifft
vielleicht schon erzeugte Plots: Bei Angabe eines Endes rechnet `calculate_date(...,
len(results))` mit der Anzahl der Dateien statt der Messwerte. Die Zeitachse ist dann
fast um die ganze Messdauer verschoben. Außerdem ist `elif "png" or "pdf" in args.format`
immer wahr. Falls du mit `-e` Plots erzeugt hast, prüfe die bitte.

### Neue Daten und Messergebnisse

**HWZ-hermetisch-Fass.txt** (5-L-Gefäß, 1170 Stundenwerte)

- Das Gerät begrenzt bei **3696 Bq/m³** (99,9 pCi/L). Der Wert flackert am Ende des Plateaus:
  3696, 3591, 3696, 3478, 3696, dann frei.
- Fit mit freiem Offset: **scheinbare Halbwertszeit 78–80 h** statt 91,8 h, Offset 29–34 Bq/m³.
  Die Fitfehler von ±0,2 h sind zu optimistisch; die Fensterwahl verschiebt um rund ±2 h.
  (Stand 19.12.: ± 0,32 h stat. mit Korrelationsfaktor 1,24, ± 0,62 h Fenster.)
- Daraus folgt $\lambda_L \approx 0{,}0013\ \mathrm{h^{-1}}$, also $T_{leck} \approx 520$ h. Etwa 15 %
  des Verlusts gehen über das Leck. Das „hermetische“ Gefäß ist also messbar undicht.
- Mit Offset 0 kämen 87–270 h heraus, je nach Fitstart. Der Offset muss also in den Fit.
- $A/L_{eff} \approx 0{,}17$ mm. Das entspricht keinem großen Loch; auch Permeation durch
  Wand oder Dichtung kommt infrage, das Modell trennt das nicht.
- Rückextrapolation, falls seit Beginn reiner Abfall vorlag: Start bei rund 16 000 Bq/m³.
- Die Quelle wurde vor der Messung entfernt, sie war nach deiner Erinnerung ohne Thoron.
- Aus dem Kopf „14 Uhr gestartet, gespeichert am 23.9.2021“ folgt der Start 5.8.2021 14:00,
  sofern am Tag des Messendes gespeichert wurde.

**HWZ2.txt** hat einen Exportschaden und wird nicht verwendet.

**Gerätewissen aus diesen Daten**

- Rauschen über 25–3400 Bq/m³: Es wächst mit $\sqrt{C}$, die wirksame Empfindlichkeit liegt bei
  rund **0,35 Impulsen/min je pCi/L** (0,29–0,42), nicht bei 0,5. Sie gilt für die Unsicherheit.
  Die Umrechnung der Impulse in Bq/m³ ist eine andere Zahl: 0,58, gemessen am Gerät am
  17./18.12.2026 (Abschnitt 8). Die Werte streuen stärker, als die Zählung allein erklärt.
- Die Residuen aufeinanderfolgender Stunden sind unkorreliert (0,01). Die Stundenwerte sind also
  unabhängige Messungen. Korrektur 19.12.: Im automatischen Fenster (181–891 h) ist die
  Autokorrelation 0,12 (erst ab 300 h etwa 0,04); der Fit vergrößert die Fehler darum um 1,24. Das Gerät bildet sie als Stundenmittel über nicht überlappende Stunden;
  nur der angezeigte 10-Minuten-Wert ist ein gleitendes Mittel. Das vereinfacht die Fit-Statistik.

**example-urlaub-gl.txt** sind die fehlenden Urlaubsdaten (143 Werte). Sie klären zwei Punkte
der Prüfliste:

- Modul-Historie und Export stimmen bis auf Rundung überein (höchstens 1 Bq/m³ Differenz).
  Der Faktor 2,7 ist also in Ordnung.
- Zwischen Start und Ende liegen 144,5 h, aber nur 143 Werte. Der erste Wert kommt also
  rund 1,5 h nach dem Start. Das Ende ist darum der verlässlichere Zeitanker.
  Korrektur 19.12.: Am Gerät endet der erste Wert genau 1 h nach dem Start. Das notierte Ende ist
  die Auslesezeit; die 1,5 h sind 29 min angefangene Stunde plus ein fehlender Wert. radonlab
  setzt das Ende darum auf Start + volle Stunden (18:15 statt 18:44).

**example_dualbuero.txt** enthält dieselben Werte wie `messwerte_buero.txt`, nur ohne Meas-End.

**sensordata.TXT**: 23 302 Zeilen mit Temperatur, Druck (Pa), Feuchte und VOC (Ohm), **ohne
Zeitstempel und ohne Angabe des Abstands**. Bei 1 s wären das 6,5 h, bei 1 min 16 Tage. Der
VOC-Wert läuft in den ersten Zeilen von 8 kΩ hoch (Aufwärmphase). Die Feuchte klebt in 1724
Zeilen (7,4 %) bei 100 %. Sie braucht also wie Radon eine Sättigungsmarke.

## 2. Festgelegte Entscheidungen

| Thema | Entscheidung |
|---|---|
| Betriebssystem | Linux und Windows. Windows-Tests machst du, hier gibt es kein Windows. |
| Sprache | Oberfläche **Englisch als Standard**, Deutsch umschaltbar (seit 2026-11-30, TOOL-SPEC 0.2; vorher Deutsch als Standard), Doku deutsch (bestätigt 2026-11-30), Code und Bezeichner englisch |
| Gefäß-Experiment | Beide Fälle: Quelle entfernt und Quelle bleibt drin |
| Oberfläche | PySide6 mit pyqtgraph: flüssig auch bei Millionen Sekundenwerten, gut mit Maus bedienbar |
| Export/CLI | matplotlib, liefert druckfähige PDF/SVG/PNG ohne laufende Oberfläche |
| Rechnen | numpy, pandas, scipy |
| Sitzungsdatei | `.rdeproj`: ZIP mit lesbarem JSON und CSV-Daten |
| Bluetooth | Eigener Hintergrund-Thread mit asyncio, Geräte werden nacheinander abgefragt |
| Doku | Sphinx mit MathJax (lokal mitgeliefert, offline lesbar), autodoc und Code-Links |
| Auslieferung | Quellcode/Wheel; dazu Programmpaket ohne Python (AppImage/Windows, E10) als Komfort für die eigenen Systeme, unsigniert, kein Verteilungsziel; NucOffice optional |
| Einheiten | Intern Bq/m³, Anzeige wahlweise pCi/L. Faktor: 1 pCi/L = 37 Bq/m³ (Pikocurie, nicht Mikrocurie) |

Annahmen, die du jederzeit ändern kannst:

- Der i-te Wert gilt für die Stunde, die zu seinem Zeitstempel *endet*. Das wird am Gerät
  geprüft und ist einstellbar.
- „Spektren“ bedeutet in deiner Beschreibung die Messverläufe.
- Dein Satz „Der Plot soll interaktiv sein, also der Graph mit Maus“ bricht ab. Ich plane
  Zoomen, Verschieben, Werte ablesen, Bereiche markieren und Fitfenster ziehen. Falls noch
  etwas gemeint war, sag es mir bitte.

## 3. Aufbau

```
src/radonlab/
  core/      Datenmodell, Einheiten, Zeitachse, Flags (ohne Oberfläche)
  io/        Parser (FTLAB, Modul-JSON, CSV), Sitzungsdatei, Export
  analysis/  Kennzahlen, Faltung, Sättigung, Korrelation, Ereignisse
  physics/   Box-Modell, Fits, Leck, Kalibrierung
  plotting/  PlotSpec plus Ausgabe für matplotlib und pyqtgraph
  device/    Geräteschnittstelle, echtes Gerät, Simulator
  cli/       Kommandozeile
  gui/       Oberfläche
tests/  docs/
```

Vier Regeln tragen das Projekt:

1. **Jede Auswertung ist eine GUI-freie Funktion.** So bekommt die CLI alles fast umsonst,
   und alles ist testbar.
2. **Rohdaten bleiben unverändert.** Ausschlüsse und Sättigungsmarken sind Flags, jede
   Auswertung speichert ihre Parameter. Dadurch ist eine Sitzung nachvollziehbar.
3. **Eine Plotbeschreibung, zwei Ausgaben.** Eine Auswertung liefert eine `PlotSpec`;
   Bildschirm und PDF zeigen dasselbe.
4. **Eine Faltungs-Funktion statt vieler Sonderfälle.** `fold(serie, position,
   gruppierung)` kombiniert frei, *wo im Zyklus* ein Wert liegt und *wonach* getrennt wird
   (siehe E2). Tagesverlauf, Wochenverlauf und dein 10-Tage-Rhythmus sind nur Einstellungen.

## 4. Physik

### Ein Modell für Raum und Gefäß

$$\frac{dC}{dt} = \frac{E}{V} + \lambda_v C_o - (\lambda_v + \lambda_{Rn})\,C$$

Für konstante Parameter ist die Lösung:

$$C(t) = C_\infty + (C_0 - C_\infty)\,e^{-\lambda_{eff} t},\quad
\lambda_{eff} = \lambda_v + \lambda_{Rn},\quad
C_\infty = \frac{E/V + \lambda_v C_o}{\lambda_{eff}}$$

Abfall und Anstieg sind **dieselbe Gleichung** mit anderem Vorzeichen von $C_0 - C_\infty$.
Darum deckt ein Fit beide Fälle des Gefäß-Experiments ab:

- **Quelle entfernt:** $E = 0$, $C_\infty \approx C_o$ (Raumluft) oder fest $C_\infty = 0$.
- **Quelle bleibt drin:** Der Anstieg liefert $\lambda_{eff}$ und $C_\infty$, daraus
  $E/V = \lambda_{eff} C_\infty - \lambda_v C_o$.

### Vom Fit zur Dichtigkeit

1. Scheinbare Halbwertszeit: $T_{app} = \ln 2 / \lambda_{eff}$
2. Leckrate: $\lambda_L = \ln 2/T_{app} - \lambda_{Rn}$, dazu als $T_{leck}$ ausgedrückt
3. Leckfluss: $Q = \lambda_L V$, mit $V$ als freiem Gasvolumen (Gefäß minus Gerät)
4. Über Fick: $Q = D\,A/L_{eff}$, also $A/L_{eff} = \lambda_L V / D$ mit
   $D \approx 1{,}1\cdot10^{-5}\ \mathrm{m^2/s}$ für Radon in Luft
5. Für ein rundes Loch gilt $L_{eff} = L + \pi r/2$ (Randkorrektur)

Beispiel: Ein 1-mm-Loch in 3 mm Wand an 1 L Gasvolumen ergibt $\lambda_L \approx 0{,}008\ \mathrm{h^{-1}}$.
Die scheinbare Halbwertszeit fällt von 3,8 d auf etwa 1,8 d. Die Methode ist also sehr
empfindlich. Die Diffusionslänge in Luft beträgt etwa 2,3 m, der Zerfall im Leckkanal ist
bei kleinen Gefäßen also vernachlässigbar.

**Kalibrierkurve:** Eine Reihe mit bekannten Lecks ergibt $\lambda_L$ über $A/L_{eff}$ mit
Geradenfit und Konfidenzband. Die Steigung sollte nahe $D/V$ liegen. Ein unbekanntes Gefäß
wird dann mit Unsicherheit einsortiert.

### Was einen Fit sonst verfälschen würde

- **Sättigung:** Plateau automatisch erkennen und ausschließen, dazu eine Randzone danach,
  weil das Gerät nahe der Sättigung vermutlich schon nicht mehr linear ist.
- **Einschwingen:** Die ersten rund 3 h nach dem Befüllen ausschließen (Folgeprodukte).
- **Gewichtung:** Die Varianz wächst mit C, nötig ist also ein gewichteter Fit.
- **Hintergrund:** Der Offset ist bei einem Leck die Raumluft, nicht null. Mit einem
  **zweiten RadonEYE im Raum** kann der echte Verlauf $C_o(t)$ ins Modell.
- **Fitfenster:** Eine Stabilitätskurve zeigt $T_{app}$ über dem Fitbeginn, damit das Ergebnis
  nicht an der Fensterwahl hängt.
- **Modellvergleich:** Einfach-Exponential gegen Variante mit Offset oder Doppel-Exponential
  per AIC. Das zeigt Wandeffekte, Adsorption oder Thoron.
- **Druck und Temperatur:** Steigt der Außendruck, wird über ein Leck verdünnt. Bei 10 hPa/Tag
  sind das rund 5 % von $\lambda_{Rn}$, also nicht vernachlässigbar. Mit deinen Sensordaten
  lässt sich das herausrechnen.

### Thoron: drei Quellenarten

Thoron selbst zerfällt in 55,6 s und folgt dem Gerät nur, solange die Quelle da ist. Für den
Abfall zählt vor allem sein Folgeprodukt Pb-212 mit rund 10,6 h Halbwertszeit. Das sieht aus
wie eine schnelle Komponente am Anfang und würde ein Leck vortäuschen. Darum wählt man pro
Experiment eine Quellenart:

| Quellenart | Quelle entfernt | Quelle bleibt drin |
|---|---|---|
| **Ohne Thoron** | Modell wie oben | Modell wie oben |
| **Anteil unbekannt** | Zusatzterm $a\,e^{-\lambda_{Pb} t}$ mit freiem $a$ | Freier konstanter Anteil. $\lambda_{eff}$ bleibt bestimmbar, $E/V$ wird zur Obergrenze |
| **Anteil bekannt** | Zusatzterm mit festem $a$ aus dem Anteil | Bekannter Anteil wird abgezogen |

Wie stark das RD200 auf Thoron und seine Folgeprodukte anspricht, ist noch offen. Der bekannte
Anteil ist deshalb als *gemessener Anteil am Gerätesignal* definiert. Die Pb-212-Halbwertszeit
wird beim Umsetzen noch belegt.

### Aus dem BfS-Bericht

Der Bericht „Untersuchung des Einflusses baulicher Energiesparmaßnahmen auf die
Radonkonzentration in Innenräumen“ nutzt dasselbe Ein-Raum-Modell. Seine Formeln 1, 5 und 6
stimmen mit Abschnitt 4 überein. Dort ist $Q$ auf das Volumen bezogen ($Q = E/V$), $k$ ist unser
$\lambda_v$. Formel 10 habe ich nachgerechnet, sie stimmt ebenfalls. Neu und nützlich:

| Formel im Bericht | Inhalt | Nutzen für uns |
|---|---|---|
| 3 | $k(n) = \dfrac{\Delta c/\Delta t - Q + \lambda c_n}{c_a - c_n}$ | Luftwechsel **als Zeitreihe** bei bekanntem $Q$. Raum: Lüftungsverhalten. Gefäß: zeigt, ob das Leck konstant ist |
| 10 | $Q$ aus zwei Konzentrationen, $k$, $t$ | Quellstärke ohne Fit, auch für kurze Abschnitte |
| 12, 13 | Volumengewichtete Mittel über Räume | Mehrere RadonEYEs ergeben ein Gebäude-Mittel |
| 7, 8 | $k = \dot V/V$, $Q = k\,c$ | Quellstärke bei bekanntem Volumenstrom, auch für ein Gefäß mit Pumpe |
| 4 | $k = e \cdot n_{50}$ | Jahresmittel des Luftwechsels, falls ein Blower-Door-Wert vorliegt |
| 9 | Fehlerfortpflanzung aus Volumenstrom und Konzentration | Muster für die Unsicherheit; Gerätefehler 7 % gilt für deren Monitor, nicht fürs RD200 |

Methodik aus dem Bericht, die wir übernehmen:

- **Filtern vor Differenzen:** Formel 3 ist sehr rauschempfindlich und braucht einen Tiefpass
  (Bericht: Fensterfunktion im Frequenzraum). Die Filterbreite wird angezeigt und ist einstellbar.
- **Zerlegung in Trend, Tagesgang und Rest**, wie im Bericht mit R.
- **Korrelation:** Rohdaten und Tagesmittel vergleichen, nicht die Tagesgänge. Zwei Größen mit
  Tagesgang korrelieren sonst immer. Zeitversatz zeigen, der Bericht fand bis zu 1 Tag.
- **Temperaturdifferenz innen/außen** als eigene Größe (Kamineffekt), passt zu den DWD-Daten.
- **Phasenversatz zwischen Räumen** als Hinweis auf den Ausbreitungsweg, ab rund 1 h erkennbar.
- **CO₂-Abfall** als zweite Luftwechsel-Methode, sobald ein CO₂-Sensor dazukommt.

Der Unterdruck-Teil (Extrapolation auf 2,5 Pa) lohnt erst mit Blower-Door-Daten und wird
nicht eingeplant.

### Raum

- Anstieg nach dem Schließen: Luftwechsel $\lambda_v$ im Ruhezustand und Quellterm $E/V$.
  Das ist die belastbarste Größe.
- Lüftungsereignisse automatisch erkennen, zählen und auswerten: Häufigkeit, Tiefe,
  Erholungszeit, typische Uhrzeit.
- Quellterm als Zeitreihe: $E(t)/V \approx \Delta C/\Delta t + (\lambda_v + \lambda_{Rn})C - \lambda_v C_o$.
- Grenze: Stundenwerte lösen eine 10-minütige Stoßlüftung nicht auf. Der Abfall liefert
  dann nur eine **Untergrenze** für den Luftwechsel. Dafür ist die Live-Aufzeichnung gut.
- Was-wäre-wenn-Rechner: Wirkung einer Lüftung, abhängig von Dauer und Häufigkeit.

## 5. Etappen

Jede Etappe endet lauffähig, mit Tests, Doku und Git-Commits. Die Formeln kommen direkt in
die Docstrings und damit automatisch in die Doku.

### E0: Grundgerüst
Git, `pyproject.toml`, Paketstruktur, venv, pytest, ruff, Sphinx-Gerüst, Testdaten.
**Fertig, wenn** `pytest` läuft und die leere Doku gebaut wird.

### E1: Daten und Schnell-Auswertung per CLI
- Parser: FTLAB-Format (mit Meas-End im Header), Modul-JSON, leere Dateien mit klarer Meldung
- Datenmodell, Zeitanker (Start oder Ende), Zeitzonen, pCi/L ↔ Bq/m³, Lücken, Flags
- Sättigungserkennung und Kennzahlen (Liste unten)
- `radonlab info`, `radonlab plot`

**Fertig, wenn** `radonlab info messwerte_buero.txt` die Kennzahlen zeigt und ein Plot als PDF
entsteht.

### E1-Nacharbeit: erledigt

Sättigung erfasst auch flackernde Werte, RD200-Grenze 3696 Bq/m³ gilt automatisch, FTLAB-Köpfe
mit `#` werden gelesen, Empfindlichkeit 0,35, das Ende ist vorrangiger Zeitanker. Der Schutzabstand
zur Sättigung gehört zu den Fits und kommt in E6.

### E2: Zeitliche Muster (erledigt)

Umgesetzt wie unten beschrieben, mit zwei Abweichungen: Der Signifikanztest verdreht jeden Zyklus
einzeln gegen den Kalender (Rotationstest). Die zuerst geplante Verschiebung der ganzen Reihe
kann ein echtes Muster nicht erkennen. Das Periodogramm rechnet per FFT statt Lomb-Scargle, weil
die Daten gleichmäßig getaktet sind; Lücken werden überbrückt und ihr Anteil angezeigt. Die
Kennzahl „dominante Periode“ ist ersetzt durch Tages- und Wochengang mit p-Wert, weil das
Periodogramm Obertöne meldet. Gruppierung nach Tagebuch-Ereignissen folgt mit dem Tagebuch in E4.

- Faltung mit zwei frei kombinierbaren Einstellungen:
  - **Position im Zyklus (x-Achse):** Stunde im Tag, Tag in der Woche, Tag im Monat,
    Woche im Jahr, Monat im Jahr, Stunde in der Woche, oder frei: Periode und Bin-Breite
    (z. B. 10 Tage in 6-h-Bins), mit wählbarem Startzeitpunkt
  - **Gruppierung (eine Kurve je Gruppe):** gesamt, pro Wochentag, Werktag/Wochenende,
    pro Woche, pro Monat, pro Jahr, pro Zyklus, oder nach Tagebuch-Ereignis
- Beispiele: Tagesverlauf pro Monat, Wochenverlauf pro Monat, Tag-im-Monat gemittelt über
  alle Monate, Tagesverlauf für jeden der zehn Tage eines 10-Tage-Rhythmus
- Kalender-Positionen (Monate sind unterschiedlich lang) und feste Perioden nutzen dieselbe
  Funktion
- Kartesisch oder polar (12 h/24 h), mit Band für Streuung und Anzahl pro Bin
- Wochen-, Monats- und Jahresmittel, Kalender-Heatmap
- Periodogramm (Lomb-Scargle, kommt mit Lücken klar)
- Statistische Prüfung, ob Unterschiede echt sind
- Zerlegung in Trend, Tagesgang und Rest

**Fertig, wenn** das CLI den Wochenverlauf aus Abschnitt 1 reproduziert.

### E3: Oberfläche (erledigt)

Umgesetzt mit diesen Entscheidungen: Der Verlauf nutzt pyqtgraph, die Analyse-Ansichten zeigen
dieselben matplotlib-Plots wie die Kommandozeile (eingebettet, mit Zoom und Speichern). Die
Sprachumschaltung nutzt die eigene Texttabelle statt Qt Linguist, damit Nachfolger nur eine
Python-Datei pflegen. Die Seitenleiste zeigt die Kennzahlen der ausgewählten Reihe, der Reiter
„Vergleich“ alle nebeneinander. Noch offen: Der Export berücksichtigt ausgesparte Zeiträume nicht,
und die Oberfläche ist nur unter Linux (offscreen) getestet.

- Hauptfenster: Serienliste links, Plot Mitte, Kennzahlen rechts, Tabs für Ansichten
- Drag & Drop, mehrere Serien, Dialog für Start/Ende
- Zoom, Fadenkreuz, Bereiche markieren oder ausschließen, Zeitachse mit ausgesparten Bereichen
- Farben, Linienstil, Achsen, Hell/Dunkel, Grenzwertlinien (100/300 Bq/m³)
- Vergleichstabelle der Kennzahlen, Überlagerung ab gemeinsamem Start
- DE/EN umschaltbar

**Fertig, wenn** du mehrere Dateien hineinziehen und sie vergleichen kannst.

### E4: Sitzungen und Export (erledigt)

Umgesetzt mit einer Abweichung: Die Sitzungsdatei speichert die Messwerte als CSV statt
Parquet. Das spart eine große Abhängigkeit, und die Daten bleiben ohne radonlab lesbar. Dazu
gekommen: Dateien ohne Messwerte, aber mit Start und Ende, landen als Zeitraum im Tagebuch;
Sitzungen sind auch Eingabe der Kommandozeile; Plot-Export und Bericht zeigen ausgesparte
Zeiträume.

Speichern/Laden, automatisches Sichern, Kommentare, Beschriftungen im Plot, Export von Plots
und Daten, Bericht als PDF/HTML. Dazu das **Ereignis-Tagebuch** (Fenster auf, Heizung an,
Urlaub): Einträge erscheinen im Plot und stehen in der Faltung als Gruppierung bereit.
**Fertig, wenn** eine gespeicherte Sitzung exakt so wieder geöffnet wird, wie sie war.

### E5: Weitere Sensoren (erledigt)

Umgesetzt mit einer bewussten Abweichung: statt mehrerer y-Achsen gestapelte Felder mit gemeinsamer
Zeitachse; eine zweite y-Achse kann durch freie Skalierung Zusammenhänge vortäuschen. Dazu: Größen-
Register mit Messbereichsgrenzen (Feuchte 100 % wird markiert), Import-Assistent und speicherbare
Sensorprofile, Korrelation auf drei Ebenen (roh, ohne Tagesgang, Tagesmittel) mit effektiver
Stichprobengröße und Zeitversatz, Korrelationsmatrix, Differenzreihen, DWD-Stundenwerte mit
Zwischenspeicher, eigene CSV-Exporte wieder einlesbar.

- CSV-Assistent: Spalten zuordnen, beliebige Abtastraten, Kennung als Sensor-Typ speicherbar
- Mehrere y-Achsen, gemeinsame Zeitachse, Mittelung aufs Radonraster
- Korrelation mit Verzögerung (Lag), Streudiagramm, Korrelationsmatrix
- Neue Größen ohne Codeänderung
- **Wetterdaten:** Außendruck, Temperatur usw. automatisch vom DWD als normale Serien laden
- Dateien ohne Zeitspalte: Abstand und Anker im Assistenten angeben (wie `sensordata.TXT`)
- Sättigungsmarken auch für andere Sensoren, Aufwärmphase ausschließen
- Korrelation nach den Regeln aus dem BfS-Bericht (Abschnitt 4)

Dafür brauche ich deinen **Beispieldatensatz aus dem Archiv**, du lieferst ihn nach.

### E6: Physik (erledigt)

Umgesetzt:
- Zerfallsfit mit automatischem und manuellem Fenster (auch per Maus):
  - Offset frei, null oder fest; Thoron-Anteil keiner, unbekannt oder bekannt.
  - Fensterunsicherheit.
- Dichtigkeit: Leckrate, Leckfluss, A/L_eff, gleichwertiges Loch, Aufteilung des Offsets.
- Anstiegsfit (BfS-Formeln 5/6) für Raum und Gefäß mit Quelle, mit Thoron-Fällen und
  Prüfungen.
- Raum-Formeln 3, 7/8, 10, 12, 13 (Luftwechsel und Quellstärke als Zeitreihe, Quellstärke
  ohne Fit, Gebäudemittel).
- Lüftungserkennung mit Übernahme ins Tagebuch.
- Was-wäre-wenn-Rechner (exakter periodischer Tagesverlauf, nötige Anzahl Lüftungen).
- Kalibrierkurve aus einer Leck-Reihe.
- Atmen des Gefäßes durch Luftdruck und Temperatur.
- Prüfungen: Residuen, Thoron, Zerfallsprodukte, Halbwertszeit, Offset gegen Raumluft;
  jeweils mit „nicht prüfbar“, wenn der Effekt nicht sichtbar wäre.

Abweichungen vom Plan:
- „Druckkorrektur“ ist umgesetzt als Abschätzung, wie viel des Lecks das Atmen erklärt. Eine
  Korrektur der Messwerte selbst wäre ohne Kenntnis der Gerätephysik geraten.
- Die Lüftungserkennung liefert aus Stundenwerten nur Untergrenzen für Luftaustausch und
  Luftwechsel.
- Die Unterdruck-Extrapolation (Blower-Door) bleibt wie geplant draußen.

Box-Modell, Fit mit interaktivem Fenster, Stabilitätskurve, Modellvergleich, Leckanalyse,
Kalibrierkurve, Raum-Analysen, Lüftungserkennung, Was-wäre-wenn, Luftwechsel als Zeitreihe
(BfS-Formel 3), Quellstärke aus zwei Werten (Formel 10), Gebäude-Mittel (Formeln 12/13). Das Gasvolumen ist pro
Experiment frei einstellbar (Standardvorschlag 5 L Gefäß minus Gerätevolumen), die
Quellenart wird pro Experiment gewählt (siehe Abschnitt 4).
**Plausibilitätsprüfung (dein Vorschlag):** Das Programm vergleicht die Angaben zum Experiment
mit dem Kurvenverlauf und meldet „passt“, „passt nicht“ oder „nicht prüfbar“:

- **Thoron:** Fit mit und ohne Pb-212-Term, Vergleich per AIC, dazu die Amplitude mit
  Unsicherheit. Passt zur Angabe „ohne Thoron“ oder widerspricht ihr.
- **Zerfallsprodukte:** Fit mit und ohne Einschwingterm in den ersten Stunden nach der Beladung.
- **Halbwertszeit:** Über 91,8 h bedeutet Nachlieferung oder falscher Offset, darunter Leck
  oder Thoron-Rest.
- **Offset:** Passt er zum angegebenen Raumluftwert?
- **Residuen:** Bleibt nach dem Fit Struktur übrig, fehlt dem Modell etwas.
- **Prüfbarkeit:** Das Programm rechnet vorher aus, ob der Effekt in den Daten überhaupt sichtbar
  wäre. Beim Fass ist Thoron zum Beispiel nicht prüfbar: Die Sättigung verdeckt die ersten
  175 h, das sind über 16 Pb-212-Halbwertszeiten. Ein Thoron-Rest wäre längst abgeklungen.

**Fertig, wenn** die Fits synthetische Daten mit bekannten Parametern wiederfinden, die Prüfung
eingebaute Thoron-Anteile erkennt und die Fass-Ergebnisse aus Abschnitt 1 reproduziert werden.

### E7: Live und Geräte (erledigt, Test am Gerät offen)

Umgesetzt:
- Geräteschicht `radonlab.device` mit zwei Anbindungen gleicher Schnittstelle: Bluetooth über
  `radoneye` 3.0.0 (optionales Extra `radonlab[device]`) und ein Simulator mit
  Poisson-Impulsen, Laufzeit, Historie, Sättigung, Einheit und Alarm, im Zeitraffer.
- Historie mit Zeitanker „Ende = Auslesezeit − angefangene Stunde der Laufzeit“, Hinweis bei
  unpassender Anzahl, Speichern im FTLAB-Format.
- Dauer-Logger: kurze Verbindung alle 2 min, jeder neue 10-Minuten-Wert eine CSV-Zeile,
  Fortsetzen, Lücken bei Fehlern, Neustart-Erkennung. Die Datei öffnet sich als Gerätewert und
  als Konzentration aus Impulsen.
- CLI `radonlab device scan|status|history|beep|unit|alarm|log`, `--simulate`.
- Oberfläche: Andockfenster „Geräte“ mit Live-Plot, mehrere Aufzeichnungen gleichzeitig.

Die Prüfliste für das echte Gerät steht in der Doku (Seite „Geräte und Live-Aufzeichnung“).

### E8: Abschluss (erledigt, Windows-Test offen)

Umgesetzt:
- Doku neu gegliedert in Einstieg, Bedienung, Auswertung und Theorie, Für Entwickler. Neu sind
  die Seiten „Installation“ (Linux, Windows, Extras, Paket bauen, Aktualisieren) und „Rezepte“
  (typische Fragen, an den Bürodaten nachgerechnet). „Aufbau des Codes“ ist neu geschrieben,
  die Code-Referenz deckt alle Module ab.
- Fertiges Paket: Das Wheel enthält die gebaute Doku (`hatch_build.py`), die Hilfe (F1) geht
  damit auch ohne Projektordner. Extra `all` = Oberfläche + Bluetooth. Das Quellpaket enthält
  keine eigenen Messdaten und Artikel. In einer frischen Umgebung installiert und geprüft.
- `radonlab shortcut`: Eintrag im Startmenü (Linux `.desktop`, Windows-Verknüpfung über
  PowerShell), dazu ein Programm-Icon.
- Windows-Feinschliff: Die Kommandozeile stürzt bei alter Codepage nicht mehr an Zeichen wie
  → ab; der DWD-Zwischenspeicher liegt unter `%LOCALAPPDATA%`.
- `report` und `device history` überschreiben keine vorhandenen Dateien mehr.

Nicht gemacht: Eine eigenständige Windows-.exe (PyInstaller) lässt sich nur unter Windows bauen
und testen. Das Wheel deckt Windows mit einer Python-Installation ab.

### E9: Nukliddaten aus NucDB (fertig, 2026-11-28)

Vorgabe: `nc-database-editor/docs/NUCDB-SPEC.md` und `NUCDB-INTEGRATION.md` (Spezifikation 1.2,
Abschnitte 1 „Für alle Tools“ und 4 „plotRDE / radonlab“). radonlab trägt keine Halbwertszeiten
mehr selbst ein.

Umgesetzt:
- **Abhängigkeit:** `nucdb @ git+https://github.com/symbio-n0mad/NucDB.git@v1.2.0` (fest auf das
  Release-Tag, `allow-direct-references` in hatch). Python ≥ 3.11. Die Installation braucht `git`;
  sonst das NucDB-Wheel vorher installieren (Doku, Installation).
- **`physics/nuclides.py`:** öffnet die Datenbank einmal und erst beim ersten Zugriff (das Lesen
  von `nuclides.json` kostet rund 0,4 s, die Befehle ohne Physik bleiben so schnell). Fehler
  (fehlender Ordner, falsches Schema, fehlendes Nuklid, Paket fehlt) werden zu verständlichen
  `RadonlabError`. `check(pfad)` prüft eine Datenbank, ohne die eingestellte zu ändern;
  `refresh()` übernimmt Änderungen am Overlay (Fenster wird aktiv).
- **`physics/constants.py`:** `RN222_HALF_LIFE_H`, `RN222_LAMBDA`, `PB212_HALF_LIFE_H`,
  `PB212_LAMBDA` kommen per Modul-`__getattr__` aus NucDB; die Physikmodule lesen sie beim Rechnen
  (`constants.RN222_LAMBDA`), damit eine andere Datenbank aus den Einstellungen gilt.
- **Fest eingetragene Zahlen entfernt:** 91,76 h in der Prüfung „über Rn-222“ und im Ausgabetext,
  10,64 h in Prüftexten und Docstrings, `THORON_VISIBLE_H` (jetzt 5 Pb-212-Halbwertszeiten zur
  Laufzeit). Prüftexte nennen Wert und Quelle, etwa „Pb-212, 10,630(7) h, DDEP“.
- **Einstellung:** Oberfläche **Ansicht → Nukliddatenbank …** (Ordner wählen oder automatisch;
  fehlt der Ordner beim Start, gilt automatisch mit Hinweis), Kommandozeile `--nucdb ORDNER` vor
  oder nach dem Befehl, neuer Befehl `radonlab nucdb`.
- **Herkunft:** „Über radonlab“, der Einstellungsdialog und `radonlab nucdb` zeigen Ort,
  Datenstand, Schema, die Werte für Rn-222 und Pb-212 mit Quelle und die Pflicht-Quellennennung.
  Der Bericht nennt sie im Überblick samt Datenstand.
- **Lizenz:** `LICENSE` (GPL-3.0), `license = "GPL-3.0-or-later"` in `pyproject.toml`, Abschnitt
  im README.
- **Tests:** `tests/test_nuclides.py` (Werte gleich NucDB, Fehlermeldungen, CLI, Bericht, und ein
  AST-Test, dass keine Halbwertszeit als Zahl im Code steht); GUI-Test für Einstellung und
  Rückfall. Tests öffnen die Datenbank ohne Overlay. Das Wheel holt `nucdb` in einer frischen
  Umgebung aus GitHub (4454 Nuklide, `radonlab nucdb` und `decay` laufen).
- **Doku:** Abschnitt „Nukliddaten“ in `physik.rst`, Installation (Python 3.11, git), Oberfläche,
  Rezepte, API.

Abnahme (`NUCDB-INTEGRATION.md`, Abschnitt 7), soweit sie radonlab betrifft: Abhängigkeit mit
festem Tag ✓; keine eigene Nukliddatei und keine festen Halbwertszeiten ✓; Einstellung für den
Pfad, Anzeige von `db.location`, `db.data_version` und Quellennennung ✓; GPL ✓. Nicht zutreffend:
PyInstaller (radonlab wird als Wheel verteilt), Ketten mit `effective_branching` (radonlab rechnet
keine Ketten), Prompt-Gammas. Halbwertszeiten werden in Stunden gerechnet, weil alle Messreihen
Stundenachsen haben; umgerechnet wird nur in `nucdb` (`half_life("h")`, `decay_constant("1/h")`).

**Fass nachgerechnet** (`HWZ-hermetisch-Fass.txt`, automatisches Fenster 181–891 h): scheinbare
Halbwertszeit 78,94 ± 0,26 (stat.) ± 0,75 (Fenster) h, 86,0 % von Rn-222, Offset 26,3 Bq/m³,
Leckrate 0,00123 ± 0,00009 1/h (seit 19.12.: ± 0,32 ± 0,62 h, Leckrate ± 0,00008 1/h) (14 % des Verlusts), Halbwertszeit des Lecks 565 h. Alles in den
angezeigten Stellen gleich wie vorher; die Rn-222-Änderung (−0,007 h) verschiebt λ_L um rund
6·10⁻⁷ 1/h.

**Später möglich:** Alpha-Energien der Folgeprodukte (`db.alphas("Po-218")`) und die Ketten
`db.chain("Rn-222")`/`db.chain("Rn-220")` für genauere Modelle von Folgeprodukten und Thoron.

Die Oberfläche wächst in E4–E7 jeweils mit. E5, E6 und E7 hängen kaum voneinander ab, die
Reihenfolge lässt sich nach Bedarf tauschen.

### E10: Vorgaben der Tool-Familie (offen, seit 2026-11-30)

Vorgabe: `~/Code/NucOffice/docs/TOOL-SPEC.md` 0.2, Abschnitte 7–12. Alle Tools laufen eigenständig,
NucOffice kann sie installieren, wird aber nicht gebraucht.

Schon erfüllt: Kommandozeile `radonlab`, Hell/Dunkel/System, Umschaltung Deutsch/Englisch, Hilfe (F1)
mit der gebauten Doku, Sphinx-Doku mit Physik-Seite und Formeln, NucDB mit der mitgelieferten Datenbank
als Rückfall.

Zu tun:
- **Englisch als Standard:** Vorgabe in `gui/settings.py` von `"de"` auf `"en"`; gespeicherte
  Einstellungen bleiben, wie sie sind. CLI-Meldungen ebenso (`--lang`).
- **Kurzanleitung im Programm:** Help → Quick guide (F1) mit der Grundbedienung auf Englisch und Deutsch
  (heute öffnet F1 die deutsche Doku); „Documentation“ öffnet weiter die HTML-Doku.
- **MathJax offline:** `sphinx.ext.mathjax` lädt MathJax standardmäßig vom CDN → Kopie mitliefern
  (`mathjax_path` bzw. `sphinx-mathjax-offline`), damit Formeln im Wheel und im Programmpaket ohne Netz erscheinen.
- **Doku-Schwerpunkt prüfen:** Zu jeder Formel in `physik.rst`, `saettigung.rst`, `raum.rst` und
  `kennzahlen.rst` die Umsetzung im Programm (Funktion mit `viewcode`-Link, Fitverfahren, Startwerte,
  Unsicherheiten) und ein nachgerechnetes Beispiel – wo es noch fehlt.
- **Programmpaket** (in E8 „nicht gemacht“, jetzt Pflicht): PyInstaller-Bauskript; Linux-AppImage hier
  bauen und testen; Windows über GitHub Actions (`windows-latest`), Test bei dir. Unter Windows zwei
  Programme (`radonlab.exe` GUI, `radonlab-cli.exe` Konsole). Bluetooth (`bleak`: BlueZ/D-Bus bzw. WinRT),
  pyqtgraph, scipy und die gebaute Doku im Paket eigens prüfen.

## 6. Kennzahlen

Immer dabei: Beginn, Ende, Dauer, Abdeckung, Lücken, Anzahl, Mittelwert, Median, Standardabweichung,
Min/Max mit Zeitpunkt, steilster Anstieg und Abfall.

Meine Ergänzungen:

- Geometrisches Mittel und GSD (Radon ist meist log-normalverteilt, das ist üblich im Fach)
- Perzentile P5/P25/P75/P95, IQR
- Zeitanteil über 100 und 300 Bq/m³ (WHO- und deutscher Referenzwert), Schwellen frei wählbar
- Integrierte Exposition in Bq·h/m³
- Jahresmittel-Schätzung mit Warnung bei kurzen Messungen
- Nacht/Tag- und Wochenende/Werktag-Verhältnis
- Dominante Periode, Korrelationszeit, Anzahl Lüftungsereignisse
- Stunden in Sättigung, Messunsicherheit aus der Zählstatistik

## 7. Weitere Feature-Vorschläge

- **Vorher/Nachher-Vergleich:** Zwei Zeiträume einer Messung gegenüberstellen, etwa vor und
  nach einer Abdichtung, mit Effektgröße und Unsicherheit.
- **Experiment-Vorlagen:** „Halbwertszeit“, „Leck-Reihe“, „Lüftungstest“, jeweils mit passenden
  Feldern und Auswertung.
- **Planungshilfe:** Wie lange muss ich bei gegebener Startkonzentration messen, um ein Leck
  einer bestimmten Größe sicher zu erkennen?
- **Rückextrapolation:** Aus dem Abfall den wahren Spitzenwert unter der Sättigung abschätzen.
- **Anomalie-Erkennung:** Ungewöhnliche Tage automatisch hervorheben.

## 8. Risiken und Prüfliste am echten Gerät

1. Zeitanker: Gehört der letzte Wert zum Auslesezeitpunkt, und passt die Laufzeit zur Anzahl?
2. ~~Skalierung~~: erledigt; seit 18.12. auch die Rundung wie im Export (Abschnitt unten)
3. ~~Sättigungswert~~: erledigt, 3696 Bq/m³
4. Dauer des Historien-Downloads bei Tausenden Werten
5. Mehrere Geräte nacheinander. Ist die Handy-App verbunden, kommt das Programm vermutlich nicht
   ans Gerät.
6. `radoneye` 3.0.0 verlangt `bleak~=2.0.0`. Prüfe bitte, welche Version bei dir bisher lief,
   damit wir genau die getestete festschreiben.

**Test am Gerät, 2026-12-17** (RD200 SN0489, Firmware V1.2.4, Protokoll V1; Debian 13,
BlueZ 5.82, `radoneye` 3.0.0, `bleak` 2.0.0):

- Suche, Status, Historie und Logger laufen. `bleak` 2.0.0 funktioniert (Punkt 6).
- Historie: 3747 Werte in 392 s, 3748 in 426 s. Die alte Grenze von 300 s brach ab; jetzt 1800 s
  (Punkt 4).
- Ein Neustart löscht die Historie nicht, neue Stundenwerte werden angehängt. Der neue Wert kam bei
  Laufzeit 60 min, der Anker „Ende“ stimmt also für die Werte seit dem Neustart. Ältere liegen um die
  unbekannte Pause zu spät; der Hinweis sagt das jetzt (Punkt 1). Offen: Vergleich mit einem
  offiziellen Export.
- `counts_previous` gehört zum Intervall, das mit dem Vielfachen von 10 min Laufzeit endet.
- Behoben: `--adapter` galt nur für die Suche; leere Fehlermeldung bei Zeitüberschreitung; der Logger
  nahm die Uhrzeit vor statt nach dem Auslesen.
- Nacht 17./18.12. (9 h, 50 Intervalle, eine gehaltene Verbindung, 0 Fehler, keine Lücke):
  Der angezeigte Wert ist das gleitende Mittel der Impulse der letzten Stunde, alle 10 min erneuert
  (in der ersten Stunde das Mittel seit dem Start). Der Stundenwert der Historie ist genau der
  angezeigte Wert bei voller Stunde Laufzeit. Je Impuls in 10 min sind es 6,1 bis 6,7 Bq/m³, im Mittel
  6,4, also etwa **0,58 Impulse/min je pCi/L** statt 0,35. Die Reihe „Impulse“ liegt damit etwa
  1,65-fach zu hoch (Punkt 4). Die Anzahl der Impulse streut wie bei Poisson (Mittel 16,8, Varianz 18,7).
  Der Anker „Ende“ stimmte auch am Morgen: letzter Wert bei Laufzeit 480 min.
- Oberfläche am Gerät bedient: Suche, Status, Piepen, Einheit und Alarm funktionieren, zurückgelesen
  und wiederhergestellt. Jeder Klick braucht 11 bis 30 s, weil jedes Mal neu verbunden wird.
- Behoben: „Einstellungen …“ zeigte ohne vorherigen Status Standardwerte (Alarm aus, 300 Bq/m³);
  ein OK hätte den Alarm im Gerät überschrieben.
- Vermutung, noch zu bestätigen: Das Gerät piept bei jeder neuen Bluetooth-Verbindung. Der Logger
  verbindet sich alle 2 min neu und würde dann ständig piepen; Abhilfe wäre, die Verbindung zu
  halten (über Nacht im Versuch) oder nur einmal je 10-Minuten-Intervall abzufragen.
- 18.12.: Empfindlichkeit in zwei Konstanten geteilt: `COUNTS_CPM_PER_PCI_L = 0,58` (Umrechnung
  der Impulse: Reihe „Impulse“, Simulator) und `DEFAULT_SENSITIVITY_CPM_PER_PCI_L = 0,35`
  (Unsicherheit, Fitgewichte, unverändert; das Rauschen der alten Historie ergibt 0,40). Die Doku
  nennt alle Werte, die nur für dieses Gerät gelten (Seite „Geräte“).
- 18.12.: Einheit und Alarm überstanden einige Minuten ohne Strom. Die Handy-App lud die Werte in
  unter einer Minute und piepte beim Verbinden nicht.
- 18.12., App-Export `RE22002040489_LogData_18.12.26.txt` (3762 Werte, ohne Meas-End): Reihenfolge
  und Anzahl passen zu radonlab (3755 bis 5:10 Uhr, 6 bis zum Stromausfall, 1 nach dem Neustart um
  10:51). Aber: Das Gerät speichert pCi/L × 100, die App rechnet `floor(roh · 0,37)` (3747 von 3747
  gleich). `radoneye` rechnet `round(roh / 2,7)` und liegt bei 51 % der Werte 1 Bq/m³ höher, bei
  hohen Werten bis etwa 0,1 % (Punkt 2 „Skalierung“ war darum nur fast erledigt).
- 18.12., behoben: radonlab rechnet die Historie (Protokoll V1) jetzt wie die App, über
  `parse_history_v1` statt der Funktion aus `radoneye`. Am Gerät geprüft: 3763 Werte, die ersten
  3762 gleich wie im Export. Der Export um 12:37 hatte 3762 Werte; laut Anker endete der 3762. um
  11:51, der 3763. um 12:51. Das passt.
- 18.12., Hörtest: Verbinden, Status lesen und gleiche Einheit setzen piepen nicht. Es piepten drei
  von vier Befehlen (Alarm setzen, Piep-Befehl, Einheit ändern, Einheit zurück); nach den notierten
  Minuten Alarm, Piepen und erste Änderung. Liefe die Uhr eine Minute nach, wären es Piepen und
  beide Änderungen. Für den Logger reicht: Verbinden piept nicht, er kann bleiben, wie er ist.
- 18.12., Historien-Download: eigene Übertragung für Protokoll V1. Mit eingeschalteter
  Status-Benachrichtigung meist 2 Nachrichten/s statt 1 (3764 Werte in 3:46 min, nicht immer
  reproduzierbar). Jedes E9 beginnt wieder bei Block 0, mehrfaches Senden bringt nichts. Nach einem
  abgebrochenen Download kommen dessen restliche Nachrichten zuerst; radonlab wartet 2,5 s Ruhe ab
  und verwirft den Überschuss vorn. Schneller ginge es vermutlich nur mit kürzerem
  Verbindungsintervall (BlueZ `main.conf`, Abschnitt `[LE]`, braucht root), nicht geprüft.
- 18.12., Oberflächenhänger: Pythons Speicherbereinigung lief in einem Rechen-Thread und räumte
  dort Qt-Objekte geschlossener Fenster ab. Jetzt nur im Hauptthread (pyqtgraph
  `GarbageCollector` in der Oberfläche, Fixture in `tests/conftest.py`); vier volle Testläufe ohne
  Hänger.
- 19./20.12., Daten löschen (Handy-App, 19.12. 22:20): Laufzeit läuft weiter (2271 min um 0:41),
  der Stundentakt auch. Werte um 22:50, 23:50, 0:50 Uhr; der dritte kam zwischen Laufzeit 2279 und
  2280 min (0:49:58 zwei Werte, 0:51:17 drei). Die Uhrzeiten von radonlab stimmten also, nur der
  Hinweis „2 Werte, die Laufzeit ließe 37 erwarten. Zeitanker prüfen.“ war irreführend; er nennt
  jetzt das Löschen als übliche Ursache. Projekte: `~/Code/teststuff/two-points.rdeproj`,
  `wrong-runtime-anchor.rdeproj`.
- 20.12., danach nachts ohne Strom: um 10:39 Laufzeit 12 min, Historie mit den 3 alten Werten.
  radonlab legte sie wie dokumentiert ans Ende 10:27 statt 0:50 Uhr (`two-points_1day-later.rdeproj`).
  Die alte Auslesung (`~/radonlab/live/SN0489_2026-12-20_0051.txt`) hat die richtigen Zeiten;
  seit dem 20.12. nutzt radonlab solche Auslesungen (`radonlab.device.reads`): eine Reihe je
  Betriebsabschnitt, hier 22:51 bis 0:51 Uhr. Dazu im Zeitanker-Dialog „Messung beendet um“, das
  Ende auf die letzte volle Stunde seit dem Einschalten setzt.
- 20.12., Neustart laut Nutzer um 11:56, Laufzeit sagt 12:00:16 (`11-56start_am20.12.rdeproj`,
  1 Wert um 13:00). 4 min Unterschied, Ursache offen (Anlaufzeit des Geräts?).
- 20.12., Piepen mit der Handy-App (Android): Verbinden piept, Historie abrufen nicht, Daten
  löschen piept. Widerspricht der Beobachtung vom 18.12. (App piepte beim Verbinden nicht).
- Offen: mehrere Geräte (nur eines vorhanden), kürzeres Verbindungsintervall ausprobieren.

Sonstige Risiken: Ausgesparte Achsenbereiche in pyqtgraph sind Eigenbau (E3). Für Windows bin
ich auf deine Tests angewiesen: Installation nach der Doku, `radonlab shortcut`, Oberfläche,
Bluetooth. Die Raum-Ergebnisse bleiben Schätzwerte, wie das Paper betont.

## 9. Offene Punkte

Diese Angaben sind nicht bekannt, das Programm muss ohne sie auskommen:

- `sensordata.TXT`: Messabstand, Startzeit und zugehörige Radonmessung sind unbekannt. Sie
  dient in E5 nur als Formatbeispiel; der Abstand wird im Assistenten von Hand gesetzt.
- Gefäßmaterial, Dichtung und Gerätevolumen sind offen, daher bleibt das Gasvolumen ein
  Eingabefeld.

Bekannt: Gefäß 5 L, Volumen pro Experiment einstellbar.

## 10. Programmprüfung (19.12.2026)

Auftrag: die gesamte Programmlogik auf Bugs, Logikfehler und Ungereimtheiten untersuchen, die
Formeln und die Plausibilität der Ergebnisse prüfen, auch den Code und die PDFs vom Anfang.

Geprüft in sechs Bereichen (Gefäßphysik, Raum und Quellen, Statistik, Daten und Import, Gerät
und CLI, Oberfläche und Plots), rund 90 Funde, fast alle behoben, mit Regressionstests in
`tests/test_review_*.py`. Die wichtigsten:

- Fensterunsicherheit von Abkling- und Anstiegsfit war 3- bis 50-fach zu groß (Streuung
  verschachtelter Teilfenster mitgezählt, ungültige Teilfits verwendet). Jetzt zählt nur der
  Überschuss; korrelierte Residuen vergrößern den statistischen Fehler. Büro-Anstieg:
  k = 0,09 ± 0,07 statt ± 0,11, Q = 17 ± 12 statt ± 17.
- Gemeinsame Lücken verschoben in Korrelation, Differenz, Gebäudemittel und Pumpen alle späteren
  Zeiten; Korrelations-p-Werte waren viel zu optimistisch (28 % statt 5 % Fehlalarme).
- Gesättigte Werte fehlten in Median, Perzentilen und Schwellenanteilen (Fass: Median 74 statt
  123,5, über 300 Bq/m³: 29 % statt ≥ 40 %).
- Periodogramm meldete Gipfel aus reinem Rauschen; jetzt Test gegen rotes Rauschen (95 %).
- Weitere: Zeitpunkt der steilsten Steigung 30 min daneben, pCi/L-Beschriftung mit Bq/m³-Zahlen
  im Streudiagramm, Felder im Abklingtab nach Einheitenwechsel falsch gelesen, Lüften-Tab las eine
  Quellstärke als Luftwechsel, Logger schrieb eine falsche 0-Zeile, `--to DATUM` schloss den Tag
  aus, Tabellen ohne Kopf verloren die erste Zeile, TT/MM/JJJJ wurde teils als MM/TT gelesen.
- PDFs: Nature-Paper Fig. 13 und Gl. (1)–(2) fehlerhaft (V fehlt, λ statt Q/V); BfS-Formeln
  richtig, nur zwei Verweis- bzw. Begriffsfehler (300 Bq/m³ ist Referenzwert, kein Grenzwert).
- `plotRDE.py` (nur Referenz, unverändert): neben den bekannten Fehlern Zeitachse nach der
  Zeitumstellung 1 h daneben, Dezimalwerte abgeschnitten; `"png" or "pdf"` war folgenlos.

Offen: Ursache der 23,91-h-Tageslinie im Büro (Neustart, Pause oder Geräteuhr); Standardsprache
(Tabelle in Abschnitt 2 sagt Englisch, Code hat Deutsch).
