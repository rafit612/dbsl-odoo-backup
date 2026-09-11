/// The sentence Odoo meant for the user, taken out of an RPC exception.
///
/// odoo_rpc wraps a server error as text shaped like
/// `{code: 0, message: Odoo Server Error, data: {name: odoo.exceptions.X,
/// message: <the sentence>, arguments: [...], context: {}, debug: Traceback…}}`.
/// Only `data.message` is for people. The older "text after the last
/// `message:` up to the first comma" approach could land inside the
/// traceback or cut a sentence at its first comma.
///
/// Returns null when [error] does not look like an Odoo server error.
String? odooUserMessage(Object error) {
  final text = error.toString();
  final match = RegExp(
    r'data: \{name: [^,]+, message: (.*?), arguments:',
    dotAll: true,
  ).firstMatch(text);
  final message = match?.group(1)?.trim();
  return (message == null || message.isEmpty) ? null : message;
}
