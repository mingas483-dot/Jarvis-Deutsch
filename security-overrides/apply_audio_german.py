#!/usr/bin/env python3
"""JARVIS: Audiokette und deutsche Ausgabe. Nach apply_security.py und apply_stability.py ausführen."""
from pathlib import Path

ROOT = Path("Jarvis-master")
L = "lib/services/"
K = "android/app/src/main/kotlin/com/privateagent/private_agent/MainActivity.kt"

def edit(path, old, new, count=1):
    p = ROOT / path
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if (count and n != count) or n == 0:
        raise SystemExit(f"{path}: expected {count or '>=1'}, found {n} for {old[:70]!r}; refusing patch")
    p.write_text(s.replace(old, new), encoding="utf-8")

# ---------- 1. Native Spracherkennung ----------
edit(K, "    private var isRestartPending = false\n", """    private var isRestartPending = false
    private var isInBackground = false
    private var consecutiveFailures = 0
    private var lastPartial = ""
""")
edit(K, "    override fun onDestroy() {", """    override fun onStart() {
        super.onStart()
        isInBackground = false
    }

    // Keine Erkennung im Hintergrund: Android sperrt dort das Mikrofon.
    override fun onStop() {
        isInBackground = true
        stopNativeListening()
        super.onStop()
    }

    override fun onDestroy() {""")
edit(K, "        if (!isContinuousListening) return@Runnable\n",
        "        if (!isContinuousListening || isInBackground) return@Runnable\n")
edit(K, "    private fun startNativeListening(continuous: Boolean, manual: Boolean = false) {\n", """    private fun startNativeListening(continuous: Boolean, manual: Boolean = false) {
        if (isInBackground) {
            isContinuousListening = false
            mainHandler.post { speechChannel?.invokeMethod("onSpeechStatus", "notListening") }
            return
        }
        consecutiveFailures = 0
        lastPartial = ""
""")
edit(K, "        isContinuousListening = false\n        mainHandler.removeCallbacks(restartRunnable)\n",
        "        isContinuousListening = false\n        lastPartial = \"\"\n        mainHandler.removeCallbacks(restartRunnable)\n")
edit(K, "        override fun onBeginningOfSpeech() {}",
        "        override fun onBeginningOfSpeech() { consecutiveFailures = 0 }")
edit(K, """            if (!isContinuousListening) {
                mainHandler.post {""", """            val silence = error == SpeechRecognizer.ERROR_NO_MATCH ||
                error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT
            // Bereits erkannten Text bei Stille nicht verlieren.
            val partial = lastPartial
            lastPartial = ""
            if (silence && partial.isNotBlank()) {
                mainHandler.post {
                    speechChannel?.invokeMethod(
                        "onSpeechResult",
                        mapOf("text" to partial, "isFinal" to true, "candidates" to listOf(partial))
                    )
                }
            }

            if (!isContinuousListening) {
                mainHandler.post {""")
s = (ROOT / K).read_text(encoding="utf-8")
a = s.index("            safeCancelAndDestroy()\n            val delay = when (error) {")
b = s.index("            scheduleRestart(delay)\n", a)
s = s[:a] + """            safeCancelAndDestroy()
            consecutiveFailures++
            if (!silence && consecutiveFailures >= 5) {
                isContinuousListening = false
                mainHandler.post {
                    speechChannel?.invokeMethod("onSpeechStatus", "notListening")
                }
                return
            }
            // Wachsende Pause: 1, 2, 4, 8 s (bei Stille höchstens 4 s).
            val step = minOf(consecutiveFailures - 1, if (silence) 2 else 3).coerceAtLeast(0)
            val delay = 1000L shl step
""" + s[b:]
(ROOT / K).write_text(s, encoding="utf-8")
edit(K, "        override fun onResults(results: Bundle?) {\n", """        override fun onResults(results: Bundle?) {
            consecutiveFailures = 0
            lastPartial = ""
""")
edit(K, """            val matches = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
            val best = matches?.firstOrNull { containsWakeWord(it) } ?: matches?.firstOrNull() ?: ""
""", """            val matches = partialResults?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)
            val best = matches?.firstOrNull { containsWakeWord(it) } ?: matches?.firstOrNull() ?: ""
            if (best.isNotEmpty()) lastPartial = best
""")
edit(K, "            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)\n", """            putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "de-DE")
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, "de-DE")
""")
for w in ["travis", "service", "davis", "davies", "harvest", "google"]:
    edit(K, f'               lower.contains("{w}") ||\n', "")

