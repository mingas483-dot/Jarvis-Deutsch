#!/usr/bin/env python3
"""Focused JARVIS voice, responsiveness and accessibility stability patch."""
from pathlib import Path
ROOT=Path("Jarvis-master")
def edit(path, old, new, count=1):
 p=ROOT/path; s=p.read_text(encoding="utf-8"); n=s.count(old)
 if n!=count: raise SystemExit(f"{path}: expected {count}, found {n}; refusing patch")
 p.write_text(s.replace(old,new,count),encoding="utf-8")

j="lib/services/jarvis_service.dart"
edit(j,"  Timer? _speechSilenceTimer;","  Timer? _speechSilenceTimer;\n  String _lastDispatchedSpeech = '';\n  DateTime? _lastDispatchedSpeechAt;")
edit(j,"""    _voice.onSpeechStatus = (status) {
      if (status == 'endOfSpeech') {
        if (_isAwake && _lastUserSpeech.isNotEmpty) {
          _speechSilenceTimer?.cancel();
          _speechSilenceTimer = Timer(const Duration(milliseconds: 350), () {
            final trimmed = _lastUserSpeech.trim();
            if (trimmed.isNotEmpty) {
              unawaited(_handleSpeechResult(trimmed));
            }
          });
        }
      }
    };
""","""    // Never dispatch on endOfSpeech: Android can deliver its final result later.
    _voice.onSpeechStatus = (_) {};
""")
edit(j,"""        // Voice Activity / Silence Debounce Timer:
        // When awake or wake-word is present, whenever user stops speaking (silence for ~950ms),
        // automatically trigger command processing so the user never gets stuck waiting on Android's silence detector!
        final hasWake = _extractWakeCommand(words) != null ||
            candidates.any((c) => _extractWakeCommand(c) != null);
        if (_isAwake || hasWake) {
          _speechSilenceTimer?.cancel();
          _speechSilenceTimer = Timer(const Duration(milliseconds: 950), () {
            final trimmed = _lastUserSpeech.trim();
            if (trimmed.isNotEmpty) {
              debugPrint('[JarvisService] Silence debounce timer fired for: "$trimmed"');
              unawaited(_handleSpeechResult(trimmed, candidates));
            }
          });
        }

""","""        // Partial results update the transcript only. The final result below
        // is the sole dispatch point, so normal pauses cannot truncate speech.

""")
edit(j,"""    final trimmed = speech.trim();
    if (trimmed.isEmpty) return;

    _followUpSilenceTimer?.cancel();""","""    final trimmed = speech.trim();
    if (trimmed.isEmpty) return;

    // Suppress an immediate duplicate final callback, but allow deliberate repeats.
    final now = DateTime.now();
    if (trimmed == _lastDispatchedSpeech &&
        _lastDispatchedSpeechAt != null &&
        now.difference(_lastDispatchedSpeechAt!) < const Duration(seconds: 3)) {
      return;
    }
    _lastDispatchedSpeech = trimmed;
    _lastDispatchedSpeechAt = now;

    _followUpSilenceTimer?.cancel();""")
edit(j,"  Future<void> processCommand(String command) async {\n    _wakeUp();","""  bool _commandInFlight = false;

  Future<void> processCommand(String command) async {
    final normalized = command.trim();
    if (normalized.isEmpty || _commandInFlight) return;
    _commandInFlight = true;
    try {
      await _processCommandInternal(normalized);
    } catch (error, stackTrace) {
      debugPrint('[JarvisService] Command failed: $error\\n$stackTrace');
      const message = 'Entschuldigung, bei der Verarbeitung ist ein Fehler aufgetreten. Bitte versuche es erneut.';
      _lastJarvisSpeech = message;
      _phase = JarvisPhase.speaking;
      _statusMessage = 'FEHLER // VERARBEITUNG UNTERBROCHEN';
      notifyListeners();
      try { await _voice.speak(message); }
      catch (speechError) { debugPrint('[JarvisService] Error announcement failed: $speechError'); }
    } finally {
      _commandInFlight = false;
      if (_phase == JarvisPhase.thinking) {
        _phase = JarvisPhase.idle;
        _statusMessage = _shouldListenContinuously
            ? 'STANDBY // SAY "HEY JARVIS"'
            : 'READY // TAP TO TALK';
        notifyListeners();
      }
    }
  }

  Future<void> _processCommandInternal(String command) async {
    _wakeUp();""")

