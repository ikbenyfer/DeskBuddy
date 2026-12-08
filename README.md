# DeskBuddy

DeskBuddy is een schattige robot-assistent op je Android-telefoon die je Windows-pc bestuurt via je wifi. Je praat (Nederlands of Engels) of typt tegen de robot, hij vertelt wat hij gaat doen, voert het echt uit op de pc, controleert het resultaat en meldt terug.

```
 Telefoon (DeskBuddy-app)  ──  versleutelde WebSocket (TLS, gekoppeld apparaat)  ──>  Windows-pc (DeskBuddy Agent)
   gezicht, spraak, geheugen                                                         AI-brein + allowlist met acties
```

## Downloads

Ga naar **Releases** en download:

| Bestand | Wat |
|---|---|
| `DeskBuddy-<versie>.apk` | Android-app (Android 8.0+) |
| `DeskBuddyAgent-portable.exe` | Windows-agent, **één bestand, geen installatie** — kopieer naar elke pc en dubbelklik |
| `DeskBuddyAgent-setup.exe` | Dezelfde agent als installer (startmenu, autostart, verwijderen via Instellingen) |

## Installeren

### Windows-pc
1. Start `DeskBuddyAgent-portable.exe` (of installeer `DeskBuddyAgent-setup.exe`).
2. Windows SmartScreen kan waarschuwen omdat de exe niet commercieel ondertekend is: *Meer info → Toch uitvoeren*.
3. Krijg je een **Windows Firewall**-vraag: sta **Privé netwerken** toe. Anders kan je telefoon de pc niet bereiken.
4. Het DeskBuddy-venster toont een QR-code en een 6-cijferige koppelcode. Sluit je het venster, dan draait hij door in het systeemvak (bij de klok).
5. Autostart staat standaard aan (Instellingen-tab). Bij de portable exe wijst de autostart naar de plek waar de exe staat; verplaats je hem, start hem dan één keer opnieuw.

Gegevens (koppelingen, certificaat, AI-instellingen, log) staan in `%APPDATA%\DeskBuddy`.

### Android
1. Installeer de APK (sta *installeren uit onbekende bronnen* toe voor je browser/bestandsbeheer).
2. Geef toegang tot de microfoon.
3. Tik op het tandwiel → **Scan QR-code** en scan de code op de pc.
   Alternatieven: **Zoek pc** (automatisch vinden op hetzelfde wifi) of **Handmatig** (IP-adres + koppelcode).

## Koppelen en beveiliging

- Alleen gekoppelde apparaten mogen opdrachten sturen. Koppelen kan alleen met de koppelcode die op het scherm van de pc staat; die wisselt elke 10 minuten en na elk gebruik. Na 5 foute pogingen wordt koppelen tijdelijk geblokkeerd.
- Elk apparaat krijgt een eigen geheime token (de pc bewaart alleen een hash). In het pc-venster onder **Apparaten** kun je een telefoon ontkoppelen.
- Alle verkeer is versleuteld met TLS. De app pint de vingerafdruk van het pc-certificaat (via de QR-code), dus een andere computer op het netwerk kan zich niet als jouw pc voordoen.
- De AI voert **nooit** vrije terminalcommando's uit. Hij kan alleen acties uit een vaste **allowlist** kiezen (54 acties), met gecontroleerde parameters. In de tab **Toegestane acties** kun je acties uitzetten.
- Risicovolle acties (afsluiten, slaapstand, bestanden verwijderen, programma's geforceerd sluiten, bureaublad opruimen, onbekende programma's openen) vragen altijd eerst bevestiging op je telefoon. Die controle zit in de agent zelf, de AI kan hem niet overslaan.
- Bestanden verwijderen gaat naar de **prullenbak** en alleen binnen je eigen gebruikersmappen.
- **Noodstop**: de rode knop in het pc-venster (of systeemvak) stopt alles en pauzeert DeskBuddy. In de app stopt tikken op de microfoon tijdens het praten/werken alles.
- Elke uitgevoerde actie staat live in het logboek van het pc-venster én als chip in de app.

## Via de USB-kabel (zonder wifi)

De tablet kan ook via de USB-kabel met de pc praten:

1. Zet op de tablet **USB-foutopsporing** aan (Instellingen → Ontwikkelaarsopties).
2. Sluit de tablet met de kabel aan op de pc en tik op de tablet op **Toestaan**.
3. Klaar: de agent zet automatisch een tunnel op (`adb reverse`), en de app probeert altijd eerst de kabel
   en daarna wifi. Bovenin staat dan "· kabel" achter de naam van de pc.