# ---------- 2. Eine Sprachausgabe, keine Wiederholung ----------
e = L + "edge_tts_service.dart"
edit(e, "  bool _isSpeaking = false;\n", "  bool _isSpeaking = false;\n  int _stopCount = 0;\n")
edit(e, """      _isSpeaking = true;
      final file = await synthesize(text, voice: voice);
""", """      _isSpeaking = true;
      final mine = _stopCount;
      final file = await synthesize(text, voice: voice);
      // Unterbrochen gilt als erledigt: keine Ersatzstimme.
      if (mine != _stopCount) return true;
""")
edit(e, """      _isSpeaking = false;
      return result == true;""", """      _isSpeaking = false;
      return mine != _stopCount || result == true;""")
edit(e, """  Future<void> stop() async {
    try {""", """  Future<void> stop() async {
    _stopCount++;
    try {""")

v = L + "voice_service.dart"
edit(v, "  Future<void> _speechQueue = Future<void>.value();\n", """  Future<void> _speechQueue = Future<void>.value();
  int _pendingSpeech = 0;
  int _speechEpoch = 0;
  bool get hasPendingSpeech => _pendingSpeech > 0;
""")
edit(v, "    if (_startingListening) return _listening;\n",
        "    if (hasPendingSpeech || _startingListening) return true;\n")
edit(v, """    _speechQueue = _speechQueue.catchError((_) {}).then((_) async {
      try {
        await _speakNow(clean);""", """    final epoch = _speechEpoch;
    _pendingSpeech++;
    isSpeaking.value = true;
    _speechQueue = _speechQueue.catchError((_) {}).then((_) async {
      try {
        if (epoch == _speechEpoch) await _speakNow(clean);""")
edit(v, "        if (!completed.isCompleted) completed.complete();\n", """        if (epoch == _speechEpoch && --_pendingSpeech == 0) {
          isSpeaking.value = false;
        }
        if (!completed.isCompleted) completed.complete();
""")
edit(v, """    final wasListening = _listening;
    if (wasListening) {
      await stopListening();
    }

    await stopSpeaking();
""", """    await stopListening();
    await _haltPlayback();
""")
p = ROOT / v
s = p.read_text(encoding="utf-8")
a = s.index("    try {\n      // 1. Try Ultra-Realistic")
b = s.index("  Future<void> stopSpeaking() async {")
body = s[a:b]
tail = "    } finally {\n      isSpeaking.value = false;\n    }\n  }\n"
if body.count(tail) != 1:
    raise SystemExit("voice_service: speak tail not found")
body = body.replace(tail, "    } catch (error) {\n      debugPrint('[VoiceService] Speech failed: $error');\n    }\n  }\n")
p.write_text(s[:a] + body + s[b:], encoding="utf-8")
edit(v, "  Future<void> stopSpeaking() async {\n    try {", """  Future<void> stopSpeaking() async {
    _speechEpoch++;
    _pendingSpeech = 0;
    await _haltPlayback();
    isSpeaking.value = false;
  }

  Future<void> _haltPlayback() async {
    try {""")
edit(v, "      await _tts.stop();\n      isSpeaking.value = false;\n", "      await _tts.stop();\n")
for h in ["setCompletionHandler(() {", "setErrorHandler((_) {", "setCancelHandler(() {"]:
    edit(v, f"      _tts.{h}\n        isSpeaking.value = false;\n", f"      _tts.{h}\n")

# Direkte Aufrufe an der Warteschlange vorbei entfernen
for name in ["air_gesture", "charging_telemetry", "code_black", "floating_copilot", "optical_solver"]:
    f = f"{L}{name}_service.dart"
    edit(f, "import 'edge_tts_service.dart';", "import 'voice_service.dart';")
    edit(f, "EdgeTtsService.instance.speak(", "VoiceService.instance.speak(", count=0)

