import SwiftUI

struct Scenario: Codable {
  let id: UUID
  let report: Date
  let wake: Date
  let status: String
  let tone: String
}
actor DueWork {
  static let shared = DueWork()
  func log(_ text: String) {
    let defaults = UserDefaults.standard
    let previous = defaults.stringArray(forKey: "trace") ?? []
    defaults.set(
      Array(([Date().ISO8601Format() + " · " + text] + previous).prefix(24)), forKey: "trace")
  }
  func run() async throws {
    log("intent started")
    guard let data = UserDefaults.standard.data(forKey: "scenario"),
      let rule = try? JSONDecoder().decode(Scenario.self, from: data), Date() >= rule.report,
      Date() < rule.wake
    else {
      log("outside window")
      return
    }
    log("decision " + rule.status)
    guard rule.status == "cancelled" else {
      log("silent")
      return
    }
    do {
      try await Bells.shared.schedule(rule.id, at: rule.wake, tone: rule.tone)
      log("AlarmKit readback OK")
    } catch {
      log("scheduling failed")
      throw error
    }
  }
  func reset() async throws {
    let d = UserDefaults.standard
    if let data = d.data(forKey: "scenario"),
      let s = try? JSONDecoder().decode(Scenario.self, from: data)
    {
      try await Bells.shared.cancel(s.id)
    }
    d.removeObject(forKey: "scenario")
    d.removeObject(forKey: "trace")
  }
  func arm(_ scenario: Scenario) async throws {
    try await reset()
    UserDefaults.standard.set(try JSONEncoder().encode(scenario), forKey: "scenario")
    log(
      "armed only · " + scenario.status + " · " + scenario.report.ISO8601Format() + " → "
        + scenario.wake.ISO8601Format())
  }
}
@main struct LabApp: App {
  var body: some Scene { WindowGroup { LabHome() } }
}
struct LabHome: View {
  @State var report = Date().addingTimeInterval(300)
  @State var wake = Date().addingTimeInterval(600)
  @State var status = "cancelled"
  @State var tone = "default"
  @AppStorage("traceMarker") var marker = 0
  @State var message: LocalizedStringKey?
  @Environment(\.scenePhase) var phase
  var body: some View {
    NavigationStack {
      Form {
        Section {
          VStack(alignment: .leading, spacing: 9) {
            Label("LAB  /  OFFLINE", systemImage: "flask.fill").font(.headline.monospaced())
              .foregroundStyle(Print.peach)
            Text("Local alarm and locked Shortcut tests. All travel decisions are simulated.")
              .foregroundStyle(.white)
          }.padding(.vertical, 6)
        }.listRowBackground(Print.petrol)
        TestControls()
        Section("Locked simulation · today") {
          Picker("Decision", selection: $status) {
            ForEach(["cancelled", "delayed", "operating", "offline", "unknown"], id: \.self) {
              Text(LocalizedStringKey($0)).tag($0)
            }
          }
          DatePicker("Decision at", selection: $report, displayedComponents: .hourAndMinute)
            .environment(\.locale, Locale(identifier: "en_GB"))
          DatePicker("Wake", selection: $wake, displayedComponents: .hourAndMinute)
            .environment(\.locale, Locale(identifier: "en_GB"))
          Button("+5 / +10 minutes") {
            report = Date().addingTimeInterval(300)
            wake = Date().addingTimeInterval(600)
          }
          TonePicker(tone: $tone)
          Text(
            "Run Check due Peachline alarms once unlocked. Create a Time of Day personal automation for one minute after the decision. Select Run Immediately and allow locked execution. Remove it after testing."
          )
          Button("Arm without scheduling") {
            Task {
              guard report > Date(), wake.timeIntervalSince(report) >= 180,
                Calendar.current.isDateInToday(wake)
              else {
                message = "Choose future times today, at least three minutes apart."
                return
              }
              do {
                try await Bells.shared.authorize()
                try await DueWork.shared.arm(
                  Scenario(id: UUID(), report: report, wake: wake, status: status, tone: tone))
                message = nil
                marker += 1
              } catch { message = "Alarm setup failed. Check Settings." }
            }
          }
          Button("Run intent now") {
            Task {
              _ = try? await DueIntent().perform()
              marker += 1
            }
          }
          Button("Clean up", role: .destructive) {
            Task {
              do {
                try await DueWork.shared.reset()
                marker += 1
                message = nil
              } catch { message = "Unable to cancel" }
            }
          }
          if let message { Text(message).foregroundStyle(Print.carmine) }
        }
        Section("Evidence") {
          ForEach(UserDefaults.standard.stringArray(forKey: "trace") ?? [], id: \.self) {
            Text(verbatim: $0).font(.footnote.monospaced())
          }
        }.id(marker)
      }.paperBackground().navigationTitle("Peachline Lab").tint(Print.carmine).onChange(of: phase) {
        _, _ in marker += 1
      }
    }
  }
}
