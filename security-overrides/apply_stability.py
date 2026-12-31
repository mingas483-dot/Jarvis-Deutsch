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