# ---------- 3. Zuhören nur nach Einschalten; Bestätigung; deutsche Befehle ----------
j = L + "jarvis_service.dart"
edit(j, "bool get _shouldListenContinuously => isAlwaysOn || _isInJarvisMode;",
        "bool get _shouldListenContinuously => isAlwaysOn;\n  String? _pendingRiskyGoal;\n  DateTime? _pendingRiskyUntil;")
edit(j, """    _standDown();
    startListening();
    // Arm mid-air""", """    _standDown();
    if (isAlwaysOn) startListening();
    // Arm mid-air""")
edit(j, "  Future<bool> startListening({bool manual = false}) async {",
        "  Future<bool> startListening({bool manual = false, bool interrupt = false}) async {")
edit(j, """      return false;
    }
    await _voice.stopSpeaking();
""", """      return false;
    }
    if (interrupt) {
      await _voice.stopSpeaking();
    } else if (_voice.hasPendingSpeech) {
      return true;
    }
""")
edit(j, """      _wakeUp();
      await startListening(manual: true);
    }
  }""", """      _wakeUp();
      await startListening(manual: true, interrupt: true);
    }
  }""")

# Deutsche Ja/Nein-Antworten
edit(j, "r'\\b(yes|", "r'\\b(ja|jawohl|gerne|klar|bitte|mach\\s+das|einverstanden|yes|")
edit(j, "r'\\b(no|nope|", "r'\\b(nein|nee|nicht|abbrechen|später|stopp|lass\\s+es|no|nope|")
edit(j, """  static bool isAffirmativeResponse(String input) {
""", """  static bool isAffirmativeResponse(String input) {
    if (isNegativeResponse(input)) return false;
""")

# Deutsche Aktivierungswörter; falsche Treffer entfernen
p = ROOT / j
s = p.read_text(encoding="utf-8")
a = s.index("final wakePattern = RegExp(")
b = s.index("caseSensitive: false", a)
block = s[a:b].replace("|travis|service|davis|davies|harvest", "").replace("|google)", ")")
block = block.replace("|(?:hey|okay|ok|hello|hi)\\s+google)", ")").replace("(?:hey|hello|", "(?:hey|hallo|hello|")
if "google" in block or "service" in block:
    raise SystemExit("wake pattern: unexpected form")
p.write_text(s[:a] + block + s[b:], encoding="utf-8")

# Deutsche Befehle auf die vorhandenen Befehle abbilden
edit(j, "  Future<void> processCommand(String command) async {\n    final normalized = command.trim();", """  static String germanToCommand(String input) {
    const exact = <String, String>{
      'stopp': 'stop', 'halt': 'stop', 'abbrechen': 'cancel',
      'danke': 'thank you', 'danke schön': 'thank you', 'nein danke': 'no thanks',
      'gute nacht': 'goodnight', 'schlaf': 'sleep', 'ruhemodus': 'stand down',
      'taschenlampe an': 'flashlight on', 'taschenlampe ein': 'flashlight on',
      'taschenlampe aus': 'flashlight off',
      'lauter': 'volume up', 'leiser': 'volume down',
    };
    final key = input.toLowerCase().replaceAll(RegExp(r'[.!?,]'), '').trim();
    return exact[key] ?? input;
  }

  Future<void> processCommand(String command) async {
    final normalized = germanToCommand(command.trim());""")

