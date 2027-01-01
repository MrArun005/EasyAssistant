import AppKit
import Vision
import PDFKit

func recognize(_ handler: VNImageRequestHandler) throws -> String {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    try handler.perform([request])
    return (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }.joined(separator: "\n")
}
let url = URL(fileURLWithPath: CommandLine.arguments[1])
if url.pathExtension.lowercased() == "pdf" {
    guard let pdf = PDFDocument(url: url), !pdf.isLocked else { exit(1) }
    var result = ""
    for i in 0..<min(50, pdf.pageCount) {
        guard let page = pdf.page(at:i) else { continue }
        var content = page.string ?? ""
        if content.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && i < 5 {
            let image = page.thumbnail(of:NSSize(width:1800,height:2400),for:.mediaBox)
            if let cg = image.cgImage(forProposedRect:nil,context:nil,hints:nil) {
                content = try recognize(VNImageRequestHandler(cgImage:cg,options:[:]))
            }
        }
        result += content + "\n"
        if result.count >= 12000 { break }
    }
    print(result.prefix(12000))
} else {
    print(try recognize(VNImageRequestHandler(url:url,options:[:])))
}
