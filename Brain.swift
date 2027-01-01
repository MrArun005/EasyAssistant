// Plans one step with the language model built into macOS 26 and later. Nothing leaves this Mac.
// Reads one JSON object per line: {"status": true}, a preview with "names", or a conversation with "tools".
import Foundation
#if canImport(FoundationModels)
import FoundationModels
#endif

func finish(_ value: [String: Any]) -> Never {
    let data = (try? JSONSerialization.data(withJSONObject: value)) ?? Data("{}".utf8)
    print(String(decoding: data, as: UTF8.self))
    exit(0)
}

#if canImport(FoundationModels)
@available(macOS 26.0, *)
func unavailable(_ model: SystemLanguageModel) -> String? {
    switch model.availability {
    case .available:
        return nil
    case .unavailable(.deviceNotEligible):
        return "This Mac does not support Apple's on-device model."
    case .unavailable(.appleIntelligenceNotEnabled):
        return "Turn on Apple Intelligence in System Settings to use the built-in model."
    case .unavailable(.modelNotReady):
        return "macOS is still downloading its built-in model. Try again later."
    default:
        return "Apple's on-device model is unavailable."
    }
}

func say(_ value: [String: Any]) {
    let data = (try? JSONSerialization.data(withJSONObject: value)) ?? Data("{}".utf8)
    FileHandle.standardOutput.write(data + Data("\n".utf8))
}

func hear() -> [String: Any]? {
    guard let line = readLine() else { return nil }
    return (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any]
}

/// Passes one call at a time to the assistant, which checks it, asks for approval and runs it.
actor Bridge {
    func run(_ name: String, _ arguments: String) -> String {
        say(["call": ["name": name, "arguments": (try? JSONSerialization.jsonObject(with: Data(arguments.utf8))) ?? [:]]])
        guard let reply = hear(), let result = reply["result"] as? String else { exit(0) }
        return result
    }
}

@available(macOS 26.0, *)
struct Remote: Tool {
    typealias Arguments = GeneratedContent
    let name: String
    let description: String
    let parameters: GenerationSchema
    let bridge: Bridge
    func call(arguments: GeneratedContent) async throws -> String {
        await bridge.run(name, arguments.jsonString)
    }
}

@available(macOS 26.0, *)
func plan(_ input: [String: Any], _ model: SystemLanguageModel) async throws -> [String: Any] {
    let list = DynamicGenerationSchema(arrayOf: DynamicGenerationSchema(name: "ToolName", anyOf: input["names"] as? [String] ?? []),
                                       minimumElements: 1, maximumElements: 12)
    let root = DynamicGenerationSchema(name: "Plan", properties: [.init(name: "steps", schema: list)])
    let session = LanguageModelSession(model: model, instructions: input["instructions"] as? String ?? "")
    let response = try await session.respond(to: input["prompt"] as? String ?? "",
        schema: try GenerationSchema(root: root, dependencies: []), includeSchemaInPrompt: false,
        options: GenerationOptions(sampling: .greedy, maximumResponseTokens: 300))
    return ["content": try JSONSerialization.jsonObject(with: Data(response.content.jsonString.utf8))]
}

/// One conversation. Each line in is a prompt or a tool result, each line out is a call or an answer.
@available(macOS 26.0, *)
func converse(_ input: [String: Any], _ model: SystemLanguageModel) async throws {
    let bridge = Bridge()
    var tools: [any Tool] = []
    for tool in input["tools"] as? [[String: Any]] ?? [] {
        let name = tool["name"] as? String ?? ""
        let fields = (tool["fields"] as? [[String: String]] ?? []).map {
            DynamicGenerationSchema.Property(name: $0["name"] ?? "", description: $0["description"],
                                             schema: DynamicGenerationSchema(type: String.self))
        }
        tools.append(Remote(name: name, description: tool["description"] as? String ?? "",
            parameters: try GenerationSchema(root: DynamicGenerationSchema(name: name + "_arguments", properties: fields),
                                             dependencies: []), bridge: bridge))
    }
    let session = LanguageModelSession(model: model, tools: tools, instructions: input["instructions"] as? String ?? "")
    while let prompt = hear()?["prompt"] as? String {
        let response = try await session.respond(to: prompt,
            options: GenerationOptions(sampling: .greedy, maximumResponseTokens: 600))
        say(["answer": response.content])
    }
}
#endif

guard let input = hear() else {
    finish(["error": "Invalid input"])
}
#if canImport(FoundationModels)
if #available(macOS 26.0, *) {
    let model = SystemLanguageModel.default
    if let reason = unavailable(model) {
        finish(["error": reason, "unavailable": true])
    }
    if input["status"] != nil {
        var size = 4096
        if #available(macOS 26.4, *) { size = model.contextSize }
        finish(["ready": true, "context": size])
    }
    do {
        if input["names"] != nil {
            finish(try await plan(input, model))
        }
        try await converse(input, model)
        exit(0)
    } catch {
        finish(["error": "Apple's model stopped: " + String(String(describing: error).prefix(300))])
    }
}
#endif
finish(["error": "The built-in model needs macOS 26 or newer and a matching Xcode.", "unavailable": true])
