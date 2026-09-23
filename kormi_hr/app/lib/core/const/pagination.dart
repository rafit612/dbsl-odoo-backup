/// One rule for every scrolling list in the app, so a person moving between
/// Attendance, Team and Time off never meets a different feel.
///
/// Lists are read a page at a time, newest first, and the next page is asked
/// for *before* the last row is reached: waiting until the bottom means the
/// person watches a spinner. Asking two rows early usually means the rows are
/// already there by the time they arrive.
class KormiPaging {
  const KormiPaging._();

  /// Rows fetched per request.
  static const pageSize = 20;

  /// How many rows from the end the next page is requested. With a page of
  /// 20 that is row 18.
  static const prefetchWithin = 2;

  /// True when the row being built is close enough to the end that the next
  /// page should be on its way.
  ///
  /// Call it from `itemBuilder`: that is the one place that knows what the
  /// person can actually see, and it costs nothing when the list is short.
  static bool shouldLoadMore(int index, int loaded) =>
      index >= loaded - prefetchWithin;
}
