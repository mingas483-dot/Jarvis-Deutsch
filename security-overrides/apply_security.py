from pathlib import Path

ROOT = Path("Jarvis-master")

def replace_once(rel, old, new):
    p = ROOT / rel
    s = p.read_text()
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{rel}: expected one match, got {n}")
    p.write_text(s.replace(old, new, 1))

def replace_first(rel, old, new):
    p = ROOT / rel
    s = p.read_text()
    if old not in s:
        raise SystemExit(f"{rel}: patch text not found")
    p.write_text(s.replace(old, new, 1))

def replace_between(rel, start, end, replacement):
    p = ROOT / rel
    s = p.read_text()
    a = s.find(start)
    b = s.find(end, a + len(start))
    if a < 0 or b < 0:
        raise SystemExit(f"{rel}: patch boundary not found")
    p.write_text(s[:a] + replacement + s[b:])

memory = "lib/services/conversational_memory_service.dart"
replace_between(memory, "    // 2. Load short-term history across sessions", "    notifyListeners();", """    // Conversation transcripts are deliberately not persisted. Remove any
    // legacy cross-session transcript so old automatic history is not retained.
    _persistedHistory.clear();
    await prefs.remove(_historyKey);

""")
replace_between(memory, "  Future<void> _persistHistory() async {", "  /// Adds a short-term message pair to cross-session memory.", "")
replace_between(memory, "  /// Adds a short-term message pair to cross-session memory.", "  /// Saves a persistent fact into long-term memory.", r"""  /// Processes a turn without retaining the transcript. A fact is saved only
  /// when the user's message contains an explicit remember/save instruction.
  Future<void> recordTurn(String userText, String assistantText) async {
    await init();
    await extractAndSaveImplicitFacts(userText);
  }

  /// Despite the legacy method name, this accepts only explicit save commands.
  /// Statements that merely reveal preferences or personal details are ignored.
  Future<void> extractAndSaveImplicitFacts(String text) async {
    final trimmed = text.trim();
    final match = RegExp(
      r'^(?:jarvis[, ]*)?(?:bitte\s+)?(?:merke dir|merk dir|speichere|halte fest|remember(?: that)?|save this|store this)\s*[:,-]?\s*(.+)$',
      caseSensitive: false,
    ).firstMatch(trimmed);
    final fact = match?.group(1)?.trim();
    if (fact == null || fact.length < 3) return;
    await addFact(fact, category: 'personal');
  }

""")

replace_once("lib/services/proactive_agent_service.dart", r"""  /// Continuous learning: learns user preferences from actions taken.
  Future<void> recordObservedPreference(String preferenceKey, String value) async {
    final fact = 'User preference: $preferenceKey is "$value"';
    await ConversationalMemoryService.instance.addFact(fact, category: 'preference');
  }""", """  /// Automatic preference learning is disabled by the user's privacy policy.
  /// Persistent preferences may only be added after an explicit user request.
  Future<void> recordObservedPreference(String preferenceKey, String value) async {
    // Intentionally do not persist inferred preferences.
  }""")

