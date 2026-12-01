import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../l10n/app_strings.dart';

class CustomerHomeScreen extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> user;
  final VoidCallback onLogout;

  const CustomerHomeScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onLogout,
  });

  @override
  State<CustomerHomeScreen> createState() => _CustomerHomeScreenState();
}

class _CustomerHomeScreenState extends State<CustomerHomeScreen> {
  int _tabIndex = 0;
  int? _selectedCompanyId;
  List<dynamic> _companies = [];
  List<dynamic> _products = [];
  List<dynamic> _orders = [];
  bool _loading = true;

  String get _lang => (widget.user['language'] as String?) ?? 'en';

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  Future<void> _loadData() async {
    setState(() => _loading = true);
    try {
      final companies = await widget.api.getCompanies();
      final products = await widget.api.getProducts(companyId: _selectedCompanyId);
      final orders = await widget.api.getMyOrders();
      setState(() {
        _companies = companies;
        _products = products;
        _orders = orders;
      });
    } finally {
      setState(() => _loading = false);
    }
  }

  Future<void> _bookProduct(Map<String, dynamic> product) async {
    final qtyCtrl = TextEditingController(text: '1');
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(product['name'] as String),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('₹${product['selling_price']} / ${product['unit_label']}'),
            const SizedBox(height: 12),
            TextField(
              controller: qtyCtrl,
              keyboardType: TextInputType.number,
              decoration: InputDecoration(labelText: AppStrings.t(_lang, 'qty_bags')),
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ElevatedButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text(AppStrings.t(_lang, 'confirm_booking')),
          ),
        ],
      ),
    );

    if (confirmed != true) return;
    final qty = int.tryParse(qtyCtrl.text.trim()) ?? 1;
    try {
      final order = await widget.api.createOrder(1, product['product_id'] as int, qty);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Booked ${order['order_number']} (₹${order['total_amount']})')),
      );
      _loadData();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.toString())));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_tabIndex == 0 ? AppStrings.t(_lang, 'todays_prices') : AppStrings.t(_lang, 'my_orders')),
        actions: [
          IconButton(onPressed: _loadData, icon: const Icon(Icons.refresh)),
          IconButton(onPressed: widget.onLogout, icon: const Icon(Icons.logout)),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _tabIndex == 0
              ? Column(
                  children: [
                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
                      child: Row(
                        children: [
                          ChoiceChip(
                            label: Text(AppStrings.t(_lang, 'all_companies')),
                            selected: _selectedCompanyId == null,
                            onSelected: (_) {
                              _selectedCompanyId = null;
                              _loadData();
                            },
                          ),
                          const SizedBox(width: 8),
                          ..._companies.map(
                            (c) => Padding(
                              padding: const EdgeInsets.only(right: 8),
                              child: ChoiceChip(
                                label: Text(c['name'] as String),
                                selected: _selectedCompanyId == c['id'],
                                onSelected: (_) {
                                  _selectedCompanyId = c['id'] as int;
                                  _loadData();
                                },
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    Expanded(
                      child: ListView.builder(
                        itemCount: _products.length,
                        itemBuilder: (_, i) {
                          final p = _products[i] as Map<String, dynamic>;
                          final inStock = p['in_stock'] == true;
                          return Card(
                            margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                            child: ListTile(
                              title: Text('${p['name']} (${p['company_name']})'),
                              subtitle: Text(
                                '₹${p['selling_price']} / ${p['unit_label']} • '
                                '${inStock ? "${AppStrings.t(_lang, 'in_stock')} (${p['available_qty']})" : AppStrings.t(_lang, 'out_of_stock')}',
                              ),
                              trailing: ElevatedButton(
                                onPressed: inStock ? () => _bookProduct(p) : null,
                                child: Text(AppStrings.t(_lang, 'book_pickup')),
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                  ],
                )
              : ListView.builder(
                  itemCount: _orders.length,
                  itemBuilder: (_, i) {
                    final o = _orders[i] as Map<String, dynamic>;
                    return Card(
                      margin: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                      child: ListTile(
                        title: Text('${o['order_number']} — ₹${o['total_amount']}'),
                        subtitle: Text('Status: ${o['order_status']} • Payment: ${o['payment_status']}'),
                      ),
                    );
                  },
                ),
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: _tabIndex,
        onTap: (i) => setState(() => _tabIndex = i),
        items: [
          BottomNavigationBarItem(icon: const Icon(Icons.storefront), label: AppStrings.t(_lang, 'todays_prices')),
          BottomNavigationBarItem(icon: const Icon(Icons.receipt_long), label: AppStrings.t(_lang, 'my_orders')),
        ],
      ),
    );
  }
}
