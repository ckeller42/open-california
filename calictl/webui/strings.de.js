// German (de) translations for the web UI, keyed by the English source string used in app.js.
// A missing key falls back to the English source (see t() in app.js), so partial coverage is safe.
// Register: informal "du". Keep keys byte-identical to the literals in app.js.
window.STRINGS_DE = {
  // --- topbar / navigation / chrome ---------------------------------------------------------
  "Vehicle": "Fahrzeug",
  "live": "live",
  "offline": "offline",
  "unit offline": "Einheit offline",
  "connecting…": "Verbindung wird aufgebaut…",
  "unreachable": "nicht erreichbar",
  "Sending…": "Wird gesendet…",
  "New version — tap to reload": "Neue Version — zum Neuladen tippen",

  // --- ⋮ menu / Device-status screen ----------------------------------------------------------
  "Device status": "Gerätestatus",
  "Help": "Hilfe",
  "More in the documentation": "Mehr in der Dokumentation",
  "Camper unit": "Camper-Einheit",
  "Last update": "Letzte Aktualisierung",
  "not paired": "nicht gekoppelt",
  "online": "online",
  "Unit firmware": "Firmware der Einheit",
  "amb {amb} · comm {comm}": "amb {amb} · comm {comm}",
  "Please slow down (below 10 km/h)": "Bitte langsamer fahren (unter 10 km/h)",
  "Uptime": "Laufzeit",
  "{m} min": "{m} Min",
  "{h} h {m} min": "{h} Std {m} Min",
  "{d} d {h} h": "{d} Tg {h} Std",
  "Storage": "Speicher",
  "SD {free} of {total} GB free": "SD {free} von {total} GB frei",
  "No SD card": "Keine SD-Karte",
  "SD card error": "SD-Kartenfehler",
  "Internal log {free} of {total} MB free": "Interner Log {free} von {total} MB frei",
  "Internal log error": "Interner Log: Fehler",
  "{n} records dropped": "{n} Einträge verworfen",
  "on USB": "an USB",
  "on USB, charging": "an USB, lädt",
  "on battery": "im Akkubetrieb",
  "~{time} left": "noch ~{time}",
  "Satellite settings ›": "Satellit-Einstellungen ›",
  "Diagnostics ›": "Diagnose ›",
  "Diagnostics": "Diagnose",
  "Connection": "Verbindung",
  "asleep": "im Ruhezustand",
  "Pairing": "Kopplung",
  "Paired ✓": "Gekoppelt ✓",
  "Not paired": "Nicht gekoppelt",
  "Details": "Details",
  "Firmware": "Firmware",
  "WiFi": "WLAN",
  "Backend": "Dienst",
  "Control writes": "Steuerbefehle",
  "Pair…": "Koppeln…",
  "Unpair…": "Entkoppeln…",
  "Unpair the camper unit? Data stops until you pair again.":
    "Camper-Einheit entkoppeln? Bis zum erneuten Koppeln kommen keine Daten.",

  // --- word producers (onoff / yn / positions / small values) -------------------------------
  "On": "An",
  "Off": "Aus",
  "off": "aus",
  "yes": "ja",
  "no": "nein",
  "none": "keine",
  "not installed": "nicht verbaut",
  "Open": "Geöffnet",
  "Closed": "Geschlossen",
  "Middle": "Zwischenposition",
  "Error": "Fehler",
  "Other": "Unbekannt",
  "Ignition on": "Zündung an",
  "Ignition off": "Zündung aus",
  "level": "Stufe",
  "Active": "Aktiv",
  "Inactive": "Inaktiv",
  "Fresh": "Frisch",
  "(last meas.)": "(zuletzt gem.)",
  "Battery": "Batterie",
  "def": "Std",
  "unknown": "unbekannt",
  "just now": "gerade eben",

  // --- feature titles (tiles + screen headers) ----------------------------------------------
  "Cooler": "Kühlbox",
  "Camping mode": "Campingmodus",
  "Lighting": "Beleuchtung",
  "Air heater": "Luftstandheizung",
  "Water": "Wasser",
  "Energy": "Energie",
  "Roof": "Aufstelldach",

  // --- cooler --------------------------------------------------------------------------------
  "Refrigerator box": "Kühlbox",
  "Cooling level": "Kühlstufe",
  "Quiet mode": "Flüstermodus",
  "Normal": "Normal",
  "Manual": "Manuell",
  "Automatic": "Automatisch",
  "Quiet mode starts at": "Flüstermodus startet um",
  "Quiet mode ends at": "Flüstermodus endet um",
  "Cooling starts at": "Kühlen startet um",
  "Start timer": "Timer starten",
  "Cancel timer": "Timer abbrechen",
  "Cancel": "Abbrechen",
  "Refrigerator box door": "Kühlbox-Tür",
  "⚠ Open": "⚠ Offen",
  "Timer": "Timer",
  "Automatic quiet mode": "Automatischer Flüstermodus",
  "⚠ Please close the refrigerator box door fully": "⚠ Die Tür der Kühlbox bitte vollständig schließen",
  "⚠ Refrigerator box in emergency mode": "⚠ Kühlbox im Notbetrieb",
  "⚠ Refrigerator box error — please visit a workshop": "⚠ Kühlbox-Fehler — bitte Werkstatt aufsuchen",
  "Set the refrigerator box's quiet mode? Not yet verified on the van. Continue?":
    "Flüstermodus der Kühlbox setzen? Am Fahrzeug noch nicht verifiziert. Fortfahren?",
  "Set the automatic quiet mode start to {h}:00? Not verified on the van. Continue?":
    "Start des automatischen Flüstermodus auf {h}:00 setzen? Am Fahrzeug nicht verifiziert. Fortfahren?",
  "Set the automatic quiet mode end to {h}:00? Not verified on the van. Continue?":
    "Ende des automatischen Flüstermodus auf {h}:00 setzen? Am Fahrzeug nicht verifiziert. Fortfahren?",
  "Set the timer so cooling starts at {t}? Not yet verified on the van. Continue?":
    "Timer setzen, damit das Kühlen um {t} startet? Am Fahrzeug noch nicht verifiziert. Fortfahren?",
  "{b}? Not yet verified on the van. Continue?":
    "{b}? Am Fahrzeug noch nicht verifiziert. Fortfahren?",

  // --- camping mode --------------------------------------------------------------------------
  "Lights off when front doors open": "Licht aus, wenn vordere Türen öffnen",
  "Rear USB ports": "Hintere USB-Anschlüsse",
  "Restore camping after you park": "Campingmodus nach dem Parken wiederherstellen",
  "⟳ will restore on park": "⟳ wird beim Parken wiederhergestellt",
  "Auto camper on": "Auto-Campingmodus an",
  "Auto camper off": "Auto-Campingmodus aus",
  "Couldn't change auto camper": "Auto-Campingmodus konnte nicht geändert werden",

  // --- lighting ------------------------------------------------------------------------------
  "All lights": "Alle Lichter",
  "Profile": "Profil",
  "Save current as": "Aktuelles speichern als",
  "Profile…": "Profil…",
  "Interior lighting": "Innenlicht",
  "Wake-up light": "Wecklicht",
  "Wake-up time": "Weckzeit",
  "Wake-up brightness": "Weckhelligkeit",
  "{n} min": "{n} Min.",
  "Wake-up settings not known yet — the unit has not reported them":
    "Wecklicht-Einstellungen noch nicht bekannt — die Einheit hat sie nicht gemeldet",
  "Lead time": "Vorlaufzeit",
  "Brightness": "Helligkeit",
  "Vehicle area": "Fahrzeugbereich",
  "Living area reading lights": "Leselichter Wohnraum",
  "Kitchen background lighting": "Ambientelicht Küche",
  "Pop-up roof reading lights": "Leselichter Aufstelldach",
  "Pop-up roof background lighting": "Ambientelicht Aufstelldach",
  "Lighting & sliding door": "Licht & Schiebetür",
  "Functions & settings": "Funktionen & Einstellungen",
  "Empty — save it under Functions & settings": "Leer — unter Funktionen & Einstellungen speichern",
  "Wake-up light {time}": "Wecklicht {time}",
  "Wake-up light off": "Wecklicht aus",
  "Sliding door light on": "Schiebetür-Licht an",
  "Sliding door light off": "Schiebetür-Licht aus",
  "Opening sliding door activates the rear interior lights.":
    "Beim Öffnen der Schiebetür wird die hintere Innenbeleuchtung eingeschaltet.",
  // no app string (the app hides ECO instead of refusing) — proposal
  "ECO needs a solar panel fitted — the unit reports none (or has not reported it yet), so the app would not offer ECO":
    "ECO braucht eine Solaranlage — die Einheit meldet keine (oder noch nichts), daher bietet die App ECO nicht an",
  "this favourite is empty on the unit — save it first":
    "Dieser Favorit ist auf der Einheit leer — speichere ihn zuerst",
  "the wake-up light needs at least one vehicle area":
    "Das Wecklicht braucht mindestens einen Fahrzeugbereich",
  // refusal reasons a wake-up edit can get (ESP clock / no config reported); no app string — owner-confirmed 2026-10-08
  "the wake-up light needs the time from the web page — set it there":
    "Das Wecklicht braucht die Uhrzeit der Webseite — dort einstellen",
  "wake-up config not known yet (the unit has not reported it): give on|off with the edit":
    "Wecklicht-Einstellungen noch nicht bekannt (die Einheit hat sie nicht gemeldet): Ein/Aus mit angeben",
  "Reading lights": "Leselichter",
  "Kitchen": "Küche",
  "Pop-up roof": "Aufstelldach",
  "Exterior light": "Außenlicht",
  "Left": "Links",
  "Right": "Rechts",
  "Front passenger": "Beifahrer",
  "Background lighting": "Ambientelicht",
  "Cabinet": "Schrank",
  "Cooking": "Kochen",
  "Reading light": "Leselicht",
  "Rear surroundings": "Umgebung hinten",
  "Entrance": "Eingang",
  "only when the pop-up roof is open": "nur bei geöffnetem Aufstelldach",
  ["Overwrite profile {n} with the current lamp levels? This writes to the unit and is not yet "
    + "verified on the van. Continue?"]:
    "Profil {n} mit den aktuellen Lampenwerten überschreiben? Dies schreibt auf die Einheit und ist "
    + "am Fahrzeug noch nicht verifiziert. Fortfahren?",

  // --- air heater ----------------------------------------------------------------------------
  "Immediate heating": "Sofortheizen",
  "Continuous heating": "Dauerbetrieb",
  "Can only be started from inside the vehicle": "Kann nur im Fahrzeug aktiviert werden",
  "Turn off continuous heating? It can only be turned back on from inside the vehicle. Continue?":
    "Dauerbetrieb ausschalten? Er kann nur im Fahrzeug wieder eingeschaltet werden. Fortfahren?",
  "Heating temperature": "Heizstufe",
  "Run time": "Laufzeit",
  "Remaining": "Restlaufzeit",
  "Start heating at": "Heizen startet um",
  "Level": "Stufe",
  "Stop timer": "Timer stoppen",
  "Active • {n} min remaining": "Aktiv • Restlaufzeit: {n} min",
  "Inactive • Timer: {t}": "Inaktiv • Timer: {t}",
  "Active • Remaining time: {n} min • Timer starts: {t}": "Aktiv • Restlaufzeit: {n} min • Timer startet: {t}",
  "Active • Continuous heating • Timer starts in {t}": "Aktiv • Dauerbetrieb • Timer startet in {t}",
  "Turn off continuous heating? You can only turn continuous heating on again using the controls in your California.":
    "Dauerbetrieb ausschalten? Den Dauerbetrieb können Sie nur über die Bedienelemente in Ihrem California wieder einschalten.",
  "Apply new settings now? Resetting the duration. The heating will stay on for {n} minutes.":
    "Neue Einstellungen jetzt übernehmen? Die Laufzeit wird zurückgesetzt. Die Heizung bleibt {n} Minuten eingeschaltet.",
  "Continuous heating will turn off when the timer ends. Would you like to proceed?":
    "Der Dauerbetrieb endet, wenn der Timer abläuft. Möchten Sie fortfahren?",
  "Not available during continuous heating": "Im Dauerbetrieb nicht verfügbar",
  "Stop the timer first": "Zuerst den Timer stoppen",
  // server refusals (control.REASON_AIRHEATER_*), toasted through t()
  "the auxiliary air heater cannot be activated when the engine is running or when the auxiliary water heater is activated":
    "die Luftstandheizung kann bei laufendem Motor oder aktivierter Wasser-Standheizung nicht eingeschaltet werden",
  "the run time cannot be changed while continuous heating is on": "die Laufzeit kann im Dauerbetrieb nicht geändert werden",
  "the start time cannot be changed while the timer is on (stop the timer first)":
    "die Startzeit kann bei aktivem Timer nicht geändert werden (zuerst den Timer stoppen)",
  "⚠ Battery voltage too low — charge the second battery or connect external power": "⚠ Batteriespannung zu niedrig — Zweitbatterie laden oder externe Stromquelle anschließen",
  "⚠ Low fuel — the heater switched off, please refuel": "⚠ Kraftstoffstand niedrig — die Heizung wurde abgeschaltet, bitte tanken",
  "⚠ Auxiliary air heater fault — please contact your workshop": "⚠ Störung der Luftstandheizung — bitte Werkstatt kontaktieren",
  "⚠ Max. operating time reached — the heater switched off, drive ≥ 5 km/h to re-enable": "⚠ Max. Betriebsdauer erreicht — die Heizung wurde abgeschaltet, ab 5 km/h wieder einschaltbar",
  "⚠ Heater deactivated — not while the engine or the auxiliary water heater is running": "⚠ Luftstandheizung deaktiviert — nicht bei laufendem Motor oder aktiver Wasser-Zusatzheizung",
  "⚠ Auxiliary air heater deactivated due to engine running.": "⚠ Luftstandheizung durch Motorlauf deaktiviert.",
  "⚠ Auxiliary air heater deactivated due to activation of the auxiliary heater.": "⚠ Luftstandheizung deaktiviert durch Aktivierung der Standheizung.",
  "⚠ Heater error": "⚠ Heizungsfehler",
  "⚠ Battery is flat. Charge now!": "⚠ Batterie ist leer. Jetzt laden!",
  "⚠ Something wrong with second battery. Please visit a workshop.": "⚠ Zweitbatterie. Bitte Werkstatt aufsuchen.",
  "⚠ The charging cable is still plugged into the vehicle's external socket. Please remove it.": "⚠ Das Ladekabel steckt noch in der Außensteckdose des Fahrzeugs. Bitte abziehen.",
  "⚠ Charging current is limited. Ambient temperature is too high.": "⚠ Ladestrom ist begrenzt. Umgebungstemperatur ist zu hoch.",
  "⚠ External power source device not functioning. Please visit a workshop.": "⚠ Landstromgerät ohne Funktion. Bitte Werkstatt aufsuchen.",
  "⚠ Charging restricted while the vehicle is moving. Please visit a workshop.": "⚠ Laden während der Fahrt eingeschränkt. Bitte Werkstatt aufsuchen.",
  "⚠ Solar inverter not working. Please visit a workshop.": "⚠ Solarwandler ohne Funktion. Bitte Werkstatt aufsuchen.",
  "⚠ Battery is not charging. Please reduce power consumption.": "⚠ Batterie wird nicht geladen. Bitte Stromverbrauch reduzieren.",
  "⚠ Additional battery: deep discharge protection is active. Please visit a workshop.": "⚠ Zweitbatterie: Tiefentladungsschutz ist aktiv. Bitte Werkstatt aufsuchen.",
  "⚠ Additional battery: charging required. Power consumers will switch off.": "⚠ Zweitbatterie: Ladung notwendig. Stromverbraucher werden abgeschaltet.",
  "⚠ External power source is currently unavailable.": "⚠ Landstrom ist gerade nicht verfügbar.",
  "⚠ Second battery warning level 2": "⚠ Zweitbatterie Warnstufe 2",
  "⚠ Pump protection is active. Please fill up fresh water.": "⚠ Pumpenschutz ist aktiv. Bitte Frischwasser nachfüllen.",
  "⚠ Fill level sensor in fresh water tank. Emergency water pump operation possible. Please visit a workshop.": "⚠ Füllstandsensor im Frischwassertank. Notbetrieb der Wasserpumpe möglich. Bitte Werkstatt aufsuchen.",
  "⚠ Unknown fresh water error.": "⚠ Unbekannter Frischwasser-Fehler.",
  "⚠ Fresh water pump. Please visit a workshop.": "⚠ Frischwasserpumpe. Bitte Werkstatt aufsuchen.",
  "⚠ Fresh water is empty. Please refill the fresh water tank.": "⚠ Frischwasser ist leer. Bitte Frischwassertank nachfüllen.",
  "⚠ Grey water tank is full. Please empty.": "⚠ Grauwassertank ist voll. Bitte entleeren.",
  "⚠ Fill level sensor in waste water tank. Please visit a workshop.": "⚠ Fehler: Füllstandsensor im Abwassertank. Bitte Werkstatt aufsuchen.",
  "⚠ General grey water error. Please visit a workshop.": "⚠ Allgemeiner Grauwasser-Fehler. Bitte Werkstatt aufsuchen.",
  "Start the air heater (it burns fuel)? Continue?":
    "Die Luftstandheizung starten (sie verbrennt Kraftstoff)? Fortfahren?",

  // --- water ---------------------------------------------------------------------------------
  "Fresh water": "Frischwasser",
  "Waste water": "Grauwasser",
  "🕒 last measured": "🕒 zuletzt gemessen",
  "🕒 measured {ago}": "🕒 {ago} gemessen",

  // --- external sensors (the ESP's ext, R_FW_SENSORS) ---------------------------------------
  // Victron charge states in VictronConnect's German words (Bulk/Absorption/Float)
  "Sensors": "Sensoren",
  "Solar yield today": "Solarertrag heute",
  "Battery sensor": "Batteriesensor",
  "⚠ Sensor battery low: {list}": "⚠ Sensorbatterie schwach: {list}",
  "Temperature": "Temperatur",
  "Humidity": "Luftfeuchte",
  "Solar charger error {n}": "Solarladeregler-Fehler {n}",
  "bulk": "Konstantstrom",
  "absorption": "Konstantspannung",
  "float": "Erhaltungsladung",
  "storage": "Lagerung",
  "equalize": "Ausgleichsladung",
  "starting up": "Startet",
  "recondition": "Regeneration",
  "external control": "Externe Steuerung",
  "Charge phase": "Ladephase",
  "fault": "Fehler",
  "error {n}": "Fehler {n}",

  // --- energy --------------------------------------------------------------------------------
  "Energy mode": "Energiemodus",
  "Max": "MAX",
  "ECO": "ECO",
  "Second battery": "Zweitbatterie",
  "Second battery power": "Zweitbatterie-Leistung",
  "House load": "Bordverbrauch",
  "Time remaining": "Restzeit",
  "Starter battery": "Starterbatterie",
  "Starter power": "Starter-Leistung",
  "Vehicle power": "Fahrzeugstrom",
  "Shore power": "Landstrom",
  "Solar power": "Solarstrom",
  "Issues": "Probleme",
  "Starter data age": "Alter der Starterdaten",
  // charger/source state words (dcdc/shore/solar), composed as "<state> (W · A)"
  "active": "aktiv",
  "inactive": "inaktiv",
  "standby": "bereit",
  "on": "an",
  "error": "Fehler",
  "🕒 stale (starter asleep)": "🕒 veraltet (Starter im Ruhezustand)",
  ["Set the energy management mode? This control is derived from the app and not yet verified on "
    + "the van. Continue?"]:
    "Energiemanagement-Modus setzen? Diese Funktion ist abgeleitet und am Fahrzeug noch nicht "
    + "verifiziert. Fortfahren?",

  // --- roof ----------------------------------------------------------------------------------
  "Position": "Position",
  "Safety valid": "Sicherheit gültig",
  "Alert": "Warnung",
  "⚠ Roof moved too often — available again in a few minutes":
    "⚠ Aufstelldach wurde zu oft bewegt — in wenigen Minuten wieder verfügbar",
  "⚠ Pop-up roof error — please visit a workshop": "⚠ Fehler beim Aufstelldach — bitte Werkstatt aufsuchen",
  "⚠ Pop-up roof is open — close it before moving the vehicle":
    "⚠ Aufstelldach ist offen — vor Fahrtbeginn schließen",
  "⚠ Check the pop-up roof — jammed or blocked": "⚠ Aufstelldach prüfen — klemmt oder ist blockiert",
  "⚠ Secure the pop-up roof manually (see operating manual)":
    "⚠ Aufstelldach manuell sichern (siehe Bedienungsanleitung)",
  "⚠ Function currently unavailable": "⚠ Funktion zurzeit nicht möglich",
  "⚠ Battery low — run the engine": "⚠ Batterie schwach — Motorlauf durchführen",
  "Please check before opening the pop-up roof: sufficient space above? Access board open? Window or vehicle door open?":
    "Bitte vor dem Öffnen des Aufstelldachs prüfen: Ausreichend Platz über dem Aufstelldach? Durchstiegsboard schon offen? Fenster oder Fahrzeugtür schon offen?",
  "Roof control is safety-sensitive and not live-verified.":
    "Die Dachsteuerung ist sicherheitskritisch und nicht live-verifiziert.",
  "open": "öffnen",
  "close": "schließen",
  "stop": "stopp",
  "Press and hold Open or Close: the roof moves while you hold and stops when you release. Keep the vehicle in view and avoid distraction during operation.":
    "Öffnen oder Schließen gedrückt halten: Das Dach bewegt sich, solange Sie halten, und stoppt beim "
    + "Loslassen. Behalten Sie das Fahrzeug im Blick und lassen Sie sich während der Bedienung nicht ablenken.",
  "Please switch on the ignition to operate the pop-up roof.":
    "Bitte schalten Sie die Zündung ein, um das Aufstelldach zu bedienen.",

  // --- vehicle -------------------------------------------------------------------------------
  "Ignition": "Zündung",
  "Model": "Modell",
  "Level indicator (roll / pitch)": "Niveauanzeige (Roll / Nick)",
  "roll": "Roll",
  "pitch": "Nick",
  "Signal unavailable. Ignition is off.": "Signal nicht verfügbar. Zündung ist aus.",
  "Vehicle clock": "Fahrzeuguhr",
  "  ⚠ untested": "  ⚠ ungetestet",
  "  ✓ tested": "  ✓ getestet",

  // --- banners (firmware / anchors) ---------------------------------------------------------
  "⚠ Untested firmware — unit reports amb {amb} · comm {comm} (validated on {tested}); readings may be off.":
    "⚠ Ungetestete Firmware — Einheit meldet Umg. {amb} · Komm {comm} (validiert auf {tested}); Werte können abweichen.",
  "⚠ Implausible reading(s): {list} — possible decode drift.":
    "⚠ Unplausible Messwerte: {list} — mögliche Dekodierungsabweichung.",
  "Loading…": "Wird geladen…",
  "Connect the fast BLE session (warm it before controlling)":
    "Schnelle BLE-Sitzung verbinden (vor dem Steuern vorwärmen)",
  "Disconnect — release this session now (it also auto-releases when idle)":
    "Trennen — diese Sitzung jetzt freigeben (im Leerlauf geschieht das automatisch)",

  // --- toasts / status / command feedback ----------------------------------------------------
  "✓ Applied": "✓ Übernommen",
  "Sent — check the lamp": "Gesendet — prüfe die Lampe",
  "Sent — the unit didn't confirm it": "Gesendet — die Einheit hat es nicht bestätigt",
  "Command failed": "Befehl fehlgeschlagen",
  "Read-only mode — writes are disabled": "Nur-Lesen-Modus — Schreibzugriffe sind deaktiviert",
  // the ESP satellite's own answers (app.js ELSEWHERE / CMD_ERRORS; the app has no such strings —
  // proposals, see the PR body).
  "Only via buspi or the app": "Nur über buspi oder die App",
  "Controls work only on your home WiFi — not over the setup hotspot":
    "Steuerung nur im eigenen WLAN — nicht über den Einrichtungs-Hotspot",
  "The satellite is still sending the previous command — try again in a moment":
    "Der Satellit sendet noch den vorherigen Befehl — gleich noch einmal versuchen",
  "Not connected to the camper unit yet — try again in a few seconds":
    "Noch nicht mit der Camper-Einheit verbunden — in ein paar Sekunden noch einmal versuchen",
  "The passcode has 6 digits": "Der Passcode hat 6 Ziffern",
  "Pairing request failed": "Kopplungsanfrage fehlgeschlagen",

  // --- banners -------------------------------------------------------------------------------
  "Satellite — display only": "Satellit — nur Anzeige",
  "🔒 Read-only — control is disabled on this daemon.":
    "🔒 Nur-Lesen — die Steuerung ist auf diesem Dienst deaktiviert.",
  "Offline — van asleep. Last data {clock} ({ago}).":
    "Offline — Fahrzeug im Ruhezustand. Letzte Daten {clock} ({ago}).",
  "Offline — no data yet (van asleep since the monitor started). Checked {clock}.":
    "Offline — noch keine Daten (Fahrzeug seit dem Start im Ruhezustand). Geprüft {clock}.",
  "Not paired yet — no data.": "Noch nicht gekoppelt — keine Daten.",
  "Connecting… Last data {clock} ({ago}).": "Verbindung wird aufgebaut… Letzte Daten {clock} ({ago}).",
  "Disconnected to save energy": "Verbindung getrennt, um Energie zu sparen",
  "Turn on camping mode to stay connected.": "Schalte den Campingmodus ein, um verbunden zu bleiben.",
  "Turn on camping mode to stay connected. Last data {clock} ({ago}).": "Schalte den Campingmodus ein, um verbunden zu bleiben. Letzte Daten {clock} ({ago}).",
  "Next reading in {next} min.": "Nächste Ablesung in {next} Min.",
  "Reconnect": "Neu verbinden",
  "Open camping mode": "Campingmodus öffnen",
  "power saving": "Energiesparen",
  "reconnecting…": "verbinde neu…",
  "Connecting…": "Verbindung wird aufgebaut…",
  "Disconnecting…": "Trenne …",
  "Couldn't change the Bluetooth connection": "Bluetooth-Verbindung konnte nicht geändert werden",
  "Dismiss": "Ausblenden",
  "⚠ {name} not reachable since {since}. Last data {clock} ({ago}).":
    "⚠ {name} nicht erreichbar seit {since}. Letzte Daten {clock} ({ago}).",
  "⚠ {name} not reachable since {since}.": "⚠ {name} nicht erreichbar seit {since}.",
  "Satellite": "Satellit",
  "{m} min ago": "vor {m} Min",
  "{h} h ago": "vor {h} Std",
  "{d} d ago": "vor {d} T",

  // --- session pill --------------------------------------------------------------------------
  "🔌 Disconnected": "🔌 Getrennt",
  "🛰 Satellite mode": "🛰 Satellit-Modus",
  "🛰 Satellite mode — Pi data from {clock} ({ago}).": "🛰 Satellit-Modus — Pi-Daten von {clock} ({ago}).",
  "🟢 Live · fast": "🟢 Live · schnell",
  "🟡 Connecting": "🟡 Verbindung wird aufgebaut",
  "⚪ Asleep — tap to wake": "⚪ Ruhezustand — zum Aufwecken tippen",

  // --- pairing wizard ------------------------------------------------------------------------
  "Pair the camper unit": "Camper-Einheit koppeln",
  "Close": "Schließen",
  ["On the camper unit open Einstellungen → Bluetooth → Gerät verbinden. It shows "
    + "“Passcode: ---” until buspi connects."]:
    "Öffne an der Camper-Einheit Einstellungen → Bluetooth → Gerät verbinden. Dort steht "
    + "„Passcode: ---“, bis buspi sich verbindet.",
  ["Close the California On Tour app while pairing — its reconnects can collide with the "
    + "passkey window."]:
    "Schließe während der Kopplung die California-On-Tour-App — ihre Verbindungsversuche können "
    + "das Passcode-Fenster stören.",
  ["Stop other Bluetooth scanners on this Pi during pairing (for example the Home Assistant "
    + "Bluetooth integration)."]:
    "Beende während der Kopplung andere Bluetooth-Scanner auf diesem Pi (zum Beispiel die "
    + "Home-Assistant-Bluetooth-Integration).",
  // the satellite's own variants (R_FW_PAIRING_WIZARD)
  ["On the camper unit open Einstellungen → Bluetooth → Gerät verbinden. It shows "
    + "“Passcode: ---” until the satellite connects."]:
    "Öffne an der Camper-Einheit Einstellungen → Bluetooth → Gerät verbinden. Dort steht "
    + "„Passcode: ---“, bis der Satellit sich verbindet.",
  ["If a Raspberry Pi with calictl runs near the van, stop it during pairing — its Bluetooth "
    + "activity can collide with the passkey window."]:
    "Läuft ein Raspberry Pi mit calictl in der Nähe des Fahrzeugs, stoppe ihn während der "
    + "Kopplung — seine Bluetooth-Aktivität kann das Passcode-Fenster stören.",
  "Saved on the satellite — survives a restart. No further action needed.":
    "Auf dem Satelliten gespeichert — übersteht einen Neustart. Keine weitere Aktion nötig.",
  ["Check that “Gerät verbinden” is open on the unit, that the satellite is in range, and that "
    + "no phone is connected to the unit."]:
    "Prüfe, dass „Gerät verbinden“ an der Camper-Einheit geöffnet ist, dass der Satellit in "
    + "Reichweite ist und dass kein Handy mit der Camper-Einheit verbunden ist.",
  ["The unit may be asleep, or a phone or a Raspberry Pi with calictl may still hold its single "
    + "connection. Wake the unit at its panel, disconnect the phone, then try again. An existing "
    + "pairing is kept."]:
    "Die Camper-Einheit schläft vielleicht, oder ein Handy oder ein Raspberry Pi mit calictl belegt "
    + "noch ihre einzige Verbindung. Wecke die Camper-Einheit an ihrem Bildschirm, trenne das Handy "
    + "und versuche es erneut. Eine bestehende Kopplung bleibt erhalten.",
  "I'm on that screen": "Ich bin auf diesem Bildschirm",
  "Pair now": "Jetzt koppeln",
  "Searching…": "Suche…",
  "Connecting to the unit…": "Verbindung wird aufgebaut…",
  ["Enter the passcode now shown on the camper unit (it replaced ---). "
    + "A fresh code each attempt."]:
    "Gib den Passcode ein, der jetzt auf der Camper-Einheit steht (er hat --- ersetzt). "
    + "Bei jedem Versuch ein neuer Code.",
  "Send": "Senden",
  "Pairing…": "Kopplung läuft…",
  "Verifying…": "Wird geprüft…",
  "Resetting…": "Wird zurückgesetzt…",
  "✓ Paired — ": "✓ Gekoppelt — ",
  "paired — address cache unavailable (see logs)":
    "gekoppelt — Adress-Cache nicht verfügbar (siehe Logs)",
  "Saved to the daemon — survives a reboot. No further action needed.":
    "Im Dienst gespeichert — übersteht einen Neustart. Keine weitere Aktion nötig.",
  "Advanced": "Erweitert",
  ["Only needed if you reflash the Pi (a fresh install wipes the saved pairing). "
    + "Set it in /etc/buspi/calictl.env to survive that."]:
    "Nur nötig, wenn du den Pi neu aufsetzt (eine Neuinstallation löscht die gespeicherte "
    + "Kopplung). Trage es in /etc/buspi/calictl.env ein, damit es das übersteht.",
  "Error: ": "Fehler: ",
  "No vehicle found.": "Kein Fahrzeug gefunden.",
  "The code was not entered in time.": "Der Code wurde nicht rechtzeitig eingegeben.",
  "The unit was found. Press Try again and type the new code at once.": "Die Camper-Einheit wurde gefunden. Tippe auf Erneut versuchen und gib den neuen Code sofort ein.",
  "New code": "Neuer Code",
  "Something went wrong. Try again.": "Etwas ist schiefgelaufen. Versuche es erneut.",
  "Could not connect to the camper unit.": "Keine Verbindung zur Camper-Einheit.",
  "Pairing was refused.": "Kopplung abgelehnt.",
  "Could not verify the pairing.": "Kopplung konnte nicht verifiziert werden.",
  ["Check that “Gerät verbinden” is open on the unit, that buspi is in range, and that no "
    + "phone is connected to the unit."]:
    "Prüfe, dass „Gerät verbinden“ an der Camper-Einheit geöffnet ist, dass buspi in Reichweite "
    + "ist und dass kein Handy mit der Camper-Einheit verbunden ist.",
  ["The unit may be asleep, a phone may still hold its single connection, or another app on "
    + "this Pi keeps Bluetooth scanning. Wake the unit at its panel, disconnect the phone, pause "
    + "other Bluetooth apps, then try again. An existing pairing is kept."]:
    "Die Camper-Einheit schläft vielleicht, ein Handy belegt noch ihre einzige Verbindung, oder "
    + "eine andere App auf diesem Pi sucht weiter nach Bluetooth-Geräten. Wecke die Camper-Einheit "
    + "an ihrem Bildschirm, trenne das Handy, pausiere andere Bluetooth-Apps und versuche es "
    + "erneut. Eine bestehende Kopplung bleibt erhalten.",
  "Enter the 6-digit passcode shown on the unit.":
    "Gib den 6-stelligen Passcode ein, den die Camper-Einheit anzeigt.",
  "Confirm the unpair first.": "Bestätige zuerst das Entkoppeln.",
  "The daemon did not answer the pairing request. Try again.":
    "Der Dienst hat auf die Kopplungsanfrage nicht geantwortet. Versuche es erneut.",
  ["Wrong passcode, or the unit left pairing mode. Reopen “Gerät verbinden” on the unit and "
    + "try again."]:
    "Falscher Passcode, oder die Camper-Einheit hat den Kopplungsmodus verlassen. Öffne „Gerät "
    + "verbinden“ an der Camper-Einheit erneut und versuche es noch einmal.",
  ["The pairing was made but the unit did not answer. Try again; if it repeats, unpair and pair "
    + "again."]:
    "Die Kopplung wurde hergestellt, aber die Camper-Einheit hat nicht geantwortet. Versuche es "
    + "erneut; wenn das wiederholt passiert, entkopple und kopple neu.",
  "Try again": "Erneut versuchen",
  ["Another app on this Pi keeps Bluetooth scanning — pairing will likely fail until it stops "
    + "(for example the Home Assistant Bluetooth integration)."]:
    "Eine andere App auf diesem Pi sucht dauerhaft nach Bluetooth-Geräten — die Kopplung "
    + "schlägt wahrscheinlich fehl, bis sie stoppt (zum Beispiel die "
    + "Home-Assistant-Bluetooth-Integration).",
  "No camper unit is paired yet.": "Noch keine Camper-Einheit gekoppelt.",

  // --- disabled-control reasons --------------------------------------------------------------
  "Turn camping mode on first": "Zuerst Campingmodus einschalten",
  "Only possible when stationary": "Nur im Stand möglich",
  "Switch the refrigerator box on first": "Zuerst die Kühlbox einschalten",
  "Switch the refrigerator box off first": "Zuerst die Kühlbox ausschalten",
  "Roof move blocked": "Dachbewegung blockiert",

  // --- per-screen Help sheets (⋮ → Help, #314): keys = the HELP texts in app.js ----------------
  ["Each tile is one function of the camper unit; tap it for details. Only functions fitted to this van "
    + "are shown. A ⚠ on a tile means the unit reports a fault there.\n\n"
    + "Sensors: on the ESP satellite, add-on Bluetooth sensors you added in its Satellite settings join the "
    + "screens, named by the alias you gave them: Victron solar charger and battery sensor on Energy, a "
    + "Govee thermometer on Vehicle (its tile then shows the temperature). They are not part of the unit "
    + "and keep updating while it is offline.\n\n"
    + "Offline: the satellite or the Pi cannot reach the unit (out of range, or Bluetooth trouble). "
    + "The page then shows the last data and its age. 🕒 marks a value that was measured earlier, not live. "
    + "Still offline while the van is in use? Check the pairing in Device status.\n\n"
    + "Not paired: no camper unit is paired yet, so there is no data; tap Pair… on the "
    + "banner, or in Device status.\n\n"
    + "Not reachable: this page cannot reach calictl or the satellite (WiFi, Tailscale, power). The van "
    + "itself may be fine.\n\n"
    + "Read-only: control writes are switched off on calictl or the satellite; values still update. An untested-firmware "
    + "warning means the unit runs software this project was not validated on, so decoded values may be off."]:
    "Jede Kachel ist eine Funktion der Camper-Einheit; tippe darauf für Details. Es werden nur "
    + "Funktionen angezeigt, die in diesem Fahrzeug verbaut sind. Ein ⚠ auf einer Kachel heißt, dass "
    + "die Einheit dort eine Störung meldet.\n\n"
    + "Sensoren: Auf dem ESP-Satelliten erscheinen Bluetooth-Sensoren, die du in seinen Satellit-Einstellungen "
    + "hinzugefügt hast, mit dem vergebenen Alias auf den Bildschirmen: Victron-Solarladeregler und "
    + "-Batteriesensor unter Energie, ein Govee-Thermometer unter Fahrzeug (die Kachel zeigt dann die "
    + "Temperatur). Sie gehören nicht zur Einheit und aktualisieren sich auch, wenn sie offline ist.\n\n"
    + "Offline: Der Satellit oder der Pi erreicht die Einheit nicht (außer Reichweite oder ein "
    + "Bluetooth-Problem). Die Seite zeigt dann die letzten "
    + "Daten und ihr Alter. 🕒 kennzeichnet einen Wert, der früher gemessen wurde, nicht "
    + "live. Trotz benutztem Fahrzeug offline? Prüfe die Kopplung im Gerätestatus.\n\nNicht gekoppelt: "
    + "Es ist noch keine Camper-Einheit gekoppelt, daher gibt es keine Daten; kopple sie über den "
    + "Hinweis oder im Gerätestatus (jeweils Koppeln…).\n\nNicht erreichbar: Diese Seite erreicht calictl oder den "
    + "Satelliten nicht (WLAN, Tailscale, Strom). Dem Fahrzeug selbst geht es womöglich gut.\n\n"
    + "Nur-Lesen: Steuerbefehle sind auf calictl bzw. dem Satelliten abgeschaltet; die Werte aktualisieren "
    + "sich trotzdem. Eine Warnung zu ungetesteter Firmware heißt, dass die Einheit Software nutzt, "
    + "auf der dieses Projekt nicht validiert wurde; dekodierte Werte können abweichen.",
  ["Camper unit: Connection is online while the Bluetooth link to the unit works; asleep usually means the "
    + "parked unit sleeps; not paired means no unit is paired yet. Last update is the age of the newest data. "
    + "Pairing says whether calictl or the satellite is paired with a unit (Details shows its Bluetooth "
    + "address). Pair… and Unpair… are here. Still offline while the van is in use? Check the pairing "
    + "here: a reset of the unit's Bluetooth ends it; unpair, then pair again.\n\n"
    + "Satellite (on the ESP satellite): its firmware, WiFi network, uptime, clock, microSD log and "
    + "battery. Satellite settings › opens its settings: WiFi (change the network there), restore "
    + "camping after you park, screen, firmware update, usage data and sensors. Diagnostics › shows its "
    + "raw values for troubleshooting (memory, CPU, log number, screen sensors).\n\n"
    + "buspi (on the Pi): the calictl backend that serves this page, and whether control writes are on."]:
    "Camper-Einheit: Die Verbindung ist online, solange die Bluetooth-Verbindung zur Einheit steht; "
    + "im Ruhezustand heißt meist, dass die geparkte Einheit schläft; nicht gekoppelt heißt, dass noch "
    + "keine Einheit gekoppelt ist. Letzte Aktualisierung ist das Alter der neuesten Daten. Kopplung "
    + "zeigt, ob calictl oder der Satellit mit einer Einheit gekoppelt ist (Details zeigt ihre "
    + "Bluetooth-Adresse). Koppeln… und Entkoppeln… findest du hier. Trotz benutztem Fahrzeug offline? "
    + "Prüfe hier die Kopplung: ein Bluetooth-Reset der Einheit beendet sie; entkoppeln, dann neu koppeln.\n\n"
    + "Satellit (auf dem ESP-Satelliten): seine Firmware, sein WLAN, Laufzeit, Uhr, das microSD-Log und "
    + "der Akku. Satellit-Einstellungen › öffnet seine Einstellungen: WLAN (dort wechselst du das "
    + "Netzwerk), Campingmodus nach dem Parken wiederherstellen, Bildschirm, Firmware-Update, "
    + "Nutzungsdaten und Sensoren. Diagnose › zeigt seine Rohwerte zur Fehlersuche (Speicher, CPU, "
    + "Log-Nummer, Bildschirmsensoren).\n\n"
    + "buspi (auf dem Pi): der calictl-Dienst, der diese Seite liefert, und ob Steuerbefehle an sind.",
  ["Switch the refrigerator box on or off and set its cooling level.\n\n"
    + "Quiet mode: Off, Manual or Automatic. Manual runs quiet mode for up to 23 hours; Automatic runs it "
    + "between the start and end hour you set. Quiet mode can only be set while the box is on.\n\n"
    + "The timer starts cooling at a set time. It can only be set while the box is off.\n\n"
    + "Quiet mode and timer are not yet verified on the van. Banners show what the unit reports: the door "
    + "is not fully closed, emergency mode, or an error for the workshop."]:
    "Schalte die Kühlbox ein oder aus und stelle die Kühlstufe ein.\n\nFlüstermodus: Aus, Manuell "
    + "oder Automatisch. Manuell läuft der Flüstermodus bis zu 23 Stunden; Automatisch zwischen der "
    + "eingestellten Start- und Endstunde. Den Flüstermodus kannst du nur bei eingeschalteter Kühlbox "
    + "einstellen.\n\nDer Timer startet das Kühlen zu einer festen Uhrzeit. Er lässt sich nur bei "
    + "ausgeschalteter Kühlbox einstellen.\n\nFlüstermodus und Timer sind am Fahrzeug noch nicht "
    + "verifiziert. Hinweise zeigen, was die Einheit meldet: Tür nicht ganz geschlossen, Notbetrieb "
    + "oder ein Fehler für die Werkstatt.",
  ["Camping mode is the unit's master switch for the camper functions. The front-door light setting and "
    + "the rear USB ports only work while it is on; the rear USB ports are off whenever camping mode is off.\n\n"
    + "The unit turns camping mode off when the engine starts and does not allow it while the ignition is "
    + "on: it is only possible when stationary.\n\n"
    + "Restore camping after you park: turns camping mode and the rear USB ports back on once you park "
    + "(ignition off), if the engine had switched them off. It respects a manual off and stands down on "
    + "low battery, so it never fights the unit's power saving."]:
    "Der Campingmodus ist der Hauptschalter der Einheit für die Camper-Funktionen. Die Einstellung "
    + "„Licht aus, wenn vordere Türen öffnen“ und die hinteren USB-Anschlüsse funktionieren nur, solange er an ist; die "
    + "hinteren USB-Anschlüsse sind immer aus, wenn der Campingmodus aus ist.\n\nDie Einheit schaltet "
    + "den Campingmodus beim Motorstart aus und lässt ihn bei eingeschalteter Zündung nicht zu: Er ist "
    + "nur im Stand möglich.\n\nCampingmodus nach dem Parken wiederherstellen: schaltet Campingmodus "
    + "und hintere USB-Anschlüsse wieder ein, sobald du parkst (Zündung aus), falls der Motor sie "
    + "abgeschaltet hatte. Ein manuelles Aus wird berücksichtigt, und bei schwacher Batterie hält sich "
    + "die Funktion zurück, damit sie nie gegen die Energiesparfunktion der Einheit arbeitet.",
  ["All lights switches every lamp on or off. The favourites 1–4 recall light profiles stored on the "
    + "unit; save the current lamp levels to one under Functions & settings.\n\n"
    + "Each lamp has a brightness from 0 (off) to 10 (100 %). The pop-up roof reading light only works "
    + "while the pop-up roof is open.\n\n"
    + "Wake-up light: at the wake-up time the chosen vehicle areas light up to the set brightness; the lead "
    + "time adds a gentle ramp of that many minutes before it. At least one area stays selected.\n\n"
    + "Lighting & sliding door: when on, opening the sliding door switches on the rear interior lights."]:
    "Alle Lichter schaltet jede Leuchte ein oder aus. Die Favoriten 1–4 rufen Lichtprofile ab, die "
    + "auf der Einheit gespeichert sind; die aktuellen Helligkeiten speicherst du unter Funktionen & "
    + "Einstellungen in einem Favoriten.\n\nJede Leuchte hat eine Helligkeit von 0 (aus) bis 10 (100 "
    + "%). Das Leselicht im Aufstelldach funktioniert nur bei geöffnetem Aufstelldach.\n\nWecklicht: "
    + "Zur Weckzeit leuchten die gewählten Fahrzeugbereiche mit der eingestellten Helligkeit; die "
    + "Vorlaufzeit fügt davor ein sanftes Hochdimmen über so viele Minuten hinzu. Mindestens ein "
    + "Bereich bleibt ausgewählt.\n\nLicht & Schiebetür: Wenn an, schaltet das Öffnen der Schiebetür "
    + "die hintere Innenbeleuchtung ein.",
  ["Immediate heating starts the heater now for the set run time (10–120 min). Continuous heating runs "
    + "without a time limit. It can only be started from inside the vehicle; here you can only turn it "
    + "off, and the run time is locked while it runs.\n\n"
    + "Heating temperature is a level from 1 to 9 or HI, not degrees.\n\n"
    + "Timer: set Start heating at, then Start timer. The heater then starts at that time for the run "
    + "time. If continuous heating is on, it turns off when the timer ends.\n\n"
    + "The heater burns fuel, so every start asks first. A ⚠ banner shows why "
    + "the unit refused or stopped it, for example low battery, low fuel or a running engine."]:
    "Sofortheizen startet die Heizung jetzt für die eingestellte Laufzeit (10–120 min). Dauerbetrieb "
    + "läuft ohne Zeitbegrenzung. Er lässt sich nur im Fahrzeug starten; hier kannst du ihn nur "
    + "ausschalten, und die Laufzeit ist gesperrt, solange er läuft.\n\nDie Heizstufe ist eine Stufe "
    + "von 1 bis 9 oder HI, keine Gradzahl.\n\nTimer: Stelle Heizen startet um ein und tippe auf Timer "
    + "starten. Die Heizung startet dann zu dieser Zeit für die Laufzeit. Ist Dauerbetrieb an, "
    + "schaltet er sich am Ende des Timers aus.\n\nDie Heizung verbrennt Kraftstoff, daher fragt jeder "
    + "Start nach. Ein ⚠-Hinweis zeigt, warum die Einheit sie "
    + "abgelehnt oder gestoppt hat, zum Beispiel schwache Batterie, wenig Kraftstoff oder laufender "
    + "Motor.",
  ["Fresh and waste water are read-only. The unit measures the tanks only while the van's water system "
    + "is running. Parked, it keeps its last measurement, so the level can lag until the water system "
    + "runs again: it is read correctly, just not live.\n\n"
    + "🕒 marks such a held value and when it was measured. A drop to about 1 litre while parked is the "
    + "unit's stale value, not a real reading; the last plausible level is kept until a new measurement "
    + "arrives.\n\n"
    + "⚠ banners are the unit's own tank alerts, for example pump protection, tank empty or full, or a "
    + "sensor fault."]:
    "Frisch- und Grauwasser werden nur gelesen. Die Einheit misst die Tanks nur, während die "
    + "Wasseranlage des Fahrzeugs läuft. Geparkt behält sie die letzte Messung, daher kann der Stand "
    + "hinterherhinken, bis die Wasseranlage wieder läuft: Er wird korrekt gelesen, nur nicht "
    + "live.\n\n🕒 kennzeichnet so einen gehaltenen Wert und wann er gemessen wurde. Ein Abfall auf "
    + "etwa 1 Liter im geparkten Fahrzeug ist der veraltete Wert der Einheit, keine echte Messung; der "
    + "letzte plausible Stand bleibt stehen, bis eine neue Messung kommt.\n\n⚠-Hinweise sind die "
    + "eigenen Tankmeldungen der Einheit, zum Beispiel Pumpenschutz, Tank leer oder voll oder ein "
    + "Sensorfehler.",
  ["Second battery is the leisure battery; it is measured all the time. The starter battery is only "
    + "measured with the engine running, so parked it keeps its last values (🕒 stale).\n\n"
    + "The battery bars come from a coarse level shown in 10 % steps, as in the app, not from a precise "
    + "percentage. Voltages and currents are in volts and amps.\n\n"
    + "Vehicle power is the charger fed by the alternator while the engine runs. Shore and solar power "
    + "appear only if fitted. House load is derived: what the chargers deliver minus what reaches the "
    + "second battery. Issues lists the unit's own warnings.\n\n"
    + "The energy mode is not yet verified on the van, and the unit can lock it."]:
    "Die Zweitbatterie wird ständig gemessen. Die Starterbatterie wird nur bei laufendem Motor "
    + "gemessen, geparkt behält sie daher ihre letzten Werte (🕒 veraltet).\n\nDie Batteriebalken "
    + "beruhen auf einer groben Stufe, angezeigt in 10-%-Schritten wie in der App, nicht auf einem "
    + "genauen Prozentwert. Spannungen und Ströme sind in Volt und Ampere.\n\nFahrzeugstrom ist das "
    + "Ladegerät, das bei laufendem Motor von der Lichtmaschine gespeist wird. Landstrom und "
    + "Solarstrom erscheinen nur, wenn verbaut. Der Bordverbrauch ist abgeleitet: was die Ladegeräte liefern, abzüglich dessen, was "
    + "die Zweitbatterie erreicht. Probleme listet die eigenen Warnungen der "
    + "Einheit.\n\nDer Energiemodus ist am Fahrzeug noch nicht verifiziert, und die Einheit kann ihn "
    + "sperren.",
  ["Press and hold open or close: the roof moves while you hold and stops when you release (or press "
    + "stop). The ignition must be on. The unit may wait about 3 seconds before the motor starts, and a "
    + "new press within 1 second is ignored. The roof stops by itself at its end position.\n\n"
    + "⚠ banners are the unit's own roof alerts; most of them block open and close, stop always works.\n\n"
    + "Roof control is not live-verified: watch the roof while it moves. The ESP satellite has no roof "
    + "control."]:
    "Halte öffnen oder schließen gedrückt: Das Dach bewegt sich, solange du hältst, und stoppt beim "
    + "Loslassen (oder mit stopp). Die Zündung muss an sein. Die Einheit wartet eventuell etwa 3 "
    + "Sekunden, bevor der Motor anläuft, und ein erneuter Druck innerhalb von 1 Sekunde wird "
    + "ignoriert. In der Endlage stoppt das Dach von selbst.\n\n⚠-Hinweise sind die eigenen "
    + "Dachmeldungen der Einheit; die meisten sperren öffnen und schließen, stopp geht immer.\n\nDie "
    + "Dachsteuerung ist nicht live verifiziert: Beobachte das Dach, während es sich bewegt. Der "
    + "ESP-Satellit hat keine Dachsteuerung.",
  ["Ignition shows terminal 15 as the unit reports it.\n\n"
    + "Level indicator: roll and pitch of the van in degrees. They are only available with the ignition "
    + "on; with it off the gauges show -.-°. Above about 10 km/h the unit sends no reading and asks you "
    + "to slow down. Positive pitch means the front is up; the roll direction is not yet confirmed.\n\n"
    + "Vehicle clock is the unit's own clock, advanced live between reads. Firmware shows the unit's "
    + "software versions and whether this project was tested on them."]:
    "Zündung zeigt Klemme 15, wie die Einheit sie meldet.\n\nNiveauanzeige: Roll- und Nickwinkel des "
    + "Fahrzeugs in Grad. Sie gibt es nur bei eingeschalteter Zündung; sonst zeigen die Anzeigen -.-°. "
    + "Über etwa 10 km/h sendet die Einheit keinen Wert und bittet dich, langsamer zu fahren. "
    + "Positiver Nickwinkel heißt: Front oben; die Rollrichtung ist noch nicht "
    + "bestätigt.\n\nFahrzeuguhr ist die eigene Uhr der Einheit, zwischen den Abfragen live "
    + "weitergezählt. Firmware zeigt die Softwarestände der Einheit und ob dieses Projekt darauf "
    + "getestet wurde.",

  // --- Satellite settings + WiFi setup (the words of the satellite's former /device page)
  "Satellite settings": "Satellit-Einstellungen",
  "WiFi setup": "WLAN einrichten",
  "Connect to your WiFi": "Mit deinem WLAN verbinden",
  "Device status ›": "Gerätestatus ›",
  "Clock": "Uhr",
  "synced": "synchronisiert",
  "not synced yet": "noch nicht synchronisiert",
  "no source": "keine Zeitquelle",
  "from the camper unit": "von der Camper-Einheit",
  "Send usage data: on": "Nutzungsdaten senden: an",
  "Send usage data: off": "Nutzungsdaten senden: aus",
  "Sensors: on": "Sensoren: an",
  "Sensors: off": "Sensoren: aus",
  "Module": "Modul",
  "Last uplink": "Letzter Uplink",
  "Airtime (24 h)": "Sendezeit (24 h)",
  "Setup": "Einrichtung",
  "Found": "Gefunden",
  "Not found": "Nicht gefunden",
  "Checking …": "Prüfe …",
  "Joined": "Verbunden",
  "Not joined": "Nicht verbunden",
  "Module not answering": "Modul antwortet nicht",
  "confirmed {n} min ago": "vor {n} min bestätigt",
  "none confirmed yet": "noch keiner bestätigt",
  "{a} s confirmed / {c} s charged": "{a} s bestätigt / {c} s berechnet",
  "Not set up": "Nicht eingerichtet",
  "Keys made, waiting for the app": "Schlüssel erzeugt, wartet auf die App",
  "Joined, waiting for the keys": "Verbunden, wartet auf die Schlüssel",
  "Set up": "Eingerichtet",
  "Key storage unreadable": "Schlüsselspeicher nicht lesbar",
  "Set up: hold the satellite's screen 3 s until the LoRa code shows (with a remote hub: the third screen), and scan it in the remote app (OC Remote).": "Einrichten: Halte den Bildschirm des Satelliten 3 s, bis der LoRa-Code erscheint (mit Fern-Hub: der dritte Bildschirm), und scanne ihn in der Fern-App (OC Remote).",
  "Forget LoRa": "LoRa vergessen",
  "LoRa: on": "LoRa: an",
  "LoRa: off": "LoRa: aus",
  "Only for a satellite with a LoRa module (RAK3172). Off: the LoRa pins stay untouched.": "Nur für einen Satelliten mit LoRa-Modul (RAK3172). Aus: Die LoRa-Pins bleiben unberührt.",
  "Forget LoRa? The satellite deletes its LoRa keys and switches LoRa off. The device stays registered at The Things Network until you delete it there.": "LoRa vergessen? Der Satellit löscht seine LoRa-Schlüssel und schaltet LoRa aus. Das Gerät bleibt im The Things Network registriert, bis du es dort löschst.",
  "Couldn't forget LoRa": "LoRa konnte nicht vergessen werden",
  // --- Satellite settings: the Remote hub card (POST /api/hub) ---
  "Remote hub": "Fern-Hub",
  "Broker address (wss://…)": "Broker-Adresse (wss://…)",
  "Van name": "Name des Vans",
  "Van user": "Benutzer des Vans",
  "Van password": "Passwort des Vans",
  "App user": "Benutzer der App",
  "App password": "Passwort der App",
  "App address (https://…, empty: the project's app)": "Adresse der App (https://…, leer: die App des Projekts)",
  "unchanged": "unverändert",
  "Not connected": "Nicht verbunden",
  "The data key cannot be stored (retried every 30 s)": "Der Datenschlüssel kann nicht gespeichert werden (neuer Versuch alle 30 s)",
  "Connected": "Verbunden",
  "Connected · state sent {n} s ago": "Verbunden · Zustand vor {n} s gesendet",
  "Install the remote app, then scan the van's code in it": "Installiere die Fern-App und scanne darin den Code des Fahrzeugs",
  // --- the setup wizard: the Remote step, the home-screen icons, the checklist (rulings R39, R40) ---
  "Remote hub how-to": "Anleitung zum Fern-Hub",
  "This satellite has the LoRa module": "Dieser Satellit hat das LoRa-Modul",
  "The remote app": "Die Fern-App",
  "Set up ✓": "Eingerichtet ✓",
  "The first code opens the app's web address (to install the app); the second is the van's code to scan in the app.":
    "Der erste Code öffnet die Webadresse der App (zum Installieren); der zweite ist der Code des Fahrzeugs, den du in der App scannst.",
  "Hold the phone about 10 cm in front of the satellite's screen.": "Halte das Handy etwa 10 cm vor den Bildschirm des Satelliten.",
  "The satellite sends its state to your MQTT broker and takes commands from the remote app through it. Then hold the satellite's screen 3 s for the app's code, and 3 s again for “The van's code”, and scan that one in the remote app.": "Der Satellit sendet seinen Zustand an deinen MQTT-Broker und nimmt darüber Befehle der Fern-App an. Halte dann den Bildschirm des Satelliten 3 s für den Code der App und noch einmal 3 s für „Code des Fahrzeugs“ und scanne diesen in der Fern-App.",
  "Remote access": "Fernzugriff",
  "See and switch the van when you are away. Two ways, each optional: skip what you do not have; Satellite settings has both later.": "Sieh und schalte das Fahrzeug, wenn du nicht da bist. Zwei Wege, jeder optional: Überspringe, was du nicht hast; die Satelliten-Einstellungen haben später beide.",
  "Over the internet (remote hub)": "Über das Internet (Fern-Hub)",
  "Needs your own MQTT broker. Where its values come from": "Braucht deinen eigenen MQTT-Broker. Woher seine Werte kommen",
  "The app part shows here when the hub is connected.": "Der Teil zur App erscheint hier, wenn der Hub verbunden ist.",
  "iPhone: open the link in Safari, tap Share, then Add to Home Screen. The icon is called OC Remote.": "iPhone: Öffne den Link in Safari, tippe auf Teilen, dann auf Zum Home-Bildschirm. Das Symbol heißt OC Remote.",
  "Android: open the link in Chrome, tap ⋮, then Install app (or Add to Home screen). The icon is called OC Remote.": "Android: Öffne den Link in Chrome, tippe auf ⋮, dann auf App installieren (oder Zum Startbildschirm hinzufügen). Das Symbol heißt OC Remote.",
  "In the app, open ⋮ and choose Scan the van's code. On the satellite, tap the screen once to light it, hold it 3 s (the app's code shows), then hold it 3 s again until “The van's code” shows, and scan that one in the app.": "Öffne in der App ⋮ und wähle Code des Fahrzeugs scannen. Tippe am Satelliten einmal auf den Bildschirm, damit er leuchtet, halte ihn 3 s (der Code der App erscheint), dann noch einmal 3 s, bis „Code des Fahrzeugs“ erscheint, und scanne diesen in der App.",
  "Then come back to this page and tap Next.": "Komm dann auf diese Seite zurück und tippe auf Weiter.",
  "Over LoRa": "Über LoRa",
  "Only for a satellite with the LoRa module (RAK3172). Works without a remote hub.": "Nur für einen Satelliten mit LoRa-Modul (RAK3172). Funktioniert ohne Fern-Hub.",
  "Then, in the remote app": "Öffne dann in der Fern-App",
  "open ⋮ and choose Set up LoRa. It needs a TTN account and a full-rights key": "⋮ und wähle LoRa einrichten. Dafür brauchst du ein TTN-Konto und einen Schlüssel mit allen Rechten",
  "LoRa how-to": "Anleitung zu LoRa",
  "On the satellite, hold the screen 3 s until the LoRa code shows (with the remote hub it is the third screen).": "Halte am Satelliten den Bildschirm 3 s, bis der LoRa-Code erscheint (mit Fern-Hub ist es der dritte Bildschirm).",
  "OC Remote, the app from the last step, is for control from anywhere.": "OC Remote, die App aus dem letzten Schritt, ist für die Steuerung von überall.",
  "Now add this page too. Its icon is called OC Van: the satellite's settings, works in the van's WiFi.": "Füge jetzt auch diese Seite hinzu. Ihr Symbol heißt OC Van: die Einstellungen des Satelliten, funktioniert im WLAN des Fahrzeugs.",
  "After the sensors, the step Remote access sets up control from anywhere: the remote app over your own remote hub, or LoRa. Both are optional.": "Nach den Sensoren richtet der Schritt Fernzugriff die Steuerung von überall ein: die Fern-App über deinen eigenen Fern-Hub, oder LoRa. Beides ist optional.",
  "Set up ›": "Einrichten ›",
  "Not connected yet": "Noch nicht verbunden",
  "Not connected: the broker address was not found. Check the broker address.": "Nicht verbunden: Die Broker-Adresse wurde nicht gefunden. Prüfe die Broker-Adresse.",
  "Not connected: the secure connection failed. Check the broker address (wss://…:8084/mqtt).": "Nicht verbunden: Die sichere Verbindung ist fehlgeschlagen. Prüfe die Broker-Adresse (wss://…:8084/mqtt).",
  "Not connected: the broker refused the login. Check the van user and the van password.": "Nicht verbunden: Der Broker hat die Anmeldung abgelehnt. Prüfe den Benutzer und das Passwort des Vans.",
  "Not connected: the broker does not answer. Check the broker address and the van's internet.": "Nicht verbunden: Der Broker antwortet nicht. Prüfe die Broker-Adresse und das Internet des Fahrzeugs.",
  "New data key": "Neuer Datenschlüssel",
  "Make a new data key? Every phone must scan the van's code again, and the bridge needs the new key (HUB_KEY).": "Neuen Datenschlüssel machen? Jedes Telefon muss den Code des Fahrzeugs neu scannen, und die Bridge braucht den neuen Schlüssel (HUB_KEY).",
  "New data key made: scan the van's code again on every phone.": "Neuer Datenschlüssel gemacht: Scanne den Code des Fahrzeugs auf jedem Telefon neu.",
  "Couldn't make a new data key": "Neuer Datenschlüssel konnte nicht gemacht werden",
  "Saved": "Gespeichert",
  "Load from file": "Aus Datei laden",
  "Settings backup": "Sicherung der Einstellungen",
  "Download settings backup": "Sicherung herunterladen",
  "Download": "Herunterladen",
  "The file holds the WiFi password, the hub passwords, the sensor keys and the camper pairing keys in plain text. Keep it private and delete it when the new satellite runs.": "Die Datei enthält das WLAN-Passwort, die Hub-Passwörter, die Sensor-Schlüssel und die Kopplungsschlüssel des Campers im Klartext. Bewahre sie privat auf und lösche sie, wenn der neue Satellit läuft.",
  "One file with this satellite's settings, for a new satellite: its setup wizard restores it. The camper pairing comes back only onto this same satellite; the LoRa keys are not in it.": "Eine Datei mit den Einstellungen dieses Satelliten, für einen neuen Satelliten: sein Einrichtungsassistent stellt sie wieder her. Die Kopplung mit dem Camper kommt nur auf diesen selben Satelliten zurück; die LoRa-Schlüssel sind nicht enthalten.",
  "Restarting… The camper pairing was kept (the same satellite); set up LoRa again.": "Startet neu… Die Kopplung mit dem Camper bleibt (derselbe Satellit); richte LoRa neu ein.",
  "Couldn't make the backup": "Sicherung konnte nicht erstellt werden",
  "Replacing a satellite? Restore the backup file of the old one instead: WiFi and every setting come with it.": "Ersetzt du einen Satelliten? Stelle stattdessen die Sicherung des alten wieder her: WLAN und alle Einstellungen sind darin.",
  "Restore from backup file": "Aus Sicherung wiederherstellen",
  "This hotspot closes: join {ssid} with this phone, then open the address on the satellite's display:": "Dieser Hotspot schließt: Verbinde dieses Handy mit {ssid} und öffne dann die Adresse auf dem Display des Satelliten:",
  "Not a settings backup (oc-backup-….json)": "Keine Sicherung der Einstellungen (oc-backup-….json)",
  "Restarting… then pair with the camper (one passkey: the bond cannot be copied) and set up LoRa again.": "Startet neu… Kopple dann mit dem Camper (ein Passkey: die Kopplung lässt sich nicht kopieren) und richte LoRa neu ein.",
  "This satellite is set up already: a backup restores only onto a new one.": "Dieser Satellit ist schon eingerichtet: eine Sicherung lässt sich nur auf einen neuen wiederherstellen.",
  "Couldn't restore the backup": "Sicherung konnte nicht wiederhergestellt werden",
  "Download app file": "App-Datei herunterladen",
  "The file holds the app password and the data key in plain text: load it in the remote app (⋮ › Scan the van's code › Load from file), then delete it.": "Die Datei enthält das App-Passwort und den Datenschlüssel im Klartext: Lade sie in der Fern-App (⋮ › Code des Fahrzeugs scannen › Aus Datei laden) und lösche sie danach.",
  "Couldn't make the app file": "App-Datei konnte nicht erstellt werden",
  "Not a hub setup file (oc-hub.json)": "Keine Hub-Einrichtungsdatei (oc-hub.json)",
  "Loaded: tap Save, then delete the file (it holds the van password).": "Geladen: Tippe auf Speichern und lösche dann die Datei (sie enthält das Passwort des Vans).",
  "Loaded: tap Save (LoRa goes on too), then delete the file (it holds the van password).": "Geladen: Tippe auf Speichern (LoRa wird auch eingeschaltet) und lösche dann die Datei (sie enthält das Passwort des Vans).",
  "Loaded: tap Save (LoRa goes on too). Then load the same file in the app's Set up LoRa, and delete it: it holds passwords.": "Geladen: Tippe auf Speichern (LoRa wird auch eingeschaltet). Lade dann dieselbe Datei in der App unter „LoRa einrichten“ und lösche sie danach: Sie enthält Passwörter.",
  "Check the fields: no * in any field, the van name only letters, digits, - and _, the broker address starts with wss://, the app address with https://": "Prüfe die Felder: kein * in einem Feld, der Name des Vans nur Buchstaben, Ziffern, - und _, die Broker-Adresse beginnt mit wss://, die Adresse der App mit https://",
  "Couldn't save the hub settings": "Die Hub-Einstellungen konnten nicht gespeichert werden",
  "Scan paused while pairing": "Suche pausiert während der Kopplung",
  "No other sensors nearby (the scan runs every minute).": "Keine weiteren Sensoren in der Nähe (Suche jede Minute).",
  "No sensors found yet (the scan runs every minute).": "Noch keine Sensoren gefunden (die Suche läuft jede Minute).",
  "Could not save the WiFi settings.": "Die WLAN-Einstellungen konnten nicht gespeichert werden.",
  "The satellite rejected the request.": "Der Satellit hat die Anfrage abgelehnt.",
  "Add": "Hinzufügen",
  "Back on {old} within a minute if the new password was wrong; otherwise the satellite opens its setup hotspot: scan the QR code on its display.": "Innerhalb einer Minute zurück in {old}, falls das neue Passwort falsch war; sonst öffnet der Satellit seinen Einrichtungs-Hotspot: den QR-Code auf seinem Display scannen.",
  "Battery sense (Victron)": "Batteriesensor (Victron)",
  "Brighter": "Heller",
  "Brightness from room light": "Helligkeit nach Raumlicht",
  "Brightness {n}": "Helligkeit {n}",
  "Change network…": "Netzwerk wechseln…",
  "Channel": "Kanal",
  "Check for update": "Nach Update suchen",
  "Choose a network (1–{max} characters).": "Wähle ein Netzwerk (1–{max} Zeichen).",
  "Choose a network and enter its password.": "Wähle ein Netzwerk und gib sein Passwort ein.",
  "Connect": "Verbinden",
  "Connected as {ip}. Join {ssid} with this phone too, then open:": "Verbunden als {ip}. Verbinde auch dieses Handy mit {ssid} und öffne dann:",
  "Connected to {ssid}": "Verbunden mit {ssid}",
  "Connecting to {ssid}…": "Verbinde mit {ssid}…",
  "Could not join the network — try again.": "Verbindung nicht möglich — versuche es erneut.",
  "Couldn't change the channel": "Kanal konnte nicht geändert werden",
  "Couldn't change the screen setting": "Bildschirmeinstellung konnte nicht geändert werden",
  "Couldn't change the sensors": "Sensoren konnten nicht geändert werden",
  "Couldn't change the switch": "Schalter konnte nicht geändert werden",
  "Couldn't change usage data": "Nutzungsdaten konnten nicht geändert werden",
  "Darker": "Dunkler",
  "Reads add-on Bluetooth sensors (Govee, Victron) once a minute.": "Liest Bluetooth-Zusatzsensoren (Govee, Victron) einmal pro Minute.",
  "Encryption key (32 hex digits)": "Verschlüsselungsschlüssel (32 Hex-Zeichen)",
  "Firmware update": "Firmware-Update",
  "Install {sha}": "{sha} installieren",
  "Join {ssid} with this phone, then open:": "Verbinde dieses Handy mit {ssid} und öffne dann:",
  "Key does not match this device": "Schlüssel passt nicht zu diesem Gerät",
  "Key must be 32 hex digits": "Schlüssel muss 32 Hex-Zeichen haben",
  "Name (a–z, 0–9, -, _)": "Name (a–z, 0–9, -, _)",
  "Name already used": "Name schon vergeben",
  "Display name (optional, max. 24 bytes)": "Anzeigename (optional, max. 24 Bytes)",
  "Display name too long (max. 24 bytes; ä, ö, ü count as 2)": "Anzeigename zu lang (max. 24 Bytes; ä, ö, ü zählen doppelt)",
  "No control characters in the display name": "Keine Steuerzeichen im Anzeigenamen",
  "The device refused this display name": "Das Gerät lehnt diesen Anzeigenamen ab",
  "Nearby sensors appear below; add the ones that are yours.": "Sensoren in der Nähe erscheinen unten; füge deine hinzu.",
  "Network": "Netzwerk",
  "Network name": "Netzwerkname",
  "Network not found — check that it is in range, then try again.": "Netzwerk nicht gefunden — prüfe, ob es in Reichweite ist, und versuche es erneut.",
  "No answer from the satellite.": "Keine Antwort vom Satelliten.",
  "No networks listed — type the network's name.": "Keine Netzwerke in der Liste — gib den Namen des Netzwerks ein.",
  "Other network…": "Anderes Netzwerk…",
  "Password": "Passwort",
  "Reload this page in ~30 s, or open:": "Lade die Seite in ~30 s neu oder öffne:",
  "Remove": "Entfernen",
  "Remove {alias}?": "{alias} entfernen?",
  "Rename": "Umbenennen",
  "Retrying the connection…": "Verbindung wird erneut versucht…",
  "Running {sha}": "Läuft: {sha}",
  "Save": "Speichern",
  "Screen": "Bildschirm",
  "Search again": "Erneut suchen",
  "Searching for networks…": "Suche Netzwerke…",
  "Sensor list is full (16)": "Sensorliste ist voll (16)",
  "Show password": "Passwort anzeigen",
  "Solar charger (Victron)": "Solarladeregler (Victron)",
  "Switch network": "Netzwerk wechseln",
  "Switching networks": "Netzwerkwechsel",
  "The new network didn't work ({why}); back on {ssid}.": "Das neue Netzwerk hat nicht funktioniert ({why}); wieder mit {ssid} verbunden.",
  "The password needs {min}–{max} characters.": "Das Passwort braucht {min}–{max} Zeichen.",
  "The satellite leaves {ssid} now. If the new password is wrong, it returns to {ssid} by itself.": "Der Satellit verlässt {ssid} jetzt. Ist das neue Passwort falsch, kehrt er von selbst zu {ssid} zurück.",
  "Thermo-hygrometer (Govee)": "Thermo-Hygrometer (Govee)",
  "needs its key": "braucht seinen Schlüssel",
  "near": "nah",
  "far": "fern",
  "Use a–z, 0–9, - or _ (max. 16)": "Nur a–z, 0–9, - oder _ (max. 16)",
  "Wake on motion": "Bei Bewegung einschalten",
  // the Raspberry Pi box (R_FW_PI_WAKE)
  "Raspberry Pi": "Raspberry Pi",
  "Wake on ignition": "Bei Zündung wecken",
  "Wake Pi": "Pi aufwecken",
  "Wake signal sent": "Wecksignal gesendet",
  "Last wake: {n} s ago ({reason})": "Zuletzt geweckt: vor {n} s ({reason})",
  "Couldn't wake the Pi ({error})": "Pi konnte nicht geweckt werden ({error})",
  "Couldn't change the Pi wake": "Pi-Wecken konnte nicht geändert werden",
  "Wakes the Raspberry Pi through pin 5 and shuts it down through pin 11.": "Weckt den Raspberry Pi über Pin 5 und fährt ihn über Pin 11 herunter.",
  "Shut down Pi": "Pi herunterfahren",
  "Shut down the Raspberry Pi?": "Raspberry Pi herunterfahren?",
  "Shutdown signal sent": "Signal zum Herunterfahren gesendet",
  "Couldn't shut down the Pi ({error})": "Pi konnte nicht heruntergefahren werden ({error})",
  "Shut down after parking": "Nach dem Parken herunterfahren",
  "Shut down at low battery": "Bei niedriger Batterie herunterfahren",
  "Always connected": "Immer verbunden",
  "Read every {n} min": "Alle {n} min lesen",
  "Read while in power-save mode": "Im Energiesparmodus lesen",
  "Every {n} min": "Alle {n} min",
  "Every {n} h": "Alle {n} Std",
  "Between reads the satellite lets go of the unit; opening this app connects again within seconds.":
    "Zwischen den Lesevorgängen trennt der Satellit die Verbindung zur Einheit; beim Öffnen dieser App verbindet er sich in Sekunden neu.",
  "Couldn't change the connection": "Verbindung konnte nicht geändert werden",
  "Shutdown in {n} min": "Herunterfahren in {n} min",
  "Shut down {n} min ago ({reason})": "Heruntergefahren vor {n} min ({reason})",
  "Battery low": "Batterie niedrig",
  "Couldn't change the Pi shutdown": "Pi-Herunterfahren konnte nicht geändert werden",
  "Wake when a hand is near": "Bei Annäherung einschalten",
  "Wrong password — try again.": "Falsches Passwort — versuche es erneut.",
  "checking …": "suche …",
  "could not join": "Verbindung nicht möglich",
  "dimmed": "gedimmt",
  "downloading {pct} %": "lade {pct} %",
  "installed, restarting …": "installiert, startet neu …",
  "latest (every merge)": "neueste (jeder Merge)",
  "needs the home WiFi": "braucht das Heim-WLAN",
  "network not found": "Netzwerk nicht gefunden",
  "no light sensor reading": "kein Lichtsensor-Wert",
  "open network, not supported": "offenes Netz, nicht unterstützt",
  "stable (tested)": "stabil (getestet)",
  "up to date": "aktuell",
  "update failed ({error})": "Update fehlgeschlagen ({error})",
  "verifying …": "prüfe …",
  "wrong password": "falsches Passwort",
  "{sha} is available": "{sha} ist verfügbar",
  "⟳ restoring …": "⟳ wird wiederhergestellt …",

  ["WiFi: the network the satellite is on. Change network… lists the networks it finds (Search again "
    + "looks once more); Other network… takes a name. Before it switches it asks: it then leaves the "
    + "current network, and if the new password is wrong it comes back to the old one by itself and "
    + "says so here.\n\nCamper unit: whether a unit is paired; Pair… and Unpair… are in Device "
    + "status.\n\nRestore camping after you park: turns camping mode and the rear USB ports back on once "
    + "you park, if the engine had switched them off.\n\nScreen: the satellite's display. Brightness from "
    + "room light, wake when a hand is near or on motion, and a brightness offset (− / +).\n\nFirmware "
    + "update: the running build and its channel; stable is tested, latest gets every change. Check "
    + "looks for an update, Install loads it and restarts the satellite.\n\nAdvanced: Send usage data "
    + "sends which screens and controls are used (never values). Sensors turns on the scan for "
    + "add-on Bluetooth sensors; below it add the ones that are yours (a Victron needs its "
    + "encryption key), rename or remove them. LoRa turns on the LoRa module; switch it on only on a "
    + "satellite that has one (RAK3172). Forget LoRa deletes its LoRa keys.\n\nOver the setup hotspot these switches need the home "
    + "WiFi."]:
    "WLAN: das Netzwerk, in dem der Satellit ist. Netzwerk wechseln… listet die Netzwerke, die er "
    + "findet (Erneut suchen sucht noch einmal); Anderes Netzwerk… nimmt einen Namen. Vor dem Wechsel "
    + "fragt er nach: er verlässt dann das aktuelle Netzwerk, und ist das neue Passwort falsch, kehrt "
    + "er von selbst zum alten zurück und sagt es hier.\n\nCamper-Einheit: ob eine Einheit gekoppelt ist; "
    + "Koppeln… und Entkoppeln… findest du im Gerätestatus.\n\nCampingmodus nach dem Parken "
    + "wiederherstellen: schaltet Campingmodus und die hinteren USB-Anschlüsse nach dem Parken wieder "
    + "ein, wenn der Motor sie abgeschaltet hatte.\n\nBildschirm: die Anzeige des Satelliten. Helligkeit "
    + "nach Raumlicht, Einschalten bei Annäherung oder Bewegung und eine Helligkeitskorrektur (− / "
    + "+).\n\nFirmware-Update: der laufende Stand und sein Kanal; stabil ist getestet, neueste bekommt "
    + "jede Änderung. Nach Update suchen prüft, ob es ein Update gibt; installieren lädt es und startet "
    + "den Satelliten neu.\n\nErweitert: Nutzungsdaten senden schickt, welche Seiten und Bedienelemente "
    + "genutzt werden (nie Werte). Sensoren schaltet die Suche nach Bluetooth-Zusatzsensoren ein; "
    + "darunter fügst du deine hinzu (ein Victron braucht seinen Verschlüsselungsschlüssel), "
    + "benennst sie um oder entfernst sie. LoRa schaltet das LoRa-Modul ein; schalte es nur bei einem "
    + "Satelliten ein, der eines hat (RAK3172). LoRa vergessen löscht seine LoRa-Schlüssel.\n\nÜber den Einrichtungs-Hotspot brauchen diese Schalter das "
    + "Heim-WLAN.",
  ["The satellite runs its setup hotspot: it has no home WiFi yet, or cannot reach it. Choose the "
    + "network, enter its password and tap Connect; the satellite then joins it and the hotspot closes. "
    + "Join that network with this phone too and open the address shown.\n\nPairing with the camper unit "
    + "works over the hotspot: tap Pair… and follow the steps. Controls of the unit work only once the "
    + "satellite is on the home WiFi."]:
    "Der Satellit betreibt seinen Einrichtungs-Hotspot: er hat noch kein Heim-WLAN oder erreicht es "
    + "nicht. Wähle das Netzwerk, gib sein Passwort ein und tippe Verbinden; der Satellit verbindet "
    + "sich dann damit und der Hotspot schließt. Verbinde auch dieses Handy mit dem Netzwerk und öffne "
    + "die angezeigte Adresse.\n\nDas Koppeln mit der Camper-Einheit klappt über den Hotspot: tippe "
    + "Koppeln… und folge den Schritten. Die Einheit steuern kannst du erst, wenn der Satellit im "
    + "Heim-WLAN ist.",

  // --- language toggle -----------------------------------------------------------------------
  "Deutsch": "Deutsch",
  "English": "English",

  // --- cabin thermostat card (Air heater, satellite) ---------------------------------------------
  "Thermostat": "Thermostat",
  "Thermostat disabled": "Thermostat deaktiviert",
  "AUTO": "AUTO",
  "Colder": "Kälter",
  "Warmer": "Wärmer",
  "Now": "Jetzt",
  "Target": "Ziel",
  "Thermometer": "Thermometer",
  "Regulate on": "Regeln nach",
  "Backup": "Reserve",
  "Outside": "Außen",
  "Outside compensation": "Außentemperatur-Ausgleich",
  "level {n}": "Stufe {n}",
  "running": "läuft",
  "continuous": "Dauerbetrieb",
  "on backup": "auf Reserve",
  "degraded": "eingeschränkt",
  "stopping": "stoppt",
  "waiting": "wartet",
  "Night": "Nacht",
  "Night · level {n} · no end": "Nacht · Stufe {n} · kein Ende",
  "Night · no end": "Nacht · kein Ende",
  "Night · level {n} · on backup · no end": "Nacht · Stufe {n} · auf Reserve · kein Ende",
  "Night · on backup · no end": "Nacht · auf Reserve · kein Ende",
  "Night · level {n} · degraded · no end": "Nacht · Stufe {n} · eingeschränkt · kein Ende",
  "Night · degraded · no end": "Nacht · eingeschränkt · kein Ende",
  "ends {t}": "endet {t}",
  "{target} °C in about {min} min (≈{t})": "{target} °C in etwa {min} min (≈{t})",
  "The run time ends before {target} °C": "Die Laufzeit endet vor {target} °C",
  "Take over the running air heater with the thermostat? It holds {target} °C (thermometer “{alias}”); the run time already set stays.":
    "Die laufende Luftstandheizung mit dem Thermostat übernehmen? Es hält {target} °C (Thermometer „{alias}“); die eingestellte Laufzeit bleibt.",
  "Open camping mode ›": "Campingmodus öffnen ›",
  "Start the air heater with the thermostat? It holds {target} °C (thermometer “{alias}”) for at most {min} min, then it stops.":
    "Die Luftstandheizung mit dem Thermostat starten? Es hält {target} °C (Thermometer „{alias}“) höchstens {min} min lang und stoppt dann.",
  "Take over the running “Dauerbetrieb” with the thermostat? It holds {target} °C (thermometer “{alias}”) until you switch it off.":
    "Den laufenden „Dauerbetrieb“ mit dem Thermostat übernehmen? Es hält {target} °C (Thermometer „{alias}“), bis du es ausschaltest.",
  "Heat for the night? 1. Tap OK. 2. Switch on “Dauerbetrieb” on the panel in the van and confirm its question with “Yes”. The thermostat then takes over and holds {target} °C (thermometer “{alias}”) until you switch it off.":
    "Für die Nacht heizen? 1. Tippe auf „OK“. 2. Schalte am Bedienteil im Fahrzeug „Dauerbetrieb“ ein und bestätige dort die Frage mit „Ja“. Das Thermostat übernimmt dann und hält {target} °C (Thermometer „{alias}“), bis du es ausschaltest.",
  "Switch on “Dauerbetrieb” on the panel now and confirm with “Yes”. Waiting {m}:{ss} min.":
    "Jetzt am Bedienteil „Dauerbetrieb“ einschalten und mit „Ja“ bestätigen. Wartet noch {m}:{ss} min.",
  "The thermostat was changed elsewhere — reloaded, please try again":
    "Das Thermostat wurde anderswo geändert — neu geladen, bitte noch einmal versuchen",
  "The thermostat is not available — the change was not sent":
    "Das Thermostat ist nicht verfügbar — die Änderung wurde nicht gesendet",
  "Couldn't change the thermostat": "Thermostat konnte nicht geändert werden",
  "AUTO is on": "AUTO ist an",
  "Air heater not installed": "Luftstandheizung nicht verbaut",
  "Heater fault — AUTO not started": "Heizungsfehler — AUTO nicht gestartet",
  "Not connected to the camper unit": "Nicht mit der Camper-Einheit verbunden",
  "Camping mode is off": "Campingmodus ist aus",
  "Ignition is on or not known yet": "Zündung ist an oder noch nicht bekannt",
  "Choose a thermometer first": "Zuerst ein Thermometer wählen",
  "Heater state not known yet — try again in a moment": "Heizungszustand noch nicht bekannt — gleich noch einmal versuchen",
  "Already warm enough — heater not started": "Schon warm genug — Heizung nicht gestartet",
  "Waiting for continuous heating": "Wartet auf den Dauerbetrieb",
  "Continuous heating not switched on — AUTO off": "Dauerbetrieb nicht eingeschaltet — AUTO aus",
  "Heater started": "Heizung gestartet",
  "Taking over the running heater": "Übernimmt die laufende Heizung",
  "Taking over continuous heating": "Übernimmt den Dauerbetrieb",
  "AUTO resumed after a restart": "AUTO nach einem Neustart fortgesetzt",
  "Level raised": "Stufe erhöht",
  "Level lowered": "Stufe gesenkt",
  "Getting colder — highest level": "Wird kälter — höchste Stufe",
  "Holding the level": "Stufe wird gehalten",
  "Warmer than the target at the lowest level": "Wärmer als das Ziel bei niedrigster Stufe",
  "Too warm — heater stopped": "Zu warm — Heizung gestoppt",
  "Using the backup thermometer": "Reserve-Thermometer wird verwendet",
  "Using the main thermometer again": "Haupt-Thermometer wird wieder verwendet",
  "Thermometer lost — lowest level": "Thermometer verloren — niedrigste Stufe",
  "Outside thermometer not available": "Außenthermometer nicht verfügbar",
  "Heater locked": "Heizung gesperrt",
  "Heater changed by hand — AUTO off": "Heizung von Hand geändert — AUTO aus",
  "The heater did not apply the change": "Die Heizung hat die Änderung nicht übernommen",
  "The heater start was not confirmed": "Der Heizungsstart wurde nicht bestätigt",
  "Run time ended — AUTO off": "Laufzeit beendet — AUTO aus",
  "Continuous heating ended — AUTO off": "Dauerbetrieb beendet — AUTO aus",
  "Battery low — AUTO off": "Batterie schwach — AUTO aus",
  "Heater state not known": "Heizungszustand nicht bekannt",
  "AUTO is off": "AUTO ist aus",
  "Stopping the heater — waits for the link": "Heizung wird gestoppt — wartet auf die Verbindung",
  "The stop was not confirmed — check the heater": "Das Stoppen wurde nicht bestätigt — Heizung prüfen",
  "Heater fault {n}": "Heizungsfehler {n}",

  // --- the first-time setup wizard (#setup/<step>, the ESP satellite)
  "Set up the satellite": "Satellit einrichten",
  "Step {n} of {total}": "Schritt {n} von {total}",
  "This page sets up your satellite in about 5 minutes. You need the camper unit's screen and, if you have Victron devices, VictronConnect on this phone.": "Diese Seite richtet deinen Satelliten in etwa 5 Minuten ein. Du brauchst den Bildschirm der Camper-Einheit und, wenn du Victron-Geräte hast, VictronConnect auf diesem Handy.",
  "Next": "Weiter",
  "Skip": "Überspringen",
  "Yes": "Ja",
  "No": "Nein",
  "No router in the van? Use your phone's hotspot. iPhone: Settings → Personal Hotspot → Maximize Compatibility on.": "Kein Router im Bus? Nimm den Hotspot deines Handys. iPhone: Einstellungen → Persönlicher Hotspot → Kompatibilität maximieren an.",
  "Join {ssid} with this phone, then scan the new QR code on the satellite's display — or open:": "Verbinde dieses Handy mit {ssid}, dann scanne den neuen QR-Code auf dem Display des Satelliten — oder öffne:",
  "Close the California app. On the camper unit open Einstellungen → Bluetooth → Gerät verbinden, then press Pair now.": "Schließe die California-App. Öffne an der Camper-Einheit Einstellungen → Bluetooth → Gerät verbinden und tippe dann auf Jetzt koppeln.",
  "{n} s left": "noch {n} s",
  "The code may have expired — press New code.": "Der Code ist vielleicht abgelaufen — tippe auf Neuer Code.",
  "Do you have Victron devices (battery monitor, solar charger)?": "Hast du Victron-Geräte (Batteriewächter, Solarladeregler)?",
  "In VictronConnect: open the device → ⋮ → Product info → Instant readout details → Show — copy the encryption key.": "In VictronConnect: Öffne das Gerät → ⋮ → Product info → Instant readout details → Show und kopiere den Verschlüsselungsschlüssel.",
  "Search for sensors": "Nach Sensoren suchen",
  "Which temperature sensors do you have? Every Govee sensor the satellite hears is listed; give each one a name (for example innen, dach).": "Welche Temperatursensoren hast du? Jeder Govee-Sensor, den der Satellit empfängt, steht in der Liste; gib jedem einen Namen (zum Beispiel innen, dach).",
  "Tap Share, then Add to Home Screen.": "Tippe auf Teilen, dann auf Zum Home-Bildschirm.",
  "Tap ⋮, then Add to Home screen.": "Tippe auf ⋮, dann auf Zum Startbildschirm hinzufügen.",
  "Address": "Adresse",
  "Ask your router to always give the satellite the same address (DHCP reservation), so the home-screen link keeps working.": "Lass deinen Router dem Satelliten immer dieselbe Adresse geben (DHCP-Reservierung), damit der Link auf dem Home-Bildschirm weiter funktioniert.",
  "Done": "Fertig",
  "Open the app": "Zur App",
  "✓ Setup done": "✓ Einrichtung abgeschlossen",
  "Couldn't finish the setup": "Einrichtung konnte nicht abgeschlossen werden",
  "not set up": "nicht eingerichtet",
  "skipped": "übersprungen",
  "Connected ✓": "Verbunden ✓",
  "On, set up in the app": "An, Einrichtung in der App",
  "Continue setup": "Einrichtung fortsetzen",
  "Other phone": "Anderes Handy",
  "Searching for sensors…": "Suche Sensoren…",
};