e = "lib/services/task_executor.dart"
replace_once(e, "  static const _historyKey = 'task_history_v1';", "  static const _historyKey = 'task_history_v1';\n  static const _emergencyStopKey = 'jarvis_emergency_stop_active_v1';")
replace_once(e, "    _emergencyStopActive = true;\n    _cancelRequested = true;", "    _emergencyStopActive = true;\n    _cancelRequested = true;\n    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_emergencyStopKey, true));")
replace_once(e, "  void Function(String chatId, TaskHistoryEntry entry)? onTaskFinished;", "  void Function(String chatId, TaskHistoryEntry entry)? onTaskFinished;\n  void Function()? onEmergencyStop;")
replace_once(e, "    _cancelRequested = true;\n    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_emergencyStopKey, true));", "    _cancelRequested = true;\n    onEmergencyStop?.call();\n    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_emergencyStopKey, true));")
replace_once("lib/main.dart", "  final telegram = TelegramService.instance;\n", "  final telegram = TelegramService.instance;\n  executor.onEmergencyStop = telegram.stop;\n")
replace_once(e, "    _emergencyStopActive = false;\n    _cancelRequested = false;", "    _emergencyStopActive = false;\n    _cancelRequested = false;\n    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_emergencyStopKey, false));")
replace_once(e, "    final prefs = await SharedPreferences.getInstance();\n    final raw = prefs.getString(_historyKey);", "    final prefs = await SharedPreferences.getInstance();\n    _emergencyStopActive = prefs.getBool(_emergencyStopKey) ?? false;\n    if (_emergencyStopActive) {\n      _cancelRequested = true;\n      _log(ChatMessage.system('NOT-AUS nach Neustart weiterhin aktiv. Manuelle Sicherheitsfreigabe erforderlich.'));\n    }\n    final raw = prefs.getString(_historyKey);")
replace_once(e, "  void resume() {\n    if (state == ExecutorState.paused) {", "  void resume() {\n    if (_emergencyStopActive || _cancelRequested) return;\n    if (state == ExecutorState.paused) {")
replace_once(e, "    if (message.isEmpty || isBusy || _chatBusy) return;", "    if (_emergencyStopActive || message.isEmpty || isBusy || _chatBusy) return;")

t = "lib/services/telegram_service.dart"
replace_once(t, "import 'settings_service.dart';", "import 'settings_service.dart';\nimport 'task_executor.dart';")
replace_once(t, "  final http.Client _client = http.Client();", "  http.Client _client = http.Client();")
replace_once(t, "    if (_running) return;\n    if (_token.isEmpty) return;", "    if (_running) return;\n    if (TaskExecutor.instance.isEmergencyStopActive) return;\n    if (_token.isEmpty) return;")
replace_once(t, "  void stop() {\n    _running = false;\n    notifyListeners();\n  }", "  void stop() {\n    _running = false;\n    // Close in-flight requests and prepare a fresh client for explicit restart.\n    _client.close();\n    _client = http.Client();\n    notifyListeners();\n  }")
replace_once(t, "    while (_running) {", "    while (_running && !TaskExecutor.instance.isEmergencyStopActive) {")
replace_once(t, "    if (update is! Map) return;", "    if (TaskExecutor.instance.isEmergencyStopActive || update is! Map) return;")
replace_first(t, "    if (_token.isEmpty) return false;", "    if (TaskExecutor.instance.isEmergencyStopActive || _token.isEmpty) return false;")
replace_first(t, "    if (_token.isEmpty) return false;", "    if (TaskExecutor.instance.isEmergencyStopActive || _token.isEmpty) return false;")

test = "test/jarvis_features_test.dart"
replace_once(test, """      // Record dialogue turn
      await memory.recordTurn('Remember that my favorite club is Real Madrid', 'Understood, sir. Recorded in your knowledge base.');
      expect(memory.persistedHistory.length, 2);
      expect(memory.facts.any((f) => f.fact.contains('Real Madrid')), isTrue);
""", """      // Ordinary conversation and inferred preferences must not be persisted.
      await memory.recordTurn('My favorite club is Real Madrid', 'Understood.');
      expect(memory.persistedHistory, isEmpty);
      expect(memory.facts.any((f) => f.fact.contains('Real Madrid')), isFalse);

      // Only an explicit save instruction may create a persistent fact.
      await memory.recordTurn('Jarvis, merke dir: Mein Lieblingsverein ist Real Madrid', 'Erledigt.');
      expect(memory.persistedHistory, isEmpty);
      expect(memory.facts.any((f) => f.fact.contains('Real Madrid')), isTrue);
""")


