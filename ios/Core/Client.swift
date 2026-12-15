import Foundation
import Security

enum ServiceMode {
  static var searchOnly: Bool {
    Bundle.main.object(forInfoDictionaryKey: "APIBase") as? String
      == "https://peachline.voronio.com"
  }
}

enum Vault {
  static func query(_ name: String) -> [String: Any] {
    [
      kSecClass as String: kSecClassGenericPassword,
      kSecAttrService as String: Bundle.main.bundleIdentifier ?? "RailNudge",
      kSecAttrAccount as String: name,
    ]
  }
  static func load<T: Decodable>(_ name: String) -> T? {
    var q = query(name)
    q[kSecReturnData as String] = true
    var item: CFTypeRef?
    guard SecItemCopyMatching(q as CFDictionary, &item) == errSecSuccess, let d = item as? Data
    else { return nil }
    return try? JSONDecoder().decode(T.self, from: d)
  }
  static func save<T: Encodable>(_ item: T, _ name: String) throws {
    var q = query(name)
    let attrs: [String: Any] = [
      kSecValueData as String: try JSONEncoder().encode(item),
      kSecAttrAccessible as String: name == "phone"
        ? kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        : kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
    ]
    let code = SecItemUpdate(q as CFDictionary, attrs as CFDictionary)
    if code == errSecItemNotFound {
      q.merge(attrs) { _, v in v }
      guard SecItemAdd(q as CFDictionary, nil) == errSecSuccess else {
        throw ServiceError("storage")
      }
    } else if code != errSecSuccess {
      throw ServiceError("storage")
    }
  }
  static func clear() {
    for k in ["phone", "auth"] { SecItemDelete(query(k) as CFDictionary) }
  }
}

struct ServiceError: Error {
  let code: String
  init(_ code: String) { self.code = code }
}
actor Client {
  static let shared = Client()
  enum Access { case publicAccess, account, phone }
  private let timetableSession: URLSession = {
    let config = URLSessionConfiguration.ephemeral
    config.httpShouldSetCookies = false
    config.urlCredentialStorage = nil
    config.urlCache = nil
    return URLSession(configuration: config)
  }()

  private func readTimetable(_ request: URLRequest) async throws -> (Data, URLResponse) {
    do {
      return try await timetableSession.data(for: request)
    } catch let error as URLError where [.timedOut, .networkConnectionLost].contains(error.code) {
      // A new query cancels the previous task, including any pending retry.
      try Task.checkCancellation()
      return try await timetableSession.data(for: request)
    }
  }

  private var refreshing: Task<RNCredentials, Error>?
  private func renew(_ old: RNCredentials) async throws {
    if let latest: RNCredentials = Vault.load("auth"), latest.access != old.access { return }
    if let running = refreshing {
      _ = try await running.value
      return
    }
    let task = Task {
      let new = try await rotate(body: RNValue(value: old.refresh))
      guard let current: RNCredentials = Vault.load("auth"), current.account == new.account else {
        throw ServiceError("sign_in")
      }
      try Vault.save(new, "auth")
      return new
    }
    refreshing = task
    defer { refreshing = nil }
    _ = try await task.value
  }
  func request<T: Decodable>(
    _ method: String, _ path: String, _ query: [URLQueryItem], _ body: Data?, _ access: Access,
    retry: Bool = true
  ) async throws -> T {
    if ServiceMode.searchOnly {
      guard method == "GET", access == .publicAccess,
        ["/v1/coverage", "/v1/stations", "/v1/departures"].contains(path)
      else { throw ServiceError("unconfigured") }
    }
    guard let base = Bundle.main.object(forInfoDictionaryKey: "APIBase") as? String,
      var c = URLComponents(string: base + path), c.scheme == "https",
      c.host?.hasSuffix(".invalid") == false
    else { throw ServiceError("unconfigured") }
    if !query.isEmpty { c.queryItems = query }
    guard let url = c.url else { throw ServiceError("unconfigured") }
    var req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 7)
    req.httpMethod = method
    req.httpBody = body
    req.setValue("application/json", forHTTPHeaderField: "Content-Type")
    let credentials: RNCredentials? = access == .account ? Vault.load("auth") : nil
    if access != .publicAccess {
      let phone: RNRegistered? = access == .phone ? Vault.load("phone") : nil
      guard let key = credentials?.access ?? phone?.scope else { throw ServiceError("sign_in") }
      req.setValue("Bearer " + key, forHTTPHeaderField: "Authorization")
    }
    let (data, response): (Data, URLResponse)
    if method == "GET" && access == .publicAccess {
      (data, response) = try await readTimetable(req)
    } else {
      (data, response) = try await URLSession(configuration: .ephemeral).data(for: req)
    }
    let code = (response as? HTTPURLResponse)?.statusCode
    if code == 401, retry, let credentials {
      try await renew(credentials)
      return try await request(method, path, query, body, access, retry: false)
    }
    guard code == 200 else {
      let detail = try? JSONDecoder().decode([String: String].self, from: data)
      throw ServiceError(detail?["detail"] ?? "network")
    }
    return try JSONDecoder().decode(T.self, from: data)
  }
}
