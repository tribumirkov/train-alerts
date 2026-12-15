import XCTest

final class AppTests: XCTestCase {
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
