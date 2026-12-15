import AuthenticationServices
import StoreKit
import SwiftUI

@main struct PeachlineApp: App {
  @UIApplicationDelegateAdaptor(Delegate.self) var delegate
  @StateObject private var s = Session()
  @Environment(\.scenePhase) private var phase
  var body: some Scene {
    WindowGroup {
      TabView {
        Tab("Watches", systemImage: "tram.fill") { Home() }
        Tab("Settings", systemImage: "gearshape") { AccountView() }
      }.environmentObject(s).tint(Print.carmine)
        .task {
          guard !ServiceMode.searchOnly else { return }
          await s.refresh()
          await s.entitlements()
          for await update in StoreKit.Transaction.updates {
            if s.signedIn { await s.perform { try await s.process(update) } }
          }
        }
        .onChange(of: phase) { _, p in
          if p == .active && !ServiceMode.searchOnly { Task { await s.refresh() } }
        }
        .onReceive(NotificationCenter.default.publisher(for: Notification.Name("registered"))) {
          _ in Task { await s.perform { try await s.register() } }
        }
        .onReceive(
          NotificationCenter.default.publisher(for: Notification.Name("registrationFailed"))
        ) { _ in s.message = "Notifications unavailable" }
        .onReceive(
          NotificationCenter.default.publisher(
            for: ASAuthorizationAppleIDProvider.credentialRevokedNotification)
        ) { _ in
          Task {
            _ = try? await s.client.logout()
            await s.reset()
          }
        }
        .alert(
          "Peachline",
          isPresented: Binding(get: { s.message != nil }, set: { if !$0 { s.message = nil } })
        ) {
          Button("OK") { s.message = nil }
        } message: {
          if let msg = s.message { Text(msg) }
        }
    }
  }
}

func label(_ code: String) -> LocalizedStringKey {
  switch code {
  case "clear": return "No cancellation reported"
  case "cancelled": return "Cancelled"
  case "not_scheduled": return "Not scheduled"
  case "missed": return "Check missed"
  case "plus_required": return "Paused · Plus required"
  case "paused": return "Paused"
  case "complete": return "Complete"
  case "attention": return "Review timetable"
  case "pending", "active": return "Scheduled"
  case "accepted": return "Accepted by APNs"
  case "scheduled": return "Alarm scheduled"
  case "failed", "invalid", "rejected": return "Delivery issue"
  default: return "Unknown"
  }
}

struct Ticket: View {
  let j: RNJourney
  var body: some View {
    VStack(alignment: .leading, spacing: 7) {
      ViewThatFits(in: .horizontal) {
        HStack(spacing: 12) {
          time
          number
        }
        VStack(alignment: .leading) {
          time
          number
        }
      }
      Text(verbatim: j.title).font(.headline)
      Text(verbatim: j.operator + " · " + j.direction).font(.subheadline)
        .foregroundStyle(Print.muted)
    }.foregroundStyle(Print.ink).accessibilityElement(children: .combine)
  }
  var time: some View {
    Text(verbatim: j.time).font(.title.bold().monospacedDigit())
  }
  var number: some View {
    Text(verbatim: j.number.isEmpty ? (j.source == "DE-FV" ? j.route : "—") : j.number).font(
      .headline.monospaced()
    ).foregroundStyle(Print.petrol)
      .padding(.horizontal, 10).padding(.vertical, 4)
      .background(Print.peach, in: RoundedRectangle(cornerRadius: 5))
  }
}

struct Home: View {
  @EnvironmentObject var s: Session
  @State var path = NavigationPath()
  var body: some View {
    NavigationStack(path: $path) {
      ScrollView {
        LazyVStack(spacing: 22) {
          Masthead(compact: !s.boards.isEmpty)
          if s.boards.isEmpty {
            welcome
          } else {
            addTrain
            Text("\(s.boards.count) watches").font(.subheadline.bold()).foregroundStyle(Print.muted)
              .frame(maxWidth: .infinity, alignment: .leading)
            ForEach(s.boards, id: \.id) { board in
              NavigationLink(value: board.id) { WatchTicket(board: board) }
                .buttonStyle(.plain)
            }
          }
        }.padding(.horizontal, 20).padding(.vertical, 24)
      }
      .background(Print.paper.ignoresSafeArea())
      .toolbar(.hidden, for: .navigationBar)
      .refreshable { if !ServiceMode.searchOnly { await s.refresh() } }
      .navigationDestination(for: String.self) { key in
        if key == "new" {
          SearchView(path: $path)
        } else if let b = s.boards.first(where: { $0.id == key }) {
          Detail(board: b, path: $path)
        }
      }
      .navigationDestination(for: RNJourney.self) { j in Editor(journey: j, path: $path) }
    }
  }
  private var welcome: some View {
    VStack(spacing: 0) {
      AlpineMorning()
      VStack(spacing: 17) {
        Text(
          ServiceMode.searchOnly
            ? LocalizedStringKey("Find a train") : "Which train should we check?"
        )
        .font(.system(.title2, design: .serif, weight: .bold))
        .foregroundStyle(Print.ink).multilineTextAlignment(.center)
        addTrain
      }.padding(20)
      Perforation()
      HStack(alignment: .top, spacing: 13) {
        Image(systemName: ServiceMode.searchOnly ? "calendar" : "bell.fill").font(.headline)
          .foregroundStyle(Print.carmine)
          .padding(10).background(Print.peach.opacity(0.23), in: Circle()).accessibilityHidden(true)
        VStack(alignment: .leading, spacing: 5) {
          Text(
            ServiceMode.searchOnly
              ? LocalizedStringKey("Timetable only · alerts unavailable")
              : "Notify only if cancelled"
          ).font(.headline).foregroundStyle(Print.ink)
          Text(
            ServiceMode.searchOnly
              ? LocalizedStringKey(
                "Search direct trains. Select both stations from the same timetable.")
              : "We check once at the time you choose. Later changes aren’t monitored."
          )
          .font(.subheadline).foregroundStyle(Print.muted)
        }.fixedSize(horizontal: false, vertical: true)
      }.frame(maxWidth: .infinity, alignment: .leading).padding(20)
    }
    .background(Print.stock).clipShape(RoundedRectangle(cornerRadius: 21))
    .shadow(color: Print.petrol.opacity(0.12), radius: 12, y: 5)
  }
  private var addTrain: some View {
    Button {
      path.append("new")
    } label: {
      Label("Add a train", systemImage: "plus").font(.headline)
        .foregroundStyle(.white).padding(.vertical, 16).frame(maxWidth: .infinity)
        .background(Print.engine, in: RoundedRectangle(cornerRadius: 14))
    }.buttonStyle(.plain).accessibilityIdentifier("addTrain")
  }
}

