from pathlib import Path

ROOT = Path("Jarvis-master")

def replace_once(rel, old, new):
    path = ROOT / rel
    text = path.read_text()
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{rel}: expected one match, found {count}")
    path.write_text(text.replace(old, new, 1))

def replace_between(rel, start, end, replacement):
    path = ROOT / rel
    text = path.read_text()
    a = text.find(start)
    if a < 0:
        raise SystemExit(f"{rel}: start marker missing")
    b = text.find(end, a)
    if b < 0:
        raise SystemExit(f"{rel}: end marker missing")
    path.write_text(text[:a] + replacement + text[b:])

memory = "lib/services/conversational_memory_service.dart"
replace_between(
    memory,
    "    // 2. Load short-term history across sessions",
    "    notifyListeners();",
    "    // Conversation transcripts are deliberately not persisted. Remove any\\n"
    "    // legacy cross-session transcript so old automatic history is not retained.\\n"
    "    _persistedHistory.clear();\\n"
    "    await prefs.remove(_historyKey);\\n\\n",
)
replace_between(
    memory,
    "  Future<void> _persistHistory() async {",
    "  /// Adds a short-term message pair to cross-session memory.",
    "",
)
replace_between(
    memory,
    "  /// Adds a short-term message pair to cross-session memory.",
    "  /// Saves a persistent fact into long-term memory.",
    """  /// Processes a turn without retaining the transcript. A fact is saved only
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
      r'^(?:jarvis[, ]*)?(?:bitte\\s+)?(?:merke dir|merk dir|speichere|halte fest|remember(?: that)?|save this|store this)\\s*[:,-]?\\s*(.+)$',
      caseSensitive: false,
    ).firstMatch(trimmed);
    final fact = match?.group(1)?.trim();
    if (fact == null || fact.length < 3) return;

    await addFact(fact, category: 'personal');
  }

""",
)

replace_once(
    "lib/services/proactive_agent_service.dart",
    """  /// Continuous learning: learns user preferences from actions taken.
  Future<void> recordObservedPreference(String preferenceKey, String value) async {
    final fact = 'User preference: $preferenceKey is "$value"';
    await ConversationalMemoryService.instance.addFact(fact, category: 'preference');
  }""",
    """  /// Automatic preference learning is disabled by the user's privacy policy.
  /// Persistent preferences may only be added after an explicit user request.
  Future<void> recordObservedPreference(String preferenceKey, String value) async {
    // Intentionally do not persist inferred preferences.
  }""",
)

executor = "lib/services/task_executor.dart"
replace_once(executor, "  static const _historyKey = 'task_history_v1';",
             "  static const _historyKey = 'task_history_v1';\\n  static const _emergencyStopKey = 'jarvis_emergency_stop_active_v1';")
replace_once(executor, "    _emergencyStopActive = true;\\n    _cancelRequested = true;",
             "    _emergencyStopActive = true;\\n    _cancelRequested = true;\\n"
             "    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_emergencyStopKey, true));")
replace_once(executor, "    _emergencyStopActive = false;\\n    _cancelRequested = false;",
             "    _emergencyStopActive = false;\\n    _cancelRequested = false;\\n"
             "    SharedPreferences.getInstance().then((prefs) => prefs.setBool(_emergencyStopKey, false));")
replace_once(executor, "    final prefs = await SharedPreferences.getInstance();\\n    final raw = prefs.getString(_historyKey);",
             "    final prefs = await SharedPreferences.getInstance();\\n"
             "    _emergencyStopActive = prefs.getBool(_emergencyStopKey) ?? false;\\n"
             "    if (_emergencyStopActive) {\\n"
             "      _cancelRequested = true;\\n"
             "      _log(ChatMessage.system('NOT-AUS nach Neustart weiterhin aktiv. Manuelle Sicherheitsfreigabe erforderlich.'));\\n"
             "    }\\n"
             "    final raw = prefs.getString(_historyKey);")
replace_once(executor, "  void resume() {\\n    if (state == ExecutorState.paused) {",
             "  void resume() {\\n    if (_emergencyStopActive || _cancelRequested) return;\\n"
             "    if (state == ExecutorState.paused) {")
replace_once(executor, "    if (message.isEmpty || isBusy || _chatBusy) return;",
             "    if (_emergencyStopActive || message.isEmpty || isBusy || _chatBusy) return;")

telegram = "lib/services/telegram_service.dart"
replace_once(telegram, "import 'settings_service.dart';",
             "import 'settings_service.dart';\\nimport 'task_executor.dart';")
replace_once(telegram, "  final http.Client _client = http.Client();",
             "  http.Client _client = http.Client();")
replace_once(telegram, "    if (_running) return;\\n    if (_token.isEmpty) return;",
             "    if (_running) return;\\n"
             "    if (TaskExecutor.instance.isEmergencyStopActive) return;\\n"
             "    if (_token.isEmpty) return;")
replace_once(telegram, "  void stop() {\\n    _running = false;\\n    notifyListeners();\\n  }",
             "  void stop() {\\n    _running = false;\\n"
             "    // Close in-flight requests and prepare a fresh client for a later restart.\\n"
             "    _client.close();\\n    _client = http.Client();\\n"
             "    notifyListeners();\\n  }")
replace_once(telegram, "    while (_running) {",
             "    while (_running && !TaskExecutor.instance.isEmergencyStopActive) {")
replace_once(telegram, "    if (update is! Map) return;",
             "    if (TaskExecutor.instance.isEmergencyStopActive || update is! Map) return;")
replace_once(telegram, "    if (_token.isEmpty) return false;",
             "    if (TaskExecutor.instance.isEmergencyStopActive || _token.isEmpty) return false;")
replace_once(telegram, "    if (_token.isEmpty) return false;",
             "    if (TaskExecutor.instance.isEmergencyStopActive || _token.isEmpty) return false;")

test = "test/jarvis_features_test.dart"
replace_once(
    test,
    """      // Record dialogue turn
      await memory.recordTurn('Remember that my favorite club is Real Madrid', 'Understood, sir. Recorded in your knowledge base.');
      expect(memory.persistedHistory.length, 2);
      expect(memory.facts.any((f) => f.fact.contains('Real Madrid')), isTrue);
""",
    """      // Ordinary conversation and inferred preferences must not be persisted.
      await memory.recordTurn('My favorite club is Real Madrid', 'Understood.');
      expect(memory.persistedHistory, isEmpty);
      expect(memory.facts.any((f) => f.fact.contains('Real Madrid')), isFalse);

      // Only an explicit save instruction may create a persistent fact.
      await memory.recordTurn('Jarvis, merke dir: Mein Lieblingsverein ist Real Madrid', 'Erledigt.');
      expect(memory.persistedHistory, isEmpty);
      expect(memory.facts.any((f) => f.fact.contains('Real Madrid')), isTrue);
""",
)

print("Applied privacy-memory, explicit-save, persistent emergency-stop and Telegram network-guard changes.")
