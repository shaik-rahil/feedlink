import 'package:flutter/material.dart';
import 'core/api_client.dart';
import 'screens/customer_home_screen.dart';
import 'screens/login_screen.dart';
import 'screens/store_home_screen.dart';

void main() {
  runApp(const FeedLinkApp());
}

class FeedLinkApp extends StatefulWidget {
  const FeedLinkApp({super.key});

  @override
  State<FeedLinkApp> createState() => _FeedLinkAppState();
}

class _FeedLinkAppState extends State<FeedLinkApp> {
  final ApiClient _api = ApiClient();
  Map<String, dynamic>? _user;
  bool _initializing = true;

  @override
  void initState() {
    super.initState();
    _restoreSession();
  }

  Future<void> _restoreSession() async {
    await _api.loadToken();
    final saved = await _api.getSavedUser();
    setState(() {
      _user = saved;
      _initializing = false;
    });
  }

  Future<void> _logout() async {
    await _api.clearSession();
    setState(() => _user = null);
  }

  @override
  Widget build(BuildContext context) {
    Widget home;
    if (_initializing) {
      home = const Scaffold(body: Center(child: CircularProgressIndicator()));
    } else if (_user == null) {
      home = LoginScreen(api: _api, onLoggedIn: (u) => setState(() => _user = u));
    } else if (_user!['role'] == 'STORE_OWNER' || _user!['role'] == 'ADMIN') {
      home = StoreHomeScreen(api: _api, user: _user!, onLogout: _logout);
    } else {
      home = CustomerHomeScreen(api: _api, user: _user!, onLogout: _logout);
    }

    return MaterialApp(
      title: 'FeedLink',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(colorSchemeSeed: Colors.green, useMaterial3: true),
      home: home,
    );
  }
}
