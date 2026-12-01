import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ApiClient {
  // 10.0.2.2 points to host localhost from Android Emulator; change to your server IP for real devices.
  static const String baseUrl = 'http://10.0.2.2:8000';

  String? _accessToken;

  Future<void> loadToken() async {
    final prefs = await SharedPreferences.getInstance();
    _accessToken = prefs.getString('access_token');
  }

  Future<void> saveSession(String token, Map<String, dynamic> user) async {
    _accessToken = token;
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString('access_token', token);
    await prefs.setString('user_json', jsonEncode(user));
  }

  Future<Map<String, dynamic>?> getSavedUser() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString('user_json');
    if (raw == null) return null;
    return jsonDecode(raw) as Map<String, dynamic>;
  }

  Future<void> clearSession() async {
    _accessToken = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.clear();
  }

  Map<String, String> _headers() => {
        'Content-Type': 'application/json',
        if (_accessToken != null) 'Authorization': 'Bearer $_accessToken',
      };

  Future<Map<String, dynamic>> sendOtp(String phone) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/auth/send-otp/'),
      headers: _headers(),
      body: jsonEncode({'phone': phone}),
    );
    return _decode(res);
  }

  Future<Map<String, dynamic>> verifyOtp(String phone, String otp, String language) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/auth/verify-otp/'),
      headers: _headers(),
      body: jsonEncode({'phone': phone, 'otp_code': otp, 'language': language}),
    );
    final data = _decode(res);
    await saveSession(data['access'] as String, data['user'] as Map<String, dynamic>);
    return data;
  }

  Future<List<dynamic>> getCompanies() async {
    final res = await http.get(Uri.parse('$baseUrl/api/companies/'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<List<dynamic>> getProducts({int? companyId, int storeId = 1}) async {
    final query = companyId != null ? '?store_id=$storeId&company_id=$companyId' : '?store_id=$storeId';
    final res = await http.get(Uri.parse('$baseUrl/api/products/$query'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<Map<String, dynamic>> createOrder(int storeId, int productId, int qty) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/orders/'),
      headers: _headers(),
      body: jsonEncode({
        'store_id': storeId,
        'fulfillment_type': 'PICKUP',
        'items': [
          {'product_id': productId, 'qty': qty}
        ],
      }),
    );
    return _decode(res);
  }

  Future<List<dynamic>> getMyOrders() async {
    final res = await http.get(Uri.parse('$baseUrl/api/orders/my/'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  // Store Owner APIs
  Future<List<dynamic>> getExtraCharges() async {
    final res = await http.get(Uri.parse('$baseUrl/api/store/extra-charges/'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<Map<String, dynamic>> updateExtraCharge(int productId, String extraType, double extraValue) async {
    final res = await http.patch(
      Uri.parse('$baseUrl/api/store/extra-charges/$productId/'),
      headers: _headers(),
      body: jsonEncode({'extra_type': extraType, 'extra_value': extraValue}),
    );
    return _decode(res);
  }

  Future<List<dynamic>> getPendingPrices() async {
    final res = await http.get(Uri.parse('$baseUrl/api/store/prices/pending/'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<void> approvePrice(int historyId, String action) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/store/prices/$historyId/approve/'),
      headers: _headers(),
      body: jsonEncode({'action': action}),
    );
    _decode(res);
  }

  Future<List<dynamic>> getStoreStock() async {
    final res = await http.get(Uri.parse('$baseUrl/api/store/stock/'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<void> adjustStock(int productId, String batchNo, int qtyChange) async {
    final res = await http.post(
      Uri.parse('$baseUrl/api/store/stock/adjust/'),
      headers: _headers(),
      body: jsonEncode({'product_id': productId, 'batch_no': batchNo, 'qty_change': qtyChange}),
    );
    _decode(res);
  }

  Future<List<dynamic>> getStoreOrders() async {
    final res = await http.get(Uri.parse('$baseUrl/api/store/orders/'), headers: _headers());
    return jsonDecode(res.body) as List<dynamic>;
  }

  Future<void> updateOrderStatus(int orderId, String orderStatus) async {
    final res = await http.patch(
      Uri.parse('$baseUrl/api/store/orders/$orderId/status/'),
      headers: _headers(),
      body: jsonEncode({'order_status': orderStatus}),
    );
    _decode(res);
  }

  Map<String, dynamic> _decode(http.Response res) {
    final data = jsonDecode(res.body) as Map<String, dynamic>;
    if (res.statusCode >= 400) {
      throw Exception(data['error'] ?? 'Request failed (${res.statusCode})');
    }
    return data;
  }
}