xml="android/app/src/main/res/xml/accessibility_service_config.xml"
edit(xml,'android:accessibilityEventTypes="typeAllMask"','android:accessibilityEventTypes="typeWindowStateChanged|typeWindowContentChanged|typeViewClicked|typeViewFocused|typeViewTextChanged|typeViewScrolled"')
edit(xml,'android:accessibilityFlags="flagRetrieveInteractiveWindows|flagReportViewIds|flagIncludeNotImportantViews"','android:accessibilityFlags="flagRetrieveInteractiveWindows|flagReportViewIds"')
edit(xml,'android:notificationTimeout="100"','android:notificationTimeout="250"')

ai="lib/services/ai_service.dart"
edit(ai,"""    await for (final chunk in res.stream.transform(utf8.decoder)) {
      buffer += chunk;""","""    await for (final chunk in res.stream
        .transform(utf8.decoder)
        .timeout(const Duration(seconds: 45))) {
      buffer += chunk;""")

e="lib/services/task_executor.dart"
edit(e,"""    } on AiException catch (e) {
      if (fullResponseBuffer.isEmpty) {
        logs.remove(agentMsg);
        _log(ChatMessage.error('AI request failed: $e'));
      }
    } catch (e) {
      if (fullResponseBuffer.isEmpty) {
        logs.remove(agentMsg);
        _log(ChatMessage.error('Chatfehler: $e'));
      }
""","""    } on AiException catch (e) {
      if (fullResponseBuffer.isEmpty) {
        logs.remove(agentMsg);
        _log(ChatMessage.error('KI-Anfrage fehlgeschlagen: $e'));
      } else {
        agentMsg.text = '${agentMsg.text}\\n\\n[Antwort unvollständig: Verbindung unterbrochen.]';
        _log(ChatMessage.error('Die Verbindung wurde während der Antwort unterbrochen.'));
      }
    } catch (e) {
      if (fullResponseBuffer.isEmpty) {
        logs.remove(agentMsg);
        _log(ChatMessage.error('Chatfehler: $e'));
      } else {
        agentMsg.text = '${agentMsg.text}\\n\\n[Antwort unvollständig: Verbindung unterbrochen.]';
        _log(ChatMessage.error('Die Verbindung wurde während der Antwort unterbrochen.'));
      }
""")

v="lib/services/voice_service.dart"
edit(v,"""    } catch (_) {
      // Gracefully allow mock/headless testing environments where permission channel is unmocked
      return true;
    }
  }

  Future<bool> initSpeech() async {""","""    } catch (error) {
      debugPrint('[VoiceService] Microphone permission check failed: $error');
      return false;
    }
  }

  Future<bool> initSpeech() async {""")
edit(v,"""    } catch (_) {
      _speechReady = true;
    }
    return _speechReady;""","""    } catch (error) {
      debugPrint('[VoiceService] Speech availability check failed: $error');
      _speechReady = false;
    }
    return _speechReady;""")
edit(v,"  bool _listening = false;","  bool _listening = false;\n  bool _startingListening = false;")
edit(v,"""    if (!await initSpeech()) return false;
    onSpeechResult = onResult;
    if (_listening && continuous && !manual) {""","""    if (!await initSpeech()) return false;
    onSpeechResult = onResult;
    if (_startingListening) return _listening;
    if (_listening && continuous && !manual) {""")
edit(v,"""    try {
      await _nativeSpeechChannel.invokeMethod('startListening', {
        'continuous': continuous,
        'manual': manual,
      });
      _listening = true;""","""    _startingListening = true;
    try {
      await _nativeSpeechChannel.invokeMethod('startListening', {
        'continuous': continuous,
        'manual': manual,
      }).timeout(const Duration(seconds: 8));
      _listening = true;""")
edit(v,"""      onListeningChanged?.call(false);
      return false;
    }
  }

  /// Notifies the native audio engine""","""      onListeningChanged?.call(false);
      return false;
    } finally {
      _startingListening = false;
    }
  }

  /// Notifies the native audio engine""")
print("JARVIS stability patch applied successfully.")


