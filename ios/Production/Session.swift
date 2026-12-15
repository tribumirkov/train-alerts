import AuthenticationServices
import CryptoKit
import StoreKit
import SwiftUI
import UserNotifications

@MainActor final class Delegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
  static var deviceToken = ""
  func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]? = nil
  ) -> Bool {
    UNUserNotificationCenter.current().delegate = self
    return true
  }
  func application(
    _ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken token: Data
  ) {
    Self.deviceToken = token.map { String(format: "%02x", $0) }.joined()
    NotificationCenter.default.post(name: Notification.Name("registered"), object: nil)
  }
  func application(
    _ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error
  ) {
    NotificationCenter.default.post(name: Notification.Name("registrationFailed"), object: nil)
  }
  nonisolated func userNotificationCenter(
    _ center: UNUserNotificationCenter, willPresent notification: UNNotification
  ) async -> UNNotificationPresentationOptions { [.banner, .sound] }
}

@MainActor final class Session: ObservableObject {
  static let productID = "com.railnudge.plus.monthly"
  @Published var boards: [RNBoard] = []
  @Published var plan: RNPlan?
  @Published var product: Product?
  @Published var message: LocalizedStringKey?
  @Published var notify = false
  @Published var phone: RNRegistered? = Vault.load("phone")
  @Published var signedIn = (Vault.load("auth") as RNCredentials?) != nil
  @Published var nonce = ""
  @Published var busy = false
  let client = Client.shared
  private var registering = false
  private var registerAgain = false
  var price: String? {
    guard let p = product, let period = p.subscription?.subscriptionPeriod, period.unit == .month,
      period.value == 1
    else { return nil }
    return p.displayPrice
  }
  func perform(_ action: () async throws -> Void) async {
    do { try await action() } catch is CancellationError {} catch {
      if (error as? ServiceError)?.code == "sign_in" && signedIn {
        signedIn = false
        plan = nil
        boards = []
      }
      message = errorMessage(error)
    }
  }
  func errorMessage(_ e: Error) -> LocalizedStringKey {
    switch (e as? ServiceError)?.code {
    case "sign_in": return "Sign in again."
    case "unconfigured": return "Server not configured. You can still test an alarm."
    case "plus_required": return "Peachline Plus is required."
    case "changed": return "Timetable changed. Select the train again."
    case "reserved": return "The free check is reserved by another watch."
    case "clock_change", "invalid_time", "alarm_lead": return "Check the times and clock changes."
    case "unsupported", "outside_coverage":
      return "Cancellation coverage unavailable for this check."
    case "store_unavailable", "ownership": return "Subscription verification failed. Try Restore."
    default:
      return e is AlarmIssue
        ? "Alarm unavailable. Check Settings." : "Could not connect. Try again."
    }
  }
  func challenge() async {
    nonce = (try? await client.challenge().value) ?? ""
  }
  func finishSignIn(_ response: Result<ASAuthorization, Error>) async {
    await perform {
      guard let c = try response.get().credential as? ASAuthorizationAppleIDCredential,
        let jwt = c.identityToken, let code = c.authorizationCode
      else { throw ServiceError("sign_in") }
      let auth = try await client.login(
        body: RNLogin(
          code: String(decoding: code, as: UTF8.self), nonce: nonce,
          token: String(decoding: jwt, as: UTF8.self)))
      try Vault.save(auth, "auth")
      signedIn = true
      await refresh()
      await entitlements()
    }
    if !signedIn { await challenge() }
  }
  func register(_ prompt: Bool = false) async throws {
    guard !registering else {
      registerAgain = true
      return
    }
    registering = true
    defer {
      registering = false
      if registerAgain {
        registerAgain = false
        Task { try? await register() }
      }
    }
    let center = UNUserNotificationCenter.current()
    if prompt { _ = try await center.requestAuthorization(options: [.alert, .sound]) }
    let status = await center.notificationSettings().authorizationStatus
    let allowed = status == .authorized || status == .provisional
    if allowed && Delegate.deviceToken.isEmpty {
      UIApplication.shared.registerForRemoteNotifications()
    }
    let token = Delegate.deviceToken
    notify = allowed && !token.isEmpty
    guard signedIn else { return }
    let env = Bundle.main.object(forInfoDictionaryKey: "AppleEnvironment") as? String ?? "Sandbox"
    let entry = try await client.register(
      body: RNRegistration(
        enabled: notify, environment: env, id: phone?.id ?? "", token: token))
    try Vault.save(entry, "phone")
    phone = entry
  }
  func refresh() async {
    guard signedIn else { return }
    await perform {
      plan = try await client.plan()
      boards = try await client.watches()
      try await register()
      try await DueWork.shared.run()
    }
  }
  func reset() async {
    try? await DueWork.shared.clear()
    Vault.clear()
    UIApplication.shared.unregisterForRemoteNotifications()
    signedIn = false
    phone = nil
    plan = nil
    boards = []
    notify = false
    nonce = ""
  }
  func update(_ b: RNBoard, _ action: String) async {
    await perform {
      if action == "delete" {
        _ = try await client.deleteWatch(key: b.id)
      } else {
        _ = try await client.changeWatch(key: b.id, body: RNAction(action: action))
      }
      try await DueWork.shared.clear(watch: b.id)
      await refresh()
    }
  }
  func loadPrice() async { product = try? await Product.products(for: [Self.productID]).first }
  func process(_ result: VerificationResult<StoreKit.Transaction>) async throws {
    guard case .verified(let tx) = result, tx.productID == Self.productID,
      let account = plan?.account,
      tx.appAccountToken == UUID(uuidString: account)
    else { throw ServiceError("ownership") }
    plan = try await client.purchase(body: RNValue(value: result.jwsRepresentation))
    await tx.finish()
  }
  func entitlements() async {
    for await entry in StoreKit.Transaction.currentEntitlements { try? await process(entry) }
    for await entry in StoreKit.Transaction.unfinished { try? await process(entry) }
  }
  func buy() async {
    guard plan?.used == true, let product, price != nil, let account = plan?.account,
      let uuid = UUID(uuidString: account)
    else { return }
    busy = true
    defer { busy = false }
    await perform {
      switch try await product.purchase(options: [.appAccountToken(uuid)]) {
      case .success(let result): try await process(result)
      case .pending: message = "Purchase pending approval."
      case .userCancelled: break
      @unknown default: throw ServiceError("store_unavailable")
      }
    }
  }
}

struct LoginView: View {
  @EnvironmentObject var s: Session
  var body: some View {
    if !s.signedIn {
      SignInWithAppleButton(.signIn) { request in
        request.nonce = SHA256.hash(data: Data(s.nonce.utf8)).map { String(format: "%02x", $0) }
          .joined()
      } onCompletion: { response in
        Task { await s.finishSignIn(response) }
      }
      .frame(height: 48).disabled(s.nonce.isEmpty).task { await s.challenge() }
      if s.nonce.isEmpty {
        Button("Retry connection") {
          Task {
            await s.challenge()
            if s.nonce.isEmpty { s.message = "Could not connect. Try again." }
          }
        }
      }
    }
  }
}