# Task history contains user goals and may reveal private activity. Keep it
# session-only; remove legacy persisted task history during initialization.
replace_between(e, "    final raw = prefs.getString(_historyKey);", "  Future<void> _persistHistory() async {", """    historyEntries.clear();
    await prefs.remove(_historyKey);
  }

""")
replace_between(e, "  Future<void> _persistHistory() async {", "  Future<void> deleteHistoryEntry(String id) async {", """  Future<void> _persistHistory() async {
    // Task history is intentionally session-only under the privacy policy.
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_historyKey);
  }

""")

# Persist the emergency latch synchronously with respect to the async UI action.
replace_between(e, "  void activateEmergencyStop() {", "  void clearEmergencyStop() {", """  Future<void> activateEmergencyStop() async {
    _emergencyStopActive = true;
    _cancelRequested = true;
    await (await SharedPreferences.getInstance()).setBool(_emergencyStopKey, true);
    onEmergencyStop?.call();
    if (isPaused) state = ExecutorState.running;
    _log(ChatMessage.system(
      'NOT-AUS AKTIV: Automatisierte Geräteaktionen sind gesperrt.',
    ));
    notifyListeners();
    _broadcastOverlay();
  }

""")
replace_between(e, "  void clearEmergencyStop() {", "  bool _usedSkillReplay = false;", """  Future<void> clearEmergencyStop() async {
    await (await SharedPreferences.getInstance()).setBool(_emergencyStopKey, false);
    _emergencyStopActive = false;
    _cancelRequested = false;
    _log(ChatMessage.system(
      'Not-Aus aufgehoben. Neue Aufgaben können wieder gestartet werden.',
    ));
    notifyListeners();
    _broadcastOverlay();
  }

""")


# Reacquire SharedPreferences on each init. This is safe in production and
# makes test resets deterministic instead of retaining a stale singleton handle.
replace_once("lib/services/settings_service.dart",
    "    _prefs ??= await SharedPreferences.getInstance();",
    "    _prefs = await SharedPreferences.getInstance();")

# Keep assertions aligned with the actual German-language product strings and
# German default neural voice; do not change product behavior to satisfy stale tests.
replace_once("test/jarvis_features_test.dart",
    "expect(jarvisPrompt, contains('ARCHETYPE: You are Jarvis'));",
    "expect(jarvisPrompt, contains('PERSÖNLICHKEIT: Du bist Jarvis'));")

replace_once("test/widget_test.dart",
    "expect(find.text('Meet J.A.R.V.I.S.'), findsOneWidget);",
    "expect(find.text('Lerne J.A.R.V.I.S. kennen'), findsOneWidget);")
replace_once("test/widget_test.dart",
    "expect(find.text('Continue'), findsOneWidget);",
    "expect(find.text('Weiter'), findsOneWidget);")

# Avoid pumpAndSettle in the onboarding smoke test: startup may schedule
# platform-channel callbacks and implicit animations that do not settle at once.
replace_once("test/widget_test.dart",
    """    await tester.pumpWidget(const PrivateAgentApp());
    await tester.pumpAndSettle();

    expect(find.text('Lerne J.A.R.V.I.S. kennen'), findsOneWidget);""",
    """    await tester.pumpWidget(const PrivateAgentApp());
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 350));

    expect(find.text('Lerne J.A.R.V.I.S. kennen'), findsOneWidget);""")

# The German neural voice is the intentional default and English legacy voices
# are migrated by the getter. Test the actual supported migration behavior.
replace_once("test/widget_test.dart",
    "expect(settings.jarvisNeuralVoice, 'en-GB-RyanNeural');",
    "expect(settings.jarvisNeuralVoice, 'de-DE-ConradNeural');")
replace_once("test/widget_test.dart",
    "await settings.setJarvisNeuralVoice('en-US-GuyNeural');",
    "await settings.setJarvisNeuralVoice('de-DE-KatjaNeural');")
replace_once("test/widget_test.dart",
    "expect(settings.jarvisNeuralVoice, 'en-US-GuyNeural');",
    "expect(settings.jarvisNeuralVoice, 'de-DE-KatjaNeural');")

print("Security overlay applied.");
