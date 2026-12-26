// SPDX-License-Identifier: MIT
import CryptoKit
import Foundation
import Security

private let context = Data("matoi-catalog-v1\n".utf8)
private let keyFile = URL(fileURLWithPath: "public-key.txt")
private let source = URL(fileURLWithPath: "catalog.json")
private let artifact = URL(fileURLWithPath: "catalog.signed")
private let item: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrAccount as String: "ed25519-v1",
    kSecAttrService as String: "io.github.kitsuyui.matoi-catalog.signer",
    kSecAttrSynchronizable as String: false
]

func require(_ ok: Bool, _ message: String) throws {
    if !ok { throw Failure(message: message) }
}
struct Failure: Error { let message: String }

@MainActor func signingKey() throws -> Curve25519.Signing.PrivateKey {
    var query = item
    query[kSecReturnData as String] = true
    var stored: CFTypeRef?
    let status = SecItemCopyMatching(query as CFDictionary, &stored)
    guard status == errSecSuccess, let data = stored as? Data else {
        throw Failure(message: "Cannot read the local signing key (\(status)).")
    }
    return try Curve25519.Signing.PrivateKey(rawRepresentation: data)
}

@MainActor func createKey() throws {
    try require(!FileManager.default.fileExists(atPath: keyFile.path), "A public key already exists.")
    let key = Curve25519.Signing.PrivateKey()
    var query = item
    query[kSecAttrLabel as String] = "Matoi catalog signing key (Ed25519)"
    query[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
    query[kSecValueData as String] = key.rawRepresentation
    let status = SecItemAdd(query as CFDictionary, nil)
    try require(status == errSecSuccess, "Keychain insertion failed (\(status)). Existing keys are never overwritten.")
    try (key.publicKey.rawRepresentation.base64EncodedString() + "\n").write(
        to: keyFile, atomically: true, encoding: .utf8)
}

func validate(_ data: Data, live: Bool) throws -> Int {
    // Reject JSON booleans that NSNumber would bridge to integers.
    struct Header: Decodable { let schema, serial: Int }
    let header = try? JSONDecoder().decode(Header.self, from: data)
    let obj = try JSONSerialization.jsonObject(with: data)
    guard let root = obj as? [String: Any], Set(root.keys) == ["schema", "serial", "issued", "expires", "rules"],
          header?.schema == 1, let serial = header?.serial, (1...Int(Int32.max)).contains(serial),
          let start = ISO8601DateFormatter().date(from: root["issued"] as? String ?? ""),
          let end = ISO8601DateFormatter().date(from: root["expires"] as? String ?? ""),
          end > start, end.timeIntervalSince(start) <= 366 * 86400,
          let rules = root["rules"] as? [[String: String]], rules.count <= 512, data.count + 89 <= 131072
    else { throw Failure(message: "Invalid schema, dates, serial or size.") }
    if live { try require(start <= Date() && Date() < end, "Check the publication dates.") }
    var seen = Set<String>()
    for rule in rules {
        guard Set(rule.keys) == ["id","kind","value"], let id = rule["id"], id.utf8.count <= 155,
              id.wholeMatch(of: /[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+/) != nil,
              seen.insert(id.lowercased()).inserted, let value = rule["value"], value.utf8.count <= 1024
        else { throw Failure(message: "Invalid or duplicate rule.") }
        let valid: Bool
        switch rule["kind"] {
        case "sparkle":
            valid = value.wholeMatch(of: /https:\/\/(?:persistent\.oaistatic\.com|release\.files\.ghostty\.org|pkgs\.tailscale\.com)\/[A-Za-z0-9_.\/-]+/) != nil && !value.contains("..")
        case "github":
            valid = value.wholeMatch(of: /[A-Za-z0-9][A-Za-z0-9-]{0,38}\/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/) != nil
        case "cask": valid = value.wholeMatch(of: /[a-z0-9][a-z0-9@+._-]{0,127}/) != nil
        case "successor": valid = value.wholeMatch(of: /[1-9][0-9]{0,11}/) != nil
        case "noSource": valid = value.isEmpty
        default: valid = false
        }
        try require(valid, "Unsupported source for \(id).")
    }
    return serial
}

func verified(_ wire: Data, key: Curve25519.Signing.PublicKey) throws -> Data {
    guard wire.count <= 131072, wire.count > 89, wire[88] == 10,
          let signature = Data(base64Encoded: wire.prefix(88)), signature.count == 64 else {
        throw Failure(message: "Invalid signed file.")
    }
    let data = Data(wire.dropFirst(89))
    try require(key.isValidSignature(signature, for: context + data), "Signature verification failed.")
    return data
}

@MainActor func run() throws {
    let command = CommandLine.arguments.dropFirst().first
    if command == "init" { return try createKey() }
    let encoded = try String(contentsOf: keyFile, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines)
    guard let bytes = Data(base64Encoded: encoded) else { throw Failure(message: "Invalid public key.") }
    let key = try Curve25519.Signing.PublicKey(rawRepresentation: bytes)
    let data = try Data(contentsOf: source)
    let serial = try validate(data, live: true)
    if command == "sign" {
        if FileManager.default.fileExists(atPath: artifact.path) {
            let old = try verified(Data(contentsOf: artifact), key: key)
            let oldSerial = try validate(old, live: false)
            try require(serial > oldSerial || old == data, "Increment serial before signing a change.")
        }
        let signer = try signingKey()
        try require(signer.publicKey.rawRepresentation == bytes, "Keychain and public key do not match.")
        let signature = try signer.signature(for: context + data)
        let wire = Data((signature.base64EncodedString() + "\n").utf8) + data
        try require(try verified(wire, key: key) == data, "Signing failed.")
        try wire.write(to: artifact, options: .atomic)
    } else {
        try require(command == "verify", "Usage: catalog-tool init | sign | verify")
    }
    let published = try verified(Data(contentsOf: artifact), key: key)
    try require(published == data, "catalog.json and catalog.signed differ.")
    print("Verified catalog serial \(serial).")
}

do { try run() }
catch {
    let message = (error as? Failure)?.message ?? "Unable to process catalog data."
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(1)
}
