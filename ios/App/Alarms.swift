import ActivityKit
import AlarmKit
import AppIntents
import SwiftUI

struct NudgeInfo: AlarmMetadata {
  var test: Bool
}

enum AlarmIssue: Error { case denied, expired, readback }
actor Bells {
  static let shared = Bells()
  static let testID = UUID(uuidString: "121A5C3D-7E21-41BE-AF5E-EBD813305A27")!
  private let manager = AlarmManager.shared
  private var inFlight = Set<UUID>()
  func authorize() async throws {
    guard try await manager.requestAuthorization() == .authorized else { throw AlarmIssue.denied }
  }
  func cancel(_ id: UUID) throws {
    if try manager.alarms.contains(where: { $0.id == id }) { try manager.cancel(id: id) }
  }
  func stopTest() throws {
    try manager.stop(id: Self.testID)
  }
  func schedule(_ id: UUID, at date: Date, tone: String, test: Bool = false) async throws {
    guard date > Date() else { throw AlarmIssue.expired }
    guard manager.authorizationState == .authorized else { throw AlarmIssue.denied }
    guard inFlight.insert(id).inserted else { throw AlarmIssue.readback }
    defer { inFlight.remove(id) }
    if try manager.alarms.contains(where: { $0.id == id }) {
      if test { try manager.cancel(id: id) } else { return }
    }
    let title: LocalizedStringResource = test ? "Test alarm" : "Train cancelled"
    let alert = AlarmPresentation.Alert(
      title: title,
      stopButton: AlarmButton(text: "Stop", textColor: .white, systemImageName: "stop.fill"))
    let attributes = AlarmAttributes(
      presentation: AlarmPresentation(alert: alert), metadata: NudgeInfo(test: test),
      tintColor: Print.engine)
    let sound: AlertConfiguration.AlertSound =
      ["harbor", "chime"].contains(tone) ? .named(tone + ".wav") : .default
    let config = AlarmManager.AlarmConfiguration<NudgeInfo>.alarm(
      schedule: .fixed(date), attributes: attributes, sound: sound)
    _ = try await manager.schedule(id: id, configuration: config)
    guard try manager.alarms.contains(where: { $0.id == id }) else { throw AlarmIssue.readback }
  }
  func testTime() -> Date? {
    guard let alarm = try? manager.alarms.first(where: { $0.id == Self.testID }),
      case .fixed(let date) = alarm.schedule
    else { return nil }
    return date
  }
}

struct DueIntent: AppIntent {
  static var title: LocalizedStringResource = "Check due Peachline alarms"
  static var authenticationPolicy: IntentAuthenticationPolicy { .alwaysAllowed }
  static var openAppWhenRun: Bool { false }
  func perform() async throws -> some IntentResult {
    try await DueWork.shared.run()
    return .result()
  }
}

struct NudgeShortcuts: AppShortcutsProvider {
  static var appShortcuts: [AppShortcut] {
    AppShortcut(
      intent: DueIntent(), phrases: ["Check due \(.applicationName) alarms"],
      shortTitle: "Check due Peachline alarms", systemImageName: "alarm")
  }
}

struct TonePicker: View {
  @Binding var tone: String
  var body: some View {
    Picker("Tone", selection: $tone) {
      Text("System sound").tag("default")
      Text("Harbor").tag("harbor")
      Text("Chime").tag("chime")
    }
  }
}

struct TestControls: View {
  @State private var date = Date().addingTimeInterval(600)
  @State private var tone = "default"
  @State private var result: LocalizedStringKey = "No test scheduled"
  var body: some View {
    Section {
      Text("Local test only. No account or credit needed. Check your volume.")
      DatePicker("Today", selection: $date, displayedComponents: .hourAndMinute).environment(
        \.locale, Locale(identifier: "en_GB"))
      HStack {
        ForEach([2, 10], id: \.self) { n in
          Button("+\(n) min") { date = Date().addingTimeInterval(Double(n * 60)) }.buttonStyle(
            .bordered)
        }
      }
      TonePicker(tone: $tone)
      Button("Schedule test alarm") {
        Task {
          do {
            guard Calendar.current.isDateInToday(date), date > Date() else {
              throw AlarmIssue.expired
            }
            try await Bells.shared.authorize()
            try await Bells.shared.schedule(Bells.testID, at: date, tone: tone, test: true)
            await refresh()
          } catch AlarmIssue.expired { result = "Choose a future time today." } catch {
            result = "Alarm unavailable. Check Settings."
          }
        }
      }.accessibilityIdentifier("scheduleTest")
      HStack {
        Button("Cancel") {
          Task {
            try? await Bells.shared.cancel(Bells.testID)
            await refresh()
          }
        }
        Button("Stop") {
          Task {
            try? await Bells.shared.stopTest()
            await refresh()
          }
        }
      }.buttonStyle(.bordered)
      Text(result).foregroundStyle(.secondary).accessibilityLabel(Text(result))
      Button("Open Settings") {
        UIApplication.shared.open(URL(string: UIApplication.openSettingsURLString)!)
      }
    } header: {
      Label("Test alarm", systemImage: "alarm.fill").foregroundStyle(Print.carmine)
    }.listRowBackground(Print.stock).task { await refresh() }
  }
  func refresh() async {
    if let t = await Bells.shared.testTime() {
      result = "Scheduled · \(Clock.time(t,TimeZone.current.identifier))"
    } else {
      result = "No test scheduled"
    }
  }
}