# Riskante Aktion: "Ja" führt sie jetzt wirklich aus
edit(j, """            await _voice.speak(confirmPrompt);
            await SecurityAlertService.instance.dispatchSecurityAlert('High-risk operation prompted: $goal');
""", """            _pendingRiskyGoal = goal;
            await _voice.speak(confirmPrompt);
            _pendingRiskyUntil = DateTime.now().add(const Duration(seconds: 30));
            await startListening(manual: true);
            await SecurityAlertService.instance.dispatchSecurityAlert('Riskante Aktion angefragt: $goal');
""")
edit(j, "    // Proactive conversational confirmation check:\n", """    final risky = _pendingRiskyGoal;
    if (risky != null) {
      final expired = _pendingRiskyUntil == null || DateTime.now().isAfter(_pendingRiskyUntil!);
      _pendingRiskyGoal = null;
      final answer = trimmed.toLowerCase().replaceAll(RegExp(r'[.!,]'), '').trim();
      if (!expired && const ['ja', 'ja bitte', 'ja ausführen', 'bestätigen'].contains(answer)) {
        await _runConfirmedGoal(risky);
        return;
      }
      if (!expired && isNegativeResponse(answer)) {
        _lastJarvisSpeech = 'In Ordnung, abgebrochen.';
        await _voice.speak(_lastJarvisSpeech);
        _standDown();
        return;
      }
    }

    // Proactive conversational confirmation check:
""")
edit(j, "  /// Stops voice input.\n", """  Future<void> _runConfirmedGoal(String goal) async {
    if (_commandInFlight || _executor.isBusy) return;
    _commandInFlight = true;
    try {
      _currentTaskGoal = goal;
      _lastJarvisSpeech = 'Verstanden. Ich führe die Aktion aus.';
      await _voice.speak(_lastJarvisSpeech);
      _phase = JarvisPhase.executing;
      notifyListeners();
      final status = await _executor.executeTask(goal);
      _lastJarvisSpeech = status == TaskStatus.success
          ? 'Die Aufgabe ist erledigt.'
          : 'Die Aufgabe konnte nicht abgeschlossen werden.';
      await _voice.speak(_lastJarvisSpeech);
    } finally {
      _commandInFlight = false;
      _phase = JarvisPhase.idle;
      notifyListeners();
    }
  }

  /// Stops voice input.
""")

h = "lib/screens/home/home_screen.dart"
edit(h, "    if (state == AppLifecycleState.resumed) _refreshStates();", """    if (state == AppLifecycleState.resumed) {
      _refreshStates();
      JarvisService.instance.ensureAlwaysOnRunning();
    }""")

edit(h, """    final started = await _voice.startListening(
      continuous: false,""", """    await _voice.stopSpeaking();
    final started = await _voice.startListening(
      continuous: false,""")

# ---------- 4. Deutsch ----------
edit(L + "hermes_evolution_service.dart", "=== [HERMES CONTEXT: SLOT 3 - AGENT.md] ===\n$agentMd\n'''.trim();",
     "=== [HERMES CONTEXT: SLOT 3 - AGENT.md] ===\n$agentMd\n'''.trim().replaceAll(\n        RegExp(r'\\*\\*Primary Language\\*\\*:[^\\n]*'),\n        '**Primary Language**: German (de-DE). Always answer in German.');")
ai = L + "ai_service.dart"
edit(ai, "Respond with ONLY a single JSON object:\n{\n  \"type\": \"routine\"",
     "LANGUAGE: The \"spoken\" field must always be natural German (de-DE). Keep \"type\" and \"tool_arg\" as specified.\n\nRespond with ONLY a single JSON object:\n{\n  \"type\": \"routine\"")
edit(ai, "decoded['spoken']?.toString() ?? 'At your service, sir.';", "decoded['spoken']?.toString() ?? '';")
for old, new in [
    ("Accessing live breaking news channels, sir.", "Ich rufe die aktuellen Nachrichten ab."),
    ("Initiating Study Protocol, sir.", "Ich starte den Lernmodus."),
    ("Activating Night Protocol, sir.", "Ich aktiviere den Nachtmodus."),
    ("Focus Protocol engaged, sir.", "Der Fokusmodus ist aktiv."),
    ("Cinema Mode active, sir.", "Der Kinomodus ist aktiv."),
    ("Checking battery status, sir.", "Ich prüfe den Akkustand."),
    ("Accessing meteorological telemetry, sir.", "Ich rufe die Wetterdaten ab."),
]:
    edit(ai, old, new, count=0)

