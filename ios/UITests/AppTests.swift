import XCTest

final class AppTests: XCTestCase {
  @MainActor private func openStationPicker() -> XCUIApplication {
    let app = XCUIApplication()
    app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_GB"]
    app.launch()
    continueAfterFailure = false
    let start = app.buttons["addTrain"]
    XCTAssertTrue(start.waitForExistence(timeout: 10))
    start.tap()
    let from = app.buttons["fromStation"]
    XCTAssertTrue(from.waitForExistence(timeout: 8))
    from.tap()
    return app
  }

  @MainActor func testStationFieldVisibleWithoutScrolling() {
    let app = openStationPicker()
    let field = app.textFields["stationSearch"]
    XCTAssertTrue(field.waitForExistence(timeout: 5))
    XCTAssertTrue(field.isHittable)
    XCTAssertTrue(app.staticTexts["stationHint"].exists)
    capture(app, "Station picker")
    field.typeText("Z")
    XCTAssertTrue(app.staticTexts["stationHint"].exists)
    app.buttons["clearSearch"].tap()
    XCTAssertFalse(app.buttons["clearSearch"].exists)
    XCTAssertTrue(field.isHittable)
  }

  #if LIVE_SEARCH
    @MainActor func testLiveStationSelection() {
      let app = openStationPicker()
      func selectStation(_ query: String, _ label: String) {
        let field = app.textFields["stationSearch"]
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        XCTAssertTrue(field.isHittable)
        field.typeText(query)
        let row = app.buttons.matching(NSPredicate(format: "label CONTAINS %@", label)).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 18))
        capture(app, query)
        row.tap()
        XCTAssertTrue(app.navigationBars["Find a train"].waitForExistence(timeout: 6))
      }
      selectStation("Zurich HB", "Zürich HB · CH")
      app.buttons["toStation"].tap()
      selectStation("Bern", "Bern · CH")
      let find = app.buttons["Find departures"]
      XCTAssertTrue(find.isEnabled)
      find.tap()
      let trains = app.buttons.matching(
        NSPredicate(format: "label CONTAINS %@", "Zürich HB → Bern"))
      XCTAssertTrue(trains.firstMatch.waitForExistence(timeout: 18))
      capture(app, "Swiss departures")
    }
  #endif

  @MainActor func testBrowseAndAlarm() {
    let app = XCUIApplication()
    app.launchArguments = ["-AppleLanguages", "(en)", "-AppleLocale", "en_GB"]
    app.launch()
    let addTrain = app.buttons["addTrain"]
    XCTAssertTrue(addTrain.waitForExistence(timeout: 10))
    let shot = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
    shot.name = "Watches"
    shot.lifetime = .keepAlways
    add(shot)
    addTrain.tap()
    XCTAssertTrue(app.navigationBars["Find a train"].waitForExistence(timeout: 4))
    capture(app, "Find a train")
    app.navigationBars.buttons.firstMatch.tap()
    app.tabBars.buttons["Settings"].tap()
    XCTAssertTrue(app.buttons["scheduleTest"].waitForExistence(timeout: 4))
    capture(app, "Alarm settings")
  }
  @MainActor func testLocalizedTickets() {
    for (language, locale, action) in [
      ("de", "de_DE", "Zug hinzufügen"), ("fr", "fr_FR", "Ajouter un train"),
      ("it", "it_IT", "Aggiungi treno"),
    ] {
      let app = XCUIApplication()
      app.launchArguments = ["-AppleLanguages", "(\(language))", "-AppleLocale", locale]
      if language == "de" {
        app.launchArguments += [
          "-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryXXXL",
        ]
      }
      app.launch()
      let button = app.buttons["addTrain"]
      XCTAssertTrue(button.waitForExistence(timeout: 10))
      XCTAssertTrue(button.label.contains(action), button.label)
      capture(app, "Welcome-\(language)")
      app.terminate()
    }
  }

  @MainActor func capture(_ app: XCUIApplication, _ name: String) {
    let photo = XCTAttachment(screenshot: XCUIScreen.main.screenshot())
    photo.name = name
    photo.lifetime = .keepAlways
    add(photo)
  }
}