# --- German speech and safe microphone startup corrections ---
edit("lib/services/settings_service.dart", "    _prefs = await SharedPreferences.getInstance();", "    _prefs = await SharedPreferences.getInstance();\n    // Do not start microphone listening automatically after install or upgrade.\n    const listeningMigrationKey = 'jarvis_always_on_safe_default_v2';\n    if (_prefs?.getBool(listeningMigrationKey) != true) {\n      await _prefs?.setBool('jarvis_always_on', false);\n      await _prefs?.setBool(listeningMigrationKey, true);\n    }", count=1)
edit("lib/services/settings_service.dart", "bool get jarvisAlwaysOn => _prefs?.getBool('jarvis_always_on') ?? true;", "bool get jarvisAlwaysOn => _prefs?.getBool('jarvis_always_on') ?? false;", count=1)
edit("android/app/src/main/kotlin/com/privateagent/private_agent/MainActivity.kt", "scheduleRestart(50L)", "scheduleRestart(1000L)", count=2)
edit("android/app/src/main/kotlin/com/privateagent/private_agent/MainActivity.kt", "scheduleRestart(150L)", "scheduleRestart(1000L)", count=1)
edit("lib/services/voice_service.dart", "  Completer<void>? _speakCompleter;", "  Completer<void>? _speakCompleter;\n  Future<void> _speechQueue = Future<void>.value();\n  String? _lastSpokenText;\n  DateTime? _lastSpokenAt;", count=1)
edit("lib/services/voice_service.dart", "  Future<void> speak(String text) async {\n    final clean = sanitizeForSpeech(text);\n    if (clean.isEmpty) return;\n\n    // Temporarily pause microphone while speaking to eliminate echo and feedback", "  Future<void> speak(String text) {\n    final clean = sanitizeForSpeech(text);\n    if (clean.isEmpty) return Future<void>.value();\n\n    // Serialize speech requests to prevent overlapping playback and duplicate callbacks.\n    final completed = Completer<void>();\n    _speechQueue = _speechQueue.catchError((_) {}).then((_) async {\n      try {\n        await _speakNow(clean);\n      } catch (error) {\n        debugPrint('[VoiceService] Speech request failed: $error');\n      } finally {\n        if (!completed.isCompleted) completed.complete();\n      }\n    });\n    return completed.future;\n  }\n\n  Future<void> _speakNow(String clean) async {\n    final now = DateTime.now();\n    if (_lastSpokenText == clean &&\n        _lastSpokenAt != null &&\n        now.difference(_lastSpokenAt!) < const Duration(seconds: 2)) {\n      debugPrint('[VoiceService] Suppressed duplicate speech within 2 seconds.');\n      return;\n    }\n    _lastSpokenText = clean;\n    _lastSpokenAt = now;\n\n    // Temporarily pause microphone while speaking to eliminate echo and feedback", count=1)
edit("lib/services/jarvis_service.dart", "const ack = 'Right away, sir. Executing now.';", "const ack = 'Selbstverständlich. Ich führe den Auftrag jetzt aus.';", count=1)
edit("lib/services/jarvis_service.dart", "'Right away, sir. Calibrating your settings environment now.'", "'Ich passe jetzt die Einstellungen an.'", count=1)
edit("lib/services/jarvis_service.dart", "'Sir, this action involves high-risk operations: ${assessment.reason}. Do you confirm execution?'", "'Diese Aktion ist mit einem hohen Risiko verbunden: ${assessment.reason}. Möchtest du sie wirklich ausführen?'", count=1)
edit("lib/services/jarvis_service.dart", "'Right away, sir. I will take care of that on your device right now.'", "'Ich kümmere mich jetzt direkt auf deinem Gerät darum.'", count=1)
edit("lib/services/ai_service.dart", "Jarvis Eye optical sensors active, sir.", "Jarvis-Bildsensoren sind aktiviert.", count=1)
edit("lib/services/ai_service.dart", "Accessing autonomous macro recorder, sir.", "Ich öffne die Makro-Aufzeichnung.", count=1)
edit("lib/services/ai_service.dart", "Accessing smart home and IoT telemetry, sir.", "Ich rufe die Smart-Home-Daten ab.", count=1)
edit("lib/services/ai_service.dart", "Analyzing traffic conditions and commute routes, sir.", "Ich analysiere die Verkehrslage und deine Route.", count=1)
edit("lib/services/ai_service.dart", "Standing down Sentry Protocol, sir. Security watchdog disarmed.", "Das Sicherheitsprotokoll ist deaktiviert.", count=1)
edit("lib/services/ai_service.dart", "Sentry Protocol active, sir. Motion sensors armed. Security perimeter established.", "Das Sicherheitsprotokoll ist aktiviert. Die Bewegungssensoren sind scharfgeschaltet.", count=1)
edit("lib/services/ai_service.dart", "Air gesture sensors disengaged, sir.", "Die Gestensteuerung ist deaktiviert.", count=1)
edit("lib/services/ai_service.dart", "Zero-touch air gestures engaged, sir. Proximity sensors active.", "Die berührungslose Gestensteuerung ist aktiviert.", count=1)
edit("lib/services/ai_service.dart", "Accessing Arc Reactor charging telemetry, sir.", "Ich rufe die Ladedaten ab.", count=1)
edit("lib/services/ai_service.dart", "Polyglot Diplomat initialized, sir.", "Der Sprachübersetzer ist bereit.", count=1)
edit("lib/services/ai_service.dart", "Code Black deceptive lockout protocol engaging, sir.", "Das Code-Black-Sperrprotokoll wird aktiviert.", count=1)
edit("lib/services/ai_service.dart", "Floating co-pilot dismissed, sir.", "Der schwebende Assistent wurde geschlossen.", count=1)
edit("lib/services/ai_service.dart", "Holographic floating co-pilot active, sir.", "Der schwebende Assistent ist aktiviert.", count=1)
edit("lib/services/ai_service.dart", "Scanning regional airspace and orbital tracking feeds, sir.", "Ich überprüfe den regionalen Luftraum und verfügbare Tracking-Daten.", count=1)
edit("lib/services/ai_service.dart", "Deconstructing chaotic multi-task dump into parallel directives, sir.", "Ich zerlege die Aufgabenliste in parallel ausführbare Schritte.", count=1)
edit("lib/services/ai_service.dart", "Real-time optical HUD solver active, sir.", "Die optische Echtzeit-Analyse ist aktiviert.", count=1)
edit("lib/services/ai_service.dart", "Initiating tactical network cyber security audit, sir.", "Ich starte die Sicherheitsprüfung des Netzwerks.", count=1)
edit("lib/services/ai_service.dart", "Good morning, sir. Preparing your morning briefing now.", "Guten Morgen. Ich bereite deine Morgenübersicht vor.", count=1)
edit("lib/services/ai_service.dart", "Initiating Night Protocol for you now, sir.", "Ich aktiviere jetzt den Nachtmodus.", count=1)
edit("lib/services/ai_service.dart", "Scanning financial markets and cryptocurrency telemetry, sir.", "Ich überprüfe die Finanzmärkte und Kryptowährungskurse.", count=1)
edit("lib/services/ai_service.dart", "Checking sports feeds and match fixtures, sir.", "Ich rufe aktuelle Sportmeldungen und Spieltermine ab.", count=1)
edit("lib/services/ai_service.dart", "Accessing your task agenda, sir.", "Ich öffne deine Aufgabenübersicht.", count=1)
edit("lib/services/ai_service.dart", "Accessing your personal knowledge base, sir.", "Ich öffne deine persönliche Wissensdatenbank.", count=1)
edit("lib/services/ai_service.dart", "Accessing your calendar schedule and reminders, sir.", "Ich rufe deinen Kalender und deine Erinnerungen ab.", count=1)
edit("lib/services/ai_service.dart", "Accessing email stream, sir.", "Ich rufe deine E-Mails ab.", count=1)
edit("lib/services/ai_service.dart", "Accessing communications telemetry, sir.", "Ich rufe deine Kommunikationsübersicht ab.", count=1)
edit("lib/services/ai_service.dart", "Observing your active screen display now, sir.", "Ich analysiere den aktuellen Bildschirminhalt.", count=1)
edit("lib/services/ai_service.dart", "Initiating multi-step executive planning sequence, sir.", "Ich starte die mehrstufige Planung.", count=1)
edit("lib/services/ai_service.dart", "Checking temporal diagnostics, sir.", "Ich überprüfe Datum und Uhrzeit.", count=1)
edit("lib/services/ai_service.dart", "Engaging flashlight, sir.", "Ich schalte die Taschenlampe ein.", count=1)
edit("lib/services/ai_service.dart", "Deactivating flashlight, sir.", "Ich schalte die Taschenlampe aus.", count=1)
edit("lib/services/ai_service.dart", "Searching the live web for you now, sir.", "Ich durchsuche jetzt das Internet.", count=1)
edit("lib/services/ai_service.dart", "Increasing volume, sir.", "Ich erhöhe die Lautstärke.", count=1)
edit("lib/services/ai_service.dart", "Lowering volume, sir.", "Ich verringere die Lautstärke.", count=1)
edit("lib/services/ai_service.dart", "Muting audio, sir.", "Der Ton ist jetzt stummgeschaltet.", count=1)
edit("lib/services/ai_service.dart", "Capturing screen now, sir.", "Ich erstelle jetzt einen Screenshot.", count=1)
edit("lib/services/ai_service.dart", "Navigating to home screen, sir.", "Ich wechsle zum Startbildschirm.", count=1)
edit("lib/services/ai_service.dart", "Going back, sir.", "Ich gehe zurück.", count=1)
edit("lib/services/ai_service.dart", "Right away, sir. Executing command.", "Selbstverständlich. Ich führe den Befehl aus.", count=1)
print('German voice and safe microphone startup corrections applied.')

