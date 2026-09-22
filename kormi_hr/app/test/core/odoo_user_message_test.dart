import 'package:flutter_test/flutter_test.dart';
import 'package:kormi_hr/core/exceptions/odoo_user_message.dart';

void main() {
  test('takes the server sentence, commas and all', () {
    const raw =
        'OdooException: {code: 200, message: Odoo Server Error, data: '
        '{name: odoo.exceptions.UserError, message: You are 2223 m from Kormi '
        'Test HQ (allowed 200 m). Move inside the area, or ask HR for remote '
        'check-in., arguments: [You are 2223 m], context: {}, debug: '
        'Traceback (most recent call last): message: noise}}';
    expect(
      odooUserMessage(raw),
      'You are 2223 m from Kormi Test HQ (allowed 200 m). Move inside the '
      'area, or ask HR for remote check-in.',
    );
  });

  test('access errors come through too', () {
    const raw =
        "{code: 0, message: Odoo Server Error, data: {name: "
        "odoo.exceptions.AccessError, message: You are not allowed to access "
        "'Action Window' records., arguments: [x], context: {}}}";
    expect(
      odooUserMessage(raw),
      "You are not allowed to access 'Action Window' records.",
    );
  });

  test('anything else is not an Odoo message', () {
    expect(odooUserMessage(Exception('SocketException: failed')), isNull);
  });
}
