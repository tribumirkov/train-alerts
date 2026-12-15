import Foundation

enum Clock {
  static func format(_ pattern: String, _ zone: String, localized: Bool = false) -> DateFormatter {
    let f = DateFormatter()
    f.calendar = Calendar(identifier: .gregorian)
    f.locale = localized ? .current : Locale(identifier: "en_GB")
    f.timeZone = TimeZone(identifier: zone)
    f.dateFormat = pattern
    f.isLenient = false
    return f
  }
  static func time(_ d: Date, _ z: String) -> String { format("HH:mm", z).string(from: d) }
  static func day(_ d: Date, _ z: String) -> String { format("yyyy-MM-dd", z).string(from: d) }
  static func date(_ d: Date, _ z: String) -> String {
    let f = format("", z, localized: true)
    f.setLocalizedDateFormatFromTemplate("EEE d MMM y")
    return f.string(from: d)
  }
  static func display(_ d: Date, _ z: String) -> String {
    var s = date(d, z) + " · " + time(d, z) + " " + z
    let here = TimeZone.current.identifier
    if here != z { s += "\n" + date(d, here) + " · " + time(d, here) + " " + here }
    return s
  }
  static func wall(_ day: String, _ clock: String, _ z: String, offset: Int = 0) -> Date? {
    var c = Calendar(identifier: .gregorian)
    guard let tz = TimeZone(identifier: z),
      let noon = format("yyyy-MM-dd HH:mm", z).date(from: day + " 12:00")
    else { return nil }
    c.timeZone = tz
    guard let base = c.date(byAdding: .day, value: offset, to: noon) else { return nil }
    let string = Self.day(base, z) + " " + clock
    let formatter = format("yyyy-MM-dd HH:mm", z)
    guard let instant = formatter.date(from: string), formatter.string(from: instant) == string,
      formatter.string(from: instant.addingTimeInterval(3600)) != string,
      formatter.string(from: instant.addingTimeInterval(-3600)) != string
    else { return nil }
    return instant
  }
  static func weekday(_ d: Date, _ z: String) -> Int {
    var c = Calendar(identifier: .gregorian)
    c.timeZone = TimeZone(identifier: z) ?? .current
    return (c.component(.weekday, from: d) + 5) % 7 + 1
  }
  static func days(_ weekdays: [Int], previous: Bool) -> [Int] {
    Array(Set(weekdays.map { previous ? ($0 + 5) % 7 + 1 : $0 })).sorted()
  }
  static func next(_ r: RNRule, after now: Date) -> [(check: Date, departure: Date, wake: Date?)] {
    let j = r.journey
    let z = j.zone
    let start = r.weekdays.isEmpty ? j.day : max(day(now, z), j.day)
    var dates: [(Date, Date, Date?)] = []
    for n in 0..<(r.weekdays.isEmpty ? 1 : 35) {
      guard let dep = wall(start, j.time, z, offset: n),
        r.weekdays.isEmpty || r.weekdays.contains(weekday(dep, z)),
        let check = wall(start, r.check, z, offset: n - (r.previous ? 1 : 0)), check > now,
        check < dep
      else { continue }
      var wake = wall(start, r.wake, z, offset: n)
      if let t = wake, t >= dep && r.previous { wake = wall(start, r.wake, z, offset: n - 1) }
      if !r.wake.isEmpty && (wake == nil || wake! >= dep || wake!.timeIntervalSince(check) < 180) {
        continue
      }
      dates.append((check, dep, wake))
      if dates.count == 4 { break }
    }
    return dates
  }
  static func instant(_ s: String) -> Date? { ISO8601DateFormatter().date(from: s) }
}

enum AlarmPolicy {
  static func permits(_ status: String, wake: Date, now: Date, known: Bool) -> Bool {
    status == "cancelled" && wake > now && !known
  }
}
