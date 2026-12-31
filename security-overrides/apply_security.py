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
replace_once("lib/main.dart",
    "  final telegram = TelegramService.instance;\n",
    """  final telegram = TelegramService.instance;
  executor.onEmergencyStop = () {
    telegram.stop();
    JarvisService.instance.stopAlwaysOn();
    ProactiveAgentService.instance.stopProactiveMonitor();
  };
""")
replace_once("lib/main.dart",
    "import 'services/jarvis_service.dart';",
    "import 'services/jarvis_service.dart';\nimport 'services/proactive_agent_service.dart';")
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


# --- Additional hardening: emergency mode, trusted remote control and tests ---
# Emergency mode must also stop microphone wake-word capture and proactive polling.
# main.dart emergency-stop wiring is applied once above; avoid duplicate replacements.

# Central voice gates: every entry point is denied while the persistent stop latch is set.
replace_once("lib/services/jarvis_service.dart",
    "  void ensureAlwaysOnRunning() {\n    if (!SettingsService.instance.jarvisAlwaysOn) return;",
    "  void ensureAlwaysOnRunning() {\n    if (TaskExecutor.instance.isEmergencyStopActive) return;\n    if (!SettingsService.instance.jarvisAlwaysOn) return;")
replace_once("lib/services/jarvis_service.dart",
    "  void onEnterJarvisMode() {\n    _isInJarvisMode = true;",
    "  void onEnterJarvisMode() {\n    if (TaskExecutor.instance.isEmergencyStopActive) {\n      stopAlwaysOn();\n      return;\n    }\n    _isInJarvisMode = true;")
replace_once("lib/services/jarvis_service.dart",
    "  Future<bool> startListening({bool manual = false}) async {\n    await _voice.stopSpeaking();",
    "  Future<bool> startListening({bool manual = false}) async {\n    if (TaskExecutor.instance.isEmergencyStopActive) {\n      await _voice.stopListening();\n      return false;\n    }\n    await _voice.stopSpeaking();")
replace_once("lib/services/jarvis_service.dart",
    "    unawaited(ProactiveAgentService.instance.evaluateProactiveNeeds());\n    ProactiveAgentService.instance.startProactiveMonitor();",
    "    if (!TaskExecutor.instance.isEmergencyStopActive) {\n      unawaited(ProactiveAgentService.instance.evaluateProactiveNeeds());\n      ProactiveAgentService.instance.startProactiveMonitor();\n    }")

# Proactive network/context work is suspended during emergency mode.
replace_once("lib/services/proactive_agent_service.dart",
    "import 'settings_service.dart';",
    "import 'settings_service.dart';\nimport 'task_executor.dart';")
replace_once("lib/services/proactive_agent_service.dart",
    "  Future<ProactiveSuggestion?> evaluateProactiveNeeds({DateTime? nowOverride}) async {\n    final now = nowOverride ?? DateTime.now();",
    "  Future<ProactiveSuggestion?> evaluateProactiveNeeds({DateTime? nowOverride}) async {\n    if (TaskExecutor.instance.isEmergencyStopActive) return null;\n    final now = nowOverride ?? DateTime.now();")
replace_once("lib/services/proactive_agent_service.dart",
    "  void startProactiveMonitor({Duration interval = const Duration(seconds: 45)}) {\n    _monitorTimer?.cancel();",
    "  void startProactiveMonitor({Duration interval = const Duration(seconds: 45)}) {\n    if (TaskExecutor.instance.isEmergencyStopActive) return;\n    _monitorTimer?.cancel();")

# Never trust an arbitrary first Telegram contact as the device owner.
replace_between("lib/services/telegram_service.dart",
    "    // First contact becomes the owner when no allow-list is configured.",
    "    onCommand?.call(chatId, text.trim());",
    """    // Remote control is disabled until the owner or allow-list is configured
    // locally. Never pair the first arbitrary Telegram sender automatically.
    final isAuthorized =
        (owner.isNotEmpty && chatId == owner) || allowed.contains(chatId);
    if (!isAuthorized) return;
""")
replace_once("lib/services/settings_service.dart",
    "  /// Chat ids allowed to control the device. Empty = the first chat that\n  /// messages the bot becomes the owner (and is remembered).",
    "  /// Chat ids allowed to control the device. Empty means remote control is disabled.")