# Häufige Ansagen und Statuszeilen
for old, new in [
    ("'At your service, sir. Say \"Hey Jarvis\" anytime.'", "'Bereit. Sag jederzeit „Hey Jarvis“.'"),
    ("'STANDBY // SAY \"HEY JARVIS\"'", "'BEREIT // SAG „HEY JARVIS“'"),
    ("'READY // TAP TO TALK'", "'BEREIT // ZUM SPRECHEN TIPPEN'"),
    ("'LISTENING // AUDIO RECEPTORS ACTIVE'", "'ICH HÖRE ZU'"),
    ("'LISTENING // ASK A FOLLOW-UP OR COMMAND'", "'ICH HÖRE ZU // NÄCHSTE FRAGE'"),
    ("'MICROPHONE UNAVAILABLE'", "'MIKROFON NICHT VERFÜGBAR'"),
    ("'COMPUTING // ANALYZING COMMAND'", "'BEFEHL WIRD VERARBEITET'"),
    ("'Always-On continuous listening active, sir. Say \"Hey Jarvis\" anytime.'", "'Dauerzuhören ist aktiv. Sag jederzeit „Hey Jarvis“.'"),
    ("'Always-On listening standby, sir.'", "'Dauerzuhören ist pausiert.'"),
    ("'Always-on continuous listening engaged, sir.'", "'Dauerzuhören ist eingeschaltet.'"),
    ("'Always-on continuous listening deactivated, sir.'", "'Dauerzuhören ist ausgeschaltet.'"),
    ("'Understood, sir. Standing by.'", "'Verstanden.'"),
    ("'Aborting task immediately, sir.'", "'Ich breche die Aufgabe sofort ab.'"),
    ("'I have completed that task for you, sir. Is there anything else you need?'", "'Die Aufgabe ist erledigt. Brauchst du noch etwas?'"),
    ("'The task was cancelled, sir. What would you like me to do instead?'", "'Die Aufgabe wurde abgebrochen. Was soll ich stattdessen tun?'"),
    ("'I encountered an obstruction with that task on the screen, sir. Would you like me to try again?'", "'Bei der Aufgabe gab es ein Problem. Soll ich es noch einmal versuchen?'"),
    ("'Your battery is currently at $level%, ${isCharging ? 'and charging' : 'discharging normally'}, sir. We have ample power for your tasks. Do you need anything else, sir?'", "'Der Akku steht bei $level Prozent${isCharging ? ' und lädt' : ''}.'"),
    ("'Your battery is currently at $level%, ${isCharging ? 'and charging' : 'discharging normally'}, sir. We have plenty of power. Do you need anything else, sir?'", "'Der Akku steht bei $level Prozent${isCharging ? ' und lädt' : ''}.'"),
    ("'Battery telemetry is currently unavailable, sir. Is there anything else I can check for you?'", "'Der Akkustand ist gerade nicht verfügbar.'"),
    ("'Battery level telemetry is currently unavailable, sir. Is there anything else I can check?'", "'Der Akkustand ist gerade nicht verfügbar.'"),
    ("'It is currently $dt, sir. How else may I assist you today?'", "'Es ist $dt.'"),
    ("'It is currently $dt, sir. How else may I be of service today?'", "'Es ist $dt.'"),
    ("'Flashlight is on, sir. Let me know when you would like it switched off.'", "'Die Taschenlampe ist an.'"),
    ("'Flashlight is deactivated, sir. Anything else I can do for you?'", "'Die Taschenlampe ist aus.'"),
]:
    edit(j, old, new, count=0)

f = L + "personality_service.dart"
p = ROOT / f
s = p.read_text(encoding="utf-8")
a = s.index("  String getStandDown() {")
b = s.index("return _pick(options);", a)
s = s[:a] + """  String getStandDown() {
    final options = [
      'In Ordnung. Ruf mich jederzeit.',
      'Verstanden, ich halte mich zurück.',
      'Bis gleich. Ich bin da, wenn du mich brauchst.',
    ];
    """ + s[b:]
p.write_text(s, encoding="utf-8")

sec = L + "security_alert_service.dart"
edit(sec, "        lower.contains('call ')) {", """        lower.contains('call ') ||
        RegExp(r'lösch|überweis|bezahl|kauf|bestell|sende|schick|deinstall|zurücksetz|anruf|anrufen|\\bruf\\b').hasMatch(lower)) {""")
edit(sec, "'Sensitive operation: modifies external data, sends messages, or initiates calls.'",
          "'Sie kann Daten ändern, Nachrichten senden oder Anrufe starten.'")

