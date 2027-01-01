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
func object(_ name: String, _ kind: String, _ fields: [String]) -> DynamicGenerationSchema {
    // "tool" comes first, so the choice is made before the details are written.
    var properties = [DynamicGenerationSchema.Property(name: "tool",
        schema: DynamicGenerationSchema(name: name + "_name", anyOf: [kind]))]
    for field in fields {
        properties.append(DynamicGenerationSchema.Property(name: field, schema: DynamicGenerationSchema(type: String.self)))
    }
    return DynamicGenerationSchema(name: name, properties: properties)
}

@available(macOS 26.0, *)
func step(_ input: [String: Any], _ model: SystemLanguageModel) async throws -> [String: Any] {
    let root: DynamicGenerationSchema
    if let names = input["names"] as? [String] {
        let name = DynamicGenerationSchema(name: "ToolName", anyOf: names)
        root = DynamicGenerationSchema(name: "Plan", properties: [
            DynamicGenerationSchema.Property(name: "steps",
                schema: DynamicGenerationSchema(arrayOf: name, minimumElements: 1, maximumElements: 12))])
    } else {
        var choices = [object("FinalAnswer", "answer", ["answer"])]
        for tool in input["tools"] as? [[String: Any]] ?? [] {
            if let name = tool["name"] as? String {
                choices.append(object("Call_" + name, name, tool["fields"] as? [String] ?? []))
            }
        }
        root = DynamicGenerationSchema(name: "Step", anyOf: choices)
    }
    let schema = try GenerationSchema(root: root, dependencies: [])
    let instructions = input["instructions"] as? String ?? ""
    let session = LanguageModelSession(model: model, instructions: instructions)
    let prompt = input["prompt"] as? String ?? ""
    let response = try await session.respond(to: prompt, schema: schema, includeSchemaInPrompt: false,
        options: GenerationOptions(sampling: .greedy, maximumResponseTokens: 500))
    let content = try JSONSerialization.jsonObject(with: Data(response.content.jsonString.utf8))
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
