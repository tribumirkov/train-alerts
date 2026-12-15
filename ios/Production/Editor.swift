import SwiftUI

struct Editor: View {
  @Binding var path: NavigationPath
  let j: RNJourney
  let existing: RNBoard?
  @EnvironmentObject var s: Session
  @State var repeating = false
  @State var days = Set<Int>()
  @State var check: Date
  @State var previous = false
  @State var alarm = false
  @State var wake: Date
  @State var tone = "default"
  @State var saving = false
  @State var permitted = false
  init(journey: RNJourney, path: Binding<NavigationPath>, existing: RNBoard? = nil) {
    self._path = path
    self.j = journey
    self.existing = existing
    let r = existing?.rule
    let dep = Clock.wall(journey.day, journey.time, journey.zone) ?? Date()
    let t = Clock.wall(journey.day, r?.check ?? "", journey.zone) ?? dep.addingTimeInterval(-1800)
    _check = State(initialValue: t)
    _previous = State(initialValue: r?.previous ?? (Clock.day(t, journey.zone) != journey.day))
    _wake = State(
      initialValue: Clock.wall(journey.day, r?.wake ?? "", journey.zone)
        ?? t.addingTimeInterval(300))
    _days = State(initialValue: Set(r?.weekdays ?? []))
    _repeating = State(initialValue: r?.weekdays.isEmpty == false)
    _alarm = State(initialValue: r?.wake.isEmpty == false)
    _tone = State(initialValue: r?.tone ?? "default")
  }
  var rule: RNRule {
    RNRule(
      check: Clock.time(check, j.zone), device: alarm ? s.phone?.id ?? "" : "", journey: j,
      previous: previous, tone: tone, wake: alarm ? Clock.time(wake, j.zone) : "",
      weekdays: repeating ? days.sorted() : [])
  }
  var next: [(check: Date, departure: Date, wake: Date?)] { Clock.next(rule, after: Date()) }
  func dayName(_ n: Int) -> String { Calendar.current.weekdaySymbols[n % 7] }
  var body: some View {
    Form {
      Section {
        Ticket(j: j)
        if let d = Clock.wall(j.day, j.time, j.zone) { Text(verbatim: Clock.display(d, j.zone)) }
        DisclosureGroup("Stops") { Text(verbatim: j.stops.joined(separator: "  ·  ")) }
        if j.max_lead > 0 {
          Text("Coverage · up to \(j.max_lead) min before departure")
        } else {
          Text("Timetable only · alerts unavailable")
        }
      }.listRowBackground(Print.stock)
      if j.max_lead > 0 {
        schedule
        delivery
        if let first = next.first, !repeating || !days.isEmpty {
          if first.departure.timeIntervalSince(first.check) > Double(j.max_lead * 60) {
            Text("Cancellation coverage unavailable for this check.")
          } else {
            confirmation
          }
        } else {
          Text(
            "Choose days and a future check before departure. Leave at least three minutes before an alarm."
          )
        }
      }
    }.paperBackground().navigationTitle("Train check")
  }
  @ViewBuilder var schedule: some View {
    Section("Service dates") {
      Picker("Service dates", selection: $repeating) {
        Text("Once").tag(false)
        Text("Repeat").tag(true)
      }.pickerStyle(.segmented)
      if repeating {
        Text("The selected service date is the start date. No holiday exclusions.")
        ForEach(1...7, id: \.self) { n in
          Toggle(
            dayName(n),
            isOn: Binding(
              get: { days.contains(n) },
              set: { active in if active { days.insert(n) } else { days.remove(n) } }))
        }
      }
    }
    Section("One snapshot") {
      Toggle("Previous evening", isOn: $previous)
      DatePicker("Check at", selection: $check, displayedComponents: .hourAndMinute)
        .environment(\.timeZone, TimeZone(identifier: j.zone) ?? .current).environment(
          \.locale, Locale(identifier: "en_GB")
        )
        .onChange(of: check) { _, t in wake = t.addingTimeInterval(300) }
      Text("One snapshot at your chosen time. Later changes are not monitored.")
    }
  }
  @ViewBuilder var delivery: some View {
    Section("Notify only if cancelled") {
      Text(
        "A notification is sent after the decision. Delivery can be delayed. An optional later alarm needs a Shortcut and may not sound."
      )
      Toggle("Wake me with an alarm", isOn: $alarm)
      if alarm {
        DatePicker("Wake", selection: $wake, displayedComponents: .hourAndMinute)
          .environment(\.timeZone, TimeZone(identifier: j.zone) ?? .current).environment(
            \.locale, Locale(identifier: "en_GB"))
        TonePicker(tone: $tone)
        Text(
          "Allow five minutes. Set the Shortcut one minute after the check. Once scheduled, AlarmKit can sound through Silent Mode and Focus."
        )
        NavigationLink("Alarm automation") { Guide() }
        Button("Allow alarms") {
          Task {
            await s.perform {
              try await Bells.shared.authorize()
              permitted = true
            }
          }
        }
      }
    }
  }
  @ViewBuilder var confirmation: some View {
    Section("Next check") {
      Text(verbatim: j.title)
      if repeating { Text(verbatim: days.sorted().map(dayName).joined(separator: " · ")) }
      ForEach(next, id: \.check) { item in
        VStack(alignment: .leading, spacing: 4) {
          Text(verbatim: Clock.display(item.check, j.zone)).font(.callout.monospacedDigit())
          if let t = item.wake { Label(Clock.display(t, j.zone), systemImage: "alarm") }
        }
      }
      if alarm, let t = next.first?.check.addingTimeInterval(60) {
        Text("Shortcut").bold()
        Text(verbatim: Clock.display(t, TimeZone.current.identifier))
        if repeating {
          Text(
            verbatim: Clock.days(days.sorted(), previous: previous).map(dayName).joined(
              separator: " · "))
        }
      }
      LoginView()
      if s.signedIn {
        if !s.notify {
          Button("Enable notifications") { Task { await s.perform { try await s.register(true) } } }
          Button("Open Settings") {
            UIApplication.shared.open(URL(string: UIApplication.openSettingsURLString)!)
          }
          Text("Notifications unavailable")
        } else {
          Label("Notifications enabled", systemImage: "bell")
        }
      }
      Credit()
      if s.signedIn && s.plan?.used == true && s.plan?.paid != true {
        Subscription(selected: j)
      } else {
        Button("Save watch") { Task { await save() } }
          .disabled(
            s.plan == nil || saving || (alarm && (!permitted || s.phone == nil))
              || (!s.notify && !alarm))
      }
    }
  }
  func save() async {
    saving = true
    defer { saving = false }
    await s.perform {
      if let b = existing {
        _ = try await s.client.editWatch(key: b.id, body: rule)
        try await DueWork.shared.clear(watch: b.id)
      } else {
        _ = try await s.client.createWatch(body: rule)
      }
      await s.refresh()
      path = NavigationPath()
    }
  }
}
