import SwiftUI

struct StationList: View {
  @Binding var selection: RNStation?
  var source: String? = nil
  @Environment(\.dismiss) var dismiss
  @State var query = ""
  @State var matches: [RNStation] = []
  @State var failure: LocalizedStringKey?
  @EnvironmentObject var s: Session
  var body: some View {
    List {
      if selection != nil {
        Button("Clear") {
          selection = nil
          dismiss()
        }
      }
      if let failure { Text(failure) }
      ForEach(matches, id: \.id) { station in
        Button {
          selection = station
          dismiss()
        } label: {
          VStack(alignment: .leading) {
            Text(
              verbatim: station.name + " · "
                + (station.country == "?"
                  ? String(station.id.prefix(while: { $0 != ":" })) : station.country)
            ).font(.headline)
            Text(verbatim: station.locality + " · " + station.id).font(.caption).foregroundStyle(
              .secondary)
          }
        }
      }
      Text("Search available timetables by name or station ID. Coverage varies by route.")
        .foregroundStyle(.secondary)
    }.paperBackground().toolbar(.visible, for: .navigationBar).navigationTitle("Station")
      .searchable(text: $query, prompt: "Name or alias")
      .task(id: query) {
        matches = []
        failure = nil
        guard query.count >= 2 else { return }
        do {
          try await Task.sleep(for: .milliseconds(300))
          let list = try await s.client.stations(q: query)
          try Task.checkCancellation()
          matches = list.filter { station in
            source.map { station.id.hasPrefix($0 + ":") } ?? true
          }
          if matches.isEmpty { failure = "No matching stations in available feeds." }
        } catch { if !Task.isCancelled { failure = s.errorMessage(error) } }
      }
  }
}

struct SearchView: View {
  @Binding var path: NavigationPath
  @EnvironmentObject var s: Session
  @State var from: RNStation?
  @State var to: RNStation?
  @State var date = Date().addingTimeInterval(3600)
  @State var coverage: [RNCoverage] = []
  @State var list: [RNJourney] = []
  @State var searched = false
  @State var busy = false
  var zone: String { from?.zone ?? TimeZone.current.identifier }
  var body: some View {
    Form {
      Section {
        NavigationLink {
          StationList(selection: $from)
        } label: {
          LabeledContent {
            Text(verbatim: from?.name ?? "—")
          } label: {
            Label {
              Text("From").foregroundStyle(Print.ink)
            } icon: {
              Image(systemName: "circle.circle.fill").foregroundStyle(Print.carmine)
            }
          }
        }
        NavigationLink {
          StationList(selection: $to, source: from?.id.components(separatedBy: ":").first)
        } label: {
          LabeledContent {
            Text(verbatim: to?.name ?? "—")
          } label: {
            Label {
              Text("To · optional").foregroundStyle(Print.ink)
            } icon: {
              Image(systemName: "mappin.circle.fill").foregroundStyle(Print.pine)
            }
          }
        }
        .disabled(from == nil)
        DatePicker(
          "Departure", selection: $date, in: Date()...,
          displayedComponents: [.date, .hourAndMinute]
        )
        .environment(\.timeZone, TimeZone(identifier: zone) ?? .current).environment(
          \.locale, Locale(identifier: "en_GB"))
        Text(verbatim: Clock.display(date, zone)).font(.caption)
        Button {
          guard let from else { return }
          busy = true
          Task {
            defer { busy = false }
            await s.perform {
              list = try await s.client.departures(
                origin: from.id, day: Clock.day(date, zone), clock: Clock.time(date, zone),
                destination: to?.id ?? "")
              searched = true
            }
          }
        } label: {
          Label("Find departures", systemImage: "magnifyingglass").font(.headline)
            .frame(maxWidth: .infinity).padding(.vertical, 4)
        }.disabled(from == nil || busy || from == to)
      }.disabled(busy).listRowBackground(Print.stock)
      if busy { ProgressView() }
      if searched && list.isEmpty {
        Text("No matching departures. A missing timetable does not mean cancellation.")
      }
      ForEach(list, id: \.trip) { j in
        NavigationLink(value: j) {
          VStack(alignment: .leading) {
            Ticket(j: j)
            if j.max_lead > 0 {
              Text("Coverage · up to \(j.max_lead) min before departure")
            } else {
              Text("Timetable only · alerts unavailable").foregroundStyle(.secondary)
            }
          }
        }
      }
      Section("Data sources") {
        if ServiceMode.searchOnly {
          Text("Search direct trains. Select both stations from the same timetable.")
          ForEach(coverage, id: \.source) { entry in
            LabeledContent(
              entry.status == "unavailable" ? LocalizedStringKey("Unavailable") : "Timetable",
              value: entry.source)
          }
          Link("Data sources", destination: URL(string: "https://peachline.voronio.com/#sources")!)
        }
        Text(
          "Coverage is confirmed per departure. German and Italian cancellation checks are unavailable."
        )
        Text(
          verbatim:
            "SNCF Voyageurs · ODbL · opentransportdata.swiss · Schedule data generated by gtfs.de / DELFI e.V. · CC BY 4.0 · STA / Open Data Hub Südtirol · CC0"
        ).font(
          .footnote)
      }
    }.paperBackground().toolbar(.visible, for: .navigationBar).navigationTitle("Find a train")
      .task { if ServiceMode.searchOnly { coverage = (try? await s.client.coverage()) ?? [] } }
      .onChange(of: from) { _, _ in
        to = nil
        clear()
      }.onChange(of: to) {
        _, _ in clear()
      }.onChange(of: date) { _, _ in clear() }
  }
  func clear() {
    list = []
    searched = false
  }
}