pro = L + "proactive_agent_service.dart"
night = ('"It\'s night time, sir. Should I turn on the night mode?"', "'Es ist spät. Soll ich den Nachtmodus einschalten?'")
edit(pro, *night, count=0)
edit(pro, "'Sir, it is time for your afternoon study and focus session. Shall I engage Study Protocol and silence distractions?'",
          "'Zeit für deine Lernphase. Soll ich den Lernmodus starten?'", count=0)
edit(pro, "'Sir, power reserves have reached $level percent. Should I activate Battery Saver protocol to preserve power?'",
          "'Der Akku steht bei $level Prozent. Soll ich den Energiesparmodus einschalten?'")
edit(pro, "\"Sir, you have $count $taskWord remaining on your agenda today, including '${top.title}'. Shall I read your pending to-do list?\"",
          "'Du hast noch offene Aufgaben: $count, darunter ${top.title}. Soll ich die Liste vorlesen?'", count=0)
edit(pro, "\"Good morning, sir. Would you like your morning briefing with today's weather, schedule, and headlines?\"",
          "'Guten Morgen. Möchtest du deine Morgenübersicht hören?'", count=0)

edit(L + "air_gesture_service.dart", "'Zero-touch air gestures engaged, sir. Sensors monitoring overhead space.'", "'Die Gestensteuerung ist aktiv.'")
edit(L + "air_gesture_service.dart", "'Air gesture sensors disengaged, sir.'", "'Die Gestensteuerung ist aus.'")
c = L + "charging_telemetry_service.dart"
edit(c, "toStringAsFixed(1)} Watts' : 'nominal levels'", "toStringAsFixed(1)} Watt' : 'normaler Leistung'")
edit(c, "', core temperature at ${_temperatureC.toStringAsFixed(1)}° Celsius'", "', Temperatur ${_temperatureC.toStringAsFixed(1)} Grad'")
edit(c, "'Arc reactor coupled, sir. Energy intake active at $wattStr. Power cells at $_batteryLevel percent$tempStr.'", "'Ladegerät verbunden, $wattStr. Akku bei $_batteryLevel Prozent$tempStr.'")
edit(c, "'Arc reactor decoupled, sir. System running on internal reserves at $_batteryLevel percent power.'", "'Ladegerät getrennt. Akku bei $_batteryLevel Prozent.'")
cb = L + "code_black_service.dart"
edit(cb, "'Code Black initiated. Hardware isolation engaged. Say Override Alpha or tap emergency override to disarm.'", "'Code Black ist aktiv. Zum Beenden die Notfreigabe antippen.'")
edit(cb, "'Code Black disarmed. Biometrics verified. Welcome back, sir.'", "'Code Black ist beendet.'")
fc = L + "floating_copilot_service.dart"
edit(fc, "'Holographic floating co-pilot active, sir. Standing by over active displays.'", "'Der schwebende Assistent ist aktiv.'")
edit(fc, "'Floating co-pilot dismissed, sir.'", "'Der schwebende Assistent wurde geschlossen.'")

# ---------- 5. Tests an das neue Verhalten anpassen ----------
t = "test/jarvis_features_test.dart"
for name in ["service", "Travis", "Davis", "Davies"]:
    edit(t, f"extractWakeCommand('Hey {name}'), '');", f"extractWakeCommand('Hey {name}'), isNull);")
edit(t, "\"It's night time, sir. Should I turn on the night mode?\"", night[1])
edit(t, "contains('study and focus session')", "contains('Lernphase')")
edit(t, "contains('remaining on your agenda today')", "contains('offene Aufgaben')")
edit(t, "      expect(JarvisService.isAffirmativeResponse('sounds good'), isTrue);\n", """      expect(JarvisService.isAffirmativeResponse('sounds good'), isTrue);
      expect(JarvisService.isAffirmativeResponse('ja bitte'), isTrue);
      expect(JarvisService.isAffirmativeResponse('nein, bitte nicht'), isFalse);
      expect(JarvisService.germanToCommand('Stopp!'), 'stop');
""")
print("Audio- und Deutsch-Patch angewendet.")
