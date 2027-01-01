import Foundation
import Vision
import PDFKit
let url = URL(fileURLWithPath: CommandLine.arguments[1])
if url.pathExtension.lowercased() == "pdf" {
    guard let pdf = PDFDocument(url: url), !pdf.isLocked else { exit(1) }
    var result = ""
    for i in 0..<min(50, pdf.pageCount) {
        result += (pdf.page(at: i)?.string ?? "") + "\n"
        if result.count >= 12000 { break }
    }
    print(result.prefix(12000))
} else {
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    try VNImageRequestHandler(url: url, options: [:]).perform([request])
    for line in request.results ?? [] {
        if let text = line.topCandidates(1).first { print(text.string) }
    }
}