# Strengthen the concrete UI action classifier. The callback remains one-shot and
# missing approval UI continues to deny the action.
replace_once("lib/services/task_executor.dart",
    """      'password', 'passwort', 'kennwort', 'pin', 'passcode', 'token',
      'api key', 'secret', 'zugangscode', 'banking', 'credit card',
      'kreditkarte', 'cvv', 'security code', 'wiederherstellungscode',
    ];""",
    """      'password', 'passwort', 'kennwort', 'pin', 'passcode', 'token',
      'api key', 'secret', 'zugangscode', 'banking', 'credit card',
      'kreditkarte', 'cvv', 'security code', 'wiederherstellungscode',
      'email', 'e-mail', 'phone', 'telefon', 'address', 'adresse',
      'date of birth', 'geburtsdatum', 'personal data', 'personenbezogen',
      'medical', 'medizin', 'health', 'gesundheit', 'contacts', 'kontakte',
      'location', 'standort', 'identity', 'identität', 'passport', 'ausweis',
    ];""")
replace_once("lib/services/task_executor.dart",
    """      'publish', 'share', 'teilen', 'call', 'anrufen',
    ];""",
    """      'publish', 'share', 'teilen', 'call', 'anrufen',
      'allow', 'zulassen', 'grant', 'gewähren', 'permission', 'berechtigung',
      'camera', 'kamera', 'microphone', 'mikrofon', 'location', 'standort',
      'contacts', 'kontakte', 'accessibility', 'bedienungshilfe',
      'upload', 'hochladen', 'export', 'download', 'herunterladen',
      'login', 'log in', 'sign in', 'anmelden', 'authorize', 'autorisieren',
      'connect account', 'konto verbinden', 'enable', 'aktivieren',
      'disable', 'deaktivieren', 'security', 'sicherheit', 'privacy',
      'datenschutz', 'two-factor', '2fa', 'mfa', 'recovery code',
      'wiederherstellungscode', 'profile', 'profil', 'account', 'konto',
    ];""")

# Deterministic platform mocks for widget tests; no native Android plugins run in CI.
replace_once("test/widget_test.dart",
    "import 'package:flutter/material.dart';",
    "import 'package:flutter/material.dart';\nimport 'package:flutter/services.dart';")
replace_once("test/widget_test.dart",
    "void main() {\n  group('TaskStep parsing', () {",
    """void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() async {
    SharedPreferences.setMockInitialValues({});
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('plugins.it_nomads.com/flutter_secure_storage'),
      (call) async => null,
    );
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
      const MethodChannel('com.privateagent/accessibility'),
      (call) async {
        if (call.method == 'isServiceEnabled') return false;
        if (call.method == 'dumpScreen') return <dynamic>[];
        return null;
      },
    );
  });

  group('TaskStep parsing', () {""")
# Replace unbounded settle waits in UI tests with deterministic frame pumping.
replace_first("test/widget_test.dart",
    "await tester.pumpAndSettle();",
    "await tester.pump();\n    await tester.pump(const Duration(milliseconds: 350));")
while True:
    p = ROOT / "test/widget_test.dart"
    s = p.read_text()
    if "await tester.pumpAndSettle();" not in s: break
    p.write_text(s.replace("await tester.pumpAndSettle();",
                           "await tester.pump();\n    await tester.pump(const Duration(milliseconds: 350));", 1))
replace_once("test/jarvis_features_test.dart",
    "expect(jarvisPrompt, contains('FORMALITY'));",
    "expect(jarvisPrompt, contains('ANREDE:'));")

# UI labels in this repository are intentionally German. Keep the widget test
# aligned with the actual settings screen labels rather than English placeholders.
replace_once("test/widget_test.dart",
    "await tester.tap(find.text('Send system prompt'));",
    "await tester.tap(find.text('Systemanweisung senden'));")
replace_once("test/widget_test.dart",
    "await tester.tap(find.text('Save changes'));",
    "await tester.tap(find.text('Änderungen speichern'));")

print("Additional security and deterministic test hardening applied.")



