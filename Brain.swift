// Plans one step with the language model built into macOS 26 and later. Nothing leaves this Mac.
// Input on stdin: {"instructions", "prompt", "tools": [{"name", "fields"}]} or {"names": [...]} or {"status": true}.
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

@available(macOS 26.0, *)
func object(_ name: String, _ fields: [DynamicGenerationSchema.Property]) throws -> GenerationSchema {
    try GenerationSchema(root: DynamicGenerationSchema(name: name, properties: fields), dependencies: [])
}

@available(macOS 26.0, *)
func text(_ name: String, _ description: String? = nil) -> DynamicGenerationSchema.Property {
    DynamicGenerationSchema.Property(name: name, description: description, schema: DynamicGenerationSchema(type: String.self))
}

@available(macOS 26.0, *)
func step(_ input: [String: Any], _ model: SystemLanguageModel) async throws -> [String: Any] {
    let session = LanguageModelSession(model: model, instructions: input["instructions"] as? String ?? "")
    func ask(_ prompt: String, _ schema: GenerationSchema, show: Bool = false) async throws -> [String: Any] {
        let response = try await session.respond(to: prompt, schema: schema, includeSchemaInPrompt: show,
            options: GenerationOptions(sampling: .greedy, maximumResponseTokens: 500))
        return try JSONSerialization.jsonObject(with: Data(response.content.jsonString.utf8)) as? [String: Any] ?? [:]
    }
    let prompt = input["prompt"] as? String ?? ""
    if let names = input["names"] as? [String] {
        let list = DynamicGenerationSchema(arrayOf: DynamicGenerationSchema(name: "ToolName", anyOf: names),
                                           minimumElements: 1, maximumElements: 12)
        return ["content": try await ask(prompt, object("Plan", [.init(name: "steps", schema: list)]))]
    }
    let tools = input["tools"] as? [[String: Any]] ?? []
    let names = ["answer"] + tools.compactMap { $0["name"] as? String }
    // Saying what is done and left first stops the model from repeating steps or finishing early.
    let choice = try await ask(prompt, object("Step", [
        text("done", "Parts of the request that the results already show done or answered, in a few words"),
        text("left", "Parts still to do, or nothing"),
        .init(name: "tool", description: "Next tool, or answer when nothing is left",
              schema: DynamicGenerationSchema(name: "ToolName", anyOf: names))]))
    let name = choice["tool"] as? String ?? "answer"
    let fields = name == "answer" ? ["answer"]
        : tools.first { $0["name"] as? String == name }?["fields"] as? [String] ?? []
    var content: [String: Any] = [:]
    if !fields.isEmpty {
        content = try await ask(name == "answer" ? "Write the brief final answer for the user, with the facts found."
                                : "Give the exact values for \(name).", object("Details", fields.map { text($0) }))
    }
    content["tool"] = name
    return ["content": content]
}
#endif

guard let input = (try? JSONSerialization.jsonObject(with: FileHandle.standardInput.readDataToEndOfFile())) as? [String: Any] else {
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
        finish(try await step(input, model))
    } catch {
        finish(["error": "Apple's model stopped: " + String(String(describing: error).prefix(300))])
    }
}
#endif
finish(["error": "The built-in model needs macOS 26 or newer and a matching Xcode.", "unavailable": true])