# --- German UI labels for the most visible screens ---
edit("lib/widgets/brain_dump_dialog.dart", "'MULTI-TASK DECOUPLER'", "'MEHRFACH-AUFGABEN-PLANER'")
edit("lib/widgets/brain_dump_dialog.dart", "'Chaotic Brain Dump Parallel Engine'", "'Parallele Aufgabenverarbeitung'")
edit("lib/widgets/brain_dump_dialog.dart", "'DECONSTRUCTING INTENTS...'", "'AUFGABEN WERDEN ANALYSIERT...'")
edit("lib/widgets/brain_dump_dialog.dart", "'EXECUTE PARALLEL DECOUPLING'", "'AUFGABEN PARALLEL AUSFÜHREN'")
edit("lib/widgets/network_audit_dialog.dart", "'NETWORK SECURITY AUDIT'", "'NETZWERK-SICHERHEITSPRÜFUNG'")
edit("lib/widgets/network_audit_dialog.dart", "'LOCAL SUBNET & PORT SWEEPER'", "'LOKALE NETZWERK- UND PORTPRÜFUNG'")
edit("lib/widgets/network_audit_dialog.dart", "'CYBER DEFENSE POSTURE'", "'SICHERHEITSSTATUS'")
edit("lib/widgets/jarvis_hud_widget.dart", "'SELF EVOLVE'", "'SELBSTOPTIMIERUNG'")
edit("lib/widgets/jarvis_hud_widget.dart", "'AIR GESTURES'", "'GESTENSTEUERUNG'")
edit("lib/widgets/jarvis_hud_widget.dart", "'LISTENING // TAP TO FINISH'", "'HÖRT ZU // ZUM BEENDEN ANTIPPEN'")
edit("lib/widgets/jarvis_hud_widget.dart", "'COMPUTING RESPONSE...'", "'ANTWORT WIRD ERSTELLT...'")
edit("lib/widgets/jarvis_hud_widget.dart", "'TAP SCREEN TO COMMUNICATE'", "'ZUM SPRECHEN BILDSCHIRM ANTIPPEN'")
edit("lib/widgets/jarvis_hud_widget.dart", "'TASK IN PROGRESS'", "'AUFGABE LÄUFT'")
edit("lib/screens/settings/settings_screen.dart", "'Max Response Tokens'", "'Maximale Antwort-Tokens'")
edit("lib/screens/settings/settings_screen.dart", "'Hands-Free Receptors'", "'Freihändiges Zuhören'")
edit("lib/screens/settings/settings_screen.dart", "'Tap to Talk'", "'Zum Sprechen antippen'")
edit("lib/screens/settings/settings_screen.dart", "'Bot actively polling for commands'", "'Dienst wartet aktiv auf Befehle'")
edit("lib/screens/settings/settings_screen.dart", "'Bot service stopped'", "'Dienst ist angehalten'")
edit("lib/screens/home/home_screen.dart", "'${TodoService.instance.pendingItems.length} pending items'", "'${TodoService.instance.pendingItems.length} offene Aufgaben'")
edit("lib/screens/home/home_screen.dart", "'${CalendarReminderService.instance.items.length} scheduled events'", "'${CalendarReminderService.instance.items.length} geplante Termine'")
edit("lib/screens/home/home_screen.dart", "'${NotesKnowledgeService.instance.notes.length} notes stored'", "'${NotesKnowledgeService.instance.notes.length} gespeicherte Notizen'")
edit("lib/overlay/overlay_app.dart", "'Close'", "'Schließen'")
edit("lib/overlay/overlay_app.dart", "'Rescan'", "'Erneut prüfen'")
edit("lib/overlay/overlay_app.dart", "'Read Aloud'", "'Vorlesen'")
edit("lib/overlay/overlay_app.dart", "'Summarize Current Screen'", "'Aktuellen Bildschirm zusammenfassen'")
edit("test/widget_test.dart", "expect(settings.jarvisAlwaysOn, isTrue);", "expect(settings.jarvisAlwaysOn, isFalse);", count=1)
print('Updated default-listening test to require opt-in.')

print('German UI labels applied.')
