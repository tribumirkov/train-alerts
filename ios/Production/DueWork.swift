import Foundation

actor DueWork {
  static let shared = DueWork()
  let client = Client.shared
  private var generation = 0
  private var running = false
  var scheduled: [String: String] {
    get { UserDefaults.standard.dictionary(forKey: "scheduled") as? [String: String] ?? [:] }
    set { UserDefaults.standard.set(newValue, forKey: "scheduled") }
  }
  func clear(watch: String? = nil) async throws {
    generation += 1
    for (key, value) in scheduled where watch == nil || watch == value {
      if let id = UUID(uuidString: key) { try await Bells.shared.cancel(id) }
      scheduled.removeValue(forKey: key)
    }
  }
  func run() async throws {
    guard !running else { return }
    running = true
    defer { running = false }
    let version = generation
    var due = try await client.alarms()
    for _ in 0..<2 where due.contains(where: { $0.status == "pending" }) {
      try await Task.sleep(for: .seconds(2))
      due = try await client.alarms()
    }
    for key in scheduled.keys
    where !due.contains(where: { $0.id == key && $0.status == "cancelled" }) {
      if let id = UUID(uuidString: key) { try await Bells.shared.cancel(id) }
      scheduled.removeValue(forKey: key)
    }
    for row in due {
      guard version == generation else { return }
      guard let date = Clock.instant(row.wake), let id = UUID(uuidString: row.id),
        AlarmPolicy.permits(row.status, wake: date, now: Date(), known: scheduled[row.id] != nil)
      else { continue }
      do {
        try await Bells.shared.schedule(id, at: date, tone: row.tone)
        guard version == generation else {
          try await Bells.shared.cancel(id)
          return
        }
        scheduled[row.id] = row.watch
        _ = try? await client.ack(key: row.id, body: RNValue(value: "scheduled"))
      } catch {
        _ = try? await client.ack(key: row.id, body: RNValue(value: "failed"))
      }
    }
  }
}