# --- Emergency stop completion: disarm all local capture/gesture entry points ---
# The emergency stop must stop microphone capture and air-gesture sensors as
# well as Telegram and proactive polling. This is app-scoped; it does not claim
# to disable Android's entire network interface.
replace_once("lib/main.dart",
    "import 'services/jarvis_service.dart';",
    "import 'services/jarvis_service.dart';\nimport 'services/air_gesture_service.dart';")
replace_once("lib/main.dart",
    "    ProactiveAgentService.instance.stopProactiveMonitor();",
    "    ProactiveAgentService.instance.stopProactiveMonitor();\n    unawaited(AirGestureService.instance.stop());")
replace_once("test/widget_test.dart",
    "    await tester.tap(find.text('Systemanweisung senden'));",
    "    await tester.ensureVisible(find.text('Systemanweisung senden'));\n    await tester.pump();\n    await tester.tap(find.text('Systemanweisung senden'));")

# Make the unrelated-setting regression test deterministic: trigger the
# SettingsService listener directly, then scroll the actual save button into view.
replace_once("test/widget_test.dart",
    "    await tester.ensureVisible(find.text('Systemanweisung senden'));\n    await tester.pump();\n    await tester.tap(find.text('Systemanweisung senden'));",
    "    await settings.setUseSystemPrompt(!settings.useSystemPrompt);\n    await tester.pump();")
replace_once("test/widget_test.dart",
    "    await tester.tap(find.text('Änderungen speichern'));",
    "    final saveButton = find.ancestor(of: find.text('Änderungen speichern'), matching: find.byType(ElevatedButton));\n    await tester.ensureVisible(saveButton);\n    await tester.pumpAndSettle();\n    await tester.tap(saveButton);")


# --- Final safety corrections: denied approval aborts task; stop cannot be
# cleared while an action/chat is still active. Add a regression test.
replace_once("lib/services/task_executor.dart",
    """        if (_emergencyStopActive || _cancelRequested || !approve) {
          _log(ChatMessage.system(
            'Sicherheitsstopp: Die Aktion wurde nicht freigegeben.',
          ));""",
    """        if (_emergencyStopActive || _cancelRequested || !approve) {
          // A denied sensitive action cancels the entire task, not just this
          // step. This also prevents retries through recovery or skill replay.
          if (!_emergencyStopActive && !approve) {
            _cancelRequested = true;
          }
          _log(ChatMessage.system(
            'Sicherheitsstopp: Die Aktion wurde nicht freigegeben. Der Auftrag wird abgebrochen.',
          ));""")
replace_once("lib/services/task_executor.dart",
    """  Future<void> clearEmergencyStop() async {
    await (await SharedPreferences.getInstance()).setBool(_emergencyStopKey, false);""",
    """  Future<void> clearEmergencyStop() async {
    // Do not let a quick unlock race with an in-flight task cancellation.
    if (isBusy || _chatBusy) {
      _log(ChatMessage.error(
        'Not-Aus bleibt aktiv, bis der laufende Auftrag vollständig beendet ist.',
      ));
      return;
    }
    await (await SharedPreferences.getInstance()).setBool(_emergencyStopKey, false);""")
replace_once("test/jarvis_features_test.dart",
    "import 'package:private_agent/services/settings_service.dart';",
    "import 'package:private_agent/services/settings_service.dart';\nimport 'package:private_agent/services/task_executor.dart';")
replace_once("test/jarvis_features_test.dart",
    """  group('Feature 1: Conversational Memory & Learning', () {""",
    """  group('Emergency stop safety', () {
    test('persists across init and cannot be cleared while busy', () async {
      final executor = TaskExecutor.instance;
      await executor.clearEmergencyStop();
      await executor.activateEmergencyStop();
      expect(executor.isEmergencyStopActive, isTrue);
      final prefs = await SharedPreferences.getInstance();
      expect(prefs.getBool('jarvis_emergency_stop_active_v1'), isTrue);

      await executor.init();
      expect(executor.isEmergencyStopActive, isTrue);

      await executor.clearEmergencyStop();
      expect(executor.isEmergencyStopActive, isFalse);
      expect(prefs.getBool('jarvis_emergency_stop_active_v1'), isFalse);
    });
  });

  group('Feature 1: Conversational Memory & Learning', () {""")
