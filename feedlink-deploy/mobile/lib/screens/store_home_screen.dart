import 'package:flutter/material.dart';
import '../core/api_client.dart';
import '../l10n/app_strings.dart';

class StoreHomeScreen extends StatefulWidget {
  final ApiClient api;
  final Map<String, dynamic> user;
  final VoidCallback onLogout;

  const StoreHomeScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onLogout,
  });

  @override
  State<StoreHomeScreen> createState() => _StoreHomeScreenState();
}

class _StoreHomeScreenState extends State<StoreHomeScreen> {
  int _tabIndex = 0;
  List<dynamic> _rules = [];
  List<dynamic> _pendingPrices = [];
  List<dynamic> _batches = [];
  List<dynamic> _orders = [];
  bool _loading = true;

  String get _lang => (widget.user['language'] as String?) ?? 'en';

  @override
  void initState() {
    super.initState();
    _loadAll();
  }

  Future<void> _loadAll() async {
    setState(() => _loading = true);
    try {
      final rules = await widget.api.getExtraCharges();
      final pending = await widget.api.getPendingPrices();
      final batches = await widget.api.getStoreStock();
      final orders = await widget.api.getStoreOrders();
      setState(() {
        _rules = rules;
        _pendingPrices = pending;
        _batches = batches;
        _orders = orders;
      });
    } finally {
      setState(() => _loading = false);
    }
  }

  Future<void> _editExtraCharge(Map<String, dynamic> rule) async {
    final valCtrl = TextEditingController(text: rule['extra_value'].toString());
    String extraType = rule['extra_type'] as String;
    final saved = await showDialog<bool>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setModalState) => AlertDialog(
          title: Text(rule['product_name'] as String),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              DropdownButtonFormField<String>(
                value: extraType,
                items: const [
                  DropdownMenuItem(value: 'FIXED', child: Text('Fixed (₹)')),
                  DropdownMenuItem(value: 'PERCENT', child: Text('Percentage (%)')),
                ],
                onChanged: (v) => setModalState(() => extraType = v ?? 'FIXED'),
              ),
              TextField(
                controller: valCtrl,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Extra Charge Value'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            ElevatedButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (saved == true) {
      await widget.api.updateExtraCharge(
        rule['product'] as int,
        extraType,
        double.tryParse(valCtrl.text.trim()) ?? 0,
      );
      _loadAll();
    }
  }

  @override
  Widget build(BuildContext context) {
    final tabs = [
      // 0: Extra Charges
      ListView.builder(
        itemCount: _rules.length,
        itemBuilder: (_, i) {
          final r = _rules[i] as Map<String, dynamic>;
          return ListTile(
            title: Text(r['product_name'] as String),
            subtitle: Text('Company: ₹${r['company_price']} + ${r['extra_value']} (${r['extra_type']}) = ₹${r['selling_price']}'),
            trailing: IconButton(icon: const Icon(Icons.edit), onPressed: () => _editExtraCharge(r)),
          );
        },
      ),
      // 1: Pending >10% Price Alerts
      ListView.builder(
        itemCount: _pendingPrices.length,
        itemBuilder: (_, i) {
          final p = _pendingPrices[i] as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.all(8),
            child: ListTile(
              title: Text('${p['product_name']} (${p['change_pct']}%)'),
              subtitle: Text('₹${p['old_company_price']} → ₹${p['new_company_price']}'),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  TextButton(
                    onPressed: () async {
                      await widget.api.approvePrice(p['id'] as int, 'APPROVE');
                      _loadAll();
                    },
                    child: Text(AppStrings.t(_lang, 'approve')),
                  ),
                  TextButton(
                    onPressed: () async {
                      await widget.api.approvePrice(p['id'] as int, 'REJECT');
                      _loadAll();
                    },
                    child: Text(AppStrings.t(_lang, 'reject')),
                  ),
                ],
              ),
            ),
          );
        },
      ),
      // 2: Stock
      ListView.builder(
        itemCount: _batches.length,
        itemBuilder: (_, i) {
          final b = _batches[i] as Map<String, dynamic>;
          return ListTile(
            title: Text('${b['product_name']} [${b['batch_no']}]'),
            subtitle: Text('Available: ${b['qty_available']} • Reserved: ${b['qty_reserved']} • Free: ${b['free_qty']}'),
            trailing: IconButton(
              icon: const Icon(Icons.add_circle_outline),
              onPressed: () async {
                await widget.api.adjustStock(b['product'] as int, b['batch_no'] as String, 10);
                _loadAll();
              },
            ),
          );
        },
      ),
      // 3: Orders
      ListView.builder(
        itemCount: _orders.length,
        itemBuilder: (_, i) {
          final o = _orders[i] as Map<String, dynamic>;
          return Card(
            margin: const EdgeInsets.all(8),
            child: ListTile(
              title: Text('${o['order_number']} — ₹${o['total_amount']}'),
              subtitle: Text('${o['order_status']} (${o['payment_status']})'),
              trailing: ElevatedButton(
                onPressed: () async {
                  final next = o['order_status'] == 'READY_FOR_PICKUP' ? 'COMPLETED' : 'READY_FOR_PICKUP';
                  await widget.api.updateOrderStatus(o['id'] as int, next);
                  _loadAll();
                },
                child: Text(
                  o['order_status'] == 'READY_FOR_PICKUP'
                      ? AppStrings.t(_lang, 'mark_completed')
                      : AppStrings.t(_lang, 'mark_ready'),
                ),
              ),
            ),
          );
        },
      ),
    ];

    return Scaffold(
      appBar: AppBar(
        title: const Text('FeedLink Store'),
        actions: [
          IconButton(onPressed: _loadAll, icon: const Icon(Icons.refresh)),
          IconButton(onPressed: widget.onLogout, icon: const Icon(Icons.logout)),
        ],
      ),
      body: _loading ? const Center(child: CircularProgressIndicator()) : tabs[_tabIndex],
      bottomNavigationBar: BottomNavigationBar(
        type: BottomNavigationBarType.fixed,
        currentIndex: _tabIndex,
        onTap: (i) => setState(() => _tabIndex = i),
        items: [
          BottomNavigationBarItem(icon: const Icon(Icons.price_change), label: AppStrings.t(_lang, 'extra_charges')),
          BottomNavigationBarItem(icon: const Icon(Icons.notifications_active), label: AppStrings.t(_lang, 'price_alerts')),
          BottomNavigationBarItem(icon: const Icon(Icons.inventory_2), label: AppStrings.t(_lang, 'stock')),
          BottomNavigationBarItem(icon: const Icon(Icons.shopping_bag), label: AppStrings.t(_lang, 'orders')),
        ],
      ),
    );
  }
}
