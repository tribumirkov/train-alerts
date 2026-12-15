import StoreKit
import SwiftUI

struct Credit: View {
  @EnvironmentObject var s: Session
  var body: some View {
    if s.plan?.paid == true {
      Label("Included with Peachline Plus", systemImage: "checkmark.circle.fill")
    } else if s.plan?.used == true {
      Text("Free check used. Peachline Plus is required.")
    } else if s.plan?.reserved.isEmpty == false {
      Text("One free check reserved. Pause or delete that watch to release it.")
    } else {
      Text(
        "One successful check free per account. No automatic purchase. Repeating watches pause after the free check."
      )
    }
  }
}

struct Subscription: View {
  var selected: RNJourney? = nil
  @EnvironmentObject var s: Session
  var body: some View {
    Section {
      Credit()
      Text(
        "Monthly auto-renewal for continued checks. Cancel in Apple subscriptions before renewal. Access continues through your paid period."
      )
      if s.plan?.paid != true, s.plan?.used == true, let j = selected, j.max_lead > 0 {
        if let price = s.price {
          Button("Subscribe · \(price) per month") {
            Task {
              await s.perform {
                let current = try await s.client.departures(
                  origin: j.origin, day: j.day, clock: j.time, destination: j.destination)
                guard
                  current.contains(where: {
                    $0.signature == j.signature && $0.max_lead >= j.max_lead
                  })
                else { throw ServiceError("unsupported") }
                await s.buy()
              }
            }
          }.disabled(
            s.busy || !s.signedIn)
        } else {
          Text("Price unavailable")
        }
      }
      Button("Restore purchases") {
        Task {
          await s.perform {
            try await AppStore.sync()
            await s.entitlements()
            await s.refresh()
          }
        }
      }.disabled(!s.signedIn)
      Link(
        "Manage subscription",
        destination: URL(string: "https://apps.apple.com/account/subscriptions")!)
      Link(
        "Terms of use",
        destination: URL(
          string: "https://www.apple.com/legal/internet-services/itunes/dev/stdeula/")!)
      NavigationLink("Privacy") { Privacy() }
    } header: {
      Label("Peachline Plus", systemImage: "ticket.fill").foregroundStyle(Print.carmine)
    }.listRowBackground(Print.stock).task { await s.loadPrice() }
  }
}
struct Privacy: View {
  var body: some View {
    List {
      Text(
        "No location access. Searches go to the server. We store your Apple account identifier, train rules, device credentials and purchase status to run checks."
      )
      Text(
        "Results expire after 30 days. Delete your account to remove active data. Backup copies expire separately. Deletion does not cancel your Apple subscription."
      )
      Text(
        "Rail data depends on the selected operator. A missing update is not proof of operation.")
      Text(verbatim: "SNCF Voyageurs · transport.data.gouv.fr · ODbL")
      Text(verbatim: "opentransportdata.swiss · DB InfraGO AG")
      Text(verbatim: "STA · Open Data Hub Südtirol · CC0")
    }.paperBackground().navigationTitle("Privacy")
  }
}

struct AccountView: View {
  @EnvironmentObject var s: Session
  @State private var removing = false
  var body: some View {
    NavigationStack {
      List {
        if !ServiceMode.searchOnly {
          LoginView()
        } else {
          Text("Timetable only · alerts unavailable")
        }
        TestControls()
        if s.signedIn && !ServiceMode.searchOnly {
          Section("Delivery") {
            Text(
              s.notify ? LocalizedStringKey("Notifications enabled") : "Notifications unavailable")
            Button("Enable notifications") {
              Task { await s.perform { try await s.register(true) } }
            }
            NavigationLink("Alarm automation") { Guide() }
          }
        }
        if !ServiceMode.searchOnly { Subscription() }
        if s.signedIn && !ServiceMode.searchOnly {
          Button("Sign out on all devices") {
            Task {
              await s.perform {
                _ = try await s.client.logout()
                await s.reset()
              }
            }
          }
          Button("Delete account", role: .destructive) { removing = true }
            .confirmationDialog(
              "Delete watches, devices and account? This cannot be undone. Cancel Plus separately in Apple subscriptions.",
              isPresented: $removing, titleVisibility: .visible
            ) {
              Button("Delete account", role: .destructive) {
                Task {
                  await s.perform {
                    let deletion = try await s.client.removeAccount()
                    await s.reset()
                    if !deletion.revoked {
                      s.message =
                        "Account deleted. Remove Peachline in Sign in with Apple settings."
                    }
                  }
                }
              }
            }
        }
      }.paperBackground().navigationTitle("Settings")
    }
  }
}
struct Guide: View {
  @EnvironmentObject var s: Session
  var body: some View {
    List {
      Text(
        "After first unlock, run Check due Peachline alarms once in Shortcuts and allow access. Create a Time of Day personal automation. Choose Run Immediately and allow locked execution where available."
      )
      Text(
        "Use one automation per device time, one minute after the check. Combine weekdays at the same time. For one date, add a date guard and remove it afterwards."
      )
      ForEach(groups.keys.sorted(), id: \.self) { key in
        VStack(alignment: .leading) {
          Text(verbatim: key).bold()
          Text(verbatim: groups[key, default: []].joined(separator: " · "))
        }
      }
      Text(
        "Use the previous weekday for evening checks. Update automations after time, zone or watch changes. Remove unused ones. Peachline cannot install or verify them."
      )
      Text(
        "Only a confirmed cancellation schedules a local alarm. Network, permissions and Shortcuts can prevent it. An offline phone may keep a previously scheduled alarm."
      )
    }.paperBackground().navigationTitle("Alarm automation")
  }
  var groups: [String: [String]] {
    var result = [String: [String]]()
    let z = TimeZone.current.identifier
    for board in s.boards where !board.rule.wake.isEmpty && board.rule.device == s.phone?.id {
      for upcoming in board.upcoming {
        if let t = Clock.instant(upcoming.due)?.addingTimeInterval(60) {
          let day = Clock.date(t, z)
          let key = Clock.time(t, z) + " " + z
          if !result[key, default: []].contains(day) { result[key, default: []].append(day) }
        }
      }
    }
    return result
  }
}