Hiervoor heeft de pc `adb` nodig (Android platform-tools). De agent zoekt die zelf in PATH, de Android SDK
en mappen `platform-tools` in je gebruikersmap; een andere plek kan in `config.json` bij `adb_path`.
Uitzetten: `"usb_cable": false`. Koppeling, certificaat-pin en token blijven hetzelfde als via wifi.

## Wat kan DeskBuddy?

Voorbeelden (Nederlands of Engels):

- *"Open Spotify"*, *"sluit kladblok"*, *"start Minecraft"* (ook Steam-games)
- *"Ik wil gamen"* → *"Zal ik Steam openen?"* → *"Ja"*
- *"Zet het volume op 30"*, *"zachter"*, *"volgende nummer"*, *"pauzeer"*
- *"Maak een screenshot"* (verschijnt in de app)
- *"Zet dit venster op mijn tweede scherm"*, *"maximaliseer"*, *"alles minimaliseren"*
- *"Hoeveel RAM gebruik ik?"*, *"hoe warm is mijn pc?"*, *"hoeveel opslag heb ik nog?"*
- *"Zoek het bestand verslag"*, *"open mijn downloads"*, *"maak een map Huiswerk op het bureaublad"*
- *"Wat voor weer is het in Utrecht?"*, *"zet een timer van 10 minuten"*, *"herinner me om 16:00 aan eten"*
- *"Speel lofi op YouTube"*, *"donkere modus aan"*, *"kopieer"*, *"typ hallo wereld"*
- *"Vergrendel de pc"*, *"slaapstand"* (met bevestiging), *"zet de pc uit"* (met bevestiging)
- Meerdere stappen: *"open Chrome en dan zet het volume op 20"*

## Stemgesprek (Gemini Live)

Vanaf 1.1.0 is de tablet alleen nog **gezicht, microfoon en luidspreker**:

- Je praat via de microfoon van de tablet. Het geluid (PCM 16 kHz) gaat versleuteld naar de pc.
- De pc praat met **Gemini Live** (native audio) en voert acties uit via de allowlist (met bevestiging op de tablet bij risicovolle acties).
- De stem van Gemini (PCM 24 kHz) gaat terug en komt uit de tablet. Op de pc zelf hoor je niets.
- Tik op het gezicht om te dempen; tik terwijl hij praat om hem te onderbreken.
- Benodigd: provider **Gemini** met een API-key in de pc-agent en een Live-model (standaard `gemini-3.1-flash-live-preview`).
- Uitzetten kan in de app: Instellingen → Stem & spraak → Stemgesprek.
- Laten zien op de tablet (pixelstijl, de robot houdt het vast met zijn handen): weer, tijd, timer, volume, zoekresultaten,
  een draaiende 3D-wereldbol (land: Natural Earth, publiek domein), straatkaarten (© OpenStreetMap-bijdragers),
  foto's en uitlegplaatjes (Wikipedia / Wikimedia Commons) en zelfgetekende schema's.
- Plaatjes laten tekenen door Gemini (`generate_image`) werkt alleen als je Gemini-sleutel beeld-quotum heeft
  (op een gratis sleutel geeft Google 429); anders toont DeskBuddy een passend echt plaatje.

De stemlus, het langetermijngeheugen (`save_memory`), webzoeken via Google en "kijk naar mijn scherm" zijn
gebaseerd op [Mark-XLVI](https://github.com/FatihMakes/Mark-XLVI) van FatihMakes (CC BY-NC 4.0, alleen
persoonlijk/niet-commercieel gebruik). Wat bewust níet is overgenomen: tools die door AI gegenereerde code of
shell-commando's uitvoeren (`code_helper`, `dev_agent`, `desktop`-exec).

## AI-brein instellen

In de app: **Instellingen → AI-instellingen** (of in het pc-venster, **AI-brein**). Met **Testen** / **Verbinding testen** controleer je meteen of de sleutel en het model werken. De sleutels worden alleen op de pc opgeslagen.

| Provider | Wanneer |
|---|---|
| **Offline** (standaard) | Werkt zonder internet of API-key. Begrijpt veelgebruikte zinnen (NL/EN) met vaste regels. |
| **Claude (Anthropic)** | Beste begrip van gewone taal, plant meerdere stappen, gebruikt context. Vul een API-key in van console.anthropic.com. Standaardmodel `claude-opus-5-5`; *Denkdiepte* bepaalt snelheid vs. grondigheid. Server-side fallback naar een ander model staat aan zodat een geweigerd verzoek niet zomaar mislukt. |
| **Google Gemini** | Vul een Gemini API-key in (gratis aan te maken op aistudio.google.com). Standaardmodel `gemini-3.1-flash-live-preview` via de **Gemini Live API**; met *Modellen ophalen* zie je welke modellen jouw sleutel mag gebruiken (⚡ = Live). Live-modellen zijn spraakmodellen: DeskBuddy gebruikt de tekst/transcriptie van het antwoord en je telefoon spreekt het uit. Niet-Live Gemini-modellen gaan via de gewone API. |
| **Lokaal / OpenAI-compatibel** | Eigen model, bijv. Ollama (`http://localhost:11434/v1`, model met tool-ondersteuning zoals `llama3.1` of `qwen2.5`) of LM Studio. |

