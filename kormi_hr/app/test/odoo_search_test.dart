import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/design/kormi_odoo_search.dart';

void main() {
  final spec = OdooSearchSpec.fromJson({
    'search_fields': [
      {'key': 'name', 'label': 'Expense'},
      {'key': 'employee', 'label': 'Employee'},
    ],
    'filters': [
      {'key': 'my_team', 'label': 'My Team', 'section': 'who', 'scopes': ['all', 'to_approve']},
      {'key': 'draft', 'label': 'To Submit', 'section': 'state', 'scopes': ['mine', 'all']},
      {'key': 'this_month', 'label': 'This month', 'section': 'date', 'scopes': null},
    ],
    'group_bys': [
      {'key': 'employee', 'label': 'Employee'},
    ],
  });

  test('filters show only on the tabs they belong to', () {
    expect(spec.filtersFor('mine').map((f) => f['key']), ['draft', 'this_month']);
    expect(spec.filtersFor('to_approve').map((f) => f['key']), ['my_team', 'this_month']);
  });

  test('only keys go to the server, never a domain', () {
    final state = OdooSearchState(filters: {'draft'})
      ..text = ' taxi '
      ..searchIn = 'employee'
      ..groupBy = 'employee';
    expect(state.toParams(), {
      'search': 'taxi',
      'search_in': 'employee',
      'filters': ['draft'],
    });
    expect(OdooSearchState().toParams(), isEmpty);
    expect(OdooSearchState().active, isFalse);
  });
}
