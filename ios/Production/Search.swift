import SwiftUI

struct StationList: View {
  @Binding var selection: RNStation?
  var source: String? = nil
  @Environment(\.dismiss) private var dismiss
  @EnvironmentObject private var s: Session
  @FocusState private var focused: Bool
  @State private var query = ""
  @State private var attempt = 0
  @State private var response: Response?

  private struct Search: Equatable {
    let term: String
    let attempt: Int
  }

  private struct Response {
    let search: Search
    let stations: [RNStation]
    let failure: LocalizedStringKey?
  }

  var body: some View {
    let search = Search(
      term: query.trimmingCharacters(in: .whitespacesAndNewlines), attempt: attempt)
    VStack(spacing: 0) {
      HStack(spacing: 10) {
        Image(systemName: "magnifyingglass").foregroundStyle(Print.pine).accessibilityHidden(true)
        TextField(
          "Station name or ID", text: $query,
          prompt: Text("Station name or ID").foregroundColor(Print.muted)
        )
        .focused($focused).autocorrectionDisabled().textInputAutocapitalization(.never)
        .submitLabel(.search).onSubmit { focused = false }
        .frame(minHeight: 48).accessibilityIdentifier("stationSearch")
        if !query.isEmpty {
          Button {
            query = ""
            focused = true
          } label: {
            Image(systemName: "xmark.circle.fill").frame(width: 44, height: 44)
          }.foregroundStyle(Print.muted).accessibilityLabel("Clear search")
            .accessibilityIdentifier("clearSearch")
        }
      }
      .padding(.leading, 14).padding(.trailing, 4).padding(.vertical, 2)
      .background(Print.stock, in: RoundedRectangle(cornerRadius: 14))
      .overlay {
        RoundedRectangle(cornerRadius: 14)
          .stroke(focused ? Print.carmine : Print.muted, lineWidth: focused ? 2 : 1)
          .allowsHitTesting(false)
      }
      .padding(.horizontal, 16).padding(.vertical, 12)
      List {
        if search.term.count < 2 {
          Text("Type at least two characters to find a station.")
            .foregroundStyle(Print.muted).listRowBackground(Color.clear).accessibilityIdentifier(
              "stationHint")
        } else if search.term.count > 100 {
          Text("Use 100 characters or fewer.")
        } else if let response, response.search == search {
          if let failure = response.failure {
            Text(failure)
            Button("Retry connection") { attempt += 1 }
          } else if response.stations.isEmpty {
            Text("No matching stations in available feeds.")
          } else {
            ForEach(response.stations, id: \.id) { station in
              stationRow(station)
            }
          }
        } else {
          HStack {
            ProgressView()
            Text("Searching…")
          }
        }
        if selection != nil {
          Button("Remove selected station") {
            selection = nil
            dismiss()
          }
        }
      }
      .listStyle(.plain).scrollContentBackground(.hidden).scrollDismissesKeyboard(.interactively)
    }
    .foregroundStyle(Print.ink).background(Print.paper.ignoresSafeArea())
    .toolbar(.visible, for: .navigationBar)
    .navigationTitle(source == nil ? LocalizedStringKey("From") : "To · optional")
    .navigationBarTitleDisplayMode(.inline)
    .onAppear { focused = true }
    .task(id: search) { await find(search) }
  }

  private func stationRow(_ station: RNStation) -> some View {
    Button {
      selection = station
      dismiss()
    } label: {
      VStack(alignment: .leading, spacing: 4) {
        Text(
          verbatim: station.name + " · "
            + (station.country == "?"
              ? String(station.id.prefix(while: { $0 != ":" })) : station.country)
        )
        .font(.headline).foregroundStyle(Print.ink)
        Text(verbatim: station.locality + " · " + station.id)
          .font(.caption).foregroundStyle(Print.muted)
      }.frame(maxWidth: .infinity, alignment: .leading).contentShape(Rectangle())
    }.listRowBackground(Print.stock)
  }

  private func find(_ search: Search) async {
    response = nil
    guard (2...100).contains(search.term.count) else { return }
    do {
      try await Task.sleep(for: .milliseconds(300))
      let list = try await s.client.stations(q: search.term)
      try Task.checkCancellation()
      let matches = list.filter { station in
        source.map { station.id.hasPrefix($0 + ":") } ?? true
      }
      response = Response(search: search, stations: matches, failure: nil)
    } catch {
      guard !Task.isCancelled else { return }
      response = Response(search: search, stations: [], failure: s.errorMessage(error))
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
        .accessibilityIdentifier("fromStation")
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
        .disabled(from == nil).accessibilityIdentifier("toStation")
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
