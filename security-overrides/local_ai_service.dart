import 'dart:io';
import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:llamadart/llamadart.dart';
import 'package:path_provider/path_provider.dart';

class LocalAiService extends ChangeNotifier {
  LocalAiService._();
  static final instance = LocalAiService._();
  static const modelLabel = 'Qwen3 4B Q4_K_M';
  static const modelUrl = 'https://huggingface.co/ggml-org/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf';
  static const fileName = 'Qwen3-4B-Q4_K_M.gguf';
  static const minBytes = 2400000000;
  static const modelSha256 = 'ab27b9bfa375a178d6cba48f3ad892b94b7739659dcc7aae8058ce0ffed6b328';
  LlamaEngine? _engine;
  final _client = http.Client();
  bool _loading = false;
  double? _progress;
  String? _error;
  bool get isReady => _engine?.isReady == true;
  bool get isLoading => _loading;
  double? get downloadProgress => _progress;
  String? get lastError => _error;
  String get status => _loading ? (_progress == null ? 'Lokales Modell wird geladen …' : 'Download: ${(_progress! * 100).toStringAsFixed(0)} %') : isReady ? 'Lokales Modell bereit' : (_error == null ? 'Lokales Modell noch nicht eingerichtet' : 'Lokales Modell nicht verfügbar');

  Future<File> _file() async {
    final root = await getApplicationSupportDirectory();
    final dir = Directory('${root.path}/jarvis_models');
    await dir.create(recursive: true);
    return File('${dir.path}/$fileName');
  }

  Future<bool> _valid(File f) async {
    if (!await f.exists() || await f.length() < minBytes) return false;
    final digest = await sha256.bind(f.openRead()).first;
    return digest.toString() == modelSha256;
  }

  Future<void> restoreIfInstalled() async {
    if (isReady || _loading) return;
    final f = await _file();
    if (await _valid(f)) await _load(f);
  }

  Future<void> prepare() async {
    if (isReady || _loading) return;
    _loading = true; _progress = null; _error = null; notifyListeners();
    File? f;
    try {
      f = await _file();
      if (!await _valid(f)) {
        if (await f.exists()) await f.delete();
        final response = await _client.send(http.Request('GET', Uri.parse(modelUrl))).timeout(const Duration(minutes: 3));
        if (response.statusCode != 200) throw HttpException('Download fehlgeschlagen: HTTP ${response.statusCode}');
        final total = response.contentLength;
        var received = 0;
        final sink = f.openWrite();
        try {
          await for (final chunk in response.stream.timeout(const Duration(minutes: 2))) {
            sink.add(chunk); received += chunk.length;
            if (total != null && total > 0) { _progress = (received / total).clamp(0.0, 1.0).toDouble(); notifyListeners(); }
          }
          await sink.flush();
        } finally { await sink.close(); }
        if (!await _valid(f)) throw const FormatException('Modelldatei unvollständig.');
      }
      await _load(f, alreadyLoading: true);
    } catch (e) {
      _error = e.toString();
      if (f != null && await f.exists() && !await _valid(f)) { try { await f.delete(); } catch (_) {} }
      rethrow;
    } finally { _loading = false; _progress = null; notifyListeners(); }
  }

  Future<void> _load(File f, {bool alreadyLoading = false}) async {
    if (!alreadyLoading) { _loading = true; _error = null; notifyListeners(); }
    try {
      final next = await LlamaEngine.load(LlamaModel(ModelSource.path(f.path)), params: const ModelParams(contextSize: 4096, gpuLayers: 0));
      final old = _engine; _engine = next; await old?.dispose();
    } catch (e) { _error = e.toString(); rethrow; }
    finally { if (!alreadyLoading) { _loading = false; notifyListeners(); } }
  }

  Future<String> complete(List<Map<String, dynamic>> messages, {required int maxTokens, required double temperature}) async {
    if (!isReady) await restoreIfInstalled();
    final engine = _engine;
    if (engine == null || !engine.isReady) throw StateError('Lokales KI-Modell noch nicht eingerichtet. Bitte zuerst herunterladen.');
    final prompt = messages.map((m) {
      final role = switch ((m['role'] ?? 'user').toString()) { 'system' => LlamaChatRole.system, 'assistant' => LlamaChatRole.assistant, _ => LlamaChatRole.user };
      final raw = m['content'];
      if (raw is List && raw.any((p) => p is Map && (p.containsKey('image_url') || p.containsKey('image')))) throw UnsupportedError('Lokale Bildanalyse ist noch nicht verfügbar.');
      final text = raw is String ? raw : raw is List ? raw.map((p) => p is Map ? (p['text'] ?? '').toString() : p.toString()).join('\n') : (raw ?? '').toString();
      return LlamaChatMessage.fromText(role: role, text: text);
    }).toList(growable: false);
    final answer = await engine.create(prompt, params: GenerationParams(maxTokens: maxTokens.clamp(64, 4096).toInt(), temp: temperature.clamp(0.0, 1.5).toDouble()), enableThinking: false).text();
    if (answer.trim().isEmpty) throw StateError('Lokales Modell lieferte keine Antwort.');
    return answer.trim();
  }

  @override
  void dispose() { _engine?.dispose(); _client.close(); super.dispose(); }
}