Alle providers gebruiken dezelfde allowlist en bevestigingsregels. Valt een online AI weg, dan werken de vaste opdrachten gewoon door.

## De app

- Groot robotgezicht met 19 expressies, knipperen, bewegende pupillen, pratende mond en luister-, denk- en slaapanimaties. Tik op het gezicht om hem te aaien.
- **"Hey DeskBuddy"**: zet het wekwoord aan in Instellingen → Stem. Hij luistert dan terwijl de app open is.
- Spraak: automatische taalherkenning NL/EN (of vast instellen), stemsnelheid en toonhoogte, onderbreken door op de microfoon te tikken.
- Geheugen (Instellingen → Geheugen): naam van de robot, jouw naam, favoriete programma's, voorkeuren, onthouden feiten en veelgebruikte opdrachten — bekijken, wijzigen of wissen.
- Pc-dashboard met CPU/RAM/schijf/temperatuur en snelknoppen.
- Meerdere pc's koppelen en wisselen, verbindingstest, gespreksgeschiedenis, donker/licht thema, 3 gezichtsstijlen, zwevend robot-icoontje over andere apps, update-melding.
- Offline modus: als de pc niet bereikbaar is zegt de robot dat duidelijk en beantwoordt hij simpele vragen (tijd, namen) lokaal.

## Bekende beperkingen

- Het wekwoord werkt alleen terwijl de app op de voorgrond staat (Android staat geen stille achtergrondmicrofoon toe). Het zwevende icoon opent de app direct in luistermodus.
- De taalherkenning en spraakkwaliteit hangen af van de spraakdienst op je telefoon (Google). Taaldetectie tijdens het luisteren werkt het best op Android 14+.
- Temperatuur: Windows geeft die niet altijd. Draait LibreHardwareMonitor of OpenHardwareMonitor, dan leest DeskBuddy die uit; anders soms alleen als beheerder.
- Telefoon en pc moeten op hetzelfde netwerk zitten (geen gast-wifi met clientisolatie).
- Het offline brein antwoordt in het Nederlands; met Claude of een lokaal model antwoordt DeskBuddy in de taal waarin je praat.

## Zelf bouwen

Alles wordt gebouwd door GitHub Actions (`.github/workflows/build.yml`) bij elke push naar `main`, inclusief een release met APK, portable exe en installer.

Lokaal (Windows-agent):

```powershell
cd windows-agent
py -3.12 -m venv .venv; .venv\Scripts\pip install -r requirements.txt pyinstaller pytest
.venv\Scripts\python -m pytest tests
.venv\Scripts\python -m deskbuddy_agent            # starten vanaf broncode
.venv\Scripts\python build_exe.py                  # -> dist\DeskBuddyAgent-portable.exe
```

Android: open `android/` in Android Studio, of `gradle -p android assembleRelease` met Gradle 8.11 en JDK 17. Zonder `DESKBUDDY_KEYSTORE`-omgevingsvariabelen wordt met de debug-sleutel ondertekend.

Nieuwe acties toevoegen: maak een functie met de `@action(...)`-decorator in `windows-agent/deskbuddy_agent/actions/` (naam, beschrijving, JSON-schema voor parameters, `risk="confirm"` voor iets risicovols). Hij verschijnt automatisch in de allowlist, in de app en bij de AI.

## Protocol (kort)

Stemmodus: `voice_start` / `voice_stop` / `voice_text`; binaire frames = audio (tablet→pc PCM16 16 kHz, pc→tablet PCM16 24 kHz); de pc stuurt `voice_state`, `voice_log`, `voice_interrupt` en `voice_turn_done`.


JSON-berichten over `wss://<pc>:47811`. Ontdekken via UDP-broadcast `DESKBUDDY_DISCOVER` op poort 47810. Na `pair` (met koppelcode) of `auth` (met token) kan de app `chat`, `action`, `confirm`, `stop`, `get_status` en `get/set_ai_config` sturen; de agent antwoordt met o.a. `say`, `action_started`, `action_done`, `confirm_required`, `reply` en elke 3 seconden `status`.