private struct WatchTicket: View {
  let board: RNBoard
  var body: some View {
    VStack(alignment: .leading, spacing: 0) {
      HStack {
        Ticket(j: board.rule.journey)
        Spacer()
        Image(systemName: "chevron.right").foregroundStyle(Print.muted).accessibilityHidden(true)
      }.padding(18)
      Perforation()
      VStack(alignment: .leading, spacing: 7) {
        Text(label(board.status)).font(.headline)
          .foregroundStyle(board.status == "active" ? Print.pine : Print.carmine)
        if let first = board.upcoming.first, let date = Clock.instant(first.due) {
          Text("Next check").font(.caption).foregroundStyle(Print.muted)
          Text(verbatim: Clock.display(date, board.rule.journey.zone))
            .font(.callout.monospacedDigit())
        }
        if let last = board.history.first {
          Text(label(last.status)).foregroundStyle(
            last.status == "cancelled" ? Print.carmine : Print.muted)
        }
      }.padding(18)
    }.foregroundStyle(Print.ink).background(Print.stock)
      .clipShape(RoundedRectangle(cornerRadius: 18))
  }
}

struct Detail: View {
  let board: RNBoard
  @Binding var path: NavigationPath
  @EnvironmentObject var s: Session
  var body: some View {
    List {
      Ticket(j: board.rule.journey)
      Text(label(board.status))
      if board.status == "plus_required" { Subscription(selected: board.rule.journey) }
      Section("Next check") {
        ForEach(board.upcoming, id: \.id) { u in
          if let d = Clock.instant(u.due) {
            Text(verbatim: Clock.display(d, board.rule.journey.zone))
          }
        }
      }
      Section("History") {
        ForEach(board.history, id: \.id) { r in
          VStack(alignment: .leading, spacing: 6) {
            Text(label(r.status)).bold()
            if let t = Clock.instant(r.finished) {
              Text(verbatim: Clock.display(t, board.rule.journey.zone))
            }
            if !r.source.isEmpty { Text(verbatim: r.source + " · " + String(r.age) + " s") }
            switch r.reason {
            case "stale", "stale_update", "static_unavailable", "outage", "missing", "missing_stop",
              "unresolved", "conflict", "ambiguous":
              Text("No reliable current update")
            case "changed": Text("Timetable changed. Select the train again.")
            case "skipped": Text("Boarding or arrival stop cancelled")
            case "full": Text("Train cancelled")
            case "clock_change": Text("Check the times and clock changes.")
            default: EmptyView()
            }
            if !r.observed.isEmpty { Text(verbatim: r.observed) }
            if !r.push.isEmpty {
              ForEach(Array(r.push.split(separator: ",").enumerated()), id: \.offset) { entry in
                Text(label(String(entry.element)))
              }
            }
            if !r.alarm.isEmpty { Text(label(r.alarm)) }
          }.font(.callout)
        }
      }
      if !board.rule.wake.isEmpty { NavigationLink("Alarm automation") { Guide() } }
      NavigationLink("Edit") { Editor(journey: board.rule.journey, path: $path, existing: board) }
      if board.status == "active" {
        Button("Pause") { Task { await s.update(board, "pause") } }
      } else if board.status != "complete" {
        Button("Resume") { Task { await s.update(board, "resume") } }
      }
      Button("Delete watch", role: .destructive) {
        Task {
          await s.update(board, "delete")
          if s.message == nil { path = NavigationPath() }
        }
      }
    }.paperBackground().toolbar(.visible, for: .navigationBar).navigationTitle("Train details")
  }
}
