#!/usr/bin/env python3
"""Apply opt-in local inference and cloud-to-local fallback to extracted Flutter project."""
from pathlib import Path
ROOT = Path("Jarvis-master")
OV = Path("security-overrides")

def once(path, old, new):
    p = ROOT / path
    s = p.read_text(encoding="utf-8")
    n = s.count(old)
    if n != 1:
        raise SystemExit(f"{path}: expected one anchor, found {n}: {old[:80]!r}")
    p.write_text(s.replace(old, new), encoding="utf-8")

# Local runtime source already lives in security-overrides and is copied into the app.
(ROOT / "lib/services/local_ai_service.dart").write_text(
    (OV / "local_ai_service.dart").read_text(encoding="utf-8"), encoding="utf-8")

# Pin the tested API generation; dependency resolution occurs in the normal build.
p = ROOT / "pubspec.yaml"
s = p.read_text(encoding="utf-8")
if "  llamadart:" not in s:
    anchor = "  http: ^1.4.0\n"
    if s.count(anchor) != 1:
        raise SystemExit("pubspec dependency anchor missing")
    p.write_text(s.replace(anchor, anchor + "  llamadart: ^0.38.0\n"), encoding="utf-8")

ai = "lib/services/ai_service.dart"
once(ai, "import 'settings_service.dart';\n",
     "import 'settings_service.dart';\nimport 'local_ai_service.dart';\n")

# The local-first privacy mode is strictly offline. Cloud fallback is allowed only
# when the user has configured a cloud provider; local fallback never downloads.
old = """  Future<String> _postChatCompletion(
    List<Map<String, dynamic>> messages,
    SettingsService settings,
  ) async {
"""
new = """  Future<String> _postChatCompletion(
    List<Map<String, dynamic>> messages,
    SettingsService settings,
  ) async {
    final local = LocalAiService.instance;
    if (settings.localFirstPrivacyMode || settings.provider == 'ollama') {
      return local.complete(messages,
          maxTokens: settings.maxTokens, temperature: settings.temperature);
    }
    try {
      return await _postCloudChatCompletion(messages, settings);
    } catch (cloudError) {
      try {
        await local.restoreIfInstalled();
        if (local.isReady) {
          return await local.complete(messages,
              maxTokens: settings.maxTokens, temperature: settings.temperature);
        }
      } catch (localError) {
        throw AiException('Cloud nicht erreichbar; lokale KI ebenfalls nicht verfügbar: $localError');
      }
      throw AiException('Cloud nicht erreichbar. Lokales Modell nicht installiert: $cloudError');
    }
  }

  Future<String> _postCloudChatCompletion(
    List<Map<String, dynamic>> messages,
    SettingsService settings,
  ) async {
"""
once(ai, old, new)

# Stream path: local privacy mode never opens a network connection.
anchor = """    if (settings.apiKey.isEmpty && !_isLocalBackend) {
      throw const AiException(
        'Kein API-Schlüssel eingerichtet. Öffne zuerst die Einstellungen und füge einen Schlüssel hinzu.',
      );
    }
    if (settings.baseUrl.isEmpty) {
"""
local = """    if (settings.localFirstPrivacyMode || settings.provider == 'ollama') {
      yield await LocalAiService.instance.complete(messages,
          maxTokens: settings.maxTokens, temperature: settings.temperature);
      return;
    }
    if (settings.apiKey.isEmpty && !_isLocalBackend) {
      throw const AiException(
        'Kein API-Schlüssel eingerichtet. Öffne zuerst die Einstellungen und füge einen Schlüssel hinzu.',
      );
    }
    if (settings.baseUrl.isEmpty) {
"""
p = ROOT / ai
s = p.read_text(encoding="utf-8")
start = s.index("Stream<String> chatStream")
pos = s.find(anchor, start)
if pos < 0:
    raise SystemExit("chatStream anchor missing")
s = s[:pos] + local + s[pos + len(anchor):]
p.write_text(s, encoding="utf-8")

# Add a user-initiated download card. No model download at startup.
ui = "lib/screens/settings/settings_screen.dart"
once(ui, "import '../../services/personality_service.dart';\n",
     "import '../../services/personality_service.dart';\nimport '../../services/local_ai_service.dart';\n")
once(ui, "                _aiProviderCard(),\n",
     "                _aiProviderCard(),\n                const SizedBox(height: 14),\n                _localModelCard(),\n")
once(ui, "for (final entry in SettingsService.providers.entries)",
     "for (final entry in SettingsService.providers.entries.where((entry) => entry.key == 'openrouter' || entry.key == 'ollama'))")
card = """  Widget _localModelCard() {
    final local = LocalAiService.instance;
    return AnimatedBuilder(
      animation: local,
      builder: (context, _) => GlassCard(
        borderRadius: 22,
        padding: const EdgeInsets.all(18),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const Text('Lokale KI auf diesem Gerät',
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w700)),
          const SizedBox(height: 8),
          const Text('Qwen3 4B · GGUF Q4_K_M · etwa 2,5 GB'),
          const SizedBox(height: 8),
          Text(local.status),
          if (local.downloadProgress != null) ...[
            const SizedBox(height: 8),
            LinearProgressIndicator(value: local.downloadProgress),
          ],
          if (local.lastError != null)
            Text(local.lastError!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
          const SizedBox(height: 10),
          SizedBox(width: double.infinity, child: ElevatedButton.icon(
            onPressed: local.isLoading || local.isReady ? null : () async {
              try { await local.prepare(); }
              catch (e) {
                if (mounted) ScaffoldMessenger.of(context).showSnackBar(
                  SnackBar(content: Text('Lokale KI: $e')));
              }
            },
            icon: const Icon(Icons.download),
            label: const Text('Lokales Modell herunterladen und laden'),
          )),
          const Text('Der Download beginnt erst nach deinem Tippen. Im lokalen Datenschutzmodus werden keine Cloud-Anfragen gesendet.',
              style: TextStyle(fontSize: 11)),
        ]),
      ),
    );
  }

"""
once(ui, "  Widget _aiProviderCard() {\n", card + "  Widget _aiProviderCard() {\n")
# Keep the executive-greeting fixture on the same calendar day. A +2h
# offset crosses midnight in late-night CI runs and makes the expected meeting
# disappear from getTodayItems(), which intentionally filters to today only.
test = "test/jarvis_features_test.dart"
once(test,
     "dateTime: DateTime.now().add(const Duration(hours: 2)),",
     "dateTime: DateTime.now(), // Keep fixture on today, including late-night CI.\n")

print("Hybrid-AI patch applied.")
