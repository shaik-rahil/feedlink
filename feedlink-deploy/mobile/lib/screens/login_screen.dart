import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../l10n/app_strings.dart';

class LoginScreen extends StatefulWidget {
  final ApiClient api;
  final void Function(Map<String, dynamic> user) onLoggedIn;

  const LoginScreen({super.key, required this.api, required this.onLoggedIn});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _phoneCtrl = TextEditingController(text: '+919876500002');
  final _otpCtrl = TextEditingController();
  String _lang = 'en';
  bool _otpSent = false;
  bool _loading = false;
  String? _devOtpHint;
  String? _error;

  Future<void> _sendOtp() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.api.sendOtp(_phoneCtrl.text.trim());
      setState(() {
        _otpSent = true;
        _devOtpHint = res['dev_otp']?.toString();
        if (_devOtpHint != null) _otpCtrl.text = _devOtpHint!;
      });
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      setState(() => _loading = false);
    }
  }

  Future<void> _verifyOtp() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final res = await widget.api.verifyOtp(
        _phoneCtrl.text.trim(),
        _otpCtrl.text.trim(),
        _lang,
      );
      widget.onLoggedIn(res['user'] as Map<String, dynamic>);
    } catch (e) {
      setState(() => _error = e.toString());
    } finally {
      setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(AppStrings.t(_lang, 'app_title'))),
      body: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            DropdownButtonFormField<String>(
              value: _lang,
              decoration: InputDecoration(labelText: AppStrings.t(_lang, 'language')),
              items: const [
                DropdownMenuItem(value: 'en', child: Text('English')),
                DropdownMenuItem(value: 'te', child: Text('తెలుగు (Telugu)')),
                DropdownMenuItem(value: 'hi', child: Text('हिंदी (Hindi)')),
              ],
              onChanged: (v) => setState(() => _lang = v ?? 'en'),
            ),
            const SizedBox(height: 16),
            Text(AppStrings.t(_lang, 'login_title'), style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 12),
            TextField(
              controller: _phoneCtrl,
              keyboardType: TextInputType.phone,
              decoration: InputDecoration(
                border: const OutlineInputBorder(),
                hintText: AppStrings.t(_lang, 'phone_hint'),
              ),
            ),
            const SizedBox(height: 12),
            if (_otpSent) ...[
              TextField(
                controller: _otpCtrl,
                keyboardType: TextInputType.number,
                decoration: InputDecoration(
                  border: const OutlineInputBorder(),
                  hintText: AppStrings.t(_lang, 'otp_hint'),
                ),
              ),
              if (_devOtpHint != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text('Dev OTP: $_devOtpHint', style: const TextStyle(color: Colors.green)),
                ),
              const SizedBox(height: 12),
            ],
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: Text(_error!, style: const TextStyle(color: Colors.red)),
              ),
            ElevatedButton(
              onPressed: _loading ? null : (_otpSent ? _verifyOtp : _sendOtp),
              child: Text(_otpSent ? AppStrings.t(_lang, 'verify_otp') : AppStrings.t(_lang, 'send_otp')),
            ),
          ],
        ),
      ),
    );
  }
}
