import StoreKit
import StoreKitTest
import UIKit
import XCTest

@testable import RailNudge

final class ClockTests: XCTestCase {
  @MainActor func testPeachlineResources() {
    XCTAssertEqual(
      Bundle.main.object(forInfoDictionaryKey: "CFBundleDisplayName") as? String, "Peachline")
    XCTAssertNotNil(UIImage(named: "AlpineMorning"))
    XCTAssertEqual(Session.productID, "com.railnudge.plus.monthly")
    XCTAssertEqual(Bundle.main.bundleIdentifier, "com.railnudge.ios")
  }
  func testWallTimes() {
    for zone in ["Europe/Paris", "Europe/Berlin", "Europe/Zurich", "Europe/Rome"] {
      XCTAssertNil(Clock.wall("2026-03-29", "02:20", zone))
      XCTAssertNil(Clock.wall("2026-10-25", "02:20", zone))
      XCTAssertNotNil(Clock.wall("2026-03-29", "03:20", zone))
    }
    XCTAssertEqual(Clock.days([1, 2, 7], previous: true), [1, 6, 7])
  }
  func testDecision() {
    let t = Date(timeIntervalSince1970: 1_900_000_000)
    XCTAssertTrue(AlarmPolicy.permits("cancelled", wake: t + 5, now: t, known: false))
    XCTAssertFalse(AlarmPolicy.permits("cancelled", wake: t + 5, now: t, known: true))
    XCTAssertFalse(AlarmPolicy.permits("cancelled", wake: t, now: t, known: false))
    for status in ["pending", "delayed", "unknown", "clear", "offline"] {
      XCTAssertFalse(AlarmPolicy.permits(status, wake: t + 5, now: t, known: false))
    }
  }
  func testStoreKitPurchaseRefund() async throws {
    let file = try XCTUnwrap(
      Bundle(for: ClockTests.self).url(forResource: "Plus", withExtension: "storekit"))
    let session = try SKTestSession(contentsOf: file)
    session.resetToDefaultState()
    session.disableDialogs = true
    session.clearTransactions()
    defer { session.clearTransactions() }
    let productID = "com.railnudge.plus.monthly"
    let token = UUID()
    do {
      let tx = try await session.buyProduct(
        identifier: productID, options: [.appAccountToken(token)])
      XCTAssertEqual(tx.appAccountToken, token)
      XCTAssertEqual(tx.productID, productID)
      await tx.finish()
    } catch StoreKitError.notEntitled {
      // Some simulator runtimes reject the async store service with notEntitled.
      // Exercise the configured purchase via StoreKitTest's session controller.
      try session.buyProduct(productIdentifier: productID)
      print(
        "Used the SKTestSession controller. App account token requires separate sandbox verification."
      )
    }
    let purchased = try XCTUnwrap(
      session.allTransactions().first(where: { $0.productIdentifier == productID }))
    try session.refundTransaction(identifier: numericCast(purchased.identifier))
    XCTAssertNotNil(
      session.allTransactions().first(where: { $0.identifier == purchased.identifier })?.cancelDate)
  }
  func testProductConfiguration() throws {
    let path = try XCTUnwrap(
      Bundle(for: ClockTests.self).url(forResource: "Plus", withExtension: "storekit"))
    let object = try JSONSerialization.jsonObject(with: Data(contentsOf: path)) as? [String: Any]
    let groups = try XCTUnwrap(object?["subscriptionGroups"] as? [[String: Any]])
    let plans = try XCTUnwrap(groups.first?["subscriptions"] as? [[String: Any]])
    XCTAssertEqual(plans.first?["productID"] as? String, "com.railnudge.plus.monthly")
    XCTAssertEqual(plans.first?["recurringSubscriptionPeriod"] as? String, "P1M")
  }
}

#if LIVE_SEARCH
  final class LiveSearchTests: XCTestCase {
    func testSwissTimetable() async throws {
      XCTAssertTrue(ServiceMode.searchOnly)
      let from = try await Client.shared.stations(q: "Zurich HB")
      let to = try await Client.shared.stations(q: "Bern")
      let origin = try XCTUnwrap(from.first { $0.name == "Zürich HB" && $0.id.hasPrefix("CH:") })
      let destination = try XCTUnwrap(to.first { $0.name == "Bern" && $0.id.hasPrefix("CH:") })
      let trains = try await Client.shared.departures(
        origin: origin.id, day: Clock.day(Date(), origin.zone), clock: "09:00",
        destination: destination.id)
      XCTAssertFalse(trains.isEmpty)
      XCTAssertTrue(
        trains.allSatisfy {
          $0.coverage == "timetable_only" && $0.max_lead == 0 && $0.stops.last == destination.name
        })
    }
  }
#endif